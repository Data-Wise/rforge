"""
Release-announcement accuracy gate — pure stdlib (R optional, network opt-in).

Backs `/rforge:announce`. Checks a drafts file (sections ``## <Platform> ...``)
against a package's git tag, reading the package **read-only** through
``git show <tag>:<path>``. It never posts, schedules or writes anything.

Checks (each result is ``pass`` | ``fail`` | ``manual``):

- **version**   every x.y.z named is the release, a CRAN claim, or in NEWS; a
  version written right after the package name must be the release
- **exports**   every ``name()`` and ``<pkg>::name(`` mentioned is exported at
  the tag (``manual`` when the tag has no NAMESPACE, or when the name is not in
  ``export()`` and NAMESPACE also uses ``exportPattern()``)
- **new-since** ``name()`` items under "New since ..." were not exported at the
  previous tag (``--prev-tag``, else the version in the header); an old name
  is ``manual`` when the line says what changed, ``fail`` otherwise; a name
  absent from ``export()`` is ``manual`` (not ``pass``) when the previous tag's
  NAMESPACE uses ``exportPattern()``
- **numbers**   **opt-in** (``run_code=True`` / ``--run``): code blocks run
  against the tag (``pkgload::load_all``) and every number in their ``# ...``
  comment appears in the output at that precision. It executes draft code with
  your permissions, so it is never part of the read-only default; ``manual``
  when ``Rscript`` is absent
- **citation**  author, year, title and page numbers in the ``Cite:`` line
  match one ``inst/CITATION`` entry
- **install**   ``pak``/``remotes`` install lines name this package and tag
- **length**    Bluesky 300, Mastodon 500, LinkedIn 3000 characters; other
  sections are ``manual``
- **style**     slop words, emoji, em dashes
- **claims**    prose sentences with a count ("three packages", "40%") are listed
  as ``manual``: the gate cannot verify framing claims, a human must
- **network**   (opt-in) CRAN / r-universe versions, URLs, tag on origin

``manual`` never passes silently. The envelope status is ``fail`` when any
check fails, else ``ok``.

Usage (CLI, from repo root):
    python3 -m lib.announce check posts.md --repo ../medfit --tag v0.21.3 [--run]

Usage (Python API):
    from lib import announce
    env = announce.check(text, "../medfit", "v0.21.3")
    print(env["status"], env["counts"])
"""
from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tarfile
import tempfile
import urllib.request

LIMITS = {"bluesky": 300, "mastodon": 500, "linkedin": 3000}
SLOP = re.compile(r"\b(delve|crucial|pivotal|testament|game.?changer|seamless|"
                  r"tapestry|showcase|excited to announce|leverag\w*|unlock\w*|"
                  r"empower\w*|thrilled|revolutioni[sz]\w*)\b|thoughts\?", re.I)
EMOJI = re.compile("[\U0001F000-\U0001FAFF☀-➿⬀-⯿️]")
VER = re.compile(r"(?<![\w.])v?(\d+\.\d+\.\d+)(?!\w|\.\d)")
FUN = re.compile(r"(?<![\w.:])([A-Za-z][A-Za-z0-9_.]*)\(")  # skips pkg::fn(
EMPTY_CALL = re.compile(r"(?<![\w.:])([A-Za-z][A-Za-z0-9_.]*)\(\)")
BASE_FUNS = {"library", "install.packages", "c", "list", "matrix", "plot",
             "print", "summary", "confint", "pak::pak", "remotes::install_github"}
COUNT = re.compile(r"\b(\d+(?:\.\d+)?%?|two|three|four|five|six|seven|eight|nine|"
                   r"ten|dozen|hundreds?|thousands?|millions?)\b", re.I)
URL = re.compile(r"https?://\S+")
CHANGE_VERB = re.compile(r"\bnow\b|handles|supports|fix", re.I)
RUN_TIMEOUT = 300


class AnnounceError(Exception):
    """Unusable input: unknown tag, unreadable repo."""


# ─────────────────────────── helpers ────────────────────────────────────

def _git_show(repo: str, tag: str, path: str) -> str | None:
    r = subprocess.run(["git", "-C", repo, "show", f"{tag}:{path}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def _tag_exists(repo: str, tag: str) -> bool:
    r = subprocess.run(["git", "-C", repo, "rev-parse", "-q", "--verify",
                        f"refs/tags/{tag}"], capture_output=True, text=True)
    return r.returncode == 0


def _resolve_tag(repo: str, ver_or_tag: str) -> str | None:
    """'0.1.0' or 'v0.1.0' -> whichever tag spelling exists, else None."""
    bare = ver_or_tag.lstrip("v")
    for t in (ver_or_tag, "v" + bare, bare):
        if _tag_exists(repo, t):
            return t
    return None


def _exports(repo: str, tag: str) -> set[str] | None:
    """Exported names at tag; None when NAMESPACE is absent (no evidence).

    S3 methods are registered, not exported, so ``print.widget()`` is not a
    callable a post may cite.
    """
    ns = _git_show(repo, tag, "NAMESPACE")
    if ns is None:
        return None
    out: set[str] = set()
    for body in re.findall(r"^\s*export\(([^)]*)\)", ns, re.M):
        out |= {n.strip().strip("\"'`") for n in body.split(",") if n.strip()}
    return out


def _has_export_pattern(repo: str, tag: str) -> bool:
    """True when NAMESPACE at tag uses ``exportPattern()``.

    Names exported that way are not listed, so absence from ``_exports`` is no
    evidence the name is unexported (or, for a previous tag, that it is new).
    """
    ns = _git_show(repo, tag, "NAMESPACE") or ""
    return bool(re.search(r"^\s*exportPattern\(", ns, re.M))


def _sections(text: str) -> list[tuple[str, str]]:
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    return [(parts[i].strip(), parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def _platform(title: str) -> str | None:
    t = title.lower()
    return next((p for p in LIMITS if p in t), None)


def _code_blocks(body: str) -> list[str]:
    blocks = re.findall(r"```(?:r)?\n(.*?)```", body, re.S)
    ind = re.findall(r"((?:^    .*\n?)+)", body, re.M)
    blocks += ["\n".join(ln[4:] for ln in b.splitlines()) for b in ind]
    return blocks


def _prose_lines(text: str) -> list[str]:
    """Lines outside headings, code, Install/Cite and hashtags; URLs and list
    markers removed."""
    out, fenced = [], False
    for ln in text.splitlines():
        if ln.startswith("```"):
            fenced = not fenced
            continue
        s = ln.strip()
        if (fenced or not s or ln.startswith("    ") or s.startswith("#")
                or re.match(r"(Install|Cite|Docs|Source|r-universe):", s)):
            continue
        s = re.sub(r"^(?:\d+[.)]|[-*])\s+", "", URL.sub("", s)).strip()
        if s and re.search(r"[A-Za-z]{2}", s):
            out.append(s)
    return out


def _news_evidence(news: str, old_ver: str, claim: str) -> list[str]:
    """NEWS.md lines newer than old_ver sharing 2+ keywords with the claim."""
    m = re.search(rf"^#\s+\S+\s+{re.escape(old_ver)}\b", news, re.M)
    newer = news.split(m.group(0))[0] if m else ""
    kw = {w.lower() for w in re.findall(r"[A-Za-z*][\w*:=]{3,}", claim)}
    kw -= {"from", "with", "that", "other", "built", "defined"}
    hits = []
    for ln in newer.splitlines():
        s = sum(1 for k in kw if k in ln.lower())
        if s >= 2:
            hits.append((s, ln.strip()[:110]))
    return [h for _, h in sorted(hits, reverse=True)[:2]]


def _fetch(url: str) -> tuple[int, bytes]:
    req = urllib.request.Request(url, headers={"User-Agent": "rforge-announce"})
    with urllib.request.urlopen(req, timeout=20) as r:  # noqa: S310 (http/https only)
        return r.status, r.read()


def _export_tree(repo: str, tag: str) -> str:
    """git archive <tag> into a fresh temp dir; the repo is never touched.
    The caller removes the directory on success; on failure it is removed here
    and AnnounceError is raised (never a raw CalledProcessError)."""
    dest = tempfile.mkdtemp(prefix="rforge-announce-")
    tar_path = os.path.join(dest, ".src.tar")
    try:
        subprocess.run(["git", "-C", repo, "archive", "-o", tar_path, tag], check=True,
                       capture_output=True)
        with tarfile.open(tar_path) as tf:
            if hasattr(tarfile, "data_filter"):
                tf.extractall(dest, filter="data")
            else:  # Python < 3.12: keep only plain files/dirs inside dest
                safe = [m for m in tf.getmembers()
                        if (m.isfile() or m.isdir()) and not os.path.isabs(m.name)
                        and ".." not in m.name.split("/")]
                tf.extractall(dest, members=safe)  # noqa: S202
        os.unlink(tar_path)
    except subprocess.CalledProcessError as e:
        shutil.rmtree(dest, ignore_errors=True)
        detail = (e.stderr or b"").decode("utf-8", "replace").strip()
        raise AnnounceError(f"git archive failed for tag {tag}: {detail or 'exit ' + str(e.returncode)}") from e
    except (tarfile.TarError, OSError) as e:
        shutil.rmtree(dest, ignore_errors=True)
        raise AnnounceError(f"could not export {tag} for --run: {e}") from e
    return dest


def _check_numbers(block: str, pkg_dir: str | None, rec) -> None:
    lines = block.splitlines()
    code = [ln for ln in lines if not ln.lstrip().startswith("#")]
    comments = [ln.strip() for ln in lines if ln.lstrip().startswith("#")]
    nums = re.findall(r"-?\d+\.\d+", " ".join(comments))
    # integers count only in purely numeric comments ("# 999", "# [1] 42")
    for c in comments:
        if re.fullmatch(r"#\s*(?:\[\d+\]\s*)?-?\d+(?:[\s,]+-?\d+)*", c):
            nums += re.findall(r"-?\d+", re.sub(r"\[\d+\]", "", c))
    if not nums:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".R", delete=False) as f:
        if pkg_dir:
            f.write(f"suppressMessages(pkgload::load_all({json.dumps(pkg_dir)}, quiet=TRUE))\n")
        f.write("\n".join(ln for ln in code if not ln.startswith("library(")))
        f.write("\n")
        path = f.name
    try:
        r = subprocess.run(["Rscript", path], capture_output=True, text=True,
                           timeout=RUN_TIMEOUT)
    except subprocess.TimeoutExpired:
        rec("fail", "numbers", f"code block timed out after {RUN_TIMEOUT}s")
        return
    finally:
        os.unlink(path)
    if r.returncode != 0:
        rec("fail", "numbers", f"code block errored: {r.stderr.strip()[-200:]}")
        return
    out = [float(x) for x in
           re.findall(r"-?\d+(?:\.\d+)?(?:e-?\d+)?", re.sub(r"\[\d+\]", "", r.stdout))]
    for n in nums:
        d = len(n.split(".")[1]) if "." in n else 0
        hit = any(round(v, d) == float(n) for v in out)
        rec("pass" if hit else "fail", "numbers",
            f"claimed {n} {'matches' if hit else 'NOT found in'} output"
            + ("" if hit else f": {r.stdout.strip()[:300]}"))


def _cite_entries(cit: str) -> list[dict]:
    out = []
    for chunk in re.split(r"(?=\b(?:bibentry|citEntry)\s*\()", cit):
        if not re.match(r"(?:bibentry|citEntry)\s*\(", chunk):
            continue
        flat = re.sub(r"\s+", " ", chunk.replace("{", "").replace("}", ""))
        y = re.search(r"\byear\s*=\s*[\"']?(\d{4})", flat)
        t = re.search(r"\btitle\s*=\s*\"([^\"]+)\"", flat)
        out.append({"flat": flat.lower(), "year": y.group(1) if y else None,
                    "title": t.group(1).lower() if t else ""})
    return out


def _check_citation(line: str, cit: str, rec) -> None:
    entries = _cite_entries(cit) or [{"flat": re.sub(r"\s+", " ", cit).lower(),
                                      "year": None, "title": ""}]
    tm = re.search(r"\)\.\s*([^.(]+?)\s*[.(]", line)
    title = tm.group(1).strip().lower() if tm else None
    ym = re.search(r"\(((?:19|20)\d\d)\)", line)
    year = ym.group(1) if ym else None
    entry = (next((e for e in entries if title and title in e["flat"]), None)
             or next((e for e in entries if year and e["year"] == year), None)
             or entries[0])
    am = re.match(r"\s*([^,(]+?)\s*,", line)
    if am:
        sur = am.group(1).strip()
        ok = sur.lower() in entry["flat"]
        rec("pass" if ok else "fail", "citation",
            f"author '{sur}' {'in' if ok else 'not in'} CITATION")
    for tok in re.findall(r"\b(?:19|20)\d\d\b", line):
        ok = tok == entry["year"] if entry["year"] else tok in entry["flat"]
        rec("pass" if ok else "fail", "citation",
            f"year '{tok}' {'matches' if ok else 'does not match'} CITATION"
            + (f" ({entry['year']})" if entry["year"] and not ok else ""))
    for tok in re.findall(r"\b\d+\b(?=,)|\d+-\d+", line):
        t = tok.replace("-", "--") if "-" in tok else tok
        ok = t in entry["flat"] or tok in entry["flat"]
        rec("pass" if ok else "fail", "citation", f"'{tok}' in CITATION")
    if tm:
        ok = title in entry["flat"]
        rec("pass" if ok else "fail", "citation", f"title '{tm.group(1)[:50]}'")


# ─────────────────────────── main check ─────────────────────────────────

def check(text: str, repo: str, tag: str, *, prev_tag: str | None = None,
          pkg_dir: str | None = None, run_code: bool = False, load_pkg: bool = True,
          network: bool = False) -> dict:
    """Run every check on a drafts text. Raises AnnounceError on an unknown tag.

    ``run_code`` executes draft R code; it is off by default.
    """
    results: list[dict] = []

    def rec(status: str, chk: str, msg: str) -> None:
        results.append({"status": status, "check": chk, "message": msg})

    if not _tag_exists(repo, tag):
        raise AnnounceError(f"tag {tag} not found in {repo}")
    desc = _git_show(repo, tag, "DESCRIPTION")
    if desc is None:
        raise AnnounceError(f"DESCRIPTION not found at {tag} in {repo}")
    pkg_m = re.search(r"^Package:\s*(\S+)", desc, re.M)
    ver_m = re.search(r"^Version:\s*(\S+)", desc, re.M)
    if not (pkg_m and ver_m):
        raise AnnounceError(f"DESCRIPTION at {tag} lacks Package/Version")
    pkg, rel = pkg_m.group(1), ver_m.group(1)
    news = _git_show(repo, tag, "NEWS.md") or ""
    news_vers = set(re.findall(r"^#\s+\S+\s+(\d+\.\d+\.\d+)", news, re.M))
    exp = _exports(repo, tag)

    # version
    cran_claims = set(re.findall(r"CRAN[^.\n]{0,40}?(\d+\.\d+\.\d+)", text))
    for v in sorted(set(VER.findall(text))):
        ok = v == rel or v in cran_claims or v in news_vers
        rec("pass" if ok else "fail", "version",
            f"{v} {'known' if ok else 'is not the release, a CRAN claim, or in NEWS'}")
    adjacent = re.compile(rf"\b{re.escape(pkg)}\s+v?(\d+\.\d+\.\d+)(?!\w|\.\d)", re.I)
    named = adjacent.findall(text)
    for v in sorted(set(named) - {rel} - cran_claims):
        rec("fail", "version", f"'{pkg} {v}' is not the release {rel}")
    if rel not in named:
        rec("fail", "version", f"release version '{pkg} {rel}' never stated")

    # exports
    names = set(EMPTY_CALL.findall(text)) - BASE_FUNS
    names |= set(re.findall(rf"\b{re.escape(pkg)}::([A-Za-z.][\w.]*)\(", text))
    if exp is None:
        if names:
            rec("manual", "exports", f"no NAMESPACE at {tag}; verify {sorted(names)}")
    else:
        pattern = _has_export_pattern(repo, tag)
        for name in sorted(names):
            if name in exp:
                rec("pass", "exports", f"{name}() exported at {tag}")
            elif pattern:
                rec("manual", "exports",
                    f"{name}() not in export() at {tag}, which also uses exportPattern(); verify")
            else:
                rec("fail", "exports", f"{name}() not exported at {tag}")

    # new-since
    for m in re.finditer(r"New since([^\n:]*)[:\n]\s*(.*?)(?:\n\n(?!- )|\Z)", text, re.S):
        hv = VER.search(m.group(1))
        old_tag = (_resolve_tag(repo, prev_tag) if prev_tag
                   else _resolve_tag(repo, hv.group(1)) if hv else None)
        old = _exports(repo, old_tag) if old_tag else None
        if old is None:
            want = prev_tag or (hv.group(1) if hv else "the previous release")
            rec("manual", "new-since", f"no tag/NAMESPACE for {want}; cannot verify")
            continue
        old_ver = old_tag.lstrip("v")
        old_pattern = _has_export_pattern(repo, old_tag)
        for line in re.split(r"\n- |, (?:and )?|; ", m.group(2)):
            line = re.sub(r"^\s*-\s+", "", line).strip()
            if not line:
                continue
            cands = [n for n in EMPTY_CALL.findall(line) if n not in BASE_FUNS]
            fresh = [n for n in cands if n not in old]
            stale = [n for n in cands if n in old]
            if fresh and old_pattern:
                rec("manual", "new-since",
                    f"{fresh} not in export() at {old_tag}, which also uses "
                    f"exportPattern(); verify they are new")
            elif fresh:
                rec("pass", "new-since", f"{fresh} absent at {old_tag}")
            if stale and not CHANGE_VERB.search(line):
                rec("fail", "new-since",
                    f"{stale} already exported at {old_tag}: {line[:90]}")
            elif stale or not cands:
                what = f"{stale} existed at {old_tag}; " if stale else ""
                rec("manual", "new-since", f"verify: {what}{line[:90]}")
                for ev in _news_evidence(news, old_ver, line):
                    rec("manual", "new-since", f"  NEWS evidence: {ev}")

    # numbers (opt-in: runs draft code)
    if run_code:
        blocks, seen = [], set()
        for _, body in _sections(text) or [("", text)]:
            for b in _code_blocks(body):
                if b not in seen and "#" in b:
                    seen.add(b)
                    blocks.append(b)
        if blocks and shutil.which("Rscript") is None:
            rec("manual", "numbers", "Rscript not found; code-block numbers unverified")
        elif blocks:
            tree, made = None, False
            if load_pkg:
                tree = pkg_dir
                if tree is None:
                    tree, made = _export_tree(repo, tag), True
            try:
                for b in blocks:
                    _check_numbers(b, tree, rec)
            finally:
                if made:
                    shutil.rmtree(tree, ignore_errors=True)

    # citation
    cit = _git_show(repo, tag, "inst/CITATION") or ""
    for line in re.findall(r"^Cite:\s*(.+)$", text, re.M):
        if not cit:
            rec("manual", "citation", f"no inst/CITATION at {tag}; verify by hand")
        else:
            _check_citation(line, cit, rec)

    # install
    q = r"[\"']"
    installs = re.findall(rf"{q}([\w.-]+)/([\w.-]+)@([^\"']+){q}", text)
    installs += re.findall(rf"install_github\(\s*{q}([\w.-]+)/([\w.-]+){q}\s*,"
                           rf"\s*ref\s*=\s*{q}([^\"']+){q}", text)
    for _owner, name, t in sorted(set(installs)):
        if name != pkg:
            rec("fail", "install", f"install line names {name}, not {pkg}")
        rec("pass" if t == tag else "fail", "install",
            f"install tag {t} {'is' if t == tag else 'is not'} the release tag {tag}")

    # length
    for title, body in _sections(text):
        p = _platform(title)
        if p:
            n = len(body)
            rec("pass" if n <= LIMITS[p] else "fail", "length", f"{title}: {n}/{LIMITS[p]}")
        else:
            rec("manual", "length", f"{title}: no known platform limit")

    # style
    for i, line in enumerate(text.splitlines(), 1):
        for pat, what in ((SLOP, "slop word"), (EMOJI, "emoji")):
            mm = pat.search(line)
            if mm:
                rec("fail", "style", f"line {i}: {what} '{mm.group(0)}'")
        if "—" in line:
            rec("fail", "style", f"line {i}: em dash")

    # claims (framing numbers the gate cannot verify)
    seen_claims = set()
    for ln in _prose_lines(text):
        for sent in re.split(r"(?<=[.!?])\s+", ln):
            scrub = VER.sub("", FUN.sub("", sent))
            if COUNT.search(scrub) and sent not in seen_claims:
                seen_claims.add(sent)
                rec("manual", "claims", f"verify: {sent[:110]}")

    # network
    if network:
        _network_checks(text, repo, tag, pkg, rel, cran_claims, rec)

    counts = {s: sum(1 for r in results if r["status"] == s)
              for s in ("pass", "fail", "manual")}
    return {
        "kind": "announce",
        "status": "fail" if counts["fail"] else "ok",
        "package": pkg,
        "version": rel,
        "tag": tag,
        "code_run": bool(run_code),
        "counts": counts,
        "results": results,
    }


def _network_checks(text, repo, tag, pkg, rel, cran_claims, rec) -> None:
    try:
        _, b = _fetch(f"https://crandb.r-pkg.org/{pkg}")
        cv = json.loads(b)["Version"]
        for c in cran_claims:
            rec("pass" if c == cv else "fail", "network", f"CRAN serves {cv}; post says {c}")
    except Exception as e:  # noqa: BLE001 (offline degrades to manual)
        rec("manual", "network", f"CRAN lookup failed: {e}")
    for u in set(re.findall(r"https?://[\w-]+\.r-universe\.dev", text)):
        try:
            _, b = _fetch(f"{u}/api/packages/{pkg}")
            uv = json.loads(b)["Version"]
            rec("pass" if uv == rel else "fail", "network", f"r-universe serves {uv}")
        except Exception as e:  # noqa: BLE001
            rec("manual", "network", f"r-universe lookup failed: {e}")
    urls = set(re.findall(r"https?://[^\s)\"']+", text))
    urls -= set(re.findall(r'repos\s*=\s*"([^"]+)"', text))
    urls |= {"https://" + u for u in
             re.findall(r"(?<![/\w.-])([\w-]+\.github\.io/[\w/-]+)", text)}
    for u in sorted(urls):
        try:
            st, _ = _fetch(u.rstrip(".,"))
            rec("pass" if st < 400 else "fail", "network", f"{st} {u}")
        except Exception as e:  # noqa: BLE001
            rec("fail", "network", f"{u}: {e}")
    r = subprocess.run(["git", "-C", repo, "ls-remote", "--tags", "origin", tag],
                       capture_output=True, text=True)
    rec("pass" if f"refs/tags/{tag}" in r.stdout else "fail", "network", f"{tag} on origin")


# ─────────────────────────── CLI ────────────────────────────────────────

def _format_text(env: dict) -> str:
    w = max((len(r["check"]) for r in env["results"]), default=5)
    lines = [f"{r['status'].upper():6} {r['check']:<{w}}  {r['message']}"
             for r in env["results"]]
    c = env["counts"]
    lines.append(f"\n{c['pass']} pass, {c['fail']} fail, {c['manual']} manual"
                 + ("" if env.get("code_run") else " (code not run; --run to execute)"))
    return "\n".join(lines)


def main(argv: list[str] | None = None) -> int:
    ap = argparse.ArgumentParser(prog="python3 -m lib.announce",
                                 description="Accuracy gate for release-announcement drafts.")
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check", help="check a drafts file against a release tag")
    c.add_argument("post", help="drafts markdown file")
    c.add_argument("--repo", required=True, help="package git checkout (read-only)")
    c.add_argument("--tag", required=True, help="release tag, e.g. v1.11.2")
    c.add_argument("--prev-tag", help="tag the 'New since' list is compared against")
    c.add_argument("--pkg-dir", help="exported tree of --tag (default: git archive to temp)")
    c.add_argument("--run", action="store_true",
                   help="run code blocks in Rscript to verify numbers (executes draft code)")
    c.add_argument("--no-run", action="store_true",
                   help="accepted for compatibility; code is not run by default")
    c.add_argument("--network", action="store_true", help="also check CRAN, r-universe, URLs")
    c.add_argument("--format", choices=["text", "json"], default="text")
    a = ap.parse_args(argv)

    try:
        with open(a.post, encoding="utf-8") as f:
            text = f.read()
        env = check(text, a.repo, a.tag, prev_tag=a.prev_tag, pkg_dir=a.pkg_dir,
                    run_code=a.run and not a.no_run, network=a.network)
    except (OSError, AnnounceError) as e:
        print(f"error: {e}", file=sys.stderr)
        return 2
    print(json.dumps(env, indent=2) if a.format == "json" else _format_text(env))
    return 1 if env["counts"]["fail"] else 0


if __name__ == "__main__":
    sys.exit(main())

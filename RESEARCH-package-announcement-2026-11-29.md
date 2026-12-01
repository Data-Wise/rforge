# Announcing R packages: reach, LinkedIn, anti-slop, and posting tools

Researched 2026-11-29 for the MediationVerse (medfit, medrobust, probmed) and rforge.
Scope: research and recommendations only. Nothing was posted, installed, or authorized.

Evidence labels: **[V]** verified on a primary or official page this session; **[S]** secondary or
vendor source; **[A]** anecdotal or unverified; **[old]** older than 2025.

## TL;DR

1. With a small network, curated R channels beat social media: R Weekly, the CRAN CausalInference
   Task View, an rOpenSci tech note, and later a paper (JOSS, R Journal, or JSS). None needs followers.
2. Use LinkedIn to amplify, not as the main channel: a PDF document post or one figure, link in the
   first comment (A/B test it), Tue to Thu, co-authors tagged and asked to comment with their own context.
3. Write it yourself, in plain field terms: the problem, one result, 3 to 5 lines of code, a limitation,
   install and cite lines. No "Excited to announce", no emoji anywhere, no "Thoughts?" closer.
4. For posting, build a thin dry-run-by-default script on the official LinkedIn, Mastodon, and Bluesky
   APIs. Typefully MCP (drafts only, you approve) is the low-code alternative.
5. Never use browser or cookie automation on LinkedIn (for example `stickerdaniel/linkedin-mcp-server`).
   LinkedIn's terms ban it and it risks your main professional profile.

## 1. Channels, ranked for a low-follower academic

| Rank | Channel | Why | Effort | Evidence |
|---|---|---|---|---|
| 1 | **CRAN CausalInference Task View** | Permanent; people choosing a mediation tool read it. It already lists `mediation`, `medflex`, `regmedint`, `mediationsens`, `paths`, `HIMA` | Low: one GitHub issue or PR | [V] https://cran.r-project.org/web/views/CausalInference.html |
| 2 | **R Weekly** | Broad R audience, every release | Low: form or PR | [S] https://github.com/rweekly/rweekly.org |
| 3 | **pkgdown news/blog post** | The page every other channel links to | Medium | practice |
| 4 | **Bluesky and fosstodon #rstats** | Followable hashtags and curated feeds route posts to strangers | Low | [S, late 2024] https://blog.stephenturner.us/p/bluesky-for-science ; https://fosstodon.org/tags/rStats |
| 5 | **LinkedIn** | Applied researchers, colleagues, industry; reach scales with your network | Medium | section 2 |
| 6 | **rOpenSci tech note** | Technical R readers; no peer review required | Medium: R Markdown + PR | [V] https://blogguide.ropensci.org/authorcontent.html |
| 7 | **A paper** | Citations and methods credibility | High, one-time | JOSS: repo public >6 months [V] https://joss.readthedocs.io/en/latest/submitting.html ; R Journal "primarily a software journal" [S] https://journal.r-project.org/R_package_guidelines.html ; JSS for a real methods contribution [S] https://www.jstatsoft.org/mission |
| 8 | **R-bloggers** | Large aggregator | Medium, one-time: full-content R-only RSS, at least 2 posts | [V] https://www.r-bloggers.com/add-your-blog/ |
| 9 | **rOpenSci statistical software review** (medfit or medrobust) | Quality badge, blog post, network | High | [V] https://stats-devguide.ropensci.org/standards.html ; scope for causal mediation **unconfirmed**, ask first |
| - | Methods lists (SEMNET, SPR, APA Div 5), r/rstats, Posit Community | Mediation users, help-seekers | Low | [A] announcement and self-promotion rules not checked |

Already happening: CRANberries posts each new or updated CRAN package to Mastodon and Bluesky
(https://dirk.eddelbuettel.com/cranberries/about/, current activity [A]). Your post adds the
narrative and reaches LinkedIn, which no bot covers.

**rforge is a different audience.** It serves R developers who use Claude Code. Use R Weekly's
tools section, Posit Community's package-development category, and #rstats. Methods lists are wrong for it.

## 2. LinkedIn tactics

**Verified**

- Hashtags do not directly affect distribution; they only help discovery. Use 0 to 3.
  [V] https://members.linkedin.com/create-insights
- Feed ranking runs on an LLM (360Brew) that matches post text to member profiles.
  [V] https://arxiv.org/abs/2501.16450 ; https://arxiv.org/html/2510.14223v1.
  Inference: specific topical words ("causal mediation", "measurement error", "R package") help
  the post reach the right members; engagement bait adds nothing.

**Reported, effect unknown**

- July 2026: a "seems like AI slop" report option. LinkedIn has not said what happens to flagged
  posts. [S] https://www.entrepreneur.com/business-news/tired-of-ai-slop-on-your-linkedin-feed-heres-how-the-company-is-pushing-back
- A vendor study (Originality.ai, 2025) found no engagement penalty for AI-written posts.
  [S, vendor] https://originality.ai/blog/linkedin-ai-study-engagement. The case for writing it
  yourself is credibility with colleagues, not the algorithm.

**Directional (vendor data)**

- Organic reach fell sharply in 2025 (views roughly halved). [S] https://www.writtenlyhub.com/news/linkedin-engagement-down-50-algorithm-insights-report-2025
- Document (PDF carousel) posts have the highest engagement. [S, vendor] https://dataslayer.ai/blog/linkedin-algorithm-february-2026-whats-working-now
- Link in body vs. first comment: studies disagree. [S, mixed] https://sproutsocial.com/insights/linkedin-link-in-comments/
  Put it in the first comment for one release, in the body for the next, and compare clicks.
- Best times: Tue 11–5, Wed 11–4, Thu 1–5 (local). [S] https://sproutsocial.com/best-times-to-post/linkedin-general/

**Borrowing reach** [A, practice]: ask co-authors to comment with their own angle (comments count
more than reactions); send your university communications office a two-sentence pitch with the figure;
later, reshare someone else's use of the package instead of reposting your announcement.

## 3. Launch playbook

**T−2 weeks**
- CRAN accepted; `CITATION` file; Zenodo GitHub integration so each release gets a DOI.
- pkgdown post: the problem, one worked example, one figure, limitations.
- A 6-slide PDF: problem → model or DAG → 5-line code → output figure → how it compares → install and cite.
- Drafts for LinkedIn, Bluesky, Mastodon; draft the Task View issue.

**Launch day (Tue to Thu)**
- Publish the pkgdown post; submit to R Weekly.
- LinkedIn document post, link in first comment.
- Bluesky and fosstodon posts with a code image and alt text.
- Message co-authors.

**Weeks 1 to 4**
- Wk 1: open the Task View issue; post to methods lists that allow announcements.
- Wk 2: pitch an rOpenSci tech note.
- Wk 3: a "how to do X" follow-up post, not a second announcement.
- Wk 4: read the metrics; decide on a paper.

**Metrics**

| Metric | Source | Caveat |
|---|---|---|
| Downloads | `cranlogs` | Posit mirror only [V] https://github.com/r-hub/cranlogs ; compare 4 weeks before vs. after |
| Repo views and referrers | GitHub traffic | Kept 14 days only [V]; export weekly with `gh api repos/OWNER/REPO/traffic/...` |
| Impressions, link clicks | LinkedIn post analytics | Per post |
| Citations | Zenodo concept DOI, Google Scholar alert | Slow; months |
| Outside interest | Stars, issues from non-collaborators | Small numbers |

Referrers tell you which channel worked. Drop channels that send nobody after two releases.

## 4. Anti-slop rules (checkable)

Based on Wikipedia's "Signs of AI writing", which calls these indicators, not proof.
[V] https://en.wikipedia.org/wiki/Wikipedia:Signs_of_AI_writing

**Delete on sight**
- Inflation: "a testament to", "pivotal", "game-changer", "stands as", "setting the stage".
- Vocabulary: delve, crucial, underscore, tapestry, showcase, seamless, landscape, "robust"
  (unless the statistical sense, which applies to medrobust).
- "serves as" / "features" where "is" / "has" works.
- "Not just X, but Y"; reflexive groups of three.
- Any emoji (bullets, rockets, pointing hands); em dashes as default punctuation; "Excited to announce"; question hooks
  ("Ever wondered…?"); vague "experts agree"; closing "Thoughts?" prompt.

**Include**
- The problem in your field's words, in the first line.
- One number or one figure.
- 3 to 5 lines of runnable code.
- One limitation.
- Co-authors and funders credited.
- Install line and cite line.

A pre-post check: `grep -inE 'delve|crucial|pivotal|testament|game.?changer|seamless|tapestry|showcase|excited to announce|thoughts\?' post.md`.
The installed `avoid-ai-writing` skill can audit a draft too.

## 5. Example posts (templates; fill the bracketed facts from the package itself)

Facts below come from each package's DESCRIPTION. Anything in `[brackets]` must come from the
vignette or README; I did not invent results.

### LinkedIn: medrobust 0.4.4 (on CRAN)

```text
Mediation analyses assume the exposure and the mediator are measured without error. In
[field/example, e.g. self-reported smoking], that assumption rarely holds, and when the
misclassification differs between groups it can change the sign of an indirect effect.

medrobust is an R package for sensitivity analysis in that setting: it computes bounds on
natural direct and indirect effects under differential misclassification of the exposure
or mediator.

In [the vignette example], [one concrete result, e.g. "the indirect effect stays positive
unless sensitivity falls below 0.8"].

[3–5 lines from the README Quick Start, e.g. a bound_ne() call]

Limitation: [one honest limit, e.g. binary exposure and mediator only].

Joint work with [co-authors]; supported by [funder].

install.packages("medrobust")
Docs: https://data-wise.github.io/medrobust/
```

First comment: the pkgdown article link and the `citation("medrobust")` line.
Attach the 6-slide PDF as a document post, or one figure of the bounds.

### Mastodon / Bluesky: probmed 0.4.2 (≤300 characters for Bluesky)

```text
probmed 0.4.2 for #rstats computes P_med, a scale-free probabilistic effect size for causal
mediation: [one-line meaning, e.g. the probability that ...]. Useful when [use case].

install.packages("probmed", repos = "https://data-wise.r-universe.dev")
https://data-wise.github.io/probmed/
```

Add a code image with alt text describing what the code does. Check the grapheme count before posting.

## 6. Posting tools

### Plugin catalog hits (claude.ai)

Posty, Ayrshare, Social Media Skills, So-me Studio, and Anthropic's Marketing plugin showed up.
Most are community-tier. Before enabling any, read its hooks and check its auth model: anything
that stores LinkedIn cookies or drives a browser has the ToS problem in 6.4.

### MCP servers

| Tool | Method | Approval step | Verdict |
|---|---|---|---|
| Typefully MCP (https://mcp.typefully.com/mcp) | Vendor API v2: LinkedIn, Mastodon, Bluesky, X, Threads [S] | Yes: no `publish_at` = draft only; you approve in Typefully | Best low-code option; paid plan likely needed [A] |
| Postiz official MCP (https://docs.postiz.com/mcp/introduction.md) | Postiz API key; app has 42.7k stars, AGPL, v2.26.0 [V] | Via Postiz drafts [S] | Powerful; self-hosting is Docker + Postgres + Redis |
| Buffer MCP (https://buffer.com/made-for/developers) | GraphQL beta, free API key [S] | Buffer queue | Viable, no edge over Typefully |
| Community LinkedIn MCPs (souravdasbiswas, abhineet34) | Official API [S] | None built in | Low stars, single maintainer |
| stickerdaniel/linkedin-mcp-server | Browser session + cookies [V]; read-only, no post tool | n/a | **Avoid** (ToS) |

### Official APIs

- **LinkedIn** [V]: add "Share on LinkedIn" self-serve in the Developer Portal for `w_member_social`.
  Post with `POST /rest/posts`, headers `Linkedin-Version: YYYYMM` and
  `X-Restli-Protocol-Version: 2.0.0`; versions sunset after about a year.
  https://learn.microsoft.com/en-us/linkedin/consumer/integrations/self-serve/share-on-linkedin ;
  https://learn.microsoft.com/en-us/linkedin/marketing/community-management/shares/posts-api.
  Access tokens last 60 days; refresh tokens are for approved partners only, so re-run the OAuth
  browser flow every ~60 days. Whether an app needs a Company Page: [A], check when registering.
- **Mastodon** [V]: `POST /api/v1/statuses`, token with `write:statuses` from Preferences >
  Development; no expiry. https://docs.joinmastodon.org/methods/statuses/
- **Bluesky** [V]: app password → `createSession` → `createRecord`; build link cards and facets
  yourself. https://docs.bsky.app/docs/advanced-guides/posts
- **X** [S]: pay-per-use, about $0.20 per post with a link. Skip unless your audience is there.
- **R packages**: `rtoot` (Mastodon), `bskyr` and `atrrr` (Bluesky). No R LinkedIn poster exists.
- **GitHub Actions**: `cbrgm/mastodon-github-action`, `myConsciousness/bluesky-post`. A GitHub
  Environment with a required reviewer pauses the job until you approve.

### 6.4 LinkedIn ToS risk

LinkedIn bans third-party "crawlers, bots, browser plug-ins, or browser extensions" that automate
activity (https://www.linkedin.com/help/linkedin/answer/a1341387 ; User Agreement §8.2). Cookie
replay and Playwright posting fall under that. Risk: account restriction, plus session cookies on
disk as a credential leak. The official `w_member_social` API is sanctioned.

### Recommended setup (ranked)

1. **Thin custom poster on the official APIs.** A Claude Code command drafts per-platform text from
   `NEWS.md` and the GitHub release into `release-posts/vX.Y.Z.md`. You edit it. A `post` script
   defaults to `--dry-run`; `--publish linkedin,mastodon,bluesky` is explicit. Tokens come from the
   Keychain via `tok` at call time, never from config. A helper re-runs LinkedIn OAuth and warns 7
   days before the 60-day expiry. Cost $0; no third party holds tokens. Cost to you: about 200 lines
   to maintain and a yearly `Linkedin-Version` bump.
2. **Typefully MCP.** Claude creates drafts; you approve in Typefully. Least code; a subscription
   and a third party holding your tokens. Confirm your plan covers personal LinkedIn, Mastodon, and Bluesky.
3. **GitHub Actions on `release: published`**, gated by an Environment reviewer. Good for Mastodon
   and Bluesky; LinkedIn needs a custom step and a manually rotated secret; reviewing draft text is awkward.
4. **Postiz self-hosted.** Overkill for a few releases a year, and you still register your own LinkedIn app.

## 7. Accuracy gate (run before every post)

`announce_gate.py` (full source in the appendix) checks a drafts file against the package's own
release tag, read-only through `git show <tag>:<path>`. It never posts. A draft file uses one
`## <Platform> ...` heading per post (LinkedIn, Bluesky, Mastodon).

```bash
python3 announce_gate.py posts.md --repo <pkg-checkout> --tag vX.Y.Z --network
```

| Check | Fails when |
|---|---|
| version | an `x.y.z` is not the release, the post's CRAN claim, or a NEWS heading |
| exports | a `name()` is not exported at the release tag (`pkg::fn(` calls are skipped) |
| new-since | an item under "New since ... X.Y.Z" names a function already exported at `vX.Y.Z` |
| numbers | a number in a code block's `# ...` comment is not in the output of running that block against the tag (same precision) |
| citation | year, volume, pages or title in `Cite:` differ from `inst/CITATION` |
| install | the tag in a `pak`/`remotes` line does not exist |
| length | Bluesky > 300, Mastodon > 500, LinkedIn > 3000 characters |
| style | slop word, emoji, or em dash |
| network (`--network`) | CRAN or r-universe serve a different version than claimed, a link does not resolve, the tag is not on origin |

Claims it cannot parse come out as `MANUAL` with the closest NEWS lines as evidence; they never pass
silently. Exit status is 1 when anything fails.

**Validation (2026-11-29, RMediation v1.11.2):**

- Real drafts with `--network`: 29 pass, 0 fail, 4 manual (22 pass offline) (the lavaan serial-product claim, matched to the 1.10.0 NEWS
  entry).
- Planted-defect copy, 9 defects (wrong CI number, `ProductNormal3()` listed as new though on CRAN since
  1.6.0, wrong version, wrong citation pages, nonexistent tag, 341-character Bluesky post, em dash plus
  "crucial", emoji, nonexistent function): 11 FAIL lines, every defect caught.
- The first run exposed three gate bugs, all fixed: `pak::pak` read as a package function, the regex
  cutting `wise.github.io` out of `data-wise.github.io`, and a bot-blocked r-universe `repos =` root
  checked as a page (the r-universe API check covers it).

**Known limits:** a "new since" item that names an older function passes only if its line says "now",
"handles", "supports" or "fix"; prose claims without a `name()` stay `MANUAL`; running code blocks
needs the package's dependencies installed.

## Open questions

- r/rstats and Posit Community self-promotion rules: not checked.
- Which methods mailing lists accept package announcements: not checked.
- Whether rOpenSci stats review covers causal mediation: ask rOpenSci.
- Whether a self-serve LinkedIn app needs a Company Page: check when registering.
- Whether CRANberries is still posting: check its Mastodon and Bluesky accounts.
- No controlled 2025 study on link placement; no engagement data on R package announcements.

## Appendix: `announce_gate.py`

```python
#!/usr/bin/env python3
"""Accuracy gate for R package announcement posts.

Checks a drafts file (sections "## <Platform> ...") against the package's
git tags, read-only via `git show <tag>:<path>`. Never posts anything.

Checks
  version     every x.y.z version named in the post is the release version,
              the CRAN version, or a version listed in NEWS at the tag
  exports     every name() mentioned is exported at the release tag
  new-since   name() items in a "New since ... X.Y.Z" passage were NOT
              exported at tag vX.Y.Z (else they are not new)
  numbers     each code block runs against the release tag (pkgload) and
              every number in its trailing "# ..." comment matches the output
              at the comment's precision
  citation    year, volume, pages and title in the "Cite:" line match
              inst/CITATION at the tag
  install     the tag named in pak/remotes install lines exists
  length      per-platform character limits (Bluesky 300, Mastodon 500,
              LinkedIn 3000)
  style       slop words, emoji, em dashes
  network     (--network) live CRAN and r-universe versions match the post's
              claims, every URL resolves, the tag exists on origin

Exit 0 when nothing FAILs. Claims the gate cannot parse are listed as
MANUAL so a human checks them; MANUAL never passes silently.
"""
import argparse, json, os, re, subprocess, sys, tempfile, urllib.request

LIMITS = {"bluesky": 300, "mastodon": 500, "linkedin": 3000}
SLOP = re.compile(r"\b(delve|crucial|pivotal|testament|game.?changer|seamless|"
                  r"tapestry|showcase|excited to announce|leverag\w*|unlock\w*|"
                  r"empower\w*|thrilled|revolutioni[sz]\w*)\b|thoughts\?", re.I)
EMOJI = re.compile("[\U0001F300-\U0001FAFF\u2600-\u27BF]")
VER = re.compile(r"(?<![\w.])v?(\d+\.\d+\.\d+)(?![\w.])")
FUN = re.compile(r"(?<![\w.:])([A-Za-z][A-Za-z0-9_.]*)\(")  # skips pkg::fn(
BASE_FUNS = {"library", "install.packages", "c", "list", "matrix", "plot",
             "print", "summary", "confint", "pak::pak", "remotes::install_github"}

results = []


def rec(status, check, msg):
    results.append((status, check, msg))


def git_show(repo, tag, path):
    r = subprocess.run(["git", "-C", repo, "show", f"{tag}:{path}"],
                       capture_output=True, text=True)
    return r.stdout if r.returncode == 0 else None


def exports(repo, tag):
    ns = git_show(repo, tag, "NAMESPACE") or ""
    out = set(re.findall(r"^export\(([^)]+)\)", ns, re.M))
    out |= {f"{m}.{c}" for m, c in re.findall(r"^S3method\(([^,]+),([^)]+)\)", ns, re.M)}
    return out


def sections(text):
    parts = re.split(r"^## (.+)$", text, flags=re.M)
    return [(parts[i].strip(), parts[i + 1].strip()) for i in range(1, len(parts), 2)]


def platform(title):
    t = title.lower()
    return next((p for p in LIMITS if p in t), None)


def code_blocks(body):
    blocks = re.findall(r"```(?:r)?\n(.*?)```", body, re.S)
    ind = re.findall(r"((?:^    .*\n?)+)", body, re.M)
    blocks += ["\n".join(l[4:] for l in b.splitlines()) for b in ind]
    return blocks


def check_numbers(block, pkg_dir):
    code = [l for l in block.splitlines() if not l.lstrip().startswith("#")]
    claims = " ".join(l for l in block.splitlines() if l.lstrip().startswith("#"))
    nums = re.findall(r"-?\d+\.\d+", claims)
    if not nums:
        return
    with tempfile.NamedTemporaryFile("w", suffix=".R", delete=False) as f:
        f.write(f'suppressMessages(pkgload::load_all("{pkg_dir}", quiet=TRUE))\n')
        f.write("\n".join(l for l in code if not l.startswith("library(")))
        f.write("\n")
        path = f.name
    r = subprocess.run(["Rscript", path], capture_output=True, text=True, timeout=600)
    os.unlink(path)
    if r.returncode != 0:
        rec("FAIL", "numbers", f"code block errored: {r.stderr.strip()[-200:]}")
        return
    out = [float(x) for x in re.findall(r"-?\d+\.\d+(?:e-?\d+)?", r.stdout)]
    for n in nums:
        d = len(n.split(".")[1])
        hit = any(round(v, d) == float(n) for v in out)
        rec("PASS" if hit else "FAIL", "numbers",
            f"claimed {n} {'matches' if hit else 'NOT found in'} output"
            + ("" if hit else f": {r.stdout.strip()[:300]}"))


def news_evidence(news, old_ver, claim):
    """NEWS.md lines newer than old_ver sharing 2+ keywords with the claim."""
    newer = news.split(re.search(rf"^#\s+\S+\s+{re.escape(old_ver)}\b", news, re.M).group(0))[0] \
        if re.search(rf"^#\s+\S+\s+{re.escape(old_ver)}\b", news, re.M) else ""
    kw = {w.lower() for w in re.findall(r"[A-Za-z*][\w*:=]{3,}", claim)} - {"from", "with", "that", "other", "built", "defined"}
    kw |= {k for k in re.findall(r"\w\*\w\*\w", claim)}
    hits = []
    for l in newer.splitlines():
        s = sum(1 for k in kw if k in l.lower())
        if s >= 2:
            hits.append((s, l.strip()[:110]))
    return [h for _, h in sorted(hits, reverse=True)[:2]]


def fetch(url):
    req = urllib.request.Request(url, headers={"User-Agent": "announce-gate"})
    with urllib.request.urlopen(req, timeout=20) as r:
        return r.status, r.read()


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("post")
    ap.add_argument("--repo", required=True, help="package git checkout (read-only)")
    ap.add_argument("--tag", required=True, help="release tag, e.g. v1.11.2")
    ap.add_argument("--pkg-dir", help="exported tree of --tag for running code; "
                    "default: git archive into a temp dir")
    ap.add_argument("--network", action="store_true")
    ap.add_argument("--no-run", action="store_true", help="skip running code blocks")
    a = ap.parse_args()

    text = open(a.post, encoding="utf-8").read()
    desc = git_show(a.repo, a.tag, "DESCRIPTION")
    if desc is None:
        sys.exit(f"tag {a.tag} not found in {a.repo}")
    pkg = re.search(r"^Package:\s*(\S+)", desc, re.M).group(1)
    rel = re.search(r"^Version:\s*(\S+)", desc, re.M).group(1)
    news = git_show(a.repo, a.tag, "NEWS.md") or ""
    news_vers = set(re.findall(r"^#\s+\S+\s+(\d+\.\d+\.\d+)", news, re.M))
    exp = exports(a.repo, a.tag)

    cran_claims = set(re.findall(r"CRAN[^.\n]{0,40}?(\d+\.\d+\.\d+)", text))
    # version
    for v in sorted(set(VER.findall(text))):
        ok = v == rel or v in cran_claims or v in news_vers
        rec("PASS" if ok else "FAIL", "version",
            f"{v} {'known' if ok else 'is not the release, a CRAN claim, or in NEWS'}")
    if rel not in text:
        rec("FAIL", "version", f"release version {rel} never stated")

    # exports + new-since
    for name in sorted(set(FUN.findall(text)) - BASE_FUNS):
        if name in exp:
            rec("PASS", "exports", f"{name}() exported at {a.tag}")
        else:
            rec("FAIL", "exports", f"{name}() not exported at {a.tag}")
    for m in re.finditer(r"New since[^\n]*?(\d+\.\d+\.\d+)\)?:?(.*?)(?:\n\n(?!- )|\Z)",
                         text, re.S):
        old_tag = "v" + m.group(1)
        old = exports(a.repo, old_tag)
        if not old:
            rec("MANUAL", "new-since", f"tag {old_tag} missing; cannot verify")
            continue
        for line in [l for l in re.split(r"\n- |, (?:and )?|; ", m.group(2)) if l.strip()]:
            names = [n for n in FUN.findall(line) if n not in BASE_FUNS]
            fresh = [n for n in names if n not in old]
            stale = [n for n in names if n in old]
            # a name that existed before is fine only if the line says what changed
            if stale and not re.search(r"\bnow\b|handles|supports|fix", line, re.I):
                rec("FAIL", "new-since", f"{stale} already exported at {old_tag}: "
                    f"{line.strip()[:90]}")
            elif fresh:
                rec("PASS", "new-since", f"{fresh} absent at {old_tag}")
            else:
                rec("MANUAL", "new-since", f"verify: {line.strip()[:90]}")
                for ev in news_evidence(news, m.group(1), line):
                    rec("MANUAL", "new-since", f"  NEWS evidence: {ev}")

    # numbers
    if not a.no_run:
        pkg_dir = a.pkg_dir
        if not pkg_dir:
            pkg_dir = tempfile.mkdtemp(prefix="gate-")
            subprocess.run(f"git -C '{a.repo}' archive {a.tag} | tar -x -C '{pkg_dir}'",
                           shell=True, check=True)
        seen = set()
        for _, body in sections(text):
            for b in code_blocks(body):
                if b in seen or "#" not in b:
                    continue
                seen.add(b)
                check_numbers(b, pkg_dir)

    # citation
    cit = git_show(a.repo, a.tag, "inst/CITATION") or ""
    for line in re.findall(r"^Cite:\s*(.+)$", text, re.M):
        for tok in re.findall(r"\b(?:19|20)\d\d\b|\b\d+\b(?=,)|\d+-\d+", line):
            t = tok.replace("-", "--") if "-" in tok else tok
            rec("PASS" if t in cit else "FAIL", "citation", f"'{tok}' in CITATION")
        tm = re.search(r"\)\.\s*([^.(]+?)\s*[.(]", line)
        if tm:
            ok = tm.group(1).lower() in re.sub(r"\s+", " ", cit.replace("{", "").replace("}", "")).lower()
            rec("PASS" if ok else "FAIL", "citation", f"title '{tm.group(1)[:50]}'")

    # install
    tags_local = subprocess.run(["git", "-C", a.repo, "tag"], capture_output=True,
                                text=True).stdout.split()
    for t in set(re.findall(r'@(v?\d+\.\d+\.\d+)"|ref\s*=\s*"(v?[\d.]+)"', text)):
        t = next(x for x in t if x)
        rec("PASS" if t in tags_local else "FAIL", "install", f"tag {t} exists locally")

    # length + style
    for title, body in sections(text):
        p = platform(title)
        if p:
            n = len(body)
            rec("PASS" if n <= LIMITS[p] else "FAIL", "length",
                f"{title}: {n}/{LIMITS[p]}")
    for i, line in enumerate(text.splitlines(), 1):
        for pat, what in ((SLOP, "slop word"), (EMOJI, "emoji")):
            mm = pat.search(line)
            if mm:
                rec("FAIL", "style", f"line {i}: {what} '{mm.group(0)}'")
        if "\u2014" in line:
            rec("FAIL", "style", f"line {i}: em dash")

    # network
    if a.network:
        try:
            _, b = fetch(f"https://crandb.r-pkg.org/{pkg}")
            cv = json.loads(b)["Version"]
            for c in cran_claims:
                rec("PASS" if c == cv else "FAIL", "network", f"CRAN serves {cv}; post says {c}")
        except Exception as e:
            rec("MANUAL", "network", f"CRAN lookup failed: {e}")
        for u in set(re.findall(r"https?://data-wise\.r-universe\.dev", text)):
            try:
                _, b = fetch(f"{u}/api/packages/{pkg}")
                uv = json.loads(b)["Version"]
                rec("PASS" if uv == rel else "FAIL", "network", f"r-universe serves {uv}")
            except Exception as e:
                rec("MANUAL", "network", f"r-universe lookup failed: {e}")
        urls = set(re.findall(r"https?://[^\s)\"']+", text))
        # repos = "..." values are CRAN-like repo roots, not pages; checked via the API above
        urls -= set(re.findall(r'repos\s*=\s*"([^"]+)"', text))
        urls |= {"https://" + u for u in re.findall(r"(?<![/\w.-])([\w-]+\.github\.io/[\w/-]+)", text)}
        for u in sorted(urls):
            try:
                st, _ = fetch(u.rstrip(".,"))
                rec("PASS" if st < 400 else "FAIL", "network", f"{st} {u}")
            except Exception as e:
                rec("FAIL", "network", f"{u}: {e}")
        r = subprocess.run(["git", "-C", a.repo, "ls-remote", "--tags", "origin", a.tag],
                           capture_output=True, text=True)
        rec("PASS" if a.tag in r.stdout else "FAIL", "network", f"{a.tag} on origin")

    w = max(len(c) for _, c, _ in results)
    for s, c, m in results:
        print(f"{s:6} {c:<{w}}  {m}")
    counts = {s: sum(1 for x in results if x[0] == s) for s in ("PASS", "FAIL", "MANUAL")}
    print(f"\n{counts['PASS']} pass, {counts['FAIL']} fail, {counts['MANUAL']} manual")
    sys.exit(1 if counts["FAIL"] else 0)


if __name__ == "__main__":
    main()
```

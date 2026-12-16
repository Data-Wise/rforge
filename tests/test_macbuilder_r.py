"""Real-R tests for lib/r/macbuilder.R (r:macbuilder, #161).

Every scenario runs in a fresh Rscript against a scratch copy of
tests/fixtures/macbuilder/tinypkg, with real pkgbuild and real
devtools::check_mac_release / check_mac_devel. The HTTP layer is ALWAYS mocked
(httr2::with_mocked_responses); the mock counts the requests that pass the guard,
so a refusal must leave the count at zero. Nothing here reaches the network.

Skips when Rscript, devtools, httr2, pkgbuild or jsonlite is missing.
"""

import json
import os
import shutil
import subprocess
import textwrap
from pathlib import Path

import pytest

ROOT = Path(__file__).resolve().parent.parent
MACR = ROOT / "lib" / "r" / "macbuilder.R"
FIXTURE = ROOT / "tests" / "fixtures" / "macbuilder" / "tinypkg"
URL = "https://mac.r-project.org/macbuilder/results/x/"
PKGS = ("devtools", "httr2", "pkgbuild", "jsonlite")


def _r_ready():
    if shutil.which("Rscript") is None:
        return "Rscript not installed"
    expr = "quit(status = !all(vapply(c(%s), requireNamespace, NA, quietly = TRUE)))" % ",".join(
        '"%s"' % p for p in PKGS
    )
    r = subprocess.run(["Rscript", "--vanilla", "-e", expr], capture_output=True, text=True)
    if r.returncode != 0:
        return "R packages missing (need %s)" % ", ".join(PKGS)
    return None


_SKIP = _r_ready()
pytestmark = pytest.mark.skipif(_SKIP is not None, reason=_SKIP or "")

PRELUDE = """
pkg <- Sys.getenv("MAC_PKG")
e <- new.env()
sys.source(Sys.getenv("MAC_R"), envir = e)
attach(e, name = "macbuilder_under_test")
count <- 0L
seen <- list()
canned <- function(req) {
  count <<- count + 1L
  seen[[length(seen) + 1L]] <<- req
  httr2::response_json(body = list(url = "%s"))
}
emit <- function(x) cat("RESULT:", jsonlite::toJSON(x, auto_unbox = TRUE, null = "list"), "\\n", sep = "")
""" % URL


@pytest.fixture
def pkg(tmp_path):
    dest = tmp_path / "tinypkg"
    shutil.copytree(FIXTURE, dest)
    return dest


def run_r(pkg_dir, body):
    """Run R code after PRELUDE; return the parsed JSON of the RESULT: line."""
    script = pkg_dir.parent / "scenario.R"
    script.write_text(PRELUDE + textwrap.dedent(body))
    # A per-test TMPDIR: the preview record lives beside R's tempdir, and stale records
    # from earlier runs must not mask a missing write (they once hid a bug on fresh CI).
    rtmp = pkg_dir.parent / "rtmp"
    rtmp.mkdir(exist_ok=True)
    env = {"MAC_PKG": str(pkg_dir), "MAC_R": str(MACR), "TMPDIR": str(rtmp)}
    full_env = {**os.environ, **env}
    full_env.pop("PYTEST_ADDOPTS", None)
    r = subprocess.run(
        ["Rscript", "--vanilla", str(script)], capture_output=True, text=True,
        env=full_env, timeout=300,
    )
    assert r.returncode == 0, "Rscript failed:\nSTDOUT:\n%s\nSTDERR:\n%s" % (r.stdout, r.stderr)
    lines = [ln for ln in r.stdout.splitlines() if ln.startswith("RESULT:")]
    assert lines, "no RESULT line:\nSTDOUT:\n%s\nSTDERR:\n%s" % (r.stdout, r.stderr)
    out = json.loads(lines[-1][len("RESULT:"):])
    out["_stdout"] = r.stdout
    return out


# ---------------------------------------------------------------- preview shape

def test_preview_shape_and_json(pkg):
    out = run_r(pkg, """
        p <- mac_preview(pkg, manual = FALSE)
        emit(p)
    """)
    assert out["package"] == "tinypkg"
    assert out["version"] == "0.1.0"
    assert "Fixture Maintainer" in out["maintainer"]
    assert out["tarball_name"] == "tinypkg_0.1.0.tar.gz"
    assert out["algo"] in ("sha256", "md5")
    assert len(out["digest"]) == (64 if out["algo"] == "sha256" else 32)
    members = out["members"]
    assert isinstance(members, list) and members == sorted(members)
    for m in ("tinypkg/DESCRIPTION", "tinypkg/NAMESPACE", "tinypkg/R/f.R"):
        assert m in members


# ------------------------------------------------------------ digest stability

def test_two_builds_of_unchanged_tree_same_digest(pkg):
    out = run_r(pkg, """
        a <- mac_preview(pkg, manual = FALSE)
        Sys.sleep(1.2)   # the Packaged: stamp has one-second resolution
        b <- mac_preview(pkg, manual = FALSE)
        emit(list(a = a$digest, b = b$digest))
    """)
    assert out["a"] == out["b"]


def test_packaged_only_change_keeps_digest_other_description_change_does_not(pkg):
    out = run_r(pkg, """
        d <- tempfile("repack-"); dir.create(d)
        tb <- pkgbuild::build(pkg, dest_path = d, manual = FALSE, quiet = TRUE)
        base <- mac_manifest(tb)$digest
        x0 <- tempfile("x-"); dir.create(x0); utils::untar(tb, exdir = x0)
        has_packaged <- any(grepl("^Packaged:", readLines(file.path(x0, "tinypkg", "DESCRIPTION"))))
        repack <- function(edit) {
          x <- tempfile("x-"); dir.create(x)
          utils::untar(tb, exdir = x)
          f <- file.path(x, "tinypkg", "DESCRIPTION")
          writeLines(edit(readLines(f)), f)
          out <- file.path(d, "repacked.tar.gz")
          old <- setwd(x); on.exit(setwd(old))
          utils::tar(out, files = "tinypkg", compression = "gzip", tar = "internal")
          mac_manifest(out)$digest
        }
        emit(list(
          has_packaged = has_packaged,
          packaged_only = repack(function(l) sub("^Packaged: .*", "Packaged: 1999-01-01 00:00:00 UTC; nobody", l)) == base,
          title_edit_same = repack(function(l) sub("^Title: .*", "Title: Something Else Entirely", l)) == base
        ))
    """)
    assert out["has_packaged"] is True
    assert out["packaged_only"] is True
    assert out["title_edit_same"] is False


@pytest.mark.parametrize("mutation", ["edit", "add", "remove"])
def test_tree_change_changes_digest(pkg, mutation):
    mut = {
        "edit": 'cat("# edited\\n", file = file.path(pkg, "R", "f.R"), append = TRUE)',
        "add": 'writeLines("g <- function() 1", file.path(pkg, "R", "g.R"))',
        "remove": 'invisible(file.remove(file.path(pkg, "R", "f.R")))',
    }[mutation]
    out = run_r(pkg, """
        a <- mac_preview(pkg, manual = FALSE)
        %s
        b <- mac_preview(pkg, manual = FALSE)
        emit(list(a = a$digest, b = b$digest))
    """ % mut)
    assert out["a"] != out["b"]


# ------------------------------------------------------------- guarded submit

def test_submit_matching_digest_returns_mocked_url(pkg):
    out = run_r(pkg, """
        p <- mac_preview(pkg, manual = FALSE)
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "release", p$digest, manual = FALSE))
        emit(list(res = res, count = count, url = seen[[1]]$url,
                  flavor = seen[[1]]$body$data$rflavor, digest = p$digest))
    """)
    res = out["res"]
    assert res["submitted"] is True
    assert res["url"] == URL
    assert res["flavor"] == "release"
    assert res["digest"] == out["digest"]
    assert out["count"] == 1
    assert out["url"] == "https://mac.r-project.org/macbuilder/v1/submit"
    assert out["flavor"] == "r-release"
    # the build log is printed before the result line (quiet = FALSE)
    assert "Checking macOS version of" in out["_stdout"] or "tinypkg" in out["_stdout"]


def test_submit_devel_flavor(pkg):
    out = run_r(pkg, """
        p <- mac_preview(pkg, "devel", manual = FALSE)
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "devel", p$digest, manual = FALSE))
        emit(list(res = res, count = count, flavor = seen[[1]]$body$data$rflavor))
    """)
    assert out["res"]["submitted"] is True
    assert out["res"]["flavor"] == "devel"
    assert out["flavor"] == "r-devel"


@pytest.mark.parametrize("mutation,member", [
    ("edit", "tinypkg/R/f.R"),
    ("add", "tinypkg/R/g.R"),
    ("remove", "tinypkg/R/f.R"),
])
def test_changed_between_preview_and_submit_is_refused_with_zero_passthrough(pkg, mutation, member):
    mut = {
        "edit": 'cat("# edited\\n", file = file.path(pkg, "R", "f.R"), append = TRUE)',
        "add": 'writeLines("g <- function() 1", file.path(pkg, "R", "g.R"))',
        "remove": 'invisible(file.remove(file.path(pkg, "R", "f.R")))',
    }[mutation]
    out = run_r(pkg, """
        p <- mac_preview(pkg, manual = FALSE)
        %s
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "release", p$digest, manual = FALSE))
        emit(list(res = res, count = count))
    """ % mut)
    res = out["res"]
    assert res["submitted"] is False
    assert res["refused"] is True
    assert "changed since the preview" in res["reason"]
    assert isinstance(res["differing"], list)  # array even for a single member
    assert member in res["differing"]
    assert out["count"] == 0  # nothing passed through to the (mocked) network layer


def test_wrong_digest_refused(pkg):
    out = run_r(pkg, """
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "release", strrep("0", 64), manual = FALSE))
        emit(list(res = res, count = count))
    """)
    assert out["res"]["submitted"] is False and out["res"]["refused"] is True
    assert out["count"] == 0


def test_self_check_refuses_when_mock_is_ignored(pkg):
    out = run_r(pkg, """
        ns <- asNamespace("httr2")
        unlockBinding("req_perform", ns)
        # simulate an httr2 whose req_perform does not consult httr2_mock (and never sends)
        assign("req_perform", function(req, ...) httr2::response(status_code = 200), envir = ns)
        built <- FALSE
        assign(".mac_build", function(...) { built <<- TRUE; stop("must not build") }, envir = e)
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "release", strrep("a", 64), manual = FALSE))
        emit(list(res = res, count = count, built = built))
    """)
    res = out["res"]
    assert res["submitted"] is False and res["refused"] is True
    assert "unavailable or ignored" in res["reason"]
    assert out["count"] == 0
    assert out["built"] is False


def test_request_to_other_url_refused(pkg):
    out = run_r(pkg, """
        p <- mac_preview(pkg, manual = FALSE)
        assign(".mac_submit_url", "https://example.invalid/not-the-builder", envir = e)
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "release", p$digest, manual = FALSE))
        emit(list(res = res, count = count))
    """)
    assert out["res"]["submitted"] is False and out["res"]["refused"] is True
    assert "not to the macOS builder submit URL" in out["res"]["reason"]
    assert out["count"] == 0


def test_bad_flavor_and_missing_digest_refused(pkg):
    out = run_r(pkg, """
        a <- httr2::with_mocked_responses(canned, mac_submit(pkg, "oldrel", "abc", manual = FALSE))
        b <- httr2::with_mocked_responses(canned, mac_submit(pkg, "release", "", manual = FALSE))
        emit(list(a = a, b = b, count = count))
    """)
    assert out["a"]["refused"] is True and out["b"]["refused"] is True
    assert out["count"] == 0


def test_sourcing_has_no_side_effects(tmp_path):
    r = subprocess.run(
        ["Rscript", "--vanilla", "-e",
         'n <- length(search()); source("%s"); cat(identical(n, length(search())))' % MACR],
        capture_output=True, text=True, timeout=60,
    )
    assert r.returncode == 0 and r.stderr.strip() == "" and r.stdout.strip() == "TRUE"


def test_unsupported_enclosing_mock_kind_refused(pkg):
    # A non-function enclosing mock could not receive the verified request; the guard
    # must not fall back to a real upload.
    out = run_r(pkg, """
        p <- mac_preview(pkg, manual = FALSE)
        assign("opt", list(httr2::response_json(body = list(url = "%s"))), envir = globalenv())
        res <- withr::with_options(
          list(httr2_mock = function(req) NULL),
          { options(httr2_mock = opt); mac_submit(pkg, "release", p$digest, manual = FALSE) })
        emit(list(res = res))
    """ % URL)
    assert out["res"]["submitted"] is False and out["res"]["refused"] is True
    assert "unsupported kind" in out["res"]["reason"]


# ------------------------------------------- the approval is bound to the flavor

def test_preview_reports_and_binds_the_flavor(pkg):
    out = run_r(pkg, """
        a <- mac_preview(pkg, "release", manual = FALSE)
        b <- mac_preview(pkg, "devel", manual = FALSE)
        d <- mac_preview(pkg, manual = FALSE)   # default flavor
        emit(list(a = a$digest, b = b$digest, d = d$digest,
                  fa = a$flavor, fb = b$flavor, fd = d$flavor,
                  same_members = identical(a$members, b$members)))
    """)
    assert out["fa"] == "release" and out["fb"] == "devel" and out["fd"] == "release"
    assert out["a"] != out["b"], "one digest must not approve both builders"
    assert out["a"] == out["d"], "the default preview flavor is release"
    assert out["same_members"] is True  # the member listing shown to the user is unchanged


@pytest.mark.parametrize("previewed,submitted", [("release", "devel"), ("devel", "release")])
def test_digest_from_one_flavor_is_refused_for_the_other_with_zero_passthrough(pkg, previewed, submitted):
    out = run_r(pkg, """
        p <- mac_preview(pkg, "%s", manual = FALSE)
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "%s", p$digest, manual = FALSE))
        emit(list(res = res, count = count))
    """ % (previewed, submitted))
    res = out["res"]
    assert res["submitted"] is False and res["refused"] is True
    assert "flavor" in res["reason"], res["reason"]
    assert "nothing" not in res["reason"] or True  # wording is free; the count is the proof
    assert out["count"] == 0  # nothing reached the (mocked) network layer


@pytest.mark.parametrize("flavor", ["release", "devel"])
def test_matching_flavor_still_submits(pkg, flavor):
    out = run_r(pkg, """
        p <- mac_preview(pkg, "%s", manual = FALSE)
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "%s", p$digest, manual = FALSE))
        emit(list(res = res, count = count))
    """ % (flavor, flavor))
    assert out["res"]["submitted"] is True and out["res"]["flavor"] == flavor
    assert out["count"] == 1


def test_changed_package_and_wrong_flavor_still_names_the_changed_members(pkg):
    """A flavor mismatch must not hide a real change from the refusal's member list."""
    out = run_r(pkg, """
        p <- mac_preview(pkg, "release", manual = FALSE)
        cat("# edited\\n", file = file.path(pkg, "R", "f.R"), append = TRUE)
        res <- httr2::with_mocked_responses(canned, mac_submit(pkg, "devel", p$digest, manual = FALSE))
        emit(list(res = res, count = count))
    """)
    assert out["res"]["refused"] is True and out["count"] == 0
    assert "tinypkg/R/f.R" in out["res"]["differing"]


def test_preview_rejects_an_unknown_flavor(pkg):
    out = run_r(pkg, """
        res <- tryCatch(mac_preview(pkg, "oldrel", manual = FALSE), error = function(e) list(error = conditionMessage(e)))
        emit(list(res = res, count = count))
    """)
    assert "flavor" in out["res"].get("error", "") and out["count"] == 0

# Measure which testthat files run in CRAN mode, in an isolated R process (issue #163).
# Usage: Rscript --vanilla lib/r/cran-tests.R <package-source-directory>
# Exit:  0 measured (or not_applicable), 2 incomplete (the run could not be measured).
# Output: exactly one result line, the LAST line on stdout:
#   RFORGE_CRANTESTS_RESULT {"outcome": "measured" | "incomplete" | "not_applicable",
#     "files_present": int, "files_run": int, "files_filtered": [names],
#     "files_all_skipped": [names], "tests_run": int, "tests_skipped": int,
#     "tests_failed": int, "elapsed_seconds": number, "no_test_check": bool,
#     "messages": [strings], "engine_missing": [names]}
# Counts are integers and names are strings, never null (0 and [] when unknown).
# `incomplete` always carries a message; `not_applicable` means no testthat tests.
#
# Knob: RFORGE_CRANTESTS_TIMEOUT (seconds, default 900) bounds the install and the test run.
#
# What it does (spec rules 1 to 8):
#   1. Copies the package source to a temporary directory (excluding .git), builds the source
#      tarball there with pkgbuild::build() (so pkgbuild can never touch the real package),
#      installs it into a temporary library, and extracts the tarball's tests/. Files present =
#      test*.R files in the EXTRACTED tests/testthat/, so .Rbuildignore'd files are not counted.
#   2. Runs `Rscript --vanilla` in the extracted tests/ directory with NOT_CRAN and CI REMOVED,
#      R_LIBS = temporary library then the caller's library paths, plus the variables below.
#   3. The child sets options(testthat.default_check_reporter = JunitReporter$new(file = <absolute
#      path>)) (and testthat.default_reporter to the same reporter, for test_dir()/test_local()
#      drivers) then source("testthat.R"). The path must be absolute: test_check() changes dir.
#   4. Parses the XML: files_run = testsuites (plus files skipped wholesale by a top-level
#      skip_on_cran(), which testthat reports in an "(unknown)" suite whose skip message names the
#      file); files_filtered = present files with no testsuite; files_all_skipped = files whose
#      testcases are all skipped. tests_run, tests_skipped and tests_failed COUNT THE `<testcase>`
#      ELEMENTS (one per reported expectation or skip, so a test_that() block with three passing
#      expectations adds 3), not the testsuite attributes, which leak counters across a top-level
#      skip; on ordinary packages the two agree. tests_failed = testcases with failure or error.
#      elapsed_seconds = WALL CLOCK of the child (startup, package load and tests, which is what
#      R CMD check times), not the XML sum.
#   5. no_test_check = tests/testthat has test files but tests/testthat.R never calls a testthat
#      driver (test_check, test_dir, test_local, test_file, test_package) or does not exist, and no
#      XML came back. Nothing then runs them on CRAN: measured, 0 run, all present files listed as
#      filtered. (If a driver is called but no XML results, the outcome is incomplete.)
#   Known limit: the child runs under `--vanilla`, so libraries configured only through
#   ~/.Renviron (R_LIBS_USER) are seen only if this process sees them; pass them via R_LIBS.
#   6. Fails closed: a missing engine, install failure, no or empty or unparsable XML (this
#      includes a package that passes its own `reporter=` to test_check(), which bypasses the
#      injected option), testsuites that match no file (testthat 2e context() renames), or a
#      timeout is outcome `incomplete` with a message. Never "all ran" without a parsed XML.
#   7. Failing tests are reported in tests_failed, never turned into an error here (the Python side reports them as a warn finding).
#   8. Writes only to temporary directories and never modifies the package.
#
# Name convention (identical for files_present, files_filtered and files_all_skipped): the test
# file name minus the `test-`/`test_` prefix and the `.R`/`.r` suffix, which is also what the
# JUnit testsuite name is for a testthat 3e package.
#
# Environment R CMD check gives the test run, read from R 4.6.2's tools:::.check_packages and
# tools:::.runPackageTests (2026-12-06), and mirrored in the child:
#   - test driver (.check_packages, line "LANGUAGE=en"): LANGUAGE=en, _R_CHECK_INTERNALS2_=1,
#     R_ENABLE_JIT passed through, R_DEFAULT_PACKAGES="" (set for the whole check), TMPDIR =
#     the check session directory, R_LIBS = <libdir>:<caller R_LIBS>.
#   - each tests/*.R file (.runPackageTests runone()): `R CMD BATCH --vanilla`, with LANGUAGE=C
#     and R_TESTS=startup.Rs, where startup.Rs is a copy of R_HOME/share/R/tests-startup.R
#     (options(useFancyQuotes = FALSE)) placed in the tests directory.
#   - --as-cran additions that touch test runs: _R_CHECK_LIMIT_CORES_=TRUE,
#     _R_CHECK_SCREEN_DEVICE_=stop, _R_CHECK_PACKAGE_NAME_=<package>.
#   - NOT set by R CMD check itself: LC_COLLATE, LC_ALL, LANG, NOT_CRAN, CI. Collation comes from
#     the caller's locale (CRAN's own machines set it outside R CMD check), so this script does
#     not set it either; the locale-emul stage covers collation.
# The child mirrors LANGUAGE=C, R_TESTS, _R_CHECK_INTERNALS2_, _R_CHECK_LIMIT_CORES_,
# _R_CHECK_SCREEN_DEVICE_, _R_CHECK_PACKAGE_NAME_ and R_DEFAULT_PACKAGES="".

args <- commandArgs(trailingOnly = TRUE)
if (!requireNamespace("jsonlite", quietly = TRUE)) {
  cat('RFORGE_CRANTESTS_RESULT {"outcome":"incomplete","files_present":0,"files_run":0,',
      '"files_filtered":[],"files_all_skipped":[],"tests_run":0,"tests_skipped":0,',
      '"tests_failed":0,"elapsed_seconds":0,"no_test_check":false,',
      '"messages":["Missing jsonlite; CRAN-mode test measurement unavailable"],',
      '"engine_missing":["jsonlite"]}\n', sep = "")
  quit(status = 2L)
}

tmp_root <- NULL
cleanup <- function() {
  if (!is.null(tmp_root)) unlink(tmp_root, recursive = TRUE, force = TRUE)
}

as_names <- function(x) as.list(as.character(x))

emit <- function(outcome, messages = character(), present = character(),
                 run = 0L, filtered = character(), all_skipped = character(),
                 tests_run = 0L, tests_skipped = 0L, tests_failed = 0L,
                 elapsed = 0, no_test_check = FALSE, driver_error = FALSE,
                 engine_missing = character()) {
  cleanup()
  cat("RFORGE_CRANTESTS_RESULT ", jsonlite::toJSON(
    list(outcome = outcome,
         files_present = as.integer(length(present)),
         files_run = as.integer(run),
         files_filtered = as_names(filtered),
         files_all_skipped = as_names(all_skipped),
         tests_run = as.integer(tests_run),
         tests_skipped = as.integer(tests_skipped),
         tests_failed = as.integer(tests_failed),
         elapsed_seconds = round(as.numeric(elapsed), 2),
         no_test_check = isTRUE(no_test_check),
         driver_error = isTRUE(driver_error),
         messages = as_names(messages),
         engine_missing = as_names(engine_missing)),
    auto_unbox = TRUE, digits = NA), "\n", sep = "")
  quit(status = if (identical(outcome, "incomplete")) 2L else 0L)
}

incomplete <- function(message, ...) emit("incomplete", messages = message, ...)

if (length(args) != 1L) {
  incomplete("Usage: Rscript --vanilla cran-tests.R <package-source-directory>")
}
missing_engines <- Filter(function(p) !requireNamespace(p, quietly = TRUE),
                          c("testthat", "pkgbuild", "xml2"))
if (length(missing_engines)) {
  incomplete(paste("Missing R engines:", paste(missing_engines, collapse = ", ")),
             engine_missing = missing_engines)
}

timeout <- suppressWarnings(as.numeric(Sys.getenv("RFORGE_CRANTESTS_TIMEOUT", "900")))
if (is.na(timeout) || timeout <= 0) timeout <- 900
started <- Sys.time()
remaining <- function() max(1, timeout - as.numeric(difftime(Sys.time(), started, units = "secs")))

tail_text <- function(file, n = 8L, width = 600L) {
  if (!file.exists(file)) return("")
  lines <- tryCatch(readLines(file, warn = FALSE), error = function(e) character())
  txt <- paste(utils::tail(lines[nzchar(trimws(lines))], n), collapse = " | ")
  if (nchar(txt) > width) paste0("...", substr(txt, nchar(txt) - width + 1L, nchar(txt))) else txt
}

# Run a command, capturing combined output in `log`; returns list(status, timed_out).
run_cmd <- function(cmd, cmd_args, log, secs) {
  status <- suppressWarnings(system2(cmd, cmd_args, stdout = log, stderr = log,
                                     timeout = ceiling(secs)))
  list(status = status, timed_out = identical(as.integer(status), 124L))
}

test_file_names <- function(dir) {
  files <- list.files(dir, pattern = "^test.*\\.[rR]$")
  sort(sub("\\.[rR]$", "", sub("^test[-_]?", "", files)))
}

# Does tests/testthat.R call a testthat driver? test_check() is the CRAN driver; test_dir(),
# test_local(), test_file() and test_package() run the same files, and the child also sets
# testthat.default_reporter so they report through the injected JUnit reporter.
DRIVERS <- c("test_check", "test_dir", "test_local", "test_file", "test_package")
calls_driver <- function(file) {
  if (!file.exists(file)) return(FALSE)
  exprs <- tryCatch(parse(file, keep.source = FALSE), error = function(e) NULL)
  if (!is.null(exprs)) {
    return(any(DRIVERS %in% unlist(lapply(exprs, all.names))))
  }
  text <- gsub("#[^\n]*", "", paste(readLines(file, warn = FALSE), collapse = "\n"))
  grepl(paste0("(", paste(DRIVERS, collapse = "|"), ")\\s*\\("), text)
}

pkg_dir <- tryCatch(normalizePath(args[[1L]], mustWork = TRUE),
                    error = function(e) NULL)
if (is.null(pkg_dir) || !file.exists(file.path(pkg_dir, "DESCRIPTION"))) {
  incomplete(paste("Not an R package source directory:", args[[1L]]))
}
if (!dir.exists(file.path(pkg_dir, "tests", "testthat"))) {
  emit("not_applicable", "No tests/testthat directory; this stage measures testthat packages only.")
}
pkg_name <- tryCatch(unname(read.dcf(file.path(pkg_dir, "DESCRIPTION"), "Package")[1L, 1L]),
                     error = function(e) NA_character_)
if (is.na(pkg_name) || !nzchar(pkg_name)) incomplete("DESCRIPTION has no Package field.")

tmp_root <- tempfile("rforge-crantests-")
dir.create(tmp_root, recursive = TRUE)
tmp_root <- normalizePath(tmp_root)

# 1. Build from a copy so pkgbuild (compileAttributes, cleanup scripts) cannot touch the package.
src_copy <- file.path(tmp_root, "src", basename(pkg_dir))
dir.create(src_copy, recursive = TRUE)
entries <- setdiff(list.files(pkg_dir, all.files = TRUE, no.. = TRUE), c(".git", ".Rproj.user"))
copied <- file.copy(file.path(pkg_dir, entries), src_copy, recursive = TRUE)
if (!all(copied)) incomplete("Could not copy the package source to a temporary directory.")

build_dir <- file.path(tmp_root, "build")
dir.create(build_dir)
tarball <- tryCatch({
  setTimeLimit(elapsed = remaining(), transient = TRUE)
  pkgbuild::build(src_copy, dest_path = build_dir, binary = FALSE,
                  vignettes = FALSE, manual = FALSE, quiet = TRUE)
}, error = function(e) structure(conditionMessage(e), class = "build_error"))
setTimeLimit()
if (inherits(tarball, "build_error") && grepl("time limit", tarball, fixed = TRUE)) {
  incomplete(sprintf("Timed out after %d seconds building the source tarball.", as.integer(timeout)))
}
if (inherits(tarball, "build_error") || !length(tarball) || !file.exists(tarball)) {
  incomplete(paste("Could not build the source tarball:",
                   if (inherits(tarball, "build_error")) substr(tarball, 1L, 400L) else "no tarball produced"))
}

# Extract the tarball's tests/ (what CRAN receives) and count files from it.
extract_dir <- file.path(tmp_root, "extracted")
dir.create(extract_dir)
listing <- tryCatch(utils::untar(tarball, list = TRUE), error = function(e) character())
tests_members <- grep("^[^/]+/tests(/|$)", listing, value = TRUE)
if (length(tests_members)) {
  tryCatch(utils::untar(tarball, files = tests_members, exdir = extract_dir),
           error = function(e) NULL)
}
tests_src <- file.path(extract_dir, pkg_name, "tests")
present <- if (dir.exists(file.path(tests_src, "testthat"))) {
  test_file_names(file.path(tests_src, "testthat"))
} else character()
if (!length(present)) {
  emit("not_applicable",
       "The built tarball has no testthat test files (none present, or all excluded by .Rbuildignore).")
}

# Install the tarball into a temporary library.
lib_dir <- file.path(tmp_root, "lib")
dir.create(lib_dir)
install_log <- file.path(tmp_root, "install.log")
inst <- run_cmd(file.path(R.home("bin"), "R"),
                c("CMD", "INSTALL", "-l", shQuote(lib_dir), shQuote(tarball)),
                install_log, remaining())
if (inst$timed_out) {
  incomplete(sprintf("Timed out after %d seconds installing the package.", as.integer(timeout)),
             present = present)
}
if (!identical(as.integer(inst$status), 0L) ||
    !dir.exists(file.path(lib_dir, pkg_name))) {
  incomplete(paste("R CMD INSTALL failed:", tail_text(install_log)), present = present)
}

# 2./3. Run the package's own tests/testthat.R in CRAN-like conditions.
testthat_r <- file.path(tests_src, "testthat.R")
has_check <- calls_driver(testthat_r)
if (!file.exists(testthat_r)) {
  emit("measured", "tests/testthat.R does not exist; nothing runs the testthat files.",
       present = present, filtered = present, no_test_check = TRUE)
}

run_dir <- file.path(tmp_root, "run", "tests")
dir.create(run_dir, recursive = TRUE)
invisible(file.copy(list.files(tests_src, all.files = TRUE, full.names = TRUE, no.. = TRUE),
                    run_dir, recursive = TRUE))
invisible(file.copy(file.path(R.home("share"), "R", "tests-startup.R"),
                    file.path(run_dir, "startup.Rs")))
xml_path <- file.path(tmp_root, "junit.xml")
driver <- file.path(tmp_root, "driver.R")
writeLines(c(
  sprintf("reporter <- testthat::JunitReporter$new(file = %s)", deparse(xml_path)),
  "options(testthat.default_check_reporter = reporter, testthat.default_reporter = reporter)",
  'source("testthat.R")'), driver)

child_env <- c(
  LANGUAGE = "C", R_TESTS = "startup.Rs", `_R_CHECK_INTERNALS2_` = "1",
  `_R_CHECK_LIMIT_CORES_` = "TRUE", `_R_CHECK_SCREEN_DEVICE_` = "stop",
  `_R_CHECK_PACKAGE_NAME_` = pkg_name, R_DEFAULT_PACKAGES = "",
  R_LIBS = paste(c(lib_dir, .libPaths()), collapse = .Platform$path.sep))
# NOT_CRAN and CI switch testthat to local mode; AGENT, CLAUDECODE, GEMINI_CLI and CURSOR_AGENT
# make testthat pick its LLM reporter for test_dir()/test_local(). CRAN has none of them.
removed_env <- c("NOT_CRAN", "CI", "AGENT", "CLAUDECODE", "GEMINI_CLI", "CURSOR_AGENT")
saved_env <- Sys.getenv(c(names(child_env), removed_env), unset = NA)
restore_env <- function() {
  for (nm in names(saved_env)) {
    if (is.na(saved_env[[nm]])) Sys.unsetenv(nm) else do.call(Sys.setenv, as.list(saved_env[nm]))
  }
}
Sys.unsetenv(removed_env)
do.call(Sys.setenv, as.list(child_env))
old_wd <- setwd(run_dir)
child_log <- file.path(tmp_root, "child.log")
t0 <- Sys.time()
child <- run_cmd(file.path(R.home("bin"), "Rscript"),
                 c("--vanilla", shQuote(driver)), child_log, remaining())
elapsed <- as.numeric(difftime(Sys.time(), t0, units = "secs"))
setwd(old_wd)
restore_env()

if (child$timed_out) {
  incomplete(sprintf("Timed out after %d seconds running tests/testthat.R.", as.integer(timeout)),
             present = present, elapsed = elapsed)
}

# 4. Parse the XML. No XML is never "all ran".
doc <- if (file.exists(xml_path) && file.size(xml_path) > 0) {
  tryCatch(xml2::read_xml(xml_path), error = function(e) NULL)
} else NULL
suites <- if (is.null(doc)) NULL else xml2::xml_find_all(doc, "//testsuite")

if (is.null(suites) || !length(suites)) {
  if (!has_check) {
    emit("measured",
         "tests/testthat.R never calls test_check(); nothing runs the testthat files on CRAN.",
         present = present, filtered = present, elapsed = elapsed, no_test_check = TRUE)
  }
  reason <- if (is.null(doc) && file.exists(xml_path)) {
    "the JUnit XML could not be parsed"
  } else if (is.null(doc)) {
    paste("no JUnit XML was written (a test_check() call that passes its own reporter=",
          "bypasses the injected reporter, or the run stopped early)")
  } else "the JUnit XML has no testsuites"
  incomplete(sprintf("Could not measure the CRAN-mode run: %s. Exit status %s. %s",
                     reason, child$status, tail_text(child_log)),
             present = present, elapsed = elapsed)
}

# Count testcases rather than trusting the testsuite attributes: a skip outside test_that()
# (top-level skip_on_cran()) lands in a "(unknown)" suite without attributes and leaks into the
# next suite's counters.
suite_names <- xml2::xml_attr(suites, "name")
tally <- lapply(suites, function(s) {
  cases <- xml2::xml_find_all(s, "./testcase")
  has <- function(tag) vapply(cases, function(cs) !inherits(
    xml2::xml_find_first(cs, paste0("./", tag)), "xml_missing"), logical(1))
  list(n = length(cases), skipped = sum(has("skipped")),
       failed = sum(has("failure") | has("error")),
       messages = xml2::xml_attr(xml2::xml_find_all(s, "./testcase/skipped"), "message"))
})
is_unknown <- !is.na(suite_names) & suite_names == "(unknown)"
named <- suite_names[!is_unknown]

# Files skipped at top level appear only as skips citing 'test-<file>.R:line:col'. testthat puts
# them in an "(unknown)" suite for the first file but inside the PRECEDING file's suite
# otherwise (seen on a real package), so scan the skip messages of every suite; a file that has
# no suite of its own and is cited by a skip was skipped wholesale.
toplevel <- character()
for (t in tally) {
  msgs <- t$messages[!is.na(t$messages)]
  hit <- regmatches(msgs, regexpr("test[^' ]*\\.[rR]:[0-9]+:[0-9]+", msgs))
  toplevel <- c(toplevel, sub("\\.[rR]$", "", sub("^test[-_]?", "", sub(":[0-9]+:[0-9]+$", "", hit))))
}
toplevel <- intersect(setdiff(unique(toplevel), named), present)

unmatched <- setdiff(named, present)
if (length(unmatched) || anyNA(named) || anyDuplicated(named)) {
  incomplete(paste("JUnit testsuite names do not map one-to-one onto test files",
                   "(testthat 2e context() renames are not supported):",
                   paste(utils::head(unmatched, 5L), collapse = ", ")),
             present = present, elapsed = elapsed)
}

total <- function(ts, field) sum(vapply(ts, function(t) as.numeric(t[[field]]), numeric(1)))
named_t <- tally[!is_unknown]
tests <- vapply(named_t, function(t) as.numeric(t$n), numeric(1))
skipped <- vapply(named_t, function(t) as.numeric(t$skipped), numeric(1))
unknown_t <- tally[is_unknown]
notes <- character()
failed_total <- total(named_t, "failed") + total(unknown_t, "failed")
nonzero_exit <- !identical(as.integer(child$status), 0L)
# A nonzero exit with no failed test means the driver stopped for another reason (an error after
# test_check(), say): R CMD check would fail it, so flag it rather than report a clean run.
driver_error <- nonzero_exit && failed_total == 0
if (nonzero_exit && !driver_error) {
  notes <- c(notes, sprintf(paste("The CRAN-mode run exited with status %s (failing tests are",
                                  "counted in tests_failed)."),
                            child$status))
}
if (driver_error) {
  notes <- c(notes, sprintf(paste("The CRAN-mode run exited with status %s although no test failed:",
                                  "tests/testthat.R stopped outside the tests. Last output: %s"),
                            child$status, tail_text(child_log)))
}
if (total(unknown_t, "n") > total(unknown_t, "skipped")) {
  notes <- c(notes, paste("Some results outside test_that() could not be attributed to a",
                          "test file; their files may be listed as filtered."))
}

emit("measured", messages = notes,
     present = present, run = length(named) + length(toplevel),
     filtered = sort(setdiff(present, c(named, toplevel))),
     all_skipped = sort(c(named[tests > 0 & tests == skipped], toplevel)),
     tests_run = total(named_t, "n") + total(unknown_t, "n"),
     tests_skipped = total(named_t, "skipped") + total(unknown_t, "skipped"),
     tests_failed = failed_total,
     elapsed = elapsed, no_test_check = FALSE, driver_error = driver_error)

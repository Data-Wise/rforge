# Emulate accepted-but-ignored collation changes in an isolated R process.
# Reference: Data-Wise/medfit scripts/emulate-locale.R (issue #162).
# Usage: Rscript --vanilla lib/r/emulate-locale.R <package-source-directory> [testthat-filter]
# Exit: 0 pass, 1 test failure, 2 incomplete/unavailable.
args <- commandArgs(trailingOnly = TRUE)
if (!length(args) %in% c(1L, 2L)) {
  message("Usage: Rscript --vanilla emulate-locale.R <package-source-directory> [testthat-filter]")
  quit(status = 2L)
}
if (!requireNamespace("jsonlite", quietly = TRUE)) {
  cat('RFORGE_LOCALE_RESULT {"outcome":"incomplete","messages":["Missing jsonlite; locale emulation unavailable"],"engine_missing":["jsonlite"]}', "\n", sep = "")
  quit(status = 2L)
}

emit <- function(outcome, messages, findings = list(), counts = NULL,
                 locale = NULL, engine_missing = list()) {
  cat("\nRFORGE_LOCALE_RESULT ", jsonlite::toJSON(
    list(outcome = outcome, messages = as.list(messages), findings = findings,
         counts = counts, locale = locale, engine_missing = engine_missing),
    auto_unbox = TRUE, null = "null"), "\n", sep = "")
  quit(status = switch(outcome, pass = 0L, fail = 1L, incomplete = 2L))
}

missing <- Filter(function(p) !requireNamespace(p, quietly = TRUE),
                  c("testthat", "pkgload"))
if (length(missing)) {
  emit("incomplete", paste("Missing R engines:", paste(missing, collapse = ", ")),
       engine_missing = as.list(missing))
}

# Establish actual C collation before masking, keeping LC_CTYPE in UTF-8.
# Do not require a particular locale spelling across Linux, macOS and Windows.
invisible(Sys.setlocale("LC_COLLATE", "C"))
if (!isTRUE(l10n_info()[["UTF-8"]])) {
  for (candidate in c("C.UTF-8", "en_US.UTF-8", "UTF-8",
                      "English_United States.utf8", ".UTF-8")) {
    suppressWarnings(Sys.setlocale("LC_CTYPE", candidate))
    if (isTRUE(l10n_info()[["UTF-8"]])) break
  }
}
if (!identical(Sys.getlocale("LC_COLLATE"), "C") ||
    !isTRUE(l10n_info()[["UTF-8"]])) {
  emit("incomplete", "Cannot establish C collation with UTF-8 character handling.")
}
locale <- list(collate = Sys.getlocale("LC_COLLATE"),
               ctype = Sys.getlocale("LC_CTYPE"), utf8 = TRUE)

run <- function(path, filter = NULL) {
  original <- base::Sys.setlocale
  locked <- bindingIsLocked("Sys.setlocale", baseenv())
  if (locked) unlockBinding("Sys.setlocale", baseenv())
  on.exit({
    if (bindingIsLocked("Sys.setlocale", baseenv())) {
      unlockBinding("Sys.setlocale", baseenv())
    }
    assign("Sys.setlocale", original, envir = baseenv())
    if (locked) lockBinding("Sys.setlocale", baseenv())
  }, add = TRUE)

  accept_only <- function(category = "LC_ALL", locale = "") {
    if (category %in% c("LC_COLLATE", "LC_ALL")) return(invisible(locale))
    original(category, locale)
  }
  assign("Sys.setlocale", accept_only, envir = baseenv())
  if (locked) lockBinding("Sys.setlocale", baseenv())

  # Prove the mask itself is live before interpreting a passing suite.
  requested <- "en_US.UTF-8"
  if (!identical(base::Sys.setlocale("LC_COLLATE", requested), requested) ||
      !identical(Sys.getlocale("LC_COLLATE"), "C") ||
      !identical(sort(c("a", "B"), method = "shell"), c("B", "a")) ||
      !isTRUE(l10n_info()[["UTF-8"]])) {
    stop("Locale mask self-check failed")
  }

  testthat::test_local(
    path, filter = filter, load_package = "source", reporter = "list",
    stop_on_failure = FALSE, stop_on_warning = FALSE
  )
}

tryCatch({
  filter <- if (length(args) == 2L) args[[2L]] else NULL
  df <- as.data.frame(run(normalizePath(args[[1L]], mustWork = TRUE), filter))
  if (!nrow(df)) emit("incomplete", "No test results were returned.", locale = locale)
  failed <- df$failed > 0L | df$error
  skipped <- df$skipped & !failed
  counts <- list(failed = sum(failed), skipped = sum(skipped),
                 passed = sum(!failed & !skipped), warnings = sum(df$warning))
  findings <- lapply(which(failed), function(i) {
    list(file = df$file[[i]], test = df$test[[i]],
         message = paste(df$file[[i]], df$test[[i]], sep = ": "))
  })
  messages <- c(sprintf("FAIL %d | SKIP %d | PASS %d | WARN %d",
                        counts$failed, counts$skipped, counts$passed, counts$warnings),
                vapply(findings, function(f) paste("FAILED", f$message), character(1)))
  # Skips are not passes: with no passing test the emulated collation was never exercised.
  if (!any(failed) && counts$passed == 0L) {
    emit("incomplete", c(messages, "No test passed (every test skipped), so the locale emulation exercised nothing."),
         findings, counts, locale)
  }
  emit(if (any(failed)) "fail" else "pass", messages, findings, counts, locale)
}, error = function(e) {
  emit("incomplete", paste("Locale emulation error:", conditionMessage(e)), locale = locale)
})

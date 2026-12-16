# lib/r/macbuilder.R -- guarded CRAN macOS builder submission for r:macbuilder.
# Sourced by lib/rcmd.py (kinds "macbuilder-preview" and "macbuilder"); the caller
# serializes the returned list with jsonlite::toJSON(auto_unbox = TRUE, null = "list").
# Functions only: sourcing this file has no side effects. Keep the return keys stable:
#   mac_preview -> package, version, maintainer, tarball_name, members, digest, algo, flavor
#   mac_submit  -> submitted, url, flavor, digest                       (success)
#              or  submitted, refused, reason, differing               (expected refusal)
#
# Approval is bound to the artifact that is uploaded AND to the builder it goes to:
# mac_preview builds the tarball and returns the digest D of its manifest (a `flavor`
# header line, then sorted member path + file digest, with the `Packaged:` line of the
# built DESCRIPTION removed). Because the flavor is part of the hashed text, a digest
# approved for the release builder cannot submit to the devel builder, or the reverse.
# mac_submit wraps
# devtools::check_mac_* in an httr2 mock that recomputes the manifest of the tarball it
# is about to POST and lets the request proceed only when it equals D. Anything else
# raises inside the mock, so nothing is sent. Never call check_mac_* outside that mock.

.mac_submit_url <- "https://mac.r-project.org/macbuilder/v1/submit"

.mac_flavors <- c("release", "devel")

.mac_valid_flavor <- function(flavor) {
  is.character(flavor) && length(flavor) == 1L && !is.na(flavor) && flavor %in% .mac_flavors
}

# Digest algorithm: sha256 where tools::sha256sum exists (R >= 4.5), else md5.
# Detects accidental change; it is not a security boundary.
.mac_algo <- function() {
  if (exists("sha256sum", envir = asNamespace("tools"), inherits = FALSE)) "sha256" else "md5"
}

.mac_hash_files <- function(paths, algo) {
  h <- if (identical(algo, "sha256")) tools::sha256sum(paths) else tools::md5sum(paths)
  # NA means unreadable (e.g. a dangling symlink): fail closed rather than let the
  # member silently drop out of the digest.
  if (anyNA(h)) stop("could not hash: ", paste(basename(paths[is.na(h)]), collapse = ", "))
  unname(as.character(h))
}

.mac_hash_text <- function(text, algo) {
  f <- tempfile("mac-text-")
  on.exit(unlink(f), add = TRUE)
  writeBin(charToRaw(enc2utf8(text)), f)
  .mac_hash_files(f, algo)
}

# Text of the manifest: a "flavor<TAB>release|devel" header, then one "member<TAB>digest"
# line per member, sorted by member path. A real member always starts with the package
# directory ("pkg/..."), so the slash-free header key cannot collide with one.
.mac_manifest_text <- function(members, hashes, flavor) {
  paste(c(paste0("flavor\t", flavor), paste(members, hashes, sep = "\t")), collapse = "\n")
}

# Manifest of a built source tarball for one builder flavor. Returns
# list(members, hashes, digest, algo, text, flavor); the digest covers the flavor.
mac_manifest <- function(tarball, flavor = "release") {
  if (!.mac_valid_flavor(flavor)) stop("flavor must be 'release' or 'devel'")
  algo <- .mac_algo()
  exdir <- tempfile("mac-untar-")
  dir.create(exdir)
  on.exit(unlink(exdir, recursive = TRUE), add = TRUE)
  members <- utils::untar(tarball, list = TRUE)
  utils::untar(tarball, exdir = exdir)
  members <- sub("/+$", "", members)
  members <- members[order(members, method = "radix")]
  hashes <- character(length(members))
  for (i in seq_along(members)) {
    p <- file.path(exdir, members[[i]])
    if (dir.exists(p)) {
      hashes[[i]] <- "<dir>"
      next
    }
    if (grepl("^[^/]+/DESCRIPTION$", members[[i]])) {
      # Every build stamps a `Packaged:` line (time and user); drop it so two builds
      # of an unchanged tree agree.
      lines <- readLines(p, warn = FALSE)
      lines <- lines[!grepl("^Packaged:", lines)]
      p2 <- tempfile("mac-desc-")
      writeLines(lines, p2)
      hashes[[i]] <- .mac_hash_files(p2, algo)
      unlink(p2)
    } else {
      hashes[[i]] <- .mac_hash_files(p, algo)
    }
  }
  text <- .mac_manifest_text(members, hashes, flavor)
  list(members = members, hashes = stats::setNames(hashes, members),
       digest = .mac_hash_text(text, algo), algo = algo, text = text, flavor = flavor)
}

# Best-effort record of the previewed manifest so a later refusal can name the members
# that differ. Lives in the shared temp dir, keyed by the digest; never trusted: it is
# only used after its own digest recomputes to the approved one.
.mac_cache_path <- function(digest) {
  file.path(dirname(tempdir()), paste0("rforge-macbuilder-", digest, ".txt"))
}

.mac_cache_write <- function(m) {
  p <- .mac_cache_path(m$digest)
  # never write through a pre-planted symlink; keep the record private to the user
  # Sys.readlink() is NA (not "") for a path that does not exist, and nzchar(NA) is TRUE,
  # so test for NA first or the record is never written on a fresh machine.
  link <- Sys.readlink(p)
  if (!is.na(link) && nzchar(link)) return(invisible(NULL))
  try({
    writeBin(charToRaw(enc2utf8(m$text)), p)
    Sys.chmod(p, "0600")
  }, silent = TRUE)
  invisible(NULL)
}

.mac_differing <- function(approved_digest, current) {
  p <- .mac_cache_path(approved_digest)
  if (!file.exists(p)) return(character())
  tryCatch({
    lines <- readLines(p, warn = FALSE, encoding = "UTF-8")
    if (length(lines) < 2L || !startsWith(lines[[1L]], "flavor\t")) return(character())
    old_flavor <- sub("^flavor\t", "", lines[[1L]])
    if (!.mac_valid_flavor(old_flavor)) return(character())
    parts <- strsplit(lines[-1L], "\t", fixed = TRUE)
    if (!all(lengths(parts) == 2L)) return(character())
    old <- stats::setNames(vapply(parts, `[`, "", 2L), vapply(parts, `[`, "", 1L))
    text <- .mac_manifest_text(names(old), unname(old), old_flavor)
    if (!identical(.mac_hash_text(text, current$algo), approved_digest)) return(character())
    both <- union(names(old), names(current$hashes))
    both <- both[order(both, method = "radix")]
    as.character(both[vapply(both, function(n) {
      !identical(unname(old[n]), unname(current$hashes[n])) || is.na(old[n]) ||
        is.na(current$hashes[n])
    }, logical(1))])
  }, error = function(e) character())
}

# Build the package exactly as check_mac does (pkgbuild::build, manual as given) into a
# fresh directory that the caller removes.
.mac_build <- function(pkg_path, dest, manual) {
  pkgbuild::build(pkg_path, dest_path = dest, manual = manual, quiet = TRUE)
}

mac_preview <- function(pkg_path, flavor = "release", manual = TRUE) {
  if (!.mac_valid_flavor(flavor)) stop("flavor must be 'release' or 'devel'")
  dest <- tempfile("mac-build-")
  dir.create(dest)
  on.exit(unlink(dest, recursive = TRUE), add = TRUE)
  tarball <- .mac_build(pkg_path, dest, manual)
  m <- mac_manifest(tarball, flavor)
  .mac_cache_write(m)
  pkg <- sub("/.*$", "", m$members[[1]])
  dfile <- tempfile("mac-built-desc-")
  dir.create(dfile)
  on.exit(unlink(dfile, recursive = TRUE), add = TRUE)
  utils::untar(tarball, files = paste0(pkg, "/DESCRIPTION"), exdir = dfile)
  d <- read.dcf(file.path(dfile, pkg, "DESCRIPTION"),
                fields = c("Package", "Version", "Maintainer"))
  one <- function(x) gsub("\\s+", " ", trimws(as.character(x)))
  list(package = one(d[1, "Package"]), version = one(d[1, "Version"]),
       maintainer = one(d[1, "Maintainer"]), tarball_name = basename(tarball),
       members = I(as.character(m$members)), digest = m$digest, algo = m$algo,
       flavor = m$flavor)
}

.mac_refusal <- function(reason, differing = character()) {
  # I() keeps a single member an array under auto_unbox serialization
  list(submitted = FALSE, refused = TRUE, reason = reason,
       differing = I(as.character(differing)))
}

# Fail-closed self-check: one harmless mocked request proves httr2 consults its mock
# (an httr2 that ignores the mock would let the guard below be bypassed).
.mac_mock_consulted <- function() {
  token <- paste0("mac-selfcheck-", format(as.hexmode(sample.int(.Machine$integer.max, 1L)), width = 8L))
  probe <- function() {
    httr2::local_mocked_responses(function(req) httr2::response_json(body = list(selfcheck = token)))
    resp <- httr2::req_perform(httr2::request("https://selfcheck.invalid/"))
    identical(httr2::resp_body_json(resp)$selfcheck, token)
  }
  isTRUE(tryCatch(probe(), error = function(e) FALSE))
}

mac_submit <- function(pkg_path, flavor, approved_digest, manual = TRUE) {
  if (!.mac_valid_flavor(flavor))
    return(.mac_refusal("flavor must be 'release' or 'devel'"))
  if (!is.character(approved_digest) || length(approved_digest) != 1L || !nzchar(approved_digest))
    return(.mac_refusal("no approved digest: run the preview first"))
  if (!.mac_mock_consulted())
    return(.mac_refusal(paste("the httr2 mock hook is unavailable or ignored, so the upload",
                              "cannot be verified; nothing was built or sent")))
  fn <- if (identical(flavor, "release")) devtools::check_mac_release else devtools::check_mac_devel
  state <- new.env(parent = emptyenv())
  state$refusal <- NULL
  state$passed <- 0L
  prev <- getOption("httr2_mock")  # an enclosing mock (test harness) receives the verified request
  if (!is.null(prev) && !is.function(prev))
    return(.mac_refusal("an enclosing httr2 mock of an unsupported kind is active; nothing was sent"))
  refuse <- function(reason, differing = character()) {
    state$refusal <- .mac_refusal(reason, differing)
    stop(structure(class = c("mac_refusal", "error", "condition"),
                   list(message = reason, call = NULL)))
  }
  guard <- function(req) {
    if (!identical(req$url, .mac_submit_url))
      refuse(paste0("request is not to the macOS builder submit URL: ", paste(req$url, collapse = " ")))
    data <- req$body$data
    if (!is.list(data) || !all(names(data) %in% c("pkgfile", "rflavor")))
      refuse("upload carries parts other than the package file and flavor")
    pf <- data$pkgfile
    if (!inherits(pf, "form_file") || !is.character(pf$path) || length(pf$path) != 1L ||
        !file.exists(pf$path))
      refuse("upload has no package file to verify")
    cur <- tryCatch(mac_manifest(pf$path, flavor), error = function(e) NULL)
    if (is.null(cur)) refuse("could not recompute the manifest of the tarball about to be uploaded")
    if (!identical(cur$digest, approved_digest)) {
      # The same package under the OTHER flavor: the approval was for another builder.
      for (other in setdiff(.mac_flavors, flavor)) {
        alt <- .mac_hash_text(.mac_manifest_text(cur$members, unname(cur$hashes), other), cur$algo)
        if (identical(alt, approved_digest))
          refuse(sprintf(paste0("the approved digest is for the %s flavor, not %s: the preview ",
                                "must be run for the builder you are submitting to"), other, flavor))
      }
      refuse("the package changed since the preview: manifest digest differs from the approved one",
             .mac_differing(approved_digest, cur))
    }
    state$passed <- state$passed + 1L
    if (is.function(prev)) prev(req) else NULL
  }
  run <- function() {
    httr2::local_mocked_responses(guard)
    fn(pkg_path, manual = manual, quiet = FALSE)
  }
  res <- tryCatch(run(), error = function(e) {
    if (!is.null(state$refusal)) return(structure(list(), class = "mac_refused"))
    stop(e)
  })
  if (inherits(res, "mac_refused")) return(state$refusal)
  if (state$passed < 1L)
    stop("check_mac returned without the verified request passing the guard")
  url <- if (is.character(res) && length(res) == 1L) res else character()
  list(submitted = TRUE, url = url, flavor = flavor, digest = approved_digest)
}

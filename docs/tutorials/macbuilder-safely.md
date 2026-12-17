# 🍎 Check on the macOS builder with r:macbuilder

⏱️ 8 minutes • 🟡 Intermediate • ✓ 5 steps

!!! tip "TL;DR (30 seconds)"
    - **What:** `/rforge:r:macbuilder` submits your package to CRAN's macOS builder and always shows you the result URL.
    - **Why:** the builder is a public service. Your source is uploaded, so the command previews what will go and asks first.
    - **How:** preview the tarball, say yes, submit; the upload is checked against what you approved.
    - **Next:** read the result, and compare with [`r:cran-status`](read-cran-check-results.md).

!!! note "You need"
    An R package that you maintain, `devtools`, `httr2` and `jsonlite` installed, and LaTeX (the manual is built too).
    Network access is needed only for the submit step.

The macOS builder runs `R CMD check` for you on a Mac. It is a public service with real consequences, so this command is
built around one rule: **nothing is uploaded until you have seen what is in the tarball and said yes.** Earlier
hand-run attempts with `devtools::check_mac_release(quiet = TRUE)` hid the result URL, so the submission could not be
confirmed. This command never passes `quiet`.

!!! warning "What the builder does with your upload"
    By the builder's own page, uploaded files are exposed: job directories are randomly named, but anyone who knows or
    guesses a name can download them. You also accept its conditions, including that you are the maintainer or have
    permission to distribute the package.

The submit examples below use a mocked HTTP layer, the same one the test suite uses, so nothing was uploaded. The real
upload has not been exercised in this repository's tests; it is first exercised when you submit for real.

## Step 1: Preview

```text
/rforge:r:macbuilder
```

The command first builds the tarball once and shows what would be uploaded. From a terminal the same step is
`python3 -m lib.rcmd --kind macbuilder-preview --path <package>`. On a small demo package:

```json
{
  "package": "tinypkg",
  "version": "0.1.0",
  "maintainer": "Fixture Maintainer <fixture@example.invalid>",
  "members": [
    "tinypkg/DESCRIPTION",
    "tinypkg/NAMESPACE",
    "tinypkg/R",
    "tinypkg/R/f.R"
  ],
  "digest": "6dadaeb5a449e95f37c207bec2c7817bc397cfcc45ac0942fecc9c47fd56f845",
  "algo": "sha256"
}
```

`members` is the whole tarball. `digest` fingerprints that listing: the member paths and a hash of each file's
content, with the build-time `Packaged:` stamp in `DESCRIPTION` left out because it changes on every build.

## Step 2: Read the listing

`R CMD build` ships every file that `.Rbuildignore` does not exclude. Look for anything that should not be public:
`.env` or credentials, local data, scratch files. If you find one, stop, add it to `.Rbuildignore`, and preview again.

## Step 3: Say yes, or stop

The command states the exposure notice, then asks you, naming the package, version and maintainer, whether to upload
to the R-release (or `--devel`) builder. Anything but a clear yes means stop, and nothing was uploaded. There is no
`--yes` flag and no way to skip the question. The approval is bound to the flavor you previewed: a `release`
preview cannot upload to `devel`, so preview again for the other flavor. The submit step also refuses `--preview`.

## Step 4: Submit

After your yes, the command runs the submit step with the digest from the preview:

```text
python3 -m lib.rcmd --kind macbuilder --path <package> --mac-flavor release --approved-digest <digest>
```

With the HTTP layer mocked, the result is:

```json
{
  "submitted": true,
  "url": "https://mac.r-project.org/macbuilder/results/x/",
  "flavor": "release",
  "reason": null,
  "differing": []
}
```

The status is `dispatched`, and the URL is printed first. The check takes several minutes; open the URL to read the log.
The submit call rebuilds the tarball (so the stamp differs), and the upload goes ahead only because the recomputed digest
still matches.

## Step 5: If it refuses

Right before the upload the command recomputes the digest of the tarball it is about to send. If you edit, add, or
remove a file after the preview, it refuses and sends nothing. Here I appended a line to `R/f.R` and submitted with the
old digest (exit 1):

```json
{
  "submitted": false,
  "url": null,
  "flavor": null,
  "reason": "the package changed since the preview: manifest digest differs from the approved one",
  "differing": [
    "tinypkg/R/f.R"
  ]
}
```

Start over at Step 1. A change that only touches the `Packaged:` stamp does not trigger a refusal.

## What a result means

A pass on the builder is **weak evidence for older macOS**. The builder runs one macOS version, which may differ from
CRAN's failing flavors in OS version and CPU, so it cannot prove a fix for those. To see which OS and CPU CRAN's failing
flavors run, use [`/rforge:r:cran-status`](read-cran-check-results.md), and read the OS the builder's own log reports.

The command does not yet classify the log for you. A builder fault (for example an empty package library) still has to be
recognized by reading it.

## Next steps

- [Read CRAN's check results](read-cran-check-results.md): which flavors are red and on which OS and CPU.
- [CRAN submission guide](../guides/cran-submission.md): where the builders fit in the submission stretch.
- [Win-builder and tarball check](cran-winbuilder-tarball-check.md): the Windows counterpart.

---
name: rforge:r:macbuilder
description: Submit the package to CRAN's macOS builder after a preview and an explicit confirmation; always shows the result URL
argument-hint: "[package] [--release | --devel]"
arguments:
  - name: package
    description: Package directory path (defaults to current directory; must be a directory, not a .tar.gz)
    required: false
    type: string
  - name: release
    description: Submit to the R-release macOS builder (the default). Mutually exclusive with --devel.
    required: false
    type: boolean
    default: true
  - name: devel
    description: Submit to the R-devel macOS builder instead of R-release. Mutually exclusive with --release.
    required: false
    type: boolean
    default: false
---

# macOS Builder Submission

Submit the package to [CRAN's macOS builder](https://mac.r-project.org/macbuilder/submit.html) for a
remote macOS check. This **uploads the package source to a public service**, so it runs in three
steps: a read-only preview, an explicit yes from you, then the upload. Nothing is uploaded before the
yes, and the yes only covers the exact tarball you were shown.

It is an **async dispatch**: the check runs remotely and takes several minutes. This command prints the
result URL and does not poll or fetch the result.

The R side uses `devtools`, `httr2` and `jsonlite`. The manual is built with the package, so a working
LaTeX installation is required.

## Usage

```
/rforge:r:macbuilder [package] [--release | --devel]
```

- `package`: package directory (default: current directory).
- `--release`: R-release builder (the default).
- `--devel`: R-devel builder.
- The two flavor flags are mutually exclusive. If both are given, stop with a usage error and run nothing.
- There is no bypass flag and no way to skip the confirmation.

## Process

1. **Preview** (read-only except one temporary tarball):
   ```bash
   python3 -m lib.rcmd --kind macbuilder-preview --path "<path>" --mac-flavor <release|devel>
   ```
   Run the preview with the same `--mac-flavor` the submit will use (the default is `release`). The
   digest is bound to the flavor: a digest from one flavor cannot upload to the other, and the other
   flavor needs a fresh preview.
   Parse the JSON envelope; `macbuilder_preview` holds `package`, `version`, `maintainer`, `members`,
   `digest`, `algo` and `flavor`. If the command exits non-zero, prints anything that is not that envelope (a
   usage error, an R crash, a missing `Rscript`), or the status is not `ok`, quote the error and stop:
   never invent a digest and never go on to the submit. A missing engine is a `warn`
   with `engine_missing` naming `devtools`, `httr2` or `jsonlite`; show the install hint:
   ```r
   install.packages(c("devtools", "httr2", "jsonlite"))
   ```

2. **Show the preview.** Print the package, version, maintainer, flavor, the full member listing of the
   tarball, and the digest. Point out anything in the listing that should not be public (for example a
   `.env` file, credentials, local data), because `R CMD build` ships every file that `.Rbuildignore`
   does not exclude.

3. **State the notice**, in these words or close to them:
   - The macOS builder exposes uploaded files: job directories are randomly named, but anyone who
     knows or guesses the name can download them.
   - The package SOURCE is uploaded, exactly the members listed above.
   - Submitting means you accept the builder's conditions, including that you are the maintainer or
     have permission to distribute the package.
   - The manual is built too, so LaTeX must be installed on this machine.

4. **Ask for an explicit yes**, naming the package, version and maintainer, for example:
   "Upload medfit 0.22.2, maintained by A. Name, to the R-release macOS builder? (yes/no)".
   Anything other than a clear yes means stop; nothing was uploaded. Do not infer consent from the
   original request, and do not ask again with a weaker prompt.

5. **Submit**, only after the yes, with `--approved-digest` set to the digest from step 1:
   ```bash
   python3 -m lib.rcmd --kind macbuilder --path "<path>" --mac-flavor <release|devel> --approved-digest "<digest>"
   ```
   The digest is re-checked against the tarball and the flavor at the moment of upload, so any change to
   the package since the preview, or a flavor other than the one previewed, makes the submit refuse.
   Never pass `--preview` to the submit kind: it uploads, has no preview mode, and refuses the flag with
   nothing sent. The preview is the separate `macbuilder-preview` kind.

6. **Report.** Print the result URL first, then the fixed reminder (see Output Format).

## Refusals and errors

The submit envelope has `macbuilder = {submitted, url, flavor, reason, differing}`. Status is
`dispatched` only when the upload happened and a `https://mac.r-project.org/` URL came back.

- **Digest mismatch** (`submitted: false`, `differing` lists members): say "The package changed since
  the preview; nothing was uploaded; re-run the preview." Name the differing members, then start over
  at step 1. Never retry the submit on your own and never reuse the old digest.
- **Wrong flavor** (`submitted: false`, `reason` names the flavor): the digest was approved for the
  other builder. Say so, run a fresh preview for the flavor you will submit to, and ask again.
- **Any other `submitted: false`**: nothing was uploaded; quote `reason`.
- **Timeout, non-JSON output or a URL on another host**: status is `error`. Quote `reason`, do not call
  it dispatched, and do not retry without a fresh preview and a fresh yes.

## Output Format

````markdown
## macOS Builder: {package} v{version} ({flavor})
### Status: 🚀 dispatched
- Result URL: {macbuilder.url}
- The check takes several minutes; open the URL to read the log.

A pass on the builder is weak evidence for older macOS. To see which OS and CPU CRAN's failing
flavors use, run `/rforge:r:cran-status`; read the OS the builder's own log reports.
````

Do not state which OS the builder runs. The reminder above is fixed text; it makes no claim about the
builder's OS.

## Boundaries

- Network and upload, not reversible. Recommend-only for the orchestrator: never auto-run it.
- Never upload without the preview, the listing, the digest and an explicit yes in this conversation.
- Never write to the package repository.
- Never pass `quiet = TRUE` to a devtools mac check; the URL must always be visible.

## Related Commands

- `/rforge:r:cran-status` — which CRAN flavors are red, and on which OS and CPU
- `/rforge:r:winbuilder` — the Windows counterpart
- `/rforge:r:rhub` — multi-platform checks via R-hub v2
- `/rforge:r:cran-prep` — full CRAN submission gate

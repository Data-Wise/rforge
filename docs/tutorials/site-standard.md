# 🎨 Check a package site with docs:check --standard

⏱️ 8 minutes • 🟡 Intermediate • ✓ 5 steps
{ .adhd-meta }

!!! tip "TL;DR (30 seconds)"
    - **What:** `/rforge:docs:check --standard` checks that a package's pkgdown site follows the shared Yazd standard: the bundled stylesheet, no stock Bootswatch theme, the build-ignore entries, brand marks, favicons, emoji and badges.
    - **Why:** the check is offline and read-only, so it is safe to run before every site deploy.
    - **How:** opt in with `site.profile: mediationverse`, run with `--fail-on error`, fix each finding.
    - **Read:** an `error` finding means the site departs from the standard. `INCOMPLETE` means the check could not run, which is not a pass.

!!! note "You need"
    One R package with a pkgdown site, PyYAML for the plugin's Python, and a `.rforge.yaml` you can edit.
    No network and no R are needed.

The stage reads files in the package and reports against bundle `yazd-standard v1`. It never writes to the package.
The full rule list is in the [site standard guide](../guides/site-standard.md).

## Step 1: Opt in

Add the profile to the package's `.rforge.yaml`:

```yaml
site:
  profile: mediationverse
```

Only the `mediationverse` profile exists. `--standard` audits one package; combining it with `--eco` is rejected.

## Step 2: Run the check

```text
/rforge:docs:check --standard
```

From a terminal the same run is `python3 -m lib.docaudit --path <package> --standard`. On a demo package whose
`_pkgdown.yml` sets `template.bootswatch` and that has no `pkgdown/` folder:

```text
scope: package tinypkg at /tmp/tinypkg
standard: complete {"checked": 6, "findings": 7}
error standard-stylesheet  pkgdown/extra.scss:1  missing: copy the bundled reference stylesheet to pkgdown/extra.scss
error standard-template    _pkgdown.yml:1  template.bootswatch: a Bootswatch theme (litera sets paragraphs in Georgia over base_font) is not allowed by the standard
warn  standard-buildignore .Rbuildignore:1  no entry ignores _pkgdown.yml; add one so the site sources stay out of the tarball
warn  standard-buildignore .Rbuildignore:1  no entry ignores pkgdown/; add one so the site sources stay out of the tarball
warn  standard-badge       README.md:1  lifecycle: Declare the lifecycle or qualified component stages
warn  standard-badge       README.md:1  unknown: Verify repository identity manually
checked 0 of 1 exported functions (1 no-usage not checked)
```

The header counts 7 findings but 6 lines show: the seventh is an `info` finding, hidden unless you add
`--detailed`.

`standard: complete` means every standard check ran. Read the first line, the scope, before the findings.

## Step 3: Read the severities

| Severity | Meaning | Examples |
|---|---|---|
| `error` | The site departs from the standard. Fix it. | `standard-stylesheet`, `standard-template` (banned key), `standard-mark`, `standard-favicon` |
| `warn` | Likely a gap; the owner decides. | `standard-buildignore`, `standard-emoji`, `standard-badge` |
| `info` | Not evaluable offline; shown only with `--detailed`. | `cran` and `rhub` badge rules |

The run exits 0 whatever it finds, unless you gate it. Add `--fail-on error` and any `error` finding exits 1:

```text
/rforge:docs:check --standard --fail-on error
```

## Step 4: Fix and re-run

1. Copy the bundled stylesheet, `lib/sitestd_assets/extra.scss` in the plugin, to `pkgdown/extra.scss`.
2. Put your own rules between the `package-local` markers. Do not edit the core block by hand.
3. Delete the banned template keys: `template.bootswatch`, `template.theme`, `template.package`, `template.bslib.preset`, `template.bslib.bootswatch`.
4. Add `_pkgdown.yml` and `pkgdown/` to `.Rbuildignore`.
5. Re-run the check from Step 2 until no `error` remains.

## Step 5: Tell INCOMPLETE from an error

An `error` is a finding about the site. INCOMPLETE is a statement about the check: it could not look, so it says
nothing about the site. Remove the `.rforge.yaml` from the demo package and run again:

```text
docaudit: standard incomplete: no site.profile in .rforge.yaml; nothing was audited
scope: package tinypkg at /tmp/tinypkg
standard: incomplete {"checked": 0}
no site.profile in .rforge.yaml; nothing was audited
checked 0 of 1 exported functions (1 no-usage not checked)
INCOMPLETE: part of the package could not be audited (see above); do not read this as clean
```

There are no findings, yet the report is not clean. With `--fail-on error` this run exits 2, not 0. Example causes the stage
names: no `site.profile`, an unsupported profile, a duplicate or malformed `site` key, PyYAML missing, a file it could
not read, or no pkgdown configuration. Fix the cause and run again.

!!! warning "Not covered yet"
    Logo width and a maintainer-link denylist are listed under `not_enforced` in the JSON stage and are not checked.
    A clean run proves the checked rules only.

## Next steps

- [Site standard guide](../guides/site-standard.md): every check, severity and fix.
- [Fix a docs:check finding](fix-a-docs-check-finding.md): the content-audit side of the same command.
- [Command Guide: docs audit](../guides/docs-audit.md): all flags, including `--site` and `--release-docs`.

!!! success adhd-next "Next step"
    Run `/rforge:docs:check --standard --fail-on error` in one package, then fix the first `error`.

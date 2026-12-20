# Check a package site against the Yazd standard

5 minutes · One package · Offline

!!! tip "TL;DR (30 seconds)"
    - **What:** `/rforge:docs:check --standard` checks that a pkgdown site uses the shared Yazd identity: the bundled stylesheet core, no stock Bootswatch theme, and the build-ignore entries.
    - **Run:** `/rforge:docs:check --standard --fail-on error` in a package whose `.rforge.yaml` sets `site.profile: mediationverse`.
    - **Read:** `error` = the site departs from the standard; `INCOMPLETE` = the check could not run, which is not a pass.

## Opt in

Add the profile to the package's `.rforge.yaml`:

```yaml
site:
  profile: mediationverse
```

Without it, with a duplicate or malformed `site` key, or without PyYAML, the stage reports
`incomplete` and the run says so. Only the `mediationverse` profile exists. `--standard`
audits one package; combining it with `--eco` is rejected.

## What it checks (`yazd-standard v1`)

| Check | Severity | Fires when |
|---|---|---|
| `standard-stylesheet` | error | `pkgdown/extra.scss` is missing, lacks the four markers (each once, in order), differs from the bundled core (compared by hash, line endings normalized), or has rules outside the core and `package-local` blocks. |
| `standard-template` | error | `template.bootswatch`, `theme`, `package`, `bslib.preset` or `bslib.bootswatch` is set in any pkgdown config file. |
| `standard-template` | warn | An unknown `template` key, or a light/dark switch (`light-switch`, `lightswitch`). The reference site ships both, so the owner decides. |
| `standard-buildignore` | warn | `.Rbuildignore` lacks `_pkgdown.yml` or `pkgdown/`. |

Every finding names the bundle version. Put package-specific rules between the
`package-local` markers; the core block is not edited by hand.

## Fix a finding

1. Copy the bundled stylesheet: `lib/sitestd_assets/extra.scss` in the plugin.
2. Keep your own rules inside the `package-local` block.
3. Delete the banned template keys.
4. Re-run the check.

## Not covered yet

Logo width, image formats and the web manifest are planned for the next release. Badge
conformance is the job of [`/rforge:badges`](badges.md).

**Next step** — [Read the docs audit guide](docs-audit.md).

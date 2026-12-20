# Check a package site against the Yazd standard

5 minutes · One package · Offline

!!! tip "TL;DR (30 seconds)"
    - **What:** `/rforge:docs:check --standard` checks that a pkgdown site uses the shared Yazd identity: the bundled stylesheet core, no stock Bootswatch theme, the build-ignore entries, the SVG marks, the favicons and web manifest, no emoji in prose (warn), and the offline badge audit.
    - **Run:** `/rforge:docs:check --standard --fail-on error` in a package whose `.rforge.yaml` sets `site.profile: mediationverse`.
    - **Read:** `error` = the site departs from the standard; `INCOMPLETE` = the check could not run, which is not a pass.

## Opt in

Add the profile to the package's `.rforge.yaml`:

```yaml
site:
  profile: mediationverse
```

Without it, with a duplicate key, invalid YAML in `.rforge.yaml`, or without PyYAML, the stage reports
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

| `standard-mark` | error | A `pkgdown/brand/*.svg` has a DTD or entity, is over 5 MB, is not parseable SVG, or its `viewBox` is not `-30 0 460 460`. |
| `standard-favicon` | error | A `pkgdown/favicon/*.png` is truncated or not square; `site.webmanifest` is invalid JSON, names a missing icon, or declares a wrong size. |
| `standard-emoji` | warn | Emoji in the prose of `README`, `NEWS.md` or `pkgdown/index.md`; code spans and fences are ignored. |
| `standard-badge` | warn / info | The offline `/rforge:badges` findings. `cran` and `rhub` need the manifest or the network, so they show as `info`, "not evaluable offline". |

## Fix a finding

1. Copy the bundled stylesheet: `lib/sitestd_assets/extra.scss` in the plugin.
2. Keep your own rules inside the `package-local` block.
3. Delete the banned template keys.
4. Re-run the check.

## Not covered yet

Logo width (no file or key is named) and a maintainer-link denylist (no profile key) are
listed under `not_enforced` in the JSON stage and not checked. The stage also lists the
files it scanned for emoji. Badge conformance itself is the job of [`/rforge:badges`](badges.md).

!!! success adhd-next "Next step"
    Read the [docs audit guide](docs-audit.md), then run `/rforge:docs:check --standard` in a package with `site.profile` set.

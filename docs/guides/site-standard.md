# Check a package site against the Yazd standard

5 minutes · One package · Offline

!!! tip "TL;DR (30 seconds)"
    - **What:** `/rforge:docs:check --standard` checks that a pkgdown site uses the shared Yazd identity: the bundled stylesheet core, no stock Bootswatch theme, the light/dark switch and fonts, the build-ignore entries, the SVG marks, the logo, favicons and web manifest, no emoji in prose (warn), and the offline badge audit.
    - **Run:** `/rforge:docs:check --standard --fail-on error` in a package whose `.rforge.yaml` sets `site.profile: mediationverse`.
    - **Read:** `error` = the site departs from the standard; `INCOMPLETE` = the check could not run, which is not a pass.

## Opt in

Add the profile to the package's `.rforge.yaml`:

```yaml
site:
  profile: mediationverse
```

If `.rforge.yaml` already has a `site:` block, add `profile:` under it. A second `site:`
key is a duplicate key, and the stage reports `incomplete`.

Without it, with a duplicate key, invalid YAML in `.rforge.yaml`, or without PyYAML, the stage reports
`incomplete` and the run says so. Only the `mediationverse` profile exists. `--standard`
audits one package; combining it with `--eco` is rejected.

## What it checks (`yazd-standard v1`)

| Check | Severity | Fires when |
|---|---|---|
| `standard-stylesheet` | error | `pkgdown/extra.scss` is missing, lacks the four markers (each once, in order), differs from the bundled core (compared by hash, line endings normalized), has rules outside the core and `package-local` blocks, or declares a core `--yz-*` token, `--bs-body-font-family` or `--bs-font-monospace` again inside `package-local`. If such a name is followed by a colon only where the check cannot tell a comment or string from a declaration (a commented-out override, for example), the stage is `incomplete` instead. |
| `standard-template` | error | `template.bootswatch`, `theme`, `package`, `bslib.preset` or `bslib.bootswatch` is set in any pkgdown config file. |
| `standard-template` | warn | An unknown `template` key; no `template.bootstrap: 5` (or `bslib.version: 5`), or both keys set, which stops pkgdown; no `template.light-switch: true`; a navbar that drops or replaces the switch (`structure.right` without `lightswitch`, a `navbar.right` list, or any `components.lightswitch` entry) or a `structure` that is not a mapping; or `template.bslib` not loading Inter (`base_font`), Montserrat (`heading_font`) and Fira Code (`code_font`) as `{google: ...}`. The switch and font rules read only the config pkgdown uses (the first one found). |
| `standard-buildignore` | warn | `.Rbuildignore` lacks `_pkgdown.yml` or `pkgdown/`. |
| `standard-mark` | error | A `pkgdown/brand/*.svg` has a DTD or entity, is over 5 MB, is not parseable SVG, or its `viewBox` is not `-30 0 460 460`. |
| `standard-mark` | warn | No SVG in `pkgdown/brand/`, or no package logo where pkgdown looks (`logo.svg`, `man/figures/logo.svg`, `logo.png`, `man/figures/logo.png`). Only the first of these that exists is judged: it must be a regular file inside the package. |
| `standard-favicon` | error | A `pkgdown/favicon/*.png` is truncated or not square; `site.webmanifest` is invalid JSON, names a missing icon, or declares a wrong size. |
| `standard-favicon` | warn | `pkgdown/favicon/` has no PNG icon (a regular file with a PNG header, subfolders included) or no `site.webmanifest`. |
| `standard-emoji` | warn | Emoji in the prose of `README`, `NEWS.md` or `pkgdown/index.md`; code spans and fences are ignored. |
| `standard-badge` | warn / info | The offline `/rforge:badges` findings. `cran` and `rhub` need the manifest or the network, so they show as `info`, "not evaluable offline". |

Every finding names the bundle version. Put package-specific rules between the
`package-local` markers; the core block is not edited by hand.

## Fix a finding

1. Move your own rules aside, then copy the bundled stylesheet to `pkgdown/extra.scss`.
   The finding prints its full path (`lib/sitestd_assets/extra.scss` in the plugin).
2. Put your own rules back inside the `package-local` block.
3. Delete the banned template keys, and set the switch and the fonts in `_pkgdown.yml`:

    ```yaml
    template:
      bootstrap: 5
      light-switch: true
      bslib:
        base_font: {google: Inter}
        heading_font: {google: Montserrat}
        code_font: {google: Fira Code}
    ```

4. Add the artwork a finding names. rforge does not ship the package marks;
   `pkgdown::build_favicons()` creates the favicon set from the package logo.
5. Re-run the check.

## Not covered yet

Logo width (no file or key is named), a maintainer-link denylist (no profile key),
`font-family` or other CSS overrides inside `package-local` (only the core tokens are
checked) and property names built with SCSS interpolation (`#{"--yz-link"}: red`) are
listed under `not_enforced` in the JSON stage and not checked. The stage also lists the
files it scanned for emoji. Badge conformance itself is the job of [`/rforge:badges`](badges.md).

!!! success adhd-next "Next step"
    Read the [docs audit guide](docs-audit.md), then run `/rforge:docs:check --standard` in a package with `site.profile` set.

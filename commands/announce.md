---
name: rforge:announce
description: Draft LinkedIn, Bluesky and Mastodon posts for an R package release and check them against the release tag (never posts)
argument-hint: "<package-repo> --tag vX.Y.Z [--prev-tag vA.B.C] [--run] [--network]"
arguments:
  - name: package
    description: Path to the R package git repo (read-only; read via git show at the tag)
    required: true
    type: string
  - name: tag
    description: Release tag the posts announce (for example v0.21.3)
    required: true
    type: string
  - name: prev-tag
    description: Tag to compare "New since" items against (default - the version in the "New since" header; MANUAL when neither is given)
    required: false
    type: string
  - name: pkg-dir
    description: Exported tree of --tag to load for --run (default - git archive of the tag into a temp dir)
    required: false
    type: string
  - name: run
    description: Execute code blocks with pkgload::load_all to verify printed numbers (needs R)
    required: false
    type: boolean
    default: false
  - name: network
    description: Also check CRAN / r-universe versions, URLs and the tag on origin
    required: false
    type: boolean
    default: false
---

# /rforge:announce - Release Announcement Drafts with an Accuracy Gate

Drafts three posts for an R package release and checks every factual claim in
them against the package's git tag. **It never posts, schedules, or calls any
social-media API, and it never writes to the package repo.** The drafts are a
local file; you post them yourself.

## Usage

```bash
/rforge:announce <package-repo> --tag vX.Y.Z [--prev-tag vA.B.C] [--run] [--network]
```

## Steps

1. **Read the release** from the tag only (`git show <tag>:<path>`): the NEWS.md
   section for the version, the README example chunk, `inst/CITATION`, NAMESPACE.
2. **Draft** `announce/<pkg>-<version>-posts.md` in the current working dir (not
   the package repo) with sections `## LinkedIn (body)`, `## LinkedIn (first comment)`,
   `## Bluesky`, `## Mastodon`. Structure: the problem the package solves, one code
   example with its real output, at most 3 "New since vA.B.C" items, one limitation,
   the install line naming the tag, the citation, hashtags. No emoji, no em dashes,
   no hype words. Links go in the LinkedIn first comment.
3. **Check** the drafts:

   ```bash
   python3 -m lib.announce check announce/<pkg>-<version>-posts.md \
     --repo <package-repo> --tag vX.Y.Z [--prev-tag vA.B.C] [--run] [--network]
   ```

4. **Loop** until 0 FAIL: fix each FAIL in the draft and re-run. Never edit the
   package to make a claim true.
5. **Report** the final table and list every MANUAL item (claims with numbers
   outside code blocks, unrun code, unknown sections) for the author to confirm.
   Stop there.

## Checks

| id | Source of truth |
|---|---|
| version | the tag |
| exports | NAMESPACE at the tag |
| new-since | NAMESPACE at `--prev-tag` |
| numbers | code run with `--run` (MANUAL otherwise) |
| citation | `inst/CITATION` at the tag |
| install | the tag and package name |
| length | Bluesky 300, Mastodon 500, LinkedIn 3000 |
| style | emoji, em dash, hype words |
| network | CRAN, r-universe, URLs (only with `--network`) |

Exit 0 when no FAIL, 1 on any FAIL, 2 on usage error (including an unknown tag).

## Safety

- Without `--run` and `--network` the check is read-only and safe to auto-run.
- `--run` executes package code; `--network` reaches CRAN, r-universe and GitHub.
  The orchestrator recommends these, never runs them on its own.

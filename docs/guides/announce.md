# 📣 Release announcements (announce)

⏱️ 8 minutes • 🟡 Intermediate • ✓ 1 command

!!! tip "TL;DR (30 seconds)"
    - **What:** `/rforge:announce` drafts LinkedIn, Bluesky and Mastodon posts for a release and checks every claim against the release tag.
    - **Why:** a post that names a function you did not export, or a stale install line, is worse than no post.
    - **How:** draft, run the checker, fix each FAIL in the draft, repeat until there are none.
    - **Next:** confirm the MANUAL items yourself, then post by hand. The command never posts.

**Safety first:** the command never posts, schedules, or calls any social-media API, and it never writes to the package
repo. The drafts are a local file that you post yourself.

## What it does

1. **Reads the release** from the tag only (`git show <tag>:<path>`): the `NEWS.md` section for the version, the README
   example chunk, `inst/CITATION`, and `NAMESPACE`.
2. **Drafts** `announce/<pkg>-<version>-posts.md` in the current directory (not in the package repo), with a LinkedIn body, a
   LinkedIn first comment, a Bluesky post and a Mastodon post.
3. **Checks** the drafts with `python3 -m lib.announce check`.
4. **Loops** until there is no FAIL. Fix the draft, never the package, to make a claim true.
5. **Reports** the final table and every MANUAL item for you to confirm.

```text
/rforge:announce <package-repo> --tag vX.Y.Z [--prev-tag vA.B.C] [--run] [--network]
```

## What it checks

| Check | Source of truth |
|---|---|
| `version` | the tag |
| `exports` | `NAMESPACE` at the tag |
| `new-since` | `NAMESPACE` at `--prev-tag` |
| `numbers` | code run with `--run` (MANUAL otherwise) |
| `citation` | `inst/CITATION` at the tag |
| `install` | the tag and the package name |
| `length` | Bluesky 300, Mastodon 500, LinkedIn 3000 characters |
| `style` | emoji, em dashes, hype words |
| `network` | CRAN, r-universe and URLs (only with `--network`) |

## A failing draft, then a passing one

These runs use a small scratch repo (`toypkg`, tagged `v0.1.0` and `v0.2.0`) with a draft that has two planted mistakes:
it advertises `gamma()`, which is not exported, and its install line names the old tag.

```text
$ python3 -m lib.announce check bad.md --repo toypkg --tag v0.2.0 --prev-tag v0.1.0
PASS   version    0.1.0 known
PASS   version    0.2.0 known
PASS   exports    alpha() exported at v0.2.0
PASS   exports    beta() exported at v0.2.0
FAIL   exports    gamma() not exported at v0.2.0
PASS   new-since  ['beta'] absent at v0.1.0
PASS   new-since  ['gamma'] absent at v0.1.0
PASS   citation   author 'Lovelace' in CITATION
PASS   citation   year '2026' matches CITATION
PASS   citation   title 'toypkg: A Toy Package for Testing'
FAIL   install    install tag v0.1.0 is not the release tag v0.2.0
PASS   length     LinkedIn (body): 222/3000
PASS   length     Bluesky (300 characters or fewer): 25/300
PASS   length     Mastodon (500 characters or fewer): 41/500

12 pass, 2 fail, 0 manual (code not run; --run to execute)
```

The exit status is 1. After removing the `gamma()` line and changing the install tag to `v0.2.0`, the same command
reports `12 pass, 0 fail, 0 manual` and exits 0.

The exit status is 0 with no FAIL, 1 on any FAIL, and 2 on a usage error, including an unknown tag.

## MANUAL items

A check that cannot be settled by the tag alone is marked MANUAL, not passed. That includes a number in the prose outside a
code block when code was not run, and a section the checker does not recognize. Without `--run`, example code is not
executed, so the report ends `code not run; --run to execute`. Read each MANUAL line and confirm it before you post.

## `--run` and `--network`

Without them the check is read-only and safe to auto-run. `--run` executes package code, and `--network` reaches CRAN,
r-universe and GitHub. Because of that, the [orchestrator](../orchestrator.md) recommends these flags and never runs them on
its own.

## Drafting rules and what the checker enforces

The command drafts to these rules: no emoji, no em dashes, no hype words, links only in the LinkedIn first comment, at
most three "New since" items, and one stated limitation. The checker enforces the first three through its `style` check;
the rest are drafting conventions that nothing verifies, so read for them yourself.

## Where it fits

- Run it after you have tagged the release; it reads the tag, so an unknown tag is a usage error.
- It does not replace reading the post: the checker verifies facts, not whether the post is good.
- To check that the release's own documentation agrees with the version, use
  [`/rforge:docs:check --release-docs`](docs-audit.md).

## Next steps

- [Commands reference: announce](../commands.md): the flag list.
- [announce reference](../reference/announce.md): the module and its envelope.
- [CRAN submission guide](cran-submission.md): the release steps that come before the announcement.

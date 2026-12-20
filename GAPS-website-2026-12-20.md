# Website gap analysis, 2026-12-20

Scope: rforge docs site (mkdocs-material), v2.33.0, 50 commands. Sources: `check_docs_adhd.py`, `_check_commands_doc.py` (50 commands, 116 flags, clean), `mkdocs build --strict` (clean), two read-only agent audits (content, UX), spot-verified by hand (G1, G2, G3, G6, G13).

Clean: no heading skips, no images without alt, no untagged code in built HTML, AA contrast in light and dark, no dead internal links, no nav orphans, live 404 works, every flag documented.

| id | sev | where | gap | fix |
|---|---|---|---|---|
| G1 | important | docs/index.md:160-164 | "What's new in {{ rforge.version }}" shows 2.32 text; no 2.32.0 fold | 2.33 text, move 2.32 into a fold |
| G2 | important | mkdocs.yml:2 | site_description says 45 commands (now 50) | 50 |
| G3 | important | docs/tutorials/cran-release-prep.md:88-89, 127-134 | `warn` row says incomplete revdep (now `blocked`); "three" Tier 4 stages, omits cran-tests, site-leaks, submission-holds, --tag, --check | align with guides/cran-submission.md |
| G4 | important | docs/tutorials/cran-submission-with-rforge.md:36-80 | 13-row stage table lacks 3 stages; stale `revdep: skipped` transcript | add rows, re-check transcript |
| G5 | important | docs/REFCARD.md:101-103 | cran-prep stage box omits cran-tests, site-leaks, revdep, submission-holds (ASCII width) | update |
| G6 | important | docs/REFCARD.md:190-206 | lib-module table stops at scaffold (8 modules missing) | add rows |
| G7 | important | docs/commands.md:552, guides/docs-audit.md:86 | `--standard` text omits marks, favicons, emoji, badges | add the four checks |
| G8 | important | docs/guides/site-standard.md:6 | TL;DR omits the 1b checks | extend |
| G9 | important | docs/index.md:67,116 | two mermaid diagrams without text alternative (18 pages carry mermaid) | one-line prose summary each |
| G10 | important | 7 pages (index, workflows/index, tutorials/README, guides/badges, guides/site-standard, commands, glossary) | no next-step block | add `.adhd-next` |
| G11 | minor | docs/command-cards.md ~100 | no `/rforge:badges` card | add |
| G12 | minor | quickstart, cookbook, troubleshooting | no badges/announce/harness recipes; no cran-status or `--standard` INCOMPLETE symptom/fix | add |
| G13 | minor | docs/hooks-and-skills.md:182 | `/rforge:check` does not exist; "once Phase 4 lands" | reword |
| G14 | minor | cran tutorials :278, :151 | rhub step lacks `--preset numerics`, `clang23` | add note |
| G15 | minor | cran-submission tutorial | no links to cran-status, macbuilder tutorials, `--submission-holds` | next steps |
| G16 | minor | docs/lib-modules.md:354 | internal modules list lacks `_sitestd`, `_sitemarks`, `_docsite`, `_docrelease`, `_docexamples` | add |
| G17 | minor | commands.md, glossary, changelog, 404 | no time line | add |
| G18 | minor | 8 pages | paragraphs over 5 sentences (start docs-audit, badges) | split |
| G19 | minor | docs/404.md | title is the site name only | `title: Page not found` |
| G20 | minor | mkdocs.yml theme | no favicon or logo | decide (Q2) |
| G21 | minor | 36 fences in 8 files | untagged code fences in source | tag `text` |
| G22 | minor | mkdocs.yml:68-71 | social card 4.32:1 (AA-large only) | #00796b |
| G23 | minor | mkdocs.yml nav | mixed emoji and plain labels; Codex/Evidence guides under Start Here | decide (Q3) |
| G24 | minor | missing pages | no tutorial for announce, badges, harness, `--standard` | optional, defer (Q1) |
| G25 | minor | agents/orchestrator.md | no BADGES/ANNOUNCE rows (unverified) | verify, then decide |

Not audited: mobile rendering in a browser, duplicate topics, rendered-readability (#122).
Open issues touching the site: #120 (ADHD kit, overlaps shipped redesign; recommend close), #122 (defer), #123 (defer), #112 (defer).

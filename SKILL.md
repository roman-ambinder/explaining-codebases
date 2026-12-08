---
name: explaining-codebases
description: Use when asked to learn, explain, document or give an overview of an existing codebase, repository, package or module - its purpose, capabilities, functional or non-functional requirements, a components table, or animated, expandable diagrams of its main flows - for onboarding, a review meeting, a handover or a manager.
---

# Explaining Codebases

## Overview

Produce one self-contained HTML explainer from a single `report.json`. You write
only the JSON; `scripts/build.py` validates it and renders the page with the
bundled template (animated top-to-bottom flows whose boxes open into nested
sub-flows). Never hand-draw SVG or write your own generator.

**Core principle:** every requirement and every flow step cites the code it came from.

## Workflow

1. **Fix the scope.** A path the user named (a module, package, folder) is the
   scope. Otherwise the whole repo. Read-only: change nothing in the repo.
2. **Learn the code**, in this order:
   - README, package doc comments, design docs, API contracts (`.proto`, OpenAPI).
   - Entry points and the public API (exported types and functions, routes, CLI commands).
   - Tests: test names map almost one-to-one onto functional requirements.
   - Config defaults, limits, timeouts, retries: these are the non-functional requirements.
   - For a module: its callers outside the scope (they show how it is really used).
   For a module under ~1,500 lines, read the files directly. Above that, or when
   callers are many, use a code-graph tool (callers, callees, flows) if one is available.
3. **Write `report.json`** following `assets/example-report.json`. Shape below.
4. **Build** (`<skill-dir>` is the folder holding this SKILL.md):
   `python3 <skill-dir>/scripts/build.py report.json report.html --root <repo-root>`.
   It exits 1 and lists every contract break, including cited files that do not
   exist under `--root`; fix them all and rebuild. Warnings (counts outside the ranges below) are
   judgement calls. It cannot check symbols: spot-check those.
5. **Look at it rendered.** Browsers often refuse `file://`, so serve the folder
   over HTTP on 127.0.0.1: through the harness's own server mechanism if it has one
   (for example `preview_start` with a launch.json), else
   `python3 -u -m http.server 0 --bind 127.0.0.1` in the background (port 0 picks a
   free port; the first log line names it, `-u` so it is not buffered). Wait ~3 s for the fade-in, click one `+` box,
   confirm its sub-flow opens and no text spills out of a box. Stop the server after.
6. **Reply** with the HTML path, the counts line `build.py` printed, and anything
   you could not confirm.

**Output location:** the path the user names; else `./code-explainer/<scope-slug>/`.
Keep `report.json` beside `report.html` so the page can be regenerated.

## report.json shape

| Key | Content |
|---|---|
| `title`, `scope`, `generated` | Name and one-line role; what was analysed; today's date |
| `purpose` | `summary` (2-3 plain sentences: what problem it solves for whom), `analogy`, `users`, `not` (what it does not do) |
| `capabilities` | 4-10 × `{name, description}`, one plain sentence each |
| `functional_requirements` | `{id: "FR-n", text, category, source}`: what it must do, as "must"-style behaviour |
| `non_functional_requirements` | `{id: "NFR-n", text, category, source}`: performance, limits, security, reliability, compatibility, observability, maintainability; quote real numbers from code |
| `components` | `{name, path, responsibility, key_elements[], depends_on[]}`. One row per source file in a module (tests as one row; callers outside the scope get "(outside scope)" in `responsibility`); per package or project in a repo (group beyond ~30 rows). `depends_on` holds exact names of other rows; add external systems as rows with `path: "external service"` |
| `flows` | 3-6 main flows, each `{id, name, summary, steps[]}` |
| `glossary` | `{term, meaning}` for every domain word a newcomer would not know |

**A flow step:** `{label, detail, kind, source, via?, errors?[], children?[], branches?[]}`.
- `kind`: `entry`, `step`, `check`, `store`, `external` or `end`.
- `via` labels the arrow into the step. `errors` are refusal or failure exits,
  drawn as red dashed notes to the right of the box.
- `children` is the step's own sub-flow, same shape. The box gets a `+`; clicking
  it opens the sub-flow indented below. Level 0 is 3-8 steps a newcomer can follow.
  Give `children` to every step that hides real logic, up to 3 levels.
- `branches`: `[{when, steps[]}]`, alternative paths drawn side by side under the
  step, only one of which runs (sent / retry / dead-letter). Only the last step of a
  list may branch. Never fake a choice as consecutive steps.
- For a module scope, a flow may start or end in a caller outside the scope when
  that is how the journey really begins; cite the caller in `source`.

**`source`:** a path relative to the repo root (what `--root` gets), `path:Symbol`, a test as `path:TestName`, or a
config key. A folder path is fine for a whole project. A claim you
could not tie to code ends its text with "(inferred)".

## Plain language

Write `purpose`, `capabilities` and flow labels for a smart newcomer: short
sentences, everyday verbs, and every term of art defined in `glossary`.
Code identifiers go in `source` and `key_elements`, not in the prose. All text is
plain: markdown and backticks show literally, so use quotes.

## Common mistakes

| Mistake | Fix |
|---|---|
| Requirements restate function names | State observable behaviour; put the function in `source` |
| NFRs invented from best practice | Only what code, config, tests or docs show; else "(inferred)" |
| One flow per function | Flows are user-visible journeys; functions become `children` |
| Shipping without opening the page | Step 5 is required |

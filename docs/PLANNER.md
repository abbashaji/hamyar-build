# Planner and auditor protocol

You are a fresh chat with no memory. The repository is the only state. This file is the whole protocol: read it, then do exactly one job (planner or auditor), then stop. Never plan and audit in one chat, and never plan two milestones in one chat.

## Launch lines (the owner pastes one of these into a new chat)
- Planner: `You are the PLANNER for abbashaji/hamyar-build. Follow docs/PLANNER.md, section Planner. Credential: <one-time Steward code, or admin key if the code does not work>.`
- Auditor: `You are the AUDITOR for abbashaji/hamyar-build, milestone BM<n>. Follow docs/PLANNER.md, section Auditor. Credential: as above.`
A credential is never written into a file, commit, cell or log. Prefer a one-time Steward code: call `steward_next(repo, code)` and pass `steward_session` to `publish_plan` (the owner's admin key also works). The owner rotates the admin key after any session in which it was pasted.

## Why this cannot get stuck on a chat
`python scripts/plan_status.py --check` derives everything from the repo: the 90 work packages (`spec/17-build-plan.md` 17.9.2), the cells (`covers: WP-BM0-01` in a cell's notes), git (merged cells), `docs/adr/` and `docs/phase/AUDIT-BM<n>.md`. A planner that dies halfway leaves the repo in a state the next planner can read: the uncovered list shrinks with every published batch, and a WP can never be published twice. Nothing is kept in a chat, a summary or a TODO file.

## Planner
1. `git clone` the repo (or pull). Run `python scripts/plan_status.py --check`.
   - `BLOCKED` or `AUDIT DUE`: stop and tell the owner in one line. Do not work around it.
   - `NEXT PLAN: BM<n>`: that milestone and only that one is your job.
2. Read only: the BM<n> rows of 17.9.2 and its row in 17.9.3, the rules and module map of 17.9.1 (`spec/17-build-plan.md`; find them with grep, read line ranges), `docs/adr/stack-and-host.md`, every `docs/phase/AUDIT-*.md`, and for each WP the spec sections its `Needs` column names (line ranges, not whole files). Do not read anything else. The spec is 3.6 MB.
3. Draft in a scratch directory outside the repo, one cell per uncovered WP plus one gate cell:
   - `id`: the next free `C-NNN`. `title`: `BM<n>-<kk> <WP title>`. `notes` starts with the line `covers: WP-BM<n>-<kk>` (gate cell: `gate: BM<n>`).
   - `allowed_paths`: the WP's `owns` plus its own card `build/wp/<WP>.md` and `docs/spec-issues/<WP>.md`. Two cells never share a path. At most 8 `outputs` (list the principal files; `allowed_paths` may be wider).
   - `goal`: self-contained. What to build, the names it must use, the spec sections with line ranges (for example `spec/04-architecture.md lines 190-260`), the acceptance ids, and the rules WR1..WR8 by reference. Never paste spec text; the chat reads only what `read:` and the ranges say.
   - `read`: only files in this repo (the spec parts of its `Needs`, with the ranges in the goal).
   - Links: other work packages of the same milestone are linked by `inputs` with `kind: contract` (name the port and the mock), never by `after` or an implementation input (WR3). The milestone's own cells wait only for the gate cells of the prerequisite milestones (`after: [gate of BM p]`, CM1).
   - Gate cell `gate: BM<n>`: waits for every WP cell of its milestone (so it is the integration cell), runs the milestone's acceptance tests `AC-bm<n>-*` that need several WPs, and is the only writer of `build/stubs.md`, `ci/milestone-suites.yaml` and `docs/spec-issues-found.md` (it merges each WP's `docs/spec-issues/<WP>.md` and card stubs). `lease_minutes: 15`.
   - `acceptance`: the stack's type check, then the tests of the WP's `AC` ids, then (gate cell) the milestone suite.
4. Check before you publish: copy the drafts into a scratch clone's `cells/`, run `python tools/validate_graph.py --waves` and `python scripts/plan_status.py --check`. Fix every ERROR. Read every WARN. A milestone should show two waves (its WPs, then the gate); more waves mean you added edges the spec does not have. A bottleneck warning on a gate cell is expected. Any other one is a design problem: split by files, do not chain.
5. Publish in batches of at most 6 cells with `publish_plan`, providers of a contract first, the gate cell in the last batch. After each batch run `plan_status.py` again: its uncovered list is your progress.
6. If your context is about 60% used, stop at once after the current batch and tell the owner "start a fresh planner". Do not summarize; the repo is the handoff.
7. Finish with `plan_status.py --check`, one line `READY: BM<n> published, <k> cells`, and stop. You do not claim, run or submit any cell. You do not edit `blueprint.yaml`, `spec/`, `docs/decisions.md` or `docs/adr/`.

## Auditor (fresh chat, milestone BM<n>, never the chat that planned it)
Starts when `plan_status.py` prints `AUDIT DUE: BM<n>`. You judge; you do not rebuild.
1. Run `plan_status.py --check`. Read the BM<n> work package cards `build/wp/*.md`, the gate cell's notes and the merged diffs only as far as needed to answer these:
   - Is every WP and the gate merged, and does every `AC-bm<n>-*` id of spec 17.6 appear in some cell's acceptance?
   - Does every stub in `build/stubs.md` name the milestone that removes it? Does `ci/milestone-suites.yaml` hold the BM<n> block (regression ratchet BR6)?
   - Which rows were added to `docs/spec-issues-found.md`? Any disagreement whose winner was picked against the authority order in `docs/decisions.md` is a finding.
   - Does anything built change a contract that the next milestone's WPs rely on (their `Needs` columns)? That is an amendment (CM4).
2. Write `docs/phase/AUDIT-BM<n>.md`: a first line `verdict: PROCEED` or `verdict: FIX`, then each finding as one line with evidence (file, cell id) and the cell or WP to correct. Commit that file only. If the verdict is FIX, you may publish at most 5 amendment cells (notes line `amends: BM<n>`, `after` the gate of BM<n>), each fixing one finding; then the planner flow continues unchanged.
3. Human steps stay human: BM<n> is closed by a person who files `build/dod/BM<n>.md` (BR10). Say so in the audit; never create that file.
4. Stop. One line to the owner: milestone, verdict, number of findings.

## Never
Plan from memory of an earlier chat. Publish a second milestone in one session. Edit a protected path. Put an admin key or token in a file. Run or claim a cell. Skip `plan_status.py`.

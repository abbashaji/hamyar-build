# Architecture decisions

Fixed decisions every cell must follow. Agents cannot edit this file (protected); the owner changes it in a normal PR.

## What this repo is
Each cell BUILDS ONE WORK PACKAGE (WP) of the Hamyar product from the frozen specification in `spec/` (`spec/VERSION` names the commit of github.com/abbashaji/hamyar it was copied from). Cells never edit `spec/**`. The plan is the work packages of `spec/17-build-plan.md` section 17.9; `docs/PLANNER.md` says how the plan is turned into cells.

## Source of truth, in this order when parts disagree
1. `docs/owner-decisions.md` (and D-30 there)
2. `docs/source/Hamyar - Founding Document.md`
3. `spec/00-conventions.md` (S0), then the owning part of the spec for the topic
`docs/SPEC-STATUS.md` has the rules for build cells and the list of known issues: read the row for your area before you build it. Never pick silently between two disagreeing parts: build to the winner and record the disagreement in your own file `docs/spec-issues/<WP>.md` (date, parts, winner, rule used). The milestone gate cell merges these files into `docs/spec-issues-found.md`.

## Ground rules (binding on every cell, from the spec)
1. Do not invent provider terms, regional availability, pricing, limits, URL parameters or legal rules; they are configuration data recorded by a human reviewer ([V]).
2. Nothing automates a volunteer's account, reads their chat page, stores their provider credentials or session, or submits on their behalf. The human presses Send.
3. No parameter value is hardcoded: parameters come from the config store and are named in S0.10.6 or S16 (`BR7`). No provider, host or CDN is hardcoded (`BR8`).
4. A stub implements a port and has a contract test; it is replaced, never edited into the real thing, and is listed in your WP card with the milestone that removes it (`BR4`).
5. Every state change emits its event into the outbox in the same transaction (`BR5`). New behavior is complete, or behind a feature flag that defaults off, or not registered (`BR3`).
6. No production secret is ever received, written or logged (`WR6`). Tests use fixtures and fictitious services.
7. A cell writes only inside its `allowed_paths`, which are the `owns` of its WP (`WR2`). A name that is wrong or missing in S0 is not invented: write it in `docs/spec-issues/<WP>.md` and stop on that point (`WR5`).

## Mechanics
- A file over ~150 lines is written in several appends/commits.
- Stack and host: `docs/adr/stack-and-host.md` (human record PB-2). Until it exists no cell is published. Acceptance commands in every cell run the type check or compiler of that stack plus the tests named by the WP's `AC-bm<n>-nn` ids.
- Shared registers are written by the milestone gate cell, never by two parallel cells: `build/stubs.md`, `ci/milestone-suites.yaml`, `docs/spec-issues-found.md`. Each WP writes its own card `build/wp/<WP>.md` and its own `docs/spec-issues/<WP>.md`.
- `.github/blueprint-setup.sh` installs dependencies for acceptance jobs; the CI image has Node preinstalled. If PB-2 needs another runtime or a database service, the owner extends the workflow (protected) before the first cell that needs it.

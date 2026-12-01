# hamyar-build

## How this repo is built
The Hamyar product is built from the frozen specification in `spec/` (see `spec/VERSION`), one cell per work package of `spec/17-build-plan.md` 17.9.
- Where is the build? `python scripts/plan_status.py --check` (derived from the repo only).
- Planning and auditing are done by fresh chats, one milestone each, following `docs/PLANNER.md`. Nothing about the plan lives in a chat.
- Before the first cell: the human records `docs/adr/panel-reuse.md` (PB-1) and `docs/adr/stack-and-host.md` (PB-2) must exist.

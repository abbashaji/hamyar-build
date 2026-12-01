"""Tests for scripts/plan_status.py. Run: python -m unittest discover -s scripts -v"""
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(HERE.parent / "tools"))
import plan_status as ps  # noqa: E402

SPEC = """# 17. Build plan
### 17.9.2 Work packages by milestone
| WP | Title | Owns | Needs | After | Accept |
| --- | --- | --- | --- | --- | --- |
| `WP-BM0-01` | `skeleton` | `ci/**`, repository layout | 17.1 | none | `AC-bm0-17` |
| `WP-BM0-02` | `core-libs` | `platform/ids`, `platform/money` | S0.6 | none | `AC-bm0-04` |
| `WP-BM0-03` | `api` | `platform/http`, `api/` | S0.11 | `-02` | `AC-bm0-02` |
| `WP-BM1-01` | `ledger` | `ledger/core` | S6 | none | `AC-bm1-01` |
### 17.9.3 Waves
"""


def cell(cid, notes, paths=("platform/ids/x.ts",), after=()):
    after_s = "[" + ", ".join(after) + "]"
    return (f"id: {cid}\ntitle: t\ntype: normal\npriority: 5\nlease_minutes: 30\ngoal: |\n  g\ninputs: []\nafter: {after_s}\n"
            f"provides:\n  - x\nread: []\nallowed_paths:\n" + "".join(f"  - {p}\n" for p in paths) +
            f"outputs:\n  - {paths[0]}\nacceptance:\n  - cmd: \"true\"\nnotes: |\n  {notes}\n")


class Fixture(unittest.TestCase):
    def make(self, cells=None, adr=True, audits=None, merged=()):
        d = Path(tempfile.mkdtemp())
        (d / "spec").mkdir()
        (d / "spec" / "17-build-plan.md").write_text(SPEC, encoding="utf-8")
        (d / "cells").mkdir()
        for cid, notes, *rest in (cells or []):
            (d / "cells" / f"{cid}.yaml").write_text(cell(cid, notes, *rest), encoding="utf-8")
        if adr:
            (d / "docs" / "adr").mkdir(parents=True)
            (d / "docs" / "adr" / "panel-reuse.md").write_text("x")
            (d / "docs" / "adr" / "stack-and-host.md").write_text("x")
        for n, v in (audits or {}).items():
            (d / "docs" / "phase").mkdir(parents=True, exist_ok=True)
            (d / "docs" / "phase" / f"AUDIT-BM{n}.md").write_text(f"verdict: {v}\n")
        subprocess.run(["git", "init", "-q", str(d)], check=True)
        for cid in merged:
            subprocess.run(["git", "-C", str(d), "-c", "user.email=a@b", "-c", "user.name=a", "commit", "-q",
                            "--allow-empty", "-m", f"cell({cid}): done"], check=True)
        return d


class RealSpec(unittest.TestCase):
    def test_ninety_work_packages_nine_per_milestone(self):
        wps = ps.parse_wps(HERE.parent)
        self.assertEqual(len(wps), 90)
        for n in range(10):
            self.assertEqual(sum(1 for w in wps.values() if w["milestone"] == n), 9, n)
        self.assertEqual(wps["WP-BM0-03"]["after"], ["WP-BM0-02"])


class Status(Fixture):
    def test_blocked_without_the_human_records(self):
        st = ps.status(self.make(adr=False))
        self.assertEqual(len(st["blockers"]), 2)
        self.assertIsNone(st["next"])

    def test_first_run_plans_bm0(self):
        st = ps.status(self.make())
        self.assertEqual(st["next"], 0)
        self.assertEqual(st["milestones"][0]["uncovered"], ["WP-BM0-01", "WP-BM0-02", "WP-BM0-03"])

    def test_coverage_is_derived_from_cells_so_a_rerun_cannot_duplicate(self):
        d = self.make(cells=[("C-000", "covers: WP-BM0-01, WP-BM0-02")])
        st = ps.status(d)
        self.assertEqual(st["milestones"][0]["uncovered"], ["WP-BM0-03"])
        self.assertEqual(st["milestones"][0]["published"], 2)

    def test_duplicate_cover_is_an_error(self):
        d = self.make(cells=[("C-000", "covers: WP-BM0-01"), ("C-001", "covers: WP-BM0-01", ("ci/a.yml",))])
        errors, _ = ps.check(ps.status(d), d)
        self.assertTrue(any("covered by 2 cells" in e for e in errors), errors)

    def test_unknown_work_package_is_an_error(self):
        d = self.make(cells=[("C-000", "covers: WP-BM0-77")])
        errors, _ = ps.check(ps.status(d), d)
        self.assertTrue(any("WP-BM0-77" in e for e in errors), errors)

    def test_next_milestone_waits_for_the_audit_of_the_one_before_its_prerequisite(self):
        full0 = [("C-000", "covers: WP-BM0-01, WP-BM0-02, WP-BM0-03"), ("C-001", "gate: BM0", ("build/g0.md",), ["C-000"])]
        d = self.make(cells=full0)
        st = ps.status(d)
        self.assertEqual(st["next"], 1)  # BM0 published, BM1 may be planned with no audit yet
        full1 = full0 + [("C-002", "covers: WP-BM1-01", ("ledger/core/a.ts",)), ("C-003", "gate: BM1", ("build/g1.md",), ["C-002"])]
        st = ps.status(self.make(cells=full1))
        self.assertNotIn(2, st["plannable"])  # BM2 needs BM0 audited
        st = ps.status(self.make(cells=full1, audits={0: "PROCEED"}))
        self.assertIn(2, st["plannable"])

    def test_wiring_rules(self):
        good = [("C-000", "covers: WP-BM0-01, WP-BM0-02, WP-BM0-03"), ("C-001", "gate: BM0", ("build/g0.md",), ["C-000"]),
                ("C-002", "covers: WP-BM1-01", ("ledger/core/a.ts",), ["C-001"])]
        d = self.make(cells=good)
        errors, _ = ps.check(ps.status(d), d)
        self.assertEqual(errors, [])
        no_gate_edge = good[:2] + [("C-002", "covers: WP-BM1-01", ("ledger/core/a.ts",))]
        d = self.make(cells=no_gate_edge)
        errors, _ = ps.check(ps.status(d), d)
        self.assertTrue(any("does not wait for the gate cell of BM0" in e for e in errors), errors)
        weak_gate = [("C-000", "covers: WP-BM0-01, WP-BM0-02, WP-BM0-03"), ("C-001", "gate: BM0", ("build/g0.md",))]
        d = self.make(cells=weak_gate)
        errors, _ = ps.check(ps.status(d), d)
        self.assertTrue(any("integration cell" in e for e in errors), errors)

    def test_work_packages_of_one_milestone_must_not_wait_for_each_other(self):
        cells = [("C-000", "covers: WP-BM0-01", ("ci/a.yml",)), ("C-001", "covers: WP-BM0-02", ("platform/ids/a.ts",), ["C-000"])]
        d = self.make(cells=cells)
        _, warnings = ps.check(ps.status(d), d)
        self.assertTrue(any("WR3" in w for w in warnings), warnings)

    def test_audit_due_when_everything_is_merged(self):
        cells = [("C-000", "covers: WP-BM0-01, WP-BM0-02, WP-BM0-03"), ("C-001", "gate: BM0", ("build/g0.md",), ["C-000"])]
        st = ps.status(self.make(cells=cells, merged=["C-000", "C-001"]))
        self.assertEqual(st["audits_due"], [0])

    def test_a_blocking_audit_stops_planning(self):
        st = ps.status(self.make(audits={0: "FIX"}))
        self.assertIsNone(st["next"])
        self.assertEqual(st["audit_blocking"], [0])


if __name__ == "__main__":
    unittest.main()

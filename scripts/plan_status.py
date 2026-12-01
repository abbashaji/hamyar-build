#!/usr/bin/env python3
"""Where is the build, and what should the next planner or auditor do?

Everything is derived from the repository, never from a chat:
  * the work packages (WP) in the tables of spec/17-build-plan.md, section 17.9.2
  * the cells in cells/ (a cell says which WP it builds with a line `covers: WP-BM0-01` in its notes;
    a milestone gate cell says `gate: BM0`)
  * git (a cell is merged when `cell(C-NNN):` is on the ref)
  * docs/adr/ (the human records PB-1 and PB-2) and docs/phase/AUDIT-BM<n>.md (the auditor's verdicts)

A fresh chat can therefore run this at any moment, see exactly what is done, and carry on. Running a planner
twice cannot publish a work package twice, because the second run sees it as covered.

Usage:  python scripts/plan_status.py [--root .] [--ref HEAD] [--check] [--json]
  --check   also audit the published cells (coverage, owned paths, padding, unread-range hints); exit 1 on errors
"""
import argparse
import json
import re
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "tools"))
import blueprintlib as bl  # noqa: E402

# Milestone prerequisites: spec/17-build-plan.md section 17.2 (authoritative text: S0.12 "Depends on").
PREREQ = {0: [], 1: [0], 2: [1], 3: [2], 4: [2], 5: [3, 4], 6: [1, 5], 7: [6], 8: [6, 7], 9: [7, 8]}
WP_RE = re.compile(r"WP-BM(\d)-(\d\d)")
COVERS_RE = re.compile(r"^\s*covers:\s*(.+)$", re.M)
GATE_RE = re.compile(r"^\s*gate:\s*BM(\d)\s*$", re.M)
BIG_SPEC_LINES = 400


def parse_wps(root):
    """{wp_id: {milestone, title, owns, after}} from the 17.9.2 tables."""
    text = (Path(root) / "spec" / "17-build-plan.md").read_text(encoding="utf-8")
    start = text.find("### 17.9.2")
    end = text.find("### 17.9.3")
    if start < 0 or end < 0:
        raise SystemExit("spec/17-build-plan.md: sections 17.9.2 / 17.9.3 not found")
    wps = {}
    for line in text[start:end].splitlines():
        m = re.match(r"^\|\s*`(WP-BM(\d)-(\d\d))`\s*\|(.*)\|\s*$", line)
        if not m:
            continue
        cols = [c.strip() for c in m.group(4).split("|")]
        if len(cols) < 4:
            continue
        wps[m.group(1)] = {
            "milestone": int(m.group(2)),
            "title": cols[0].strip("`"),
            "owns": re.findall(r"`([^`]+)`", cols[1]),
            "after": [f"WP-BM{m.group(2)}-{n}" for n in re.findall(r"-(\d\d)", cols[3])],
        }
    return wps


def covers_of(cell):
    notes = str(cell.get("notes") or "")
    out = []
    for m in COVERS_RE.finditer(notes):
        out += [f"WP-BM{a}-{b}" for a, b in WP_RE.findall(m.group(1))]
    return out


def gate_of(cell):
    m = GATE_RE.search(str(cell.get("notes") or ""))
    return int(m.group(1)) if m else None


def audit_verdict(root, n):
    p = Path(root) / "docs" / "phase" / f"AUDIT-BM{n}.md"
    if not p.is_file():
        return None
    m = re.search(r"^verdict:\s*(\w+)", p.read_text(encoding="utf-8"), re.M | re.I)
    return (m.group(1).upper() if m else "UNKNOWN")


def status(root=".", ref="HEAD"):
    root = Path(root)
    wps = parse_wps(root)
    cells, load_errors = bl.load_cells(root / "cells")
    try:
        merged = bl.merged_from_git(root, ref)
    except RuntimeError:
        merged = set()
    cover = {}
    gates = {}
    for cid, c in cells.items():
        for wp in covers_of(c):
            cover.setdefault(wp, []).append(cid)
        g = gate_of(c)
        if g is not None:
            gates.setdefault(g, []).append(cid)
    ms = {}
    for n in range(10):
        ids = sorted(w for w, d in wps.items() if d["milestone"] == n)
        covered = [w for w in ids if w in cover]
        merged_wps = [w for w in covered if all(c in merged for c in cover[w])]
        gate_ids = gates.get(n, [])
        ms[n] = {
            "wps": len(ids),
            "published": len(covered),
            "merged": len(merged_wps),
            "uncovered": [w for w in ids if w not in cover],
            "duplicates": {w: cover[w] for w in ids if len(cover.get(w, [])) > 1},
            "gate": gate_ids,
            "gate_merged": bool(gate_ids) and all(g in merged for g in gate_ids),
            "audit": audit_verdict(root, n),
        }
    ms_done_publishing = {n: m["wps"] > 0 and not m["uncovered"] and bool(m["gate"]) for n, m in ms.items()}
    ms_done_merged = {n: ms_done_publishing[n] and m["merged"] == m["wps"] and m["gate_merged"] for n, m in ms.items()}
    blockers = []
    adr = root / "docs" / "adr"
    for name, label in (("panel-reuse", "PB-1 (keep/wrap/replace record)"), ("stack-and-host", "PB-2 (stack and host record)")):
        if not list(adr.glob(name + "*")):
            blockers.append(f"docs/adr/{name}.md is missing: {label} is a human step that must exist (or be deferred in writing) before BM0 code is planned")

    audits_due = [n for n in ms if ms_done_merged[n] and ms[n]["audit"] is None]
    audit_blocking = [n for n, m in ms.items() if m["audit"] not in (None, "PROCEED")]
    plannable = []
    for n in range(10):
        if ms_done_publishing[n]:
            continue
        pre = PREREQ[n]
        if any(not ms_done_publishing[p] for p in pre):
            continue
        # the audit lags one milestone: the prerequisites of my prerequisites must be merged and audited
        older = sorted({q for p in pre for q in PREREQ[p]})
        if any(ms[q]["audit"] != "PROCEED" for q in older):
            continue
        plannable.append(n)
    nxt = plannable[0] if plannable and not blockers and not audit_blocking else None
    return {"wps": wps, "cells": cells, "cover": cover, "milestones": ms, "blockers": blockers, "audits_due": audits_due,
            "audit_blocking": audit_blocking, "plannable": plannable, "next": nxt, "load_errors": load_errors, "merged": merged}


def check(st, root="."):
    """Static audit of the published cells. Returns (errors, warnings)."""
    root = Path(root)
    cfg = bl.load_config(root)
    wps, cells = st["wps"], st["cells"]
    errors, warnings = list(st["load_errors"]), []
    if not cells:
        return errors, ["no cells yet"]
    e, w = bl.validate(cells, cfg)
    errors += e
    warnings += w
    for wp, ids in st["cover"].items():
        if wp not in wps:
            errors.append(f"{', '.join(ids)} covers {wp}, which is not in spec/17-build-plan.md 17.9.2")
        elif len(ids) > 1:
            errors.append(f"{wp} is covered by {len(ids)} cells ({', '.join(ids)}); one cell per work package")
    for cid, c in cells.items():
        cov = covers_of(c)
        if cov and not gate_of(c):
            owns = [re.sub(r"(/\*\*|/\*|\*+)$", "", t).rstrip("/") for wp in cov if wp in wps for t in wps[wp]["owns"]]
            for p in bl.slist(c, "allowed_paths"):
                if owns and not any(p.startswith(o) or o.startswith(p.rstrip("*/")) for o in owns) \
                        and not p.startswith(("build/", "docs/spec-issues/", "ci/", "test", "tests")):
                    warnings.append(f"{cid}: allowed path {p} is outside the owns of {', '.join(cov)} ({', '.join(sorted(set(owns)))[:80]})")
        if len(bl.slist(c, "after")) > 6:
            warnings.append(f"{cid}: {len(bl.slist(c, 'after'))} entries in after; use the milestone gate cell or a contract input instead of padding")
        for r in bl.slist(c, "read"):
            f = root / r
            if r.startswith("spec/") and f.is_file():
                n = sum(1 for _ in f.open(encoding="utf-8", errors="replace"))
                if n > BIG_SPEC_LINES and not re.search(r"lines?\s+\d+\s*[-–]\s*\d+", str(c.get("goal") or ""), re.I):
                    warnings.append(f"{cid}: reads {r} ({n} lines) but the goal names no line range (write e.g. 'spec/04-architecture.md lines 190-260')")
    # wiring rules (spec 17.9 WR3 and CM1): work packages of one milestone are linked by contracts, never by waiting;
    # the gate cell is the integration cell of its milestone; milestones are ordered only through their gates
    hg = bl.hard_graph(cells)

    def reach(start):
        seen, todo = set(), list(hg.get(start, []))
        while todo:
            x = todo.pop()
            if x not in seen:
                seen.add(x)
                todo.extend(hg.get(x, []))
        return seen

    wp_cells = {}
    for cid, c in cells.items():
        for wp in covers_of(c):
            if wp in wps:
                wp_cells.setdefault(wps[wp]["milestone"], set()).add(cid)
    gate_cells = {}
    for cid, c in cells.items():
        g = gate_of(c)
        if g is not None:
            gate_cells.setdefault(g, set()).add(cid)
    for cid, c in cells.items():
        for wp in covers_of(c):
            if wp not in wps:
                continue
            n = wps[wp]["milestone"]
            same = [d for d in hg.get(cid, []) if d in wp_cells.get(n, set())]
            if same:
                warnings.append(f"{cid}: waits for {', '.join(same)} of the same milestone; WR3 says link work packages with kind: contract inputs (mock), not after or implementation")
            for pre in PREREQ[n]:
                if gate_cells.get(pre) and not (gate_cells[pre] & (reach(cid) | set(hg.get(cid, [])))):
                    errors.append(f"{cid} (BM{n}) does not wait for the gate cell of BM{pre} ({', '.join(sorted(gate_cells[pre]))}); CM1 orders milestones through gates")
    for n, gids in gate_cells.items():
        for gid in gids:
            missing = sorted(wp_cells.get(n, set()) - set(hg.get(gid, [])))
            if missing:
                errors.append(f"{gid} is the gate of BM{n} but does not wait for {', '.join(missing)}; the gate is the integration cell of its milestone")
    return errors, warnings


def render(st):
    out = []
    ms = st["milestones"]
    out.append("milestone  WPs  published  merged  gate        audit")
    for n, m in ms.items():
        gate = ("merged" if m["gate_merged"] else ",".join(m["gate"])) if m["gate"] else "-"
        out.append(f"BM{n:<9} {m['wps']:<4} {m['published']:<10} {m['merged']:<7} {gate:<11} {m['audit'] or '-'}")
    for b in st["blockers"]:
        out.append("BLOCKED: " + b)
    for n in st["audit_blocking"]:
        out.append(f"BLOCKED: docs/phase/AUDIT-BM{n}.md says {ms[n]['audit']}, not PROCEED; resolve its findings first")
    for n in st["audits_due"]:
        out.append(f"AUDIT DUE: BM{n} is fully merged and has no docs/phase/AUDIT-BM{n}.md (start a fresh auditor chat)")
    if st["next"] is not None:
        n = st["next"]
        out.append(f"NEXT PLAN: BM{n}, {ms[n]['wps'] - ms[n]['published']} work packages still uncovered: {', '.join(ms[n]['uncovered'])}")
        if ms[n]["published"] and not ms[n]["gate"]:
            out.append(f"           (BM{n} also needs its gate cell: notes line 'gate: BM{n}')")
    elif not st["blockers"] and not st["audit_blocking"]:
        later = [n for n in range(10) if not (ms[n]["wps"] and not ms[n]["uncovered"] and ms[n]["gate"])]
        out.append("NEXT PLAN: none right now. " + ("Waiting for audits of earlier milestones." if later else "Every milestone is published."))
    return "\n".join(out)


def main(argv=None):
    ap = argparse.ArgumentParser()
    ap.add_argument("--root", default=".")
    ap.add_argument("--ref", default="HEAD")
    ap.add_argument("--check", action="store_true")
    ap.add_argument("--json", action="store_true")
    a = ap.parse_args(argv)
    st = status(a.root, a.ref)
    if a.json:
        slim = {k: v for k, v in st.items() if k not in ("wps", "cells", "merged", "cover")}
        print(json.dumps(slim, indent=1, default=str))
        return 0
    print(render(st))
    if a.check:
        errors, warnings = check(st, a.root)
        for w in warnings:
            print("WARN  " + w)
        for e in errors:
            print("ERROR " + e)
        print(f"CHECK: {len(errors)} error(s), {len(warnings)} warning(s)")
        return 1 if errors else 0
    return 0


if __name__ == "__main__":
    sys.exit(main())

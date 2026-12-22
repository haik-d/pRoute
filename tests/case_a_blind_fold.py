#!/usr/bin/env python3
"""Case A - blind fold (acceptance items 1 + 3).

Ensemble sampler on the synthetic 24-component board, 20 candidates,
seeds 0-19.  Generation never reads the movable human placement; the
4 mounting holes are motif-locked.  Asserts the acceptance lines:
>=1 candidate with zero geometric violations, median HPWL <= 1.5x
human, locked parts unmoved in every candidate.

"Violations" = geometric approximation (same-side bbox clearance >=
0.2mm + inside board outline), NOT JLCPCB/KiCad DRC.  See
notes/集成采样原型.md for the same check on a real PCBench board
(20/20 zero-violation, median HPWL 0.96x human).

Run:  python3 tests/case_a_blind_fold.py     (stdlib only, ~1 min)
"""
from __future__ import annotations

import json
import statistics
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))
from board_fixture import make_board  # noqa: E402
from ensemble_sampler import Sampler  # noqa: E402


def main() -> int:
    board = make_board()
    sampler = Sampler(board)
    human = sampler.human_state()
    human_hpwl = sampler.hpwl(human)
    assert not sampler.geometric_violations(human), "human fixture must be legal"

    t0 = time.time()
    rows = []
    for seed in range(20):
        state = sampler.generate(seed)
        violations = sampler.geometric_violations(state)
        locked_ok = all(
            state[i][:2] == [board.components[i].human_x,
                             board.components[i].human_y]
            for i in sampler.locked)
        rows.append({"seed": seed, "hpwl_mm": round(sampler.hpwl(state), 1),
                     "violations": len(violations), "locked_unmoved": locked_ok})
        print(f"seed {seed:2d}  HPWL {rows[-1]['hpwl_mm']:7.1f} mm  "
              f"violations {len(violations)}  locked_unmoved {locked_ok}")

    hpwls = [r["hpwl_mm"] for r in rows]
    summary = {
        "board": f"{board.name} {board.width:.0f}x{board.height:.0f}mm "
                 f"{len(board.components)} comps ({len(sampler.movable)} movable, "
                 f"{len(sampler.locked)} locked), {len(board.nets)} nets",
        "human_hpwl_mm": round(human_hpwl, 1),
        "candidates": len(rows),
        "zero_violation_candidates": sum(1 for r in rows if r["violations"] == 0),
        "hpwl_median_mm": round(statistics.median(hpwls), 1),
        "hpwl_median_ratio_vs_human": round(statistics.median(hpwls) / human_hpwl, 3),
        "hpwl_best_ratio_vs_human": round(min(hpwls) / human_hpwl, 3),
        "locked_unmoved_all": all(r["locked_unmoved"] for r in rows),
        "elapsed_s": round(time.time() - t0, 1),
    }
    print(json.dumps(summary, indent=2, ensure_ascii=False))
    assert summary["zero_violation_candidates"] >= 1, "no zero-violation candidate"
    assert summary["hpwl_median_ratio_vs_human"] <= 1.5, "median HPWL over 1.5x human"
    assert summary["locked_unmoved_all"], "a locked part moved"
    print("CASE A PASS: >=1 zero-violation candidate, median HPWL <= 1.5x human, "
          "locked parts unmoved")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

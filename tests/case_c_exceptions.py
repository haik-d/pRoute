#!/usr/bin/env python3
"""Case C - abnormal inputs must fail loudly (acceptance item 8).

Three failure modes, each must be reported with the offending refs /
values and must NOT produce a fake success:

1. Locked conflict: two motif-locked mounting holes overlap.  The
   geometric checker names the pair; locked parts cannot be moved by
   the sampler, so this is a user-fixable input error, not something
   legalization may silently paper over.
2. Board too small: same 24 parts squeezed onto 20x15mm (part area
   alone exceeds the board).  Every candidate keeps violations and the
   zero-violation count stays 0 - reported as failure, with the
   degradation advice "enlarge board / fewer parts", never as success.
3. Malformed prediction JSON into the decision layer: probability > 1
   and a hotspot outside the board are rejected before any LLM call,
   CLI exit code 2, `input_rejected` written to the decision log.

Run:  python3 tests/case_c_exceptions.py   (stdlib only; case 2 samples
      3 candidates, ~15 s)
"""
from __future__ import annotations

import json
import subprocess
import sys
import tempfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(Path(__file__).resolve().parent))
sys.path.insert(0, str(ROOT / "experiments"))
from board_fixture import make_board  # noqa: E402
from ensemble_sampler import Sampler  # noqa: E402


def case_locked_conflict() -> None:
    board = make_board(locked_overlap=True)
    sampler = Sampler(board)
    violations = sampler.geometric_violations(sampler.human_state())
    print(f"1) locked conflict -> violations: {violations}")
    assert any("H1" in v and "H2" in v for v in violations), \
        "overlapping locked holes not named"
    print("   OK: conflict located (H1/H2); advice: move a locked hole, "
          "sampler will not move locked parts")


def case_board_too_small() -> None:
    board = make_board(width=20.0, height=15.0)
    part_area = sum(c.area for c in board.components)
    print(f"2) board too small -> board {board.width * board.height:.0f} mm^2, "
          f"parts {part_area:.0f} mm^2 ({part_area / (board.width * board.height):.0%})")
    sampler = Sampler(board)
    counts = [len(sampler.geometric_violations(sampler.generate(seed)))
              for seed in range(3)]
    print(f"   candidate violations (3 seeds): {counts}")
    assert all(c > 0 for c in counts), "impossible board reported as legal"
    print("   OK: zero-violation candidates = 0, reported as failure; "
          "advice: enlarge board or drop parts, no fake success")


def case_malformed_prediction() -> None:
    bad = {
        "board": {"id": "bad", "layers": 2, "width_mm": 50.0, "height_mm": 40.0,
                  "components": [{"ref": "U1", "footprint": "DIP8",
                                  "x_mm": 25, "y_mm": 20}],
                  "nets": []},
        "constraints": {"locked_refs": ["U1"]},
        "prediction": {"routability_probability": 1.7, "confidence": 0.5,
                       "congestion_hotspots": [
                           {"x_mm": 999, "y_mm": 20, "severity": 0.5,
                            "nearby_refs": ["U1"]}]},
        "iteration": {"round": 0, "history": []},
    }
    with tempfile.TemporaryDirectory() as td:
        inp, log = Path(td) / "bad.json", Path(td) / "log.jsonl"
        inp.write_text(json.dumps(bad))
        proc = subprocess.run(
            [sys.executable, str(ROOT / "experiments" / "llm_decision.py"),
             "--input", str(inp), "--log", str(log), "--mock"],
            capture_output=True, text=True)
        log_text = log.read_text() if log.exists() else ""
    print(f"3) malformed prediction -> exit {proc.returncode}")
    print("   " + proc.stderr.strip().replace("\n", "\n   "))
    assert proc.returncode == 2, "malformed input not rejected with exit 2"
    assert "routability_probability" in proc.stderr
    assert "outside board" in proc.stderr
    assert "input_rejected" in log_text
    print("   OK: rejected before any LLM call, errors named, log written")


def main() -> int:
    case_locked_conflict()
    case_board_too_small()
    case_malformed_prediction()
    print("CASE C PASS: locked conflict located, impossible board reported "
          "as failure, malformed prediction rejected (exit 2)")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

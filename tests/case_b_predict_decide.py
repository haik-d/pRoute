#!/usr/bin/env python3
"""Case B - prediction + LLM decision, offline (acceptance item 9, mock).

Pipeline: constructed clustered baseline layout (24 parts, 8 squeezed at
board centre, from experiments/eda_loop) -> RUDY congestion prediction
(real computation, 128x96 grid) -> prediction JSON (routability is an
uncalibrated proxy, labelled as such in provenance) -> llm_decision
validation + decision with a MOCK client.  No DeepSeek / network call:
the mock reply is fixed below so the case is reproducible anywhere.
Real-call evidence (2 calls, deepseek-flash) is in notes/LLM决策层原型.md
and notes/EDA闭环演示.md; reproduce those with --transport env and your
own key.

Also checks the archived tabular-model benchmark (experiments/archive/
metrics.json, PCBench 1156 boards) if present: selected model and its
out-of-fold AUC.  Training itself needs scikit-learn + the Freerouting
benchmarks.jsonl, see notes/候选模型基准.md.

Run:  python3 tests/case_b_predict_decide.py   (stdlib only, seconds)
      python3 experiments/llm_decision.py --self-test   (18 checks)
"""
from __future__ import annotations

import json
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT / "experiments"))
sys.path.insert(0, str(ROOT / "experiments" / "eda_loop"))
import eda_loop  # noqa: E402
import llm_decision  # noqa: E402

MOCK_REPLY = json.dumps({
    "modules": [
        {"name": "timer_core", "refs": ["U1", "R1", "R2", "C1"],
         "function_guess": "555 astable core", "evidence": ["TIMING/DISCH nets"],
         "confidence": 0.6},
        {"name": "regulator_3v3", "refs": ["U2", "C2", "C3", "C4"],
         "function_guess": "3.3V regulator + decoupling",
         "evidence": ["VCC3V3/VIN5V nets"], "confidence": 0.6},
    ],
    "lock_recommendations": [
        {"ref": "U1", "action": "lock", "reason": "timing anchor", "confidence": 0.9},
        {"ref": "U2", "action": "lock", "reason": "regulator anchor", "confidence": 0.9},
    ],
    "risk": {"level": "medium", "score": 0.55,
             "drivers": ["centre cluster hotspot", "routability is an uncalibrated proxy"],
             "hotspot_assessments": [{"hotspot_index": 0, "assessment": "clustered 8 parts"}]},
    "revision_strategy": {
        "choice": "local_move",
        "rationale": "congestion is local; spread the centre cluster, keep anchors",
        "actions": [{"type": "move",
                     "targets": ["R5", "R6", "R7", "R8", "R11", "C6", "C7", "C8"],
                     "detail": "spread north/south to free slots, nearest-neighbour >= 2.5mm",
                     "expected_effect": "clearance violations 7 -> 0"}],
        "alternatives_rejected": [
            {"choice": "increase_layers", "reason": "hot cells are a small fraction"}]},
    "iteration": {"decision": "continue", "reason": "proxy probability is not a stop basis",
                  "stop_criteria_met": [], "next_round_focus": ["verify by routing"]},
    "uncertainties": ["routability_probability is an uncalibrated proxy"],
})


def main() -> int:
    pos = eda_loop.baseline_layout()
    stats, hotspots = eda_loop.rudy(pos)
    prediction = eda_loop.prediction_json(pos)
    print(f"baseline HPWL {eda_loop.hpwl(pos):.1f} mm")
    print("RUDY stats:", json.dumps({k: round(v, 4) for k, v in stats.items()}))
    print(f"hotspots: {len(hotspots)}, worst severity {hotspots[0]['severity']} "
          f"at ({hotspots[0]['x_mm']}, {hotspots[0]['y_mm']})mm "
          f"near {hotspots[0]['nearby_refs']}")
    print(f"routability proxy {prediction['prediction']['routability_probability']} "
          f"(uncalibrated, see provenance), "
          f"confidence {prediction['prediction']['confidence']}")
    assert hotspots and hotspots[0]["severity"] > 0.5, "cluster hotspot not found"

    llm_decision.validate_prediction(prediction)  # raises InputError if malformed
    client = llm_decision.MockClient([MOCK_REPLY])
    decision = llm_decision.decide(prediction, client)
    print(f"mock decision: strategy={decision['revision_strategy']['choice']} "
          f"risk={decision['risk']['level']} "
          f"iteration={decision['iteration']['decision']} "
          f"degraded={decision['degraded']} llm_calls={client.calls}")
    targets = [t for a in decision["revision_strategy"]["actions"]
               for t in a.get("targets", [])]
    assert decision["revision_strategy"]["choice"] == "local_move"
    assert not decision["degraded"]
    assert not ({"U1", "U2"} & set(targets)), "locked anchor in move targets"
    assert set(eda_loop.CLUSTER) <= set(targets), "cluster parts not targeted"

    metrics_path = ROOT / "experiments" / "archive" / "metrics.json"
    if metrics_path.exists():
        metrics = json.loads(metrics_path.read_text())
        sel = metrics["selected"]
        r = metrics["results"][sel]
        print(f"tabular benchmark (archived): selected={sel} "
              f"OOF AUC={r['auc']:.3f} ECE={r['ece']:.3f} "
              f"AUC non-Tier-A={r['auc_non_tier_a']:.3f} (PCBench 1156 boards)")
        assert r["auc"] > 0.8 and r["ece"] < 0.05
    else:
        print("tabular benchmark archive not present, skipped")

    print("CASE B PASS: RUDY hotspot found, prediction validated, mock decision "
          "local_move/continue, locked anchors untouched, no network call")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

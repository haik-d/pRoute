#!/usr/bin/env python3
"""Self-built synthetic board for the pRoute test cases.

No external data: PCBench boards are evaluation-only and not redistributed
in this repo, so the runnable cases build a 24-component 2-layer board in
code (3 hubs, 2 connectors, 1 TO-220, 14 passives, 4 locked mounting
holes).  The "human" placement below is a hand-arranged clustered layout
used only as the HPWL reference; candidate generation never reads it
(except the locked holes, which are motif-locked by design).
"""
from __future__ import annotations

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "experiments"))
from ensemble_sampler import Board, Component  # noqa: E402


def _comp(ref, image, x, y, w, h, npins, locked=False):
    pins = {}
    for k in range(npins):
        # pins along the two long edges, offsets relative to bbox centre
        side = -1 if k < npins // 2 else 1
        t = (k % max(1, npins // 2) + 0.5) / max(1, npins // 2)
        pins[str(k + 1)] = (side * (w / 2 - 0.5), (t - 0.5) * (h - 1.0))
    return Component(ref=ref, image=image, side="front", human_x=x, human_y=y,
                     human_rot=0.0, width=w, height=h, pins=pins, locked=locked)


def make_board(width=44.0, height=36.0, locked_overlap=False) -> Board:
    comps = [
        _comp("H1", "hole_M3", 3.5, 3.5, 3.2, 3.2, 0, locked=True),
        _comp("H2", "hole_M3", width - 3.5, 3.5, 3.2, 3.2, 0, locked=True),
        _comp("H3", "hole_M3", 3.5, height - 3.5, 3.2, 3.2, 0, locked=True),
        _comp("H4", "hole_M3", width - 3.5, height - 3.5, 3.2, 3.2, 0, locked=True),
        _comp("U1", "DIP8", 19, 26, 10, 7, 8),
        _comp("U2", "DIP8", 31, 26, 10, 7, 8),
        _comp("U3", "DIP8", 25, 15, 10, 7, 8),
        _comp("Q1", "TO-220", 37, 15, 10, 4.5, 3),
        _comp("P1", "PinHeader1x04", 10, 21, 3, 9, 4),
        _comp("P2", "PinHeader1x04", 39, 20, 9, 3, 4),
    ]
    if locked_overlap:  # case C: two locked holes forced on top of each other
        comps[1].human_x, comps[1].human_y = comps[0].human_x + 1.0, comps[0].human_y
    passive_xy = [(16, 32), (21, 32), (29, 32), (34, 32), (13, 15), (19, 20.5),
                  (25, 21), (31, 20.5), (19, 8.5), (25, 8.5), (31, 8.5),
                  (12, 27), (25, 32), (37, 8.5)]
    for i, (x, y) in enumerate(passive_xy):
        ref = f"R{i + 1}" if i < 8 else f"C{i - 7}"
        comps.append(_comp(ref, "0805", x, y, 2.0, 1.25, 2))
    idx = {c.ref: i for i, c in enumerate(comps)}

    def net(name, *pinrefs):
        return (name, [(idx[p.rsplit("-", 1)[0]], p.rsplit("-", 1)[1])
                       for p in pinrefs])

    nets = [
        net("GND", "U1-4", "U2-4", "U3-4", "Q1-2", "P1-4", "C1-2", "C2-2",
            "C3-2", "C4-2", "C5-2", "C6-2"),
        net("+5V", "P1-1", "U1-8", "U2-8", "U3-8", "C1-1", "C2-1", "C3-1",
            "C4-1", "C5-1", "C6-1"),
        net("TX", "U1-1", "P1-2", "R1-1"), net("RX", "U1-2", "P1-3", "R2-1"),
        net("SDA", "U1-3", "U2-1", "R3-1"), net("SCL", "U1-5", "U2-2", "R4-1"),
        net("OUT", "U2-3", "Q1-1", "R5-1"), net("DRAIN", "Q1-3", "P2-1", "R6-1"),
        net("ADC", "U3-1", "R7-1", "R8-1"), net("PWM", "U3-2", "U2-5", "P2-2"),
        net("AUX1", "U3-3", "R1-2", "R5-2"), net("AUX2", "U3-5", "R2-2", "R6-2"),
        net("AUX3", "U2-6", "R3-2", "R7-2"), net("AUX4", "U1-6", "R4-2", "R8-2"),
        net("AUX5", "U1-7", "U3-6", "P2-3"), net("AUX6", "U2-7", "U3-7", "P2-4"),
    ]
    return Board(name="synthetic-24", layers=2, clearance_mm=0.2,
                 x0=0.0, y0=0.0, x1=width, y1=height,
                 components=comps, excluded=[], nets=nets)

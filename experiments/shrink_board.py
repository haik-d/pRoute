#!/usr/bin/env python3
"""Shrink a DSN board outline about its centre to make a dense variant.

Scales, by the same factor about the boundary bounding-box centre:
  - the (boundary (path pcb ...)) polygon,
  - any (plane NET (polygon ...)) polygon in the structure,
  - placements of mounting-hole components (image name contains
    "mounting", the parts ensemble_sampler motif-locks).

Everything else is byte-identical: library, netlist, rules, padstacks and
movable placements.  Movable placements therefore describe the ORIGINAL
human layout, which no longer fits the shrunk outline -- they are only a
starting point that ensemble_sampler overwrites for every movable part,
and must not be routed or scored as a human reference on the shrunk board.

Purpose: the original prog-cc-100mA board (movable bbox area 39.7% of the
board) routes 20/20 sampler candidates to completion, so filter-score vs
completion correlation is unmeasurable there.  Shrinking the outline keeps
the netlist, footprints and frozen filter-score definitions while raising
density until some candidates genuinely fail to route.

Usage:
    python3 shrink_board.py --dsn unrouted.dsn --scale 0.80 --out dense.dsn
"""

from __future__ import annotations

import argparse
import re
import sys
from pathlib import Path

NUM = r"-?\d+(?:\.\d+)?"


def _scale_coords(coords, cx, cy, scale):
    out = []
    for i in range(0, len(coords), 2):
        out.append(cx + (coords[i] - cx) * scale)
        out.append(cy + (coords[i + 1] - cy) * scale)
    return out


def _fmt(v):
    return str(int(round(v))) if abs(v - round(v)) < 1e-9 else f"{v:.1f}"


def shrink(text: str, scale: float) -> str:
    boundary = re.search(
        r"(\(boundary\s+\(path\s+pcb\s+" + NUM + r"\s+)([-\d.\s]+?)(\))", text)
    if not boundary:
        raise ValueError("boundary path not found")
    coords = [float(v) for v in boundary.group(2).split()]
    xs, ys = coords[0::2], coords[1::2]
    cx, cy = (min(xs) + max(xs)) / 2, (min(ys) + max(ys)) / 2

    scaled = _scale_coords(coords, cx, cy, scale)
    text = (text[:boundary.start(2)]
            + " ".join(_fmt(v) for v in scaled)
            + text[boundary.end(2):])

    def scale_plane(m):
        pts = [float(v) for v in m.group(2).split()]
        return m.group(1) + " ".join(
            _fmt(v) for v in _scale_coords(pts, cx, cy, scale)) + m.group(3)

    text = re.sub(
        r"(\(plane\s+\S+\s+\(polygon\s+\S+\s+" + NUM + r"\s+)([-\d.\s]+?)(\))",
        scale_plane, text)

    # mounting-hole placements: (place REF x y side rot ...) inside a
    # component whose image name contains "mounting"
    def scale_component(m):
        def scale_place(p):
            x = cx + (float(p.group(2)) - cx) * scale
            y = cy + (float(p.group(3)) - cy) * scale
            return f"{p.group(1)}{_fmt(x)} {_fmt(y)}{p.group(4)}"
        return re.sub(r"(\(place\s+\S+\s+)(" + NUM + r")\s+(" + NUM + r")(\s+)",
                      scale_place, m.group(0))

    text = re.sub(
        r"\(component\s+\S*mounting\S*(?:\s+\(place[^()]*"
        r"(?:\([^()]*\))?[^()]*\))+",
        scale_component, text, flags=re.IGNORECASE)
    return text


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dsn", required=True)
    ap.add_argument("--scale", type=float, required=True,
                    help="linear scale factor, e.g. 0.80")
    ap.add_argument("--out", required=True)
    args = ap.parse_args(argv)
    if not 0 < args.scale <= 1:
        ap.error("--scale must be in (0, 1]")
    src = Path(args.dsn).read_text(errors="ignore")
    Path(args.out).write_text(shrink(src, args.scale))
    print(f"wrote {args.out} (scale {args.scale})")
    return 0


if __name__ == "__main__":
    sys.exit(main())

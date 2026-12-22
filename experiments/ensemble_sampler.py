#!/usr/bin/env python3
"""pRoute ensemble sampler prototype.

Device-center prior + relation-constraint energy + force-field relaxation /
simulated annealing, for 20-60 component 2-layer boards.

Input is a Specctra DSN (as exported by KiCad / used by PCBench).  The human
placement of movable components is parsed only for evaluation (HPWL and
distance-to-human); candidate generation never reads it.  Mechanical parts
(mounting holes) are motif-locked at their human position, graphic-only
placements (silkscreen logos, no pins) are excluded.

"DRC" here is a geometric approximation only: same-side footprint bounding
boxes (outline union pad boxes) must keep the DSN clearance rule apart and
stay inside the board outline bounding box.  It is NOT JLCPCB DRC, not KiCad
DRC, and says nothing about tracks, vias, copper pours or silkscreen.

Usage:
    python3 ensemble_sampler.py --dsn board.dsn --candidates 20 --seed 0 \
        --out result.json
"""

from __future__ import annotations

import argparse
import json
import math
import random
import re
import statistics
import sys
from dataclasses import dataclass, field
from pathlib import Path

# ---------------------------------------------------------------- DSN parsing


def tokenize(text: str) -> list[str]:
    out, i, n = [], 0, len(text)
    while i < n:
        c = text[i]
        if c.isspace():
            i += 1
        elif c in "()":
            out.append(c)
            i += 1
        elif c == '"':
            j = text.index('"', i + 1)
            out.append(text[i + 1 : j])
            i = j + 1
        else:
            j = i
            while j < n and not text[j].isspace() and text[j] not in "()":
                j += 1
            out.append(text[i:j])
            i = j
    return out


def parse_sexpr(tokens: list[str]):
    pos = 0

    def rec():
        nonlocal pos
        if tokens[pos] == "(":
            pos += 1
            lst = []
            while tokens[pos] != ")":
                lst.append(rec())
            pos += 1
            return lst
        val = tokens[pos]
        pos += 1
        return val

    return rec()


def children(node, key):
    return [c for c in node if isinstance(c, list) and c and c[0] == key]


def child(node, key):
    found = children(node, key)
    return found[0] if found else None


def rotate_xy(x: float, y: float, deg: float) -> tuple[float, float]:
    r = math.radians(deg)
    c, s = math.cos(r), math.sin(r)
    return x * c - y * s, x * s + y * c


@dataclass
class Component:
    ref: str
    image: str
    side: str
    human_x: float  # footprint bbox centre, mm
    human_y: float
    human_rot: float
    width: float  # unrotated bbox, mm
    height: float
    pins: dict = field(default_factory=dict)  # pin id -> (dx, dy) rel. centre
    locked: bool = False
    local_cx: float = 0.0  # bbox centre in footprint-local coords (for DSN write-back)
    local_cy: float = 0.0

    @property
    def area(self) -> float:
        return self.width * self.height

    def dims(self, rot_idx: int) -> tuple[float, float]:
        return (self.width, self.height) if rot_idx % 2 == 0 else (self.height, self.width)

    def pin_offset(self, pin_id: str, rot_idx: int) -> tuple[float, float]:
        dx, dy = self.pins[pin_id]
        return rotate_xy(dx, dy, rot_idx * 90.0)


@dataclass
class Board:
    name: str
    layers: int
    clearance_mm: float
    x0: float
    y0: float
    x1: float
    y1: float
    components: list  # movable + locked electrical/mechanical
    excluded: list  # graphic-only refs
    nets: list  # (name, [(comp_index, pin_id), ...])

    @property
    def width(self):
        return self.x1 - self.x0

    @property
    def height(self):
        return self.y1 - self.y0


def _padstack_bbox(padstack) -> tuple[float, float, float, float] | None:
    """Bounding box (mm) of the first shape of a padstack, local coords."""
    for shape in children(padstack, "shape"):
        if len(shape) < 2 or not isinstance(shape[1], list):
            continue
        geom = shape[1]
        kind = geom[0]
        try:
            if kind == "rect":  # (rect layer x0 y0 x1 y1)
                vals = [float(v) / 1000.0 for v in geom[2:6]]
                return min(vals[0], vals[2]), min(vals[1], vals[3]), max(vals[0], vals[2]), max(vals[1], vals[3])
            if kind == "circle":  # (circle layer diameter [x y])
                d = float(geom[2]) / 1000.0
                cx = float(geom[3]) / 1000.0 if len(geom) > 4 else 0.0
                cy = float(geom[4]) / 1000.0 if len(geom) > 4 else 0.0
                return cx - d / 2, cy - d / 2, cx + d / 2, cy + d / 2
            if kind == "path":  # (path layer width x y x y ...)
                w = float(geom[2]) / 1000.0
                coords = [float(v) / 1000.0 for v in geom[3:]]
                xs, ys = coords[0::2], coords[1::2]
                return min(xs) - w / 2, min(ys) - w / 2, max(xs) + w / 2, max(ys) + w / 2
        except (ValueError, IndexError):
            continue
    return None


def parse_dsn(path: Path) -> Board:
    root = parse_sexpr(tokenize(path.read_text(errors="ignore")))
    structure = child(root, "structure")
    layers = len(children(structure, "layer"))
    boundary_path = child(child(structure, "boundary"), "path")
    coords = [float(v) / 1000.0 for v in boundary_path[3:]]  # DSN unit: um
    xs, ys = coords[0::2], coords[1::2]
    clearance = 0.2
    rule = child(structure, "rule")
    if rule is not None:
        for c in children(rule, "clearance"):
            if len(c) == 2:  # plain (clearance value), not a typed subtype
                clearance = float(c[1]) / 1000.0

    library = child(root, "library")
    padstacks = {p[1]: _padstack_bbox(p) for p in children(library, "padstack")}

    images = {}
    for image in children(library, "image"):
        name = image[1]
        pts: list[tuple[float, float]] = []
        for outline in children(image, "outline"):
            p = child(outline, "path")
            if p is not None:
                cs = [float(v) / 1000.0 for v in p[3:]]
                pts += list(zip(cs[0::2], cs[1::2]))
        pins = {}
        for pin in children(image, "pin"):
            # (pin padstack [(rotate deg)] pin_id x y)
            rest = [a for a in pin[2:] if not isinstance(a, list)]
            pin_id, px, py = rest[0], float(rest[1]) / 1000.0, float(rest[2]) / 1000.0
            pins[pin_id] = (px, py, pin[1])
            bb = padstacks.get(pin[1])
            if bb is not None:
                pts += [(px + bb[0], py + bb[1]), (px + bb[2], py + bb[3])]
        keepout_d = None
        for ko in children(image, "keepout"):
            for geom in ko[1:]:
                if isinstance(geom, list) and geom and geom[0] == "circle":
                    keepout_d = float(geom[2]) / 1000.0
        images[name] = {"pts": pts, "pins": pins, "keepout_d": keepout_d}

    components, excluded = [], []
    for comp_node in children(child(root, "placement"), "component"):
        image_name = comp_node[1]
        img = images.get(image_name, {"pts": [], "pins": {}, "keepout_d": None})
        for place in children(comp_node, "place"):
            ref = place[1]
            ox, oy = float(place[2]) / 1000.0, float(place[3]) / 1000.0
            side, rot = place[4], float(place[5])
            is_mounting = "mounting" in image_name.lower() or ref.startswith("H***")
            if not img["pins"] and not is_mounting:
                excluded.append(ref)  # silkscreen graphic etc.
                continue
            if is_mounting and img["keepout_d"]:
                d = img["keepout_d"]
                local_bbox = (-d / 2, -d / 2, d / 2, d / 2)
            elif img["pts"]:
                local_bbox = (
                    min(p[0] for p in img["pts"]),
                    min(p[1] for p in img["pts"]),
                    max(p[0] for p in img["pts"]),
                    max(p[1] for p in img["pts"]),
                )
            else:
                local_bbox = (-1.0, -1.0, 1.0, 1.0)
            cx_local = (local_bbox[0] + local_bbox[2]) / 2
            cy_local = (local_bbox[1] + local_bbox[3]) / 2
            rcx, rcy = rotate_xy(cx_local, cy_local, rot)
            pins = {
                pid: (px - cx_local, py - cy_local)
                for pid, (px, py, _pad) in img["pins"].items()
            }
            components.append(
                Component(
                    ref=ref,
                    image=image_name,
                    side=side,
                    human_x=ox + rcx,
                    human_y=oy + rcy,
                    human_rot=rot,
                    width=max(local_bbox[2] - local_bbox[0], 0.5),
                    height=max(local_bbox[3] - local_bbox[1], 0.5),
                    pins=pins,
                    locked=is_mounting,
                    local_cx=cx_local,
                    local_cy=cy_local,
                )
            )

    index = {c.ref: i for i, c in enumerate(components)}
    nets = []
    network = child(root, "network")
    if network is not None:
        for net in children(network, "net"):
            pins_node = child(net, "pins")
            if pins_node is None:
                continue
            pins = []
            for token in pins_node[1:]:
                if "-" not in token:
                    continue
                ref, pin_id = token.rsplit("-", 1)
                if ref in index and pin_id in components[index[ref]].pins:
                    pins.append((index[ref], pin_id))
            if pins:
                nets.append((net[1], pins))

    return Board(
        name=path.parent.name,
        layers=layers,
        clearance_mm=clearance,
        x0=min(xs),
        y0=min(ys),
        x1=max(xs),
        y1=max(ys),
        components=components,
        excluded=excluded,
        nets=nets,
    )


# ------------------------------------------------------------- energy / priors

POWER_NETS = {"GND", "+5V", "+V", "-V", "VCC", "VDD", "3V3", "+3V3", "VBUS"}


def net_weight(name: str) -> float:
    if name.upper() == "GND":
        return 0.15  # plane net: HPWL barely matters
    if name.upper() in POWER_NETS:
        return 0.4
    return 1.0


class Sampler:
    """One board, relation constraints derived from the netlist only."""

    def __init__(self, board: Board):
        self.b = board
        # legalize against clearance + margin so candidates do not sit
        # exactly on the rule boundary (grid rounding would break them)
        self.eff_clearance = board.clearance_mm + 0.05
        self.movable = [i for i, c in enumerate(board.components) if not c.locked]
        self.locked = [i for i, c in enumerate(board.components) if c.locked]
        self.degree = [0] * len(board.components)
        for _name, pins in board.nets:
            for ci, _pid in pins:
                self.degree[ci] += 1
        self.connectors = [
            i for i in self.movable if board.components[i].ref[0] in "PJX"
        ]
        # hubs: most-connected movable non-connector parts (device centres)
        self.hubs = sorted(
            (
                i
                for i in self.movable
                if len(board.components[i].pins) >= 4 and i not in self.connectors
            ),
            key=lambda i: -self.degree[i],
        )[:4]
        self.decap_pairs = self._find_decap_pairs()
        self.thermal = [
            i
            for i in self.movable
            if "TO-220" in board.components[i].image
            or board.components[i].ref.startswith("Q")
        ]
        self.diff_pairs = self._find_diff_pairs()
        self.nets_of = [[] for _ in board.components]
        for ni, (_name, pins) in enumerate(board.nets):
            for ci, _pid in pins:
                if ni not in self.nets_of[ci]:
                    self.nets_of[ci].append(ni)

    def _find_decap_pairs(self):
        """2-pin capacitor sharing a power net with a hub -> keep it near."""
        pairs = []
        power_of = {}
        for name, pins in self.b.nets:
            if name.upper() in POWER_NETS:
                for ci, _ in pins:
                    power_of.setdefault(ci, set()).add(name.upper())
        for i in self.movable:
            comp = self.b.components[i]
            if comp.ref.startswith("C") and len(comp.pins) == 2:
                # prefer the hub sharing a non-GND rail (the rail being
                # decoupled); GND alone is shared with everything
                best, best_score = None, 0
                for hub in self.hubs:
                    shared = power_of.get(i, set()) & power_of.get(hub, set())
                    score = 2 * len(shared - {"GND"}) + len(shared & {"GND"})
                    if score > best_score:
                        best, best_score = hub, score
                if best is not None:
                    pairs.append((i, best))
        return pairs

    def _find_diff_pairs(self):
        names = {name for name, _ in self.b.nets}
        pairs = []
        for name in names:
            for suffix in ("_P", "+", "P"):
                if name.endswith(suffix):
                    mate = name[: -len(suffix)] + suffix.replace("P", "N")
                    if mate in names:
                        pairs.append((name, mate))
        return pairs

    # -- geometry helpers; state = list of [x, y, rot_idx] for ALL components
    def pin_pos(self, state, ci, pin_id):
        x, y, rot = state[ci]
        dx, dy = self.b.components[ci].pin_offset(pin_id, rot)
        return x + dx, y + dy

    def hpwl(self, state, weighted=False, signal_only=False):
        total = 0.0
        for name, pins in self.b.nets:
            if len(pins) < 2:
                continue
            if signal_only and name.upper() in POWER_NETS:
                continue
            pts = [self.pin_pos(state, ci, pid) for ci, pid in pins]
            span = (max(p[0] for p in pts) - min(p[0] for p in pts)) + (
                max(p[1] for p in pts) - min(p[1] for p in pts)
            )
            total += span * (net_weight(name) if weighted else 1.0)
        return total

    def _pair_penalty(self, state, i, j):
        a, bb = self.b.components[i], self.b.components[j]
        if a.side != bb.side:
            return 0.0
        wa, ha = a.dims(state[i][2])
        wb, hb = bb.dims(state[j][2])
        ox = (wa + wb) / 2 + self.eff_clearance - abs(state[i][0] - state[j][0])
        oy = (ha + hb) / 2 + self.eff_clearance - abs(state[i][1] - state[j][1])
        if ox > 0 and oy > 0:
            return 10.0 * min(ox, oy) + 2.0 * ox * oy
        return 0.0

    def _boundary_penalty(self, state, i):
        w, h = self.b.components[i].dims(state[i][2])
        x, y = state[i][0], state[i][1]
        excess = (
            max(0.0, self.b.x0 - (x - w / 2))
            + max(0.0, (x + w / 2) - self.b.x1)
            + max(0.0, self.b.y0 - (y - h / 2))
            + max(0.0, (y + h / 2) - self.b.y1)
        )
        return 20.0 * excess + 5.0 * excess * excess

    def _relation_penalty_for(self, state, i):
        pen = 0.0
        for cap, hub in self.decap_pairs:
            if i in (cap, hub):
                d = math.dist(state[cap][:2], state[hub][:2])
                pen += 0.15 * max(0.0, d - 9.0)
        if i in self.connectors:
            w, h = self.b.components[i].dims(state[i][2])
            x, y = state[i][0], state[i][1]
            edge_gap = min(
                (x - w / 2) - self.b.x0,
                self.b.x1 - (x + w / 2),
                (y - h / 2) - self.b.y0,
                self.b.y1 - (y + h / 2),
            )
            pen += 0.5 * max(0.0, edge_gap)
        for a in self.thermal:
            for bb in self.thermal:
                if a < bb and i in (a, bb):
                    d = math.dist(state[a][:2], state[bb][:2])
                    pen += 0.3 * max(0.0, 16.0 - d)
        if self.hubs and i == self.hubs[0]:
            cx, cy = (self.b.x0 + self.b.x1) / 2, (self.b.y0 + self.b.y1) / 2
            pen += 0.02 * math.dist(state[i][:2], (cx, cy))
        return pen

    def _terms_for(self, state, i):
        """Energy terms involving component i (for delta evaluation)."""
        total = self._boundary_penalty(state, i) + self._relation_penalty_for(state, i)
        for ni in self.nets_of[i]:
            name, pins = self.b.nets[ni]
            if len(pins) >= 2:
                pts = [self.pin_pos(state, ci, pid) for ci, pid in pins]
                total += net_weight(name) * (
                    (max(p[0] for p in pts) - min(p[0] for p in pts))
                    + (max(p[1] for p in pts) - min(p[1] for p in pts))
                )
        for j in range(len(self.b.components)):
            if j != i:
                total += self._pair_penalty(state, i, j)
        return total

    # ------------------------------------------------------------ generation
    def initial_state(self, rng: random.Random):
        b = self.b
        state = [[c.human_x, c.human_y, int(round(c.human_rot / 90)) % 4] for c in b.components]
        cx, cy = (b.x0 + b.x1) / 2, (b.y0 + b.y1) / 2
        placed_hubs = {}
        for k, hub in enumerate(self.hubs):
            if k == 0:
                x, y = cx + rng.gauss(0, 4), cy + rng.gauss(0, 4)
            else:
                ang = rng.uniform(0, 2 * math.pi)
                r = 0.30 * min(b.width, b.height) * rng.uniform(0.7, 1.15)
                x, y = cx + r * math.cos(ang), cy + r * math.sin(ang)
            state[hub] = [x, y, rng.randrange(4)]
            placed_hubs[hub] = (x, y)
        for i in self.connectors:
            if i in placed_hubs:
                continue
            edge = rng.randrange(4)
            t = rng.uniform(0.12, 0.88)
            inset = rng.uniform(2.0, 5.0)
            if edge == 0:
                x, y = b.x0 + t * b.width, b.y0 + inset
            elif edge == 1:
                x, y = b.x0 + t * b.width, b.y1 - inset
            elif edge == 2:
                x, y = b.x0 + inset, b.y0 + t * b.height
            else:
                x, y = b.x1 - inset, b.y0 + t * b.height
            state[i] = [x, y, rng.randrange(4)]
        # passives: device-centre prior -- sample around a connected hub
        neighbours = {i: set() for i in self.movable}
        for _name, pins in b.nets:
            comps = {ci for ci, _ in pins}
            for ci in comps:
                if ci in neighbours:
                    neighbours[ci] |= comps
        for i in self.movable:
            if i in placed_hubs or i in self.connectors:
                continue
            hub_neighbours = [h for h in neighbours[i] if h in placed_hubs]
            if hub_neighbours and rng.random() < 0.75:
                hx, hy = placed_hubs[rng.choice(hub_neighbours)]
                x, y = hx + rng.gauss(0, 9), hy + rng.gauss(0, 9)
            else:
                x = rng.uniform(b.x0 + 3, b.x1 - 3)
                y = rng.uniform(b.y0 + 3, b.y1 - 3)
            state[i] = [x, y, rng.randrange(4)]
        for i in self.movable:
            self._clamp(state, i)
        return state

    def _clamp(self, state, i):
        w, h = self.b.components[i].dims(state[i][2])
        state[i][0] = min(max(state[i][0], self.b.x0 + w / 2), self.b.x1 - w / 2)
        state[i][1] = min(max(state[i][1], self.b.y0 + h / 2), self.b.y1 - h / 2)

    def force_relax(self, state, iterations=220):
        b = self.b
        for step in range(iterations):
            forces = {i: [0.0, 0.0] for i in self.movable}
            for name, pins in b.nets:
                if len(pins) < 2:
                    continue
                pts = [(ci, self.pin_pos(state, ci, pid)) for ci, pid in pins]
                mx = sum(p[1][0] for p in pts) / len(pts)
                my = sum(p[1][1] for p in pts) / len(pts)
                k = 0.06 * net_weight(name) / math.sqrt(len(pins))
                for ci, (px, py) in pts:
                    if ci in forces:
                        forces[ci][0] += k * (mx - px)
                        forces[ci][1] += k * (my - py)
            for a_idx, i in enumerate(self.movable):
                for j in self.movable[a_idx + 1 :]:
                    self._repulsion(state, i, j, forces)
                for j in self.locked:
                    self._repulsion(state, i, j, forces)
            for cap, hub in self.decap_pairs:
                d = math.dist(state[cap][:2], state[hub][:2])
                if d > 9.0 and cap in forces:
                    forces[cap][0] += 0.02 * (state[hub][0] - state[cap][0])
                    forces[cap][1] += 0.02 * (state[hub][1] - state[cap][1])
            decay = 1.0 - 0.6 * step / iterations
            for i in self.movable:
                fx, fy = forces[i]
                norm = math.hypot(fx, fy)
                if norm > 0.6:
                    fx, fy = fx / norm * 0.6, fy / norm * 0.6
                state[i][0] += fx * decay
                state[i][1] += fy * decay
                self._clamp(state, i)
        return state

    def _repulsion(self, state, i, j, forces):
        a, bb = self.b.components[i], self.b.components[j]
        if a.side != bb.side:
            return
        wa, ha = a.dims(state[i][2])
        wb, hb = bb.dims(state[j][2])
        dx, dy = state[i][0] - state[j][0], state[i][1] - state[j][1]
        ox = (wa + wb) / 2 + self.eff_clearance - abs(dx)
        oy = (ha + hb) / 2 + self.eff_clearance - abs(dy)
        if ox <= 0 or oy <= 0:
            return
        if ox < oy:
            push = 0.5 * ox * (1 if dx >= 0 else -1)
            forces[i][0] += push
            if j in forces:
                forces[j][0] -= push
        else:
            push = 0.5 * oy * (1 if dy >= 0 else -1)
            forces[i][1] += push
            if j in forces:
                forces[j][1] -= push

    def anneal(self, state, rng: random.Random, moves=30000):
        for step in range(moves):
            frac = step / moves
            temp = 2.5 * (0.02 / 2.5) ** frac
            sigma = 4.0 * (0.15 / 4.0) ** frac
            i = rng.choice(self.movable)
            old = state[i][:]
            before = self._terms_for(state, i)
            r = rng.random()
            if r < 0.08:
                state[i][2] = (state[i][2] + rng.choice((1, 3))) % 4
            elif r < 0.10:
                state[i][0] = rng.uniform(self.b.x0 + 3, self.b.x1 - 3)
                state[i][1] = rng.uniform(self.b.y0 + 3, self.b.y1 - 3)
            else:
                state[i][0] += rng.gauss(0, sigma)
                state[i][1] += rng.gauss(0, sigma)
            self._clamp(state, i)
            delta = self._terms_for(state, i) - before
            if delta > 0 and rng.random() >= math.exp(-delta / max(temp, 1e-9)):
                state[i] = old
        return state

    def legalize(self, state, rng: random.Random, max_iter=3000):
        """Force-field separation until no bbox clearance violation remains."""
        for _ in range(max_iter):
            moved = False
            pairs = [(i, j) for k, i in enumerate(self.movable) for j in self.movable[k + 1 :]]
            pairs += [(i, j) for i in self.movable for j in self.locked]
            rng.shuffle(pairs)
            for i, j in pairs:
                a, bb = self.b.components[i], self.b.components[j]
                if a.side != bb.side:
                    continue
                wa, ha = a.dims(state[i][2])
                wb, hb = bb.dims(state[j][2])
                dx, dy = state[i][0] - state[j][0], state[i][1] - state[j][1]
                ox = (wa + wb) / 2 + self.eff_clearance - abs(dx)
                oy = (ha + hb) / 2 + self.eff_clearance - abs(dy)
                if ox <= 0 or oy <= 0:
                    continue
                moved = True
                # heavier / larger part moves less; locked part never moves
                wi = 1.0 / math.sqrt(a.area)
                wj = 0.0 if bb.locked else 1.0 / math.sqrt(bb.area)
                total_w = wi + wj
                if ox < oy:
                    sign = 1 if dx >= 0 else -1
                    state[i][0] += sign * ox * wi / total_w
                    state[j][0] -= sign * ox * wj / total_w
                else:
                    sign = 1 if dy >= 0 else -1
                    state[i][1] += sign * oy * wi / total_w
                    state[j][1] -= sign * oy * wj / total_w
                self._clamp(state, i)
                if not bb.locked:
                    self._clamp(state, j)
            if not moved:
                break
        return state

    def polish(self, state, rng: random.Random, moves=6000):
        """Hill-climb that never reintroduces a geometric violation."""
        for step in range(moves):
            sigma = 1.2 * (0.05 / 1.2) ** (step / moves)
            i = rng.choice(self.movable)
            old = state[i][:]
            before = self._terms_for(state, i)
            if rng.random() < 0.05:
                state[i][2] = (state[i][2] + rng.choice((1, 3))) % 4
            else:
                state[i][0] += rng.gauss(0, sigma)
                state[i][1] += rng.gauss(0, sigma)
            self._clamp(state, i)
            # _pair_penalty > 0 exactly when a clearance violation exists
            if any(self._pair_penalty(state, i, j) > 0 for j in range(len(self.b.components)) if j != i):
                state[i] = old
                continue
            if self._terms_for(state, i) > before:
                state[i] = old
        return state

    def generate(self, seed: int):
        rng = random.Random(seed)
        state = self.initial_state(rng)
        state = self.force_relax(state)
        state = self.anneal(state, rng)
        state = self.legalize(state, rng)
        state = self.polish(state, rng)
        return state

    # ------------------------------------------------------------ evaluation
    def geometric_violations(self, state):
        """Approximate DRC: bbox clearance + board-edge containment only."""
        violations = []
        n = len(self.b.components)
        for i in range(n):
            a = self.b.components[i]
            w, h = a.dims(state[i][2])
            x, y = state[i][0], state[i][1]
            if x - w / 2 < self.b.x0 - 1e-9 or x + w / 2 > self.b.x1 + 1e-9 or \
               y - h / 2 < self.b.y0 - 1e-9 or y + h / 2 > self.b.y1 + 1e-9:
                violations.append(f"{a.ref}:outside-board")
            for j in range(i + 1, n):
                bb = self.b.components[j]
                if a.side != bb.side:
                    continue
                wb, hb = bb.dims(state[j][2])
                ox = (w + wb) / 2 + self.b.clearance_mm - abs(x - state[j][0])
                oy = (h + hb) / 2 + self.b.clearance_mm - abs(y - state[j][1])
                if ox > 1e-9 and oy > 1e-9:
                    violations.append(f"{a.ref}-{bb.ref}:clearance")
        return violations

    def human_state(self):
        return [
            [c.human_x, c.human_y, int(round(c.human_rot / 90)) % 4]
            for c in self.b.components
        ]


def write_dsn_with_placement(source: Path, board: Board, state, dest: Path):
    """Copy a DSN, replacing movable placements with a candidate state.

    Only the (place REF x y side rot ...) coordinates change; library,
    network, boundary and rules are byte-identical to the source, so the
    result can go straight to Freerouting for self-consistency filtering.
    """
    text = source.read_text(errors="ignore")
    for i, comp in enumerate(board.components):
        if comp.locked:
            continue
        rot_deg = state[i][2] * 90
        rcx, rcy = rotate_xy(comp.local_cx, comp.local_cy, rot_deg)
        origin_x = int(round((state[i][0] - rcx) * 1000))
        origin_y = int(round((state[i][1] - rcy) * 1000))
        pattern = re.compile(
            r"(\(place\s+" + re.escape(comp.ref) + r"\s+)-?[\d.]+\s+-?[\d.]+(\s+"
            + comp.side + r"\s+)-?[\d.]+"
        )
        text, count = pattern.subn(
            rf"\g<1>{origin_x} {origin_y}\g<2>{rot_deg}", text, count=1
        )
        if count != 1:
            raise ValueError(f"placement for {comp.ref} not found in DSN")
    dest.write_text(text)


def spearman(xs, ys):
    def ranks(vals):
        order = sorted(range(len(vals)), key=lambda i: vals[i])
        out = [0.0] * len(vals)
        for rank, i in enumerate(order):
            out[i] = rank
        return out

    rx, ry = ranks(xs), ranks(ys)
    mx, my = statistics.mean(rx), statistics.mean(ry)
    num = sum((a - mx) * (b - my) for a, b in zip(rx, ry))
    den = math.sqrt(sum((a - mx) ** 2 for a in rx) * sum((b - my) ** 2 for b in ry))
    return num / den if den else float("nan")


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dsn", required=True, help="path to unrouted.dsn")
    ap.add_argument("--candidates", type=int, default=20)
    ap.add_argument("--seed", type=int, default=0, help="first seed; candidate k uses seed+k")
    ap.add_argument("--out", help="write full JSON result here")
    ap.add_argument(
        "--write-dsn-dir",
        help="also write each candidate as a DSN (placement replaced) here, "
        "for Freerouting self-consistency filtering",
    )
    args = ap.parse_args(argv)

    board = parse_dsn(Path(args.dsn))
    sampler = Sampler(board)
    human = sampler.human_state()
    human_hpwl = sampler.hpwl(human)
    human_signal_hpwl = sampler.hpwl(human, signal_only=True)
    human_violations = sampler.geometric_violations(human)

    candidates = []
    for k in range(args.candidates):
        state = sampler.generate(args.seed + k)
        violations = sampler.geometric_violations(state)
        candidates.append(
            {
                "seed": args.seed + k,
                "hpwl_mm": sampler.hpwl(state),
                "signal_hpwl_mm": sampler.hpwl(state, signal_only=True),
                "violations": violations,
                "placement": {
                    board.components[i].ref: {
                        "x": round(state[i][0] - board.x0, 3),
                        "y": round(state[i][1] - board.y0, 3),
                        "rot_deg": state[i][2] * 90,
                    }
                    for i in sampler.movable
                },
                "_state": state,
            }
        )

    hpwls = [c["hpwl_mm"] for c in candidates]
    signal_hpwls = [c["signal_hpwl_mm"] for c in candidates]

    # ensemble consistency -> per-component confidence prototype
    per_component = {}
    for i in sampler.movable:
        comp = board.components[i]
        xs = [c["_state"][i][0] for c in candidates]
        ys = [c["_state"][i][1] for c in candidates]
        std = math.sqrt(statistics.pvariance(xs) + statistics.pvariance(ys))
        rots = [c["_state"][i][2] % 2 for c in candidates]  # axis, ignoring flip
        axis_agreement = max(rots.count(0), rots.count(1)) / len(rots)
        mean_x, mean_y = statistics.mean(xs), statistics.mean(ys)
        per_component[comp.ref] = {
            "position_std_mm": round(std, 3),
            "confidence_0_100": round(100.0 * math.exp(-std / 8.0), 1),
            "axis_agreement": round(axis_agreement, 3),
            "mean_distance_to_human_mm": round(
                statistics.mean(
                    math.dist(c["_state"][i][:2], (comp.human_x, comp.human_y))
                    for c in candidates
                ),
                3,
            ),
            "ensemble_mean_offset_from_human_mm": round(
                math.dist((mean_x, mean_y), (comp.human_x, comp.human_y)), 3
            ),
        }
    stds = [v["position_std_mm"] for v in per_component.values()]
    confs = [v["confidence_0_100"] for v in per_component.values()]
    dists = [v["mean_distance_to_human_mm"] for v in per_component.values()]

    result = {
        "board": board.name,
        "layers": board.layers,
        "board_size_mm": [round(board.width, 2), round(board.height, 2)],
        "clearance_rule_mm": board.clearance_mm,
        "placed_components": len(board.components) + len(board.excluded),
        "movable_components": len(sampler.movable),
        "locked_components": [board.components[i].ref for i in sampler.locked],
        "excluded_graphic_components": board.excluded,
        "nets": len(board.nets),
        "hubs": [board.components[i].ref for i in sampler.hubs],
        "connectors": [board.components[i].ref for i in sampler.connectors],
        "decap_pairs": [
            [board.components[a].ref, board.components[b].ref]
            for a, b in sampler.decap_pairs
        ],
        "thermal_components": [board.components[i].ref for i in sampler.thermal],
        "diff_pairs_detected": sampler.diff_pairs,
        "human": {
            "hpwl_mm": round(human_hpwl, 2),
            "signal_hpwl_mm": round(human_signal_hpwl, 2),
            "geometric_violations": human_violations,
        },
        "candidates": [
            {k: v for k, v in c.items() if k != "_state"} for c in candidates
        ],
        "summary": {
            "candidate_count": len(candidates),
            "zero_violation_candidates": sum(1 for c in candidates if not c["violations"]),
            "hpwl_median_mm": round(statistics.median(hpwls), 2),
            "hpwl_min_mm": round(min(hpwls), 2),
            "hpwl_max_mm": round(max(hpwls), 2),
            "hpwl_median_ratio_vs_human": round(statistics.median(hpwls) / human_hpwl, 3),
            "hpwl_best_ratio_vs_human": round(min(hpwls) / human_hpwl, 3),
            "signal_hpwl_median_ratio_vs_human": round(
                statistics.median(signal_hpwls) / human_signal_hpwl, 3
            ),
            "mean_position_std_mm": round(statistics.mean(stds), 3),
            "median_position_std_mm": round(statistics.median(stds), 3),
            "mean_confidence_0_100": round(statistics.mean(confs), 1),
            "spearman_confidence_vs_distance_to_human": round(
                spearman(confs, dists), 3
            ),
        },
        "per_component_consistency": per_component,
    }
    if args.write_dsn_dir:
        out_dir = Path(args.write_dsn_dir)
        out_dir.mkdir(parents=True, exist_ok=True)
        for c in candidates:
            write_dsn_with_placement(
                Path(args.dsn), board, c["_state"], out_dir / f"candidate_seed{c['seed']}.dsn"
            )
    print(json.dumps({k: v for k, v in result.items() if k != "candidates"}, indent=2, ensure_ascii=False))
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2, ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

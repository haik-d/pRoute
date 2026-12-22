#!/usr/bin/env python3
"""Self-consistency filtering + symmetry-aligned confidence, on top of
ensemble_sampler candidates.

Part 1 (filtering): route EVERY candidate with Freerouting (optimizer off,
per-candidate timeout), then correlate pre-routing filter scores (HPWL
variants + congestion proxies) with the actual routing outcome (completion,
routed length, bends, vias, violations).  Compare top-k filtered subsets
against the unfiltered pool.

Part 2 (confidence): the raw per-component position std across candidates
mixes global board symmetry (this board is square with D4-symmetric mounting
holes) and equivalent-device swaps (identical footprint + identical pin-net
signature, e.g. parallel decoupling caps) with genuine uncertainty.  Align
each candidate to the ensemble mean over the 8 dihedral transforms and
equivalent-device permutations, then recompute std / confidence.  Cluster
candidates under the same symmetry-invariant distance.  Report high- vs
low-confidence distance-to-human, a reliability table, ECE, and temperature
scaling (in-sample and leave-one-out).

Usage:
    python3 self_consistency_filter.py \
        --dsn board/unrouted.dsn --candidates-json result.json \
        --work-dir /tmp/filter_run \
        --java /path/to/java --freerouting-jar freerouting-2.6.0.jar \
        --timeout 240 --out filter_result.json

--candidates-json is the --out file of ensemble_sampler.py.  Candidate DSNs,
SES files and router logs land in --work-dir (dsn/, ses/, logs/); existing
SES/log pairs are reused unless --reroute is given.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import random
import re
import statistics
import subprocess
import sys
import time
from collections import defaultdict
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent))
from ensemble_sampler import (  # noqa: E402
    POWER_NETS,
    Sampler,
    children,
    net_weight,
    parse_dsn,
    parse_sexpr,
    spearman,
    tokenize,
    write_dsn_with_placement,
)

# ---------------------------------------------------------------- statistics


def pearson(xs, ys):
    mx, my = statistics.mean(xs), statistics.mean(ys)
    num = sum((a - mx) * (b - my) for a, b in zip(xs, ys))
    den = math.sqrt(sum((a - mx) ** 2 for a in xs) * sum((b - my) ** 2 for b in ys))
    return num / den if den else float("nan")


def perm_p_spearman(xs, ys, n_perm=20000, seed=0):
    """Two-sided permutation p-value for Spearman rho."""
    obs = abs(spearman(xs, ys))
    if math.isnan(obs):
        return float("nan")
    rng = random.Random(seed)
    ys = list(ys)
    hits = 0
    for _ in range(n_perm):
        rng.shuffle(ys)
        if abs(spearman(xs, ys)) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (n_perm + 1)


def corr_pair(xs, ys):
    pairs = [(x, y) for x, y in zip(xs, ys) if x is not None and y is not None]
    if len(pairs) < 4 or len({p[1] for p in pairs}) < 2 or len({p[0] for p in pairs}) < 2:
        return {"n": len(pairs), "pearson": None, "spearman": None,
                "spearman_perm_p": None, "note": "zero variance or too few points"}
    a = [p[0] for p in pairs]
    b = [p[1] for p in pairs]
    return {
        "n": len(pairs),
        "pearson": round(pearson(a, b), 3),
        "spearman": round(spearman(a, b), 3),
        "spearman_perm_p": round(perm_p_spearman(a, b), 4),
    }


# ---------------------------------------------------------------- filter scores


def net_bboxes(sampler, state):
    out = []
    for name, pins in sampler.b.nets:
        if len(pins) < 2:
            continue
        pts = [sampler.pin_pos(state, ci, pid) for ci, pid in pins]
        out.append((name, min(p[0] for p in pts), min(p[1] for p in pts),
                    max(p[0] for p in pts), max(p[1] for p in pts), pts))
    return out


def congestion_scores(sampler, state, cell=1.0):
    """Grid congestion proxies computed from net bounding boxes / pins."""
    b = sampler.b
    nx = max(1, int(math.ceil(b.width / cell)))
    ny = max(1, int(math.ceil(b.height / cell)))
    overlap = [[0.0] * nx for _ in range(ny)]   # weighted #net bboxes per cell
    rudy = [[0.0] * nx for _ in range(ny)]      # RUDY-style demand per cell
    for name, x0, y0, x1, y1, _pts in net_bboxes(sampler, state):
        w = net_weight(name)
        area = max((x1 - x0) * (y1 - y0), 1.0)
        dens = w * ((x1 - x0) + (y1 - y0)) / area  # half-perimeter / area
        ix0 = max(0, int((x0 - b.x0) / cell)); ix1 = min(nx - 1, int((x1 - b.x0) / cell))
        iy0 = max(0, int((y0 - b.y0) / cell)); iy1 = min(ny - 1, int((y1 - b.y0) / cell))
        for iy in range(iy0, iy1 + 1):
            for ix in range(ix0, ix1 + 1):
                overlap[iy][ix] += w
                rudy[iy][ix] += dens
    flat_o = sorted(v for row in overlap for v in row)
    flat_r = sorted(v for row in rudy for v in row)

    def pct(flat, q):
        return flat[min(len(flat) - 1, int(q * len(flat)))]

    # pin density: max pins inside any 5x5 mm window (1 mm steps)
    pins = []
    for i in sampler.movable:
        for pid in b.components[i].pins:
            pins.append(sampler.pin_pos(state, i, pid))
    pin_max = 0
    for gx in range(nx - 4):
        for gy in range(ny - 4):
            lo_x, lo_y = b.x0 + gx * cell, b.y0 + gy * cell
            cnt = sum(1 for px, py in pins
                      if lo_x <= px < lo_x + 5 and lo_y <= py < lo_y + 5)
            pin_max = max(pin_max, cnt)
    return {
        "bbox_overlap_mean_sq": round(statistics.mean(v * v for v in flat_o), 3),
        "bbox_overlap_p95": round(pct(flat_o, 0.95), 3),
        "bbox_overlap_max": round(flat_o[-1], 3),
        "rudy_mean": round(statistics.mean(flat_r), 4),
        "rudy_p95": round(pct(flat_r, 0.95), 4),
        "rudy_max": round(flat_r[-1], 4),
        "pin_density_5mm_max": pin_max,
    }


def mst_crossings(sampler, state):
    """Crossings between MST segments of different signal nets."""
    segs = []  # (net_idx, p, q)
    for ni, (name, pins) in enumerate(sampler.b.nets):
        if len(pins) < 2 or name.upper() in POWER_NETS:
            continue
        pts = [sampler.pin_pos(state, ci, pid) for ci, pid in pins]
        in_tree = [0]
        rest = set(range(1, len(pts)))
        while rest:
            best = min(((math.dist(pts[i], pts[j]), i, j)
                        for i in in_tree for j in rest))
            segs.append((ni, pts[best[1]], pts[best[2]]))
            in_tree.append(best[2])
            rest.discard(best[2])

    def orient(a, b, c):
        return (b[0] - a[0]) * (c[1] - a[1]) - (b[1] - a[1]) * (c[0] - a[0])

    def crosses(p1, p2, p3, p4):
        d1, d2 = orient(p3, p4, p1), orient(p3, p4, p2)
        d3, d4 = orient(p1, p2, p3), orient(p1, p2, p4)
        return ((d1 > 0) != (d2 > 0)) and ((d3 > 0) != (d4 > 0)) \
            and d1 and d2 and d3 and d4

    n = 0
    for i in range(len(segs)):
        for j in range(i + 1, len(segs)):
            if segs[i][0] != segs[j][0] and crosses(
                    segs[i][1], segs[i][2], segs[j][1], segs[j][2]):
                n += 1
    return n


def filter_scores(sampler, state):
    scores = {
        "hpwl_mm": round(sampler.hpwl(state), 2),
        "signal_hpwl_mm": round(sampler.hpwl(state, signal_only=True), 2),
        "weighted_hpwl_mm": round(sampler.hpwl(state, weighted=True), 2),
        "mst_crossings": mst_crossings(sampler, state),
        # geometric (bbox clearance / board edge) violations of the
        # placement itself; zero on loose boards, nonzero once the
        # sampler can no longer legalise a dense board
        "geometric_violations": len(sampler.geometric_violations(state)),
    }
    scores.update(congestion_scores(sampler, state))
    return scores


# ---------------------------------------------------------------- routing


def parse_ses(path: Path):
    """Routed length / bends / vias from a Freerouting SES file.

    SES resolution here is (resolution um 10): coordinates are 0.1 um units,
    so mm = coord / 10000 (wire width 5080 -> 0.508 mm, sanity anchor).
    """
    root = parse_sexpr(tokenize(path.read_text(errors="ignore")))
    routes = children(root, "routes")[0]
    network = children(routes, "network_out")[0]
    length = 0.0
    bends = 0
    vias = 0
    wires = 0
    for net in children(network, "net"):
        for wire in children(net, "wire"):
            for p in children(wire, "path"):
                coords = [float(v) / 10000.0 for v in p[3:]]
                pts = list(zip(coords[0::2], coords[1::2]))
                wires += 1
                bends += max(0, len(pts) - 2)
                length += sum(math.dist(pts[i], pts[i + 1])
                              for i in range(len(pts) - 1))
        vias += len(children(net, "via"))
    return {"routed_length_mm": round(length, 2), "bends": bends,
            "vias": vias, "wire_segments": wires}


def parse_log(text: str):
    base = re.search(r"baseline score [\d.]+ for (\d+) unrouted items", text)
    finals = re.findall(r"final score: ([\d.]+) \((\d+) unrouted and (\d+) violations\)", text)
    out = {"baseline_unrouted_items": int(base.group(1)) if base else None}
    if finals:
        score, unrouted, violations = finals[-1]
        out.update({"router_score": float(score), "unrouted": int(unrouted),
                    "violations": int(violations)})
    return out


def route_one(java, jar, dsn: Path, ses: Path, log: Path, timeout, reroute):
    if ses.exists() and log.exists() and not reroute:
        return {"wall_s": None, "rc": "cached", "timed_out": False}
    cmd = [java, "-Xmx768m", "-jar", jar,
           "--gui.enabled=false", "--feature_flags.offline_mode=true",
           "--router.optimizer.enabled=false",
           "-de", str(dsn), "-do", str(ses)]
    t0 = time.time()
    timed_out = False
    with open(log, "wb") as fh:
        try:
            proc = subprocess.run(cmd, stdout=fh, stderr=subprocess.STDOUT,
                                  timeout=timeout)
            rc = proc.returncode
        except subprocess.TimeoutExpired:
            rc, timed_out = "TIMEOUT", True
    return {"wall_s": round(time.time() - t0, 2), "rc": rc,
            "timed_out": timed_out}


# ---------------------------------------------------------------- alignment

# Dihedral group D4 as (a, b, c, d): (x, y) -> (a*x + b*y, c*x + d*y),
# applied about the board centre.  Valid only for a square board whose
# locked parts are D4-symmetric (checked in main()).
D4 = [
    ("identity", (1, 0, 0, 1)),
    ("rot90", (0, -1, 1, 0)),
    ("rot180", (-1, 0, 0, -1)),
    ("rot270", (0, 1, -1, 0)),
    ("mirror_x", (-1, 0, 0, 1)),
    ("mirror_y", (1, 0, 0, -1)),
    ("transpose", (0, 1, 1, 0)),
    ("anti_transpose", (0, -1, -1, 0)),
]


def apply_d4(pos, mat, centre):
    a, b, c, d = mat
    cx, cy = centre
    return {ref: (cx + a * (x - cx) + b * (y - cy),
                  cy + c * (x - cx) + d * (y - cy))
            for ref, (x, y) in pos.items()}


def equivalent_classes(board, movable_idx):
    """Same image, same side, identical pin->net signature: freely swappable."""
    pin_net = {}
    for name, pins in board.nets:
        for ci, pid in pins:
            pin_net[(ci, pid)] = name
    groups = defaultdict(list)
    for i in movable_idx:
        comp = board.components[i]
        sig = (comp.image, comp.side,
               tuple(sorted((pid, pin_net.get((i, pid), "?"))
                            for pid in comp.pins)))
        groups[sig].append(comp.ref)
    return [refs for refs in groups.values() if len(refs) > 1]


def assign_equivalents(pos, target, classes):
    """Relabel positions within each equivalence class to best match target.

    Returns (relabeled_pos, total_squared_distance_to_target)."""
    out = dict(pos)
    for refs in classes:
        best_perm, best_cost = None, None
        for perm in itertools.permutations(refs):
            cost = sum((pos[src][0] - target[dst][0]) ** 2
                       + (pos[src][1] - target[dst][1]) ** 2
                       for src, dst in zip(perm, refs))
            if best_cost is None or cost < best_cost:
                best_perm, best_cost = perm, cost
        for src, dst in zip(best_perm, refs):
            out[dst] = pos[src]
    total = sum((out[r][0] - target[r][0]) ** 2
                + (out[r][1] - target[r][1]) ** 2 for r in target)
    return out, total


def align_to(pos, target, centre, classes, use_d4=True, use_swap=True):
    mats = D4 if use_d4 else D4[:1]
    best = None
    for name, mat in mats:
        moved = apply_d4(pos, mat, centre)
        if use_swap and classes:
            moved, cost = assign_equivalents(moved, target, classes)
        else:
            cost = sum((moved[r][0] - target[r][0]) ** 2
                       + (moved[r][1] - target[r][1]) ** 2 for r in target)
        if best is None or cost < best[2]:
            best = (moved, name, cost)
    return best  # (aligned_pos, transform_name, sq_cost)


def ensemble_mean(positions, refs):
    return {r: (statistics.mean(p[r][0] for p in positions),
                statistics.mean(p[r][1] for p in positions)) for r in refs}


def align_ensemble(positions, refs, centre, classes, use_d4=True,
                   use_swap=True, iters=20):
    """Iteratively align every candidate to the running ensemble mean."""
    aligned = [dict(p) for p in positions]
    transforms = ["identity"] * len(positions)
    for _ in range(iters):
        mean = ensemble_mean(aligned, refs)
        new_aligned, new_transforms = [], []
        for p in positions:
            moved, name, _ = align_to(p, mean, centre, classes,
                                      use_d4, use_swap)
            new_aligned.append(moved)
            new_transforms.append(name)
        if new_transforms == transforms and all(
                new_aligned[i] == aligned[i] for i in range(len(aligned))):
            aligned, transforms = new_aligned, new_transforms
            break
        aligned, transforms = new_aligned, new_transforms
    return aligned, transforms


def per_component_std(positions, refs):
    out = {}
    for r in refs:
        xs = [p[r][0] for p in positions]
        ys = [p[r][1] for p in positions]
        out[r] = math.sqrt(statistics.pvariance(xs) + statistics.pvariance(ys))
    return out


def invariant_distance(pos_a, pos_b, refs, centre, classes):
    """RMS per-component distance minimised over D4 + equivalent swaps."""
    _, _, cost = align_to(pos_a, pos_b, centre, classes)
    return math.sqrt(cost / len(refs))


def k_medoids(dist, k, seed=0, restarts=50):
    n = len(dist)
    rng = random.Random(seed)
    best = None
    for _ in range(restarts):
        medoids = rng.sample(range(n), k)
        for _ in range(100):
            assign = [min(medoids, key=lambda m: dist[i][m]) for i in range(n)]
            new_medoids = []
            for m in medoids:
                members = [i for i in range(n) if assign[i] == m]
                if not members:
                    new_medoids.append(m)
                    continue
                new_medoids.append(min(
                    members, key=lambda c: sum(dist[c][i] for i in members)))
            if sorted(new_medoids) == sorted(medoids):
                medoids = new_medoids
                break
            medoids = new_medoids
        assign = [min(medoids, key=lambda m: dist[i][m]) for i in range(n)]
        cost = sum(dist[i][assign[i]] for i in range(n))
        if best is None or cost < best[0]:
            best = (cost, sorted(medoids), assign)
    return best  # cost, medoids, assignment (medoid index per point)


def silhouette(dist, assign):
    n = len(dist)
    clusters = defaultdict(list)
    for i, a in enumerate(assign):
        clusters[a].append(i)
    if len(clusters) < 2:
        return float("nan")
    vals = []
    for i in range(n):
        own = [j for j in clusters[assign[i]] if j != i]
        a = statistics.mean(dist[i][j] for j in own) if own else 0.0
        b = min(statistics.mean(dist[i][j] for j in members)
                for m, members in clusters.items() if m != assign[i])
        vals.append((b - a) / max(a, b) if max(a, b) else 0.0)
    return statistics.mean(vals)


# ---------------------------------------------------------------- confidence


def ece_and_table(probs, labels, n_bins=5):
    """Quantile-binned reliability table + ECE (labels are 0/1)."""
    order = sorted(range(len(probs)), key=lambda i: probs[i])
    # contiguous quantile bins over sorted confidence
    bins = [order[round(i * len(order) / n_bins):
                  round((i + 1) * len(order) / n_bins)]
            for i in range(n_bins)]
    table, ece = [], 0.0
    for idxs in bins:
        mp = statistics.mean(probs[i] for i in idxs)
        obs = statistics.mean(labels[i] for i in idxs)
        ece += len(idxs) / len(probs) * abs(mp - obs)
        table.append({"n": len(idxs), "mean_confidence": round(mp, 3),
                      "observed_rate": round(obs, 3),
                      "confidence_range": [round(min(probs[i] for i in idxs), 3),
                                           round(max(probs[i] for i in idxs), 3)]})
    return round(ece, 4), table


def _logit(p):
    p = min(max(p, 1e-9), 1 - 1e-9)
    return math.log(p / (1 - p))


def _sigmoid(z):
    return 1.0 / (1.0 + math.exp(-z))


def _nll(probs, labels):
    return -statistics.mean(
        y * math.log(max(p, 1e-12)) + (1 - y) * math.log(max(1 - p, 1e-12))
        for p, y in zip(probs, labels))


def _brier(probs, labels):
    return statistics.mean((p - y) ** 2 for p, y in zip(probs, labels))


def fit_temperature(probs, labels):
    """Grid-search T for p_T = sigmoid(logit(p)/T) minimising NLL."""
    best = None
    for k in range(-60, 61):
        temp = math.exp(k * 0.05)
        scaled = [_sigmoid(_logit(p) / temp) for p in probs]
        nll = _nll(scaled, labels)
        if best is None or nll < best[1]:
            best = (temp, nll)
    return best[0]


def auc(probs, labels):
    pos = [p for p, y in zip(probs, labels) if y == 1]
    neg = [p for p, y in zip(probs, labels) if y == 0]
    if not pos or not neg:
        return None
    wins = sum(1.0 if a > b else 0.5 if a == b else 0.0
               for a in pos for b in neg)
    return round(wins / (len(pos) * len(neg)), 3)


def calibration(probs, labels):
    temp = fit_temperature(probs, labels)
    scaled = [_sigmoid(_logit(p) / temp) for p in probs]
    # leave-one-out temperature: honest version, T never sees its own point
    loo = []
    for i in range(len(probs)):
        t_i = fit_temperature(probs[:i] + probs[i + 1:],
                              labels[:i] + labels[i + 1:])
        loo.append(_sigmoid(_logit(probs[i]) / t_i))
    ece0, table0 = ece_and_table(probs, labels)
    ece1, table1 = ece_and_table(scaled, labels)
    ece_loo, _ = ece_and_table(loo, labels)
    return {
        "positives": sum(labels),
        "auc": auc(probs, labels),
        "base_rate": round(statistics.mean(labels), 3),
        "mean_confidence": round(statistics.mean(probs), 3),
        "ece_before": ece0, "reliability_before": table0,
        "nll_before": round(_nll(probs, labels), 4),
        "brier_before": round(_brier(probs, labels), 4),
        "temperature_insample": round(temp, 3),
        "ece_after_insample": ece1, "reliability_after_insample": table1,
        "nll_after_insample": round(_nll(scaled, labels), 4),
        "brier_after_insample": round(_brier(scaled, labels), 4),
        "ece_after_loo_temperature": ece_loo,
        "nll_after_loo_temperature": round(_nll(loo, labels), 4),
        "brier_after_loo_temperature": round(_brier(loo, labels), 4),
    }


# ---------------------------------------------------------------- main


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--dsn", required=True)
    ap.add_argument("--candidates-json", required=True,
                    help="ensemble_sampler.py --out file (seeds 0..N-1)")
    ap.add_argument("--work-dir", required=True)
    ap.add_argument("--java", default="java")
    ap.add_argument("--freerouting-jar", required=True)
    ap.add_argument("--timeout", type=float, default=240)
    ap.add_argument("--reroute", action="store_true")
    ap.add_argument("--jobs", type=int, default=1,
                    help="parallel Freerouting processes (wall times then "
                         "reflect shared CPU and are not comparable to "
                         "sequential runs)")
    ap.add_argument("--filter-only", action="store_true",
                    help="skip human-reference routing and the confidence "
                         "part; for boards whose stored placement is not a "
                         "valid human layout (e.g. a shrunk outline)")
    ap.add_argument("--out")
    args = ap.parse_args(argv)

    board = parse_dsn(Path(args.dsn))
    sampler = Sampler(board)
    refs = [board.components[i].ref for i in sampler.movable]
    ref_index = {board.components[i].ref: i for i in range(len(board.components))}
    centre = (board.width / 2, board.height / 2)  # relative coords below

    cand_json = json.loads(Path(args.candidates_json).read_text())
    candidates = []
    for c in cand_json["candidates"]:
        state = sampler.human_state()
        pos = {}
        for ref, p in c["placement"].items():
            i = ref_index[ref]
            state[i] = [p["x"] + board.x0, p["y"] + board.y0,
                        int(round(p["rot_deg"] / 90)) % 4]
            pos[ref] = (p["x"], p["y"])
        candidates.append({"seed": c["seed"], "state": state, "pos": pos,
                           "scores": filter_scores(sampler, state)})
    human_state = sampler.human_state()
    human_pos = {board.components[i].ref:
                 (board.components[i].human_x - board.x0,
                  board.components[i].human_y - board.y0)
                 for i in sampler.movable}

    # locked parts must be D4-symmetric for the alignment to be legitimate
    locked_rel = [(board.components[i].human_x - board.x0,
                   board.components[i].human_y - board.y0)
                  for i in sampler.locked]
    d4_ok = abs(board.width - board.height) < 0.01 and all(
        any(abs(q[0] - p[0]) < 0.01 and abs(q[1] - p[1]) < 0.01
            for q in locked_rel)
        for name, mat in D4
        for p in [apply_d4({"_": pt}, mat, centre)["_"] for pt in locked_rel])

    # ---- route every candidate (+ human reference), optimizer off
    work = Path(args.work_dir)
    for sub in ("dsn", "ses", "logs"):
        (work / sub).mkdir(parents=True, exist_ok=True)
    jobs = [(f"seed{c['seed']}", c["state"]) for c in candidates]
    if not args.filter_only:
        jobs.append(("human", human_state))
    timing_path = work / "timing.json"
    timing = json.loads(timing_path.read_text()) if timing_path.exists() else {}
    routing = {}

    def route_job(job):
        tag, state = job
        dsn = work / "dsn" / f"{tag}.dsn"
        if tag == "human":
            dsn.write_text(Path(args.dsn).read_text(errors="ignore"))
        else:
            write_dsn_with_placement(Path(args.dsn), board, state, dsn)
        ses, log = work / "ses" / f"{tag}.ses", work / "logs" / f"{tag}.log"
        run = route_one(args.java, args.freerouting_jar, dsn, ses, log,
                        args.timeout, args.reroute)
        if run["wall_s"] is not None:
            timing[tag] = run["wall_s"]
        elif tag in timing:
            run["wall_s"] = timing[tag]  # wall time of the original run
        entry = dict(run)
        entry.update(parse_log(log.read_text(errors="ignore"))
                     if log.exists() else {})
        if ses.exists() and not run["timed_out"]:
            entry.update(parse_ses(ses))
        base = entry.get("baseline_unrouted_items")
        if run["timed_out"]:
            entry["completion"] = 0.0  # censored: counted as not routed
        elif base and entry.get("unrouted") is not None:
            entry["completion"] = round(1 - entry["unrouted"] / base, 4)
        routing[tag] = entry
        print(f"routed {tag}: {entry}", flush=True)
        return tag, entry

    if args.jobs > 1:
        from concurrent.futures import ThreadPoolExecutor
        with ThreadPoolExecutor(max_workers=args.jobs) as pool:
            for tag, entry in pool.map(route_job, jobs):
                routing[tag] = entry
    else:
        for job in jobs:
            tag, entry = route_job(job)
            routing[tag] = entry

    timing_path.write_text(json.dumps(timing, indent=2))
    for c in candidates:
        c["routing"] = routing[f"seed{c['seed']}"]
    score_keys = list(candidates[0]["scores"])
    outcome_keys = ["completion", "routed_length_mm", "bends", "vias",
                    "violations", "wall_s"]
    correlations = {
        sk: {ok: corr_pair([c["scores"][sk] for c in candidates],
                           [c["routing"].get(ok) for c in candidates])
             for ok in outcome_keys}
        for sk in score_keys
    }
    # combined filter: mean rank of HPWL + bbox congestion + MST crossings
    def ranks(vals):
        order = sorted(range(len(vals)), key=lambda i: vals[i])
        out = [0.0] * len(vals)
        for r, i in enumerate(order):
            out[i] = r
        return out

    combo_parts = [ranks([c["scores"][k] for c in candidates])
                   for k in ("hpwl_mm", "bbox_overlap_mean_sq", "mst_crossings")]
    for i, c in enumerate(candidates):
        c["scores"]["combined_rank"] = round(
            statistics.mean(part[i] for part in combo_parts), 2)
    correlations["combined_rank"] = {
        ok: corr_pair([c["scores"]["combined_rank"] for c in candidates],
                      [c["routing"].get(ok) for c in candidates])
        for ok in outcome_keys}

    def subset_stats(subset):
        def agg(key, fn):
            vals = [c["routing"][key] for c in subset
                    if c["routing"].get(key) is not None]
            digits = 4 if key == "completion" else 2
            return round(fn(vals), digits) if vals else None
        return {
            "seeds": [c["seed"] for c in subset],
            "n": len(subset),
            "mean_completion": agg("completion", statistics.mean),
            "fully_routed": sum(1 for c in subset
                                if c["routing"].get("unrouted") == 0),
            "mean_routed_length_mm": agg("routed_length_mm", statistics.mean),
            "median_routed_length_mm": agg("routed_length_mm", statistics.median),
            "mean_bends": agg("bends", statistics.mean),
            "mean_vias": agg("vias", statistics.mean),
            "mean_violations": agg("violations", statistics.mean),
        }

    filtering = {"unfiltered": subset_stats(candidates)}
    for key in ("hpwl_mm", "signal_hpwl_mm", "bbox_overlap_mean_sq",
                "mst_crossings", "combined_rank"):
        ordered = sorted(candidates, key=lambda c: c["scores"][key])
        for k in (5, 10):
            filtering[f"top{k}_by_{key}"] = subset_stats(ordered[:k])
        filtering[f"bottom5_by_{key}"] = subset_stats(ordered[-5:])
    oracle = sorted(candidates,
                    key=lambda c: c["routing"].get("routed_length_mm") or 1e9)
    filtering["oracle_top5_by_routed_length"] = subset_stats(oracle[:5])
    oracle_c = sorted(candidates,
                      key=lambda c: -(c["routing"].get("completion") or 0))
    filtering["oracle_top5_by_completion"] = subset_stats(oracle_c[:5])

    if args.filter_only:
        result = {
            "board": board.name,
            "board_size_mm": [round(board.width, 2), round(board.height, 2)],
            "d4_symmetry_of_locked_parts": d4_ok,
            "router": {"optimizer_enabled": False,
                       "timeout_s": args.timeout, "jobs": args.jobs,
                       "human_reference": None},
            "candidates": [{"seed": c["seed"], "scores": c["scores"],
                            "routing": c["routing"]} for c in candidates],
            "correlations_filter_score_vs_outcome": correlations,
            "filtering": filtering,
            "confidence": None,
        }
        print(json.dumps({k: v for k, v in result.items()
                          if k != "candidates"}, indent=2, ensure_ascii=False))
        if args.out:
            Path(args.out).write_text(json.dumps(result, indent=2,
                                                 ensure_ascii=False))
        return 0

    # ---- symmetry-aligned confidence
    classes = equivalent_classes(board, sampler.movable)
    positions = [c["pos"] for c in candidates]
    raw_std = per_component_std(positions, refs)
    d4_aligned, d4_transforms = align_ensemble(
        positions, refs, centre, classes, use_d4=True, use_swap=False)
    d4_std = per_component_std(d4_aligned, refs)
    aligned, transforms = align_ensemble(
        positions, refs, centre, classes, use_d4=True, use_swap=True)
    aligned_std = per_component_std(aligned, refs)

    # clustering under the symmetry-invariant distance
    n = len(candidates)
    dist = [[0.0] * n for _ in range(n)]
    for i in range(n):
        for j in range(i + 1, n):
            dist[i][j] = dist[j][i] = invariant_distance(
                positions[i], positions[j], refs, centre, classes)
    cluster_scan = {}
    for k in range(2, 6):
        cost, medoids, assign = k_medoids(dist, k)
        cluster_scan[k] = {"cost": round(cost, 2),
                           "silhouette": round(silhouette(dist, assign), 3),
                           "medoid_seeds": [candidates[m]["seed"] for m in medoids],
                           "sizes": sorted(
                               (assign.count(m) for m in medoids), reverse=True)}
    best_k = max(cluster_scan, key=lambda k: cluster_scan[k]["silhouette"])
    _, medoids, assign = k_medoids(dist, best_k)
    clusters = []
    for m in medoids:
        members = [i for i in range(n) if assign[i] == m]
        sub_aligned, _ = align_ensemble([positions[i] for i in members],
                                        refs, centre, classes)
        sub_std = per_component_std(sub_aligned, refs) if len(members) > 1 \
            else {r: 0.0 for r in refs}
        clusters.append({
            "medoid_seed": candidates[m]["seed"],
            "member_seeds": [candidates[i]["seed"] for i in members],
            "mean_within_std_mm": round(statistics.mean(sub_std.values()), 3),
        })

    # distance to human: raw (old definition) vs aligned ensemble rotated
    # into the human frame (best global D4 + equivalent assignment)
    raw_dist = {r: statistics.mean(math.dist(p[r], human_pos[r])
                                   for p in positions) for r in refs}
    best_human = None
    for name, mat in D4:
        moved = [apply_d4(p, mat, centre) for p in aligned]
        moved = [assign_equivalents(p, human_pos, classes)[0] for p in moved]
        total = sum(math.dist(p[r], human_pos[r]) for p in moved for r in refs)
        if best_human is None or total < best_human[0]:
            best_human = (total, name, moved)
    _, human_frame_transform, aligned_human = best_human
    aligned_dist = {r: statistics.mean(math.dist(p[r], human_pos[r])
                                       for p in aligned_human) for r in refs}
    mean_pos = ensemble_mean(aligned_human, refs)
    mean_offset = {r: math.dist(mean_pos[r], human_pos[r]) for r in refs}

    def conf(std):
        return math.exp(-std / 8.0)  # same scale as the prototype

    raw_conf = [conf(raw_std[r]) for r in refs]
    aligned_conf = [conf(aligned_std[r]) for r in refs]
    order = sorted(refs, key=lambda r: -conf(aligned_std[r]))
    third = len(refs) // 3
    high, low = order[:third], order[-third:]

    def group_stats(group):
        return {
            "refs": group,
            "mean_std_mm": round(statistics.mean(aligned_std[r] for r in group), 3),
            "mean_confidence": round(statistics.mean(conf(aligned_std[r])
                                                     for r in group), 3),
            "mean_distance_to_human_mm": round(
                statistics.mean(aligned_dist[r] for r in group), 3),
            "median_distance_to_human_mm": round(
                statistics.median(aligned_dist[r] for r in group), 3),
            "mean_ensemble_mean_offset_mm": round(
                statistics.mean(mean_offset[r] for r in group), 3),
        }

    # permutation test: high vs low tercile distance difference
    rng = random.Random(0)
    obs_diff = (statistics.mean(aligned_dist[r] for r in low)
                - statistics.mean(aligned_dist[r] for r in high))
    pool = high + low
    hits = 0
    for _ in range(20000):
        rng.shuffle(pool)
        d = (statistics.mean(aligned_dist[r] for r in pool[third:])
             - statistics.mean(aligned_dist[r] for r in pool[:third]))
        hits += d >= obs_diff
    perm_p_groups = (hits + 1) / 20001

    calib = {}
    for thresh in (10.0, 5.0):
        labels = [1 if mean_offset[r] <= thresh else 0 for r in refs]
        calib[f"within_{int(thresh)}mm"] = calibration(aligned_conf, labels)
    raw_labels = [1 if mean_offset[r] <= 10.0 else 0 for r in refs]

    result = {
        "board": board.name,
        "board_size_mm": [round(board.width, 2), round(board.height, 2)],
        "d4_symmetry_of_locked_parts": d4_ok,
        "equivalent_classes": classes,
        "router": {"optimizer_enabled": False, "timeout_s": args.timeout,
                   "human_reference": routing["human"]},
        "candidates": [{"seed": c["seed"], "scores": c["scores"],
                        "routing": c["routing"]} for c in candidates],
        "correlations_filter_score_vs_outcome": correlations,
        "filtering": filtering,
        "confidence": {
            "transforms_chosen": {str(candidates[i]["seed"]): transforms[i]
                                  for i in range(n)},
            "transform_counts": {t: transforms.count(t)
                                 for t in sorted(set(transforms))},
            "human_frame_transform": human_frame_transform,
            "mean_std_raw_mm": round(statistics.mean(raw_std.values()), 3),
            "mean_std_d4_only_mm": round(statistics.mean(d4_std.values()), 3),
            "mean_std_aligned_mm": round(statistics.mean(aligned_std.values()), 3),
            "median_std_aligned_mm": round(statistics.median(aligned_std.values()), 3),
            "mean_distance_to_human_raw_mm": round(
                statistics.mean(raw_dist.values()), 3),
            "mean_distance_to_human_aligned_mm": round(
                statistics.mean(aligned_dist.values()), 3),
            "mean_ensemble_mean_offset_mm": round(
                statistics.mean(mean_offset.values()), 3),
            "spearman_raw_conf_vs_raw_distance": round(
                spearman(raw_conf, [raw_dist[r] for r in refs]), 3),
            "spearman_aligned_conf_vs_aligned_distance": round(
                spearman(aligned_conf, [aligned_dist[r] for r in refs]), 3),
            "spearman_aligned_conf_vs_aligned_distance_perm_p": round(
                perm_p_spearman(aligned_conf,
                                [aligned_dist[r] for r in refs]), 4),
            "spearman_aligned_std_vs_mean_offset": round(
                spearman([aligned_std[r] for r in refs],
                         [mean_offset[r] for r in refs]), 3),
            "cluster_scan": cluster_scan,
            "best_k_by_silhouette": best_k,
            "clusters": clusters,
            "high_confidence_tercile": group_stats(high),
            "low_confidence_tercile": group_stats(low),
            "tercile_distance_diff_mm": round(obs_diff, 3),
            "tercile_perm_p_one_sided": round(perm_p_groups, 4),
            "calibration_aligned": calib,
            "calibration_raw_confidence_within_10mm": calibration(
                raw_conf, raw_labels),
            "per_component": {
                r: {"std_raw_mm": round(raw_std[r], 3),
                    "std_aligned_mm": round(aligned_std[r], 3),
                    "confidence_aligned": round(conf(aligned_std[r]), 3),
                    "mean_distance_to_human_aligned_mm":
                        round(aligned_dist[r], 3),
                    "ensemble_mean_offset_mm": round(mean_offset[r], 3)}
                for r in refs},
        },
    }
    print(json.dumps({k: v for k, v in result.items()
                      if k != "candidates"}, indent=2, ensure_ascii=False))
    if args.out:
        Path(args.out).write_text(json.dumps(result, indent=2,
                                             ensure_ascii=False))
    return 0


if __name__ == "__main__":
    sys.exit(main())

#!/usr/bin/env python3
"""pRoute stage-2 data pipeline (2026-12-24).

Sources: pcb-corpus (2-layer, 10-100 parts) + PCBench (2-layer, 10-100 parts,
subsampled to target, dedup vs corpus by source repo).
DSN: KiCad 9.0.9 official Specctra export via sandboxed pcbnew (read-only
parse of external board files; tracks/vias stripped in the sandbox copy).
Labels: FreeRouting CLI v2.6.0, fast mp=3 timeout180, high mp=40 timeout900,
1 seed (seed 0, DSN net/placement order shuffle, same method as pilot).
Candidates: 2 perturbations/board, fast only.
  pert1 jitter: each placement xy += N(0, 1.0mm) capped at 3mm, clamped to
        boundary bbox inset 1mm. Seed = hash(board_id)+1.
  pert2 shrink: placements and boundary scaled 0.92 about boundary centroid
        (pad sizes unchanged -> tighter layout). Seed = hash(board_id)+2
        (only affects net/placement shuffle seed for routing).
All JSONL append-only with (board_id, profile[, candidate]) resume keys.
"""
import json, hashlib, random, re, subprocess, time, os, shutil, sys, math, glob
from concurrent.futures import ThreadPoolExecutor, as_completed

BASE = os.path.dirname(os.path.abspath(__file__))
NF = os.path.join(os.path.dirname(BASE), "noise_floor_2026-12-24")
FR = os.path.join(NF, "tools/freerouting-cli")
DSN_DIR = os.path.join(BASE, "dsn")
CAND_DSN_DIR = os.path.join(BASE, "dsn_candidates")
WORK = "/tmp/pipeline_2026-12-24"
os.makedirs(DSN_DIR, exist_ok=True); os.makedirs(CAND_DSN_DIR, exist_ok=True)
os.makedirs(WORK, exist_ok=True)

# ---------- DSN helpers (same as pilot run_kicad9.py) ----------
def shuffle_dsn(src, dst, seed):
    txt = open(src).read()
    def blocks_of(txt, start_marker, item_marker, end_before=None):
        m = re.search(start_marker, txt)
        if not m: return m, []
        blocks, i = [], m.end()
        while True:
            j = txt.find(item_marker, i)
            if j < 0 or (end_before is not None and j > end_before): break
            depth, k = 0, j
            while k < len(txt):
                if txt[k] == "(": depth += 1
                elif txt[k] == ")":
                    depth -= 1
                    if depth == 0: break
                k += 1
            blocks.append((j, k + 1)); i = k + 1
        return m, blocks
    m, blocks = blocks_of(txt, r"\(network\b", "(net ")
    pm, cblocks = blocks_of(txt, r"\(placement\b", "(component ", m.start() if m else None)
    if len(cblocks) > 1:
        ctexts = [txt[a:b] for a, b in cblocks]
        order = list(range(len(ctexts))); random.Random(seed + 999).shuffle(order)
        txt = txt[:cblocks[0][0]] + "\n  ".join(ctexts[o] for o in order) + txt[cblocks[-1][1]:]
        m, blocks = blocks_of(txt, r"\(network\b", "(net ")
    if len(blocks) > 1:
        texts = [txt[a:b] for a, b in blocks]
        order = list(range(len(texts))); random.Random(seed).shuffle(order)
        txt = txt[:blocks[0][0]] + "\n  ".join(texts[o] for o in order) + txt[blocks[-1][1]:]
    open(dst, "w").write(txt)

def parse_log(log):
    r = {}
    m = re.findall(r"final score: [\d.]+ \((\d+) unrouted and (\d+) violations\)", log)
    if m: r["unrouted"], r["violations"] = int(m[-1][0]), int(m[-1][1])
    m = re.findall(r"started with (\d+) unrouted", log)
    if m: r["initial_unrouted"] = int(m[-1])
    m = re.findall(r"trace length [\d.]+ -> ([\d.]+) mm", log)
    if m: r["wire_mm"] = float(m[-1])
    m = re.findall(r"vias \d+ -> (\d+)", log)
    if m: r["vias"] = int(m[-1])
    r["ripup_removed"] = sum(int(x) for x in re.findall(r"rip-up removed (\d+)", log))
    m = re.findall(r"Auto-routing pass #(\d+)", log)
    if m: r["passes"] = int(m[-1])
    return r

def run_router(dsn0, tag, profile, seed):
    dsn = os.path.join(WORK, tag + ".dsn"); ses = os.path.join(WORK, tag + ".ses")
    shuffle_dsn(dsn0, dsn, seed)
    mp = 3 if profile == "fast" else 40
    timeout = 180 if profile == "fast" else 900
    t0 = time.time(); timed = False
    try:
        p = subprocess.run([FR, "-de", dsn, "-do", ses, "-mp", str(mp), "-mt", "1"],
                           capture_output=True, text=True, timeout=timeout)
        log = p.stdout + p.stderr; rc = p.returncode
    except subprocess.TimeoutExpired as e:
        timed, rc = True, None
        log = (e.stdout or b"").decode(errors="ignore") if isinstance(e.stdout, bytes) else (e.stdout or "")
        if e.stderr: log += e.stderr.decode(errors="ignore") if isinstance(e.stderr, bytes) else e.stderr
    dt = time.time() - t0
    rec = {"router": "freerouting-cli", "router_version": "2.6.0", "profile": profile,
           "seed": seed, "seed_method": "dsn_net_and_placement_order_shuffle",
           "max_passes": mp, "dsn_source": "kicad9_official_export", "kicad_version": "9.0.9",
           "elapsed_s": round(dt, 2), "timeout": timed, "timeout_s": timeout, "returncode": rc}
    rec.update(parse_log(log))
    if "unrouted" in rec and rec.get("initial_unrouted"):
        rec["completion"] = round(1 - rec["unrouted"] / rec["initial_unrouted"], 4)
        rec["success"] = bool(rec["unrouted"] == 0 and rec.get("violations", 1) == 0)
        rec["routed_all"] = bool(rec["unrouted"] == 0)
    with open(os.path.join(WORK, tag + ".log"), "w") as f: f.write(log[-4000:])
    return rec

# ---------- board selection ----------
def load_boards():
    return json.load(open(os.path.join(BASE, "boards.json")))["boards"]

def board_key(b):
    return f"{b['source']}__{b['id']}"

def dsn_path(b):
    return os.path.join(DSN_DIR, board_key(b) + ".dsn")

# ---------- DSN export ----------
EXPORT_SCRIPT = """import pcbnew,sys,collections
b=pcbnew.LoadBoard(sys.argv[1])
seen=collections.Counter()
for fp in b.GetFootprints():
    r=fp.GetReference(); seen[r]+=1
    if seen[r]>1: fp.SetReference(f'{r}_{seen[r]}')
for t in list(b.GetTracks()):
    b.Remove(t)
print(pcbnew.ExportSpecctraDSN(b,sys.argv[2]))
"""

def export_one(b):
    dst = dsn_path(b)
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return {"board_id": b["id"], "source": b["source"], "ok": True, "cached": True}
    stage = os.path.join(WORK, "stage_" + board_key(b))
    os.makedirs(stage, exist_ok=True)
    src = b["board_file"]
    inp = os.path.join(stage, "unrouted.kicad_pcb")
    shutil.copy(src, inp)
    # corpus project rules: board.kicad_pro beside source -> unrouted.kicad_pro
    pro = os.path.join(os.path.dirname(src), "board.kicad_pro")
    if os.path.exists(pro):
        shutil.copy(pro, os.path.join(stage, "unrouted.kicad_pro"))
    dru = os.path.join(os.path.dirname(src), "board.kicad_dru")
    if os.path.exists(dru):
        shutil.copy(dru, os.path.join(stage, "unrouted.kicad_dru"))
    script = os.path.join(WORK, "export_dsn.py")
    with open(script, "w") as f: f.write(EXPORT_SCRIPT)
    t0 = time.time()
    try:
        p = subprocess.run(["/opt/hatch/bin/run-sandboxed", "--input", script, "--input", inp,
                            "--output", dst, "--", "python3", script, inp, dst],
                           capture_output=True, text=True, timeout=300)
        out, err, rc = p.stdout, p.stderr, p.returncode
    except subprocess.TimeoutExpired:
        out, err, rc = "", "export timeout 300s", None
    ok = os.path.exists(dst) and os.path.getsize(dst) > 0
    if not ok and os.path.exists(dst):
        os.remove(dst)
    return {"board_id": b["id"], "source": b["source"], "ok": ok, "cached": False,
            "elapsed_s": round(time.time() - t0, 2), "returncode": rc,
            "dsn_bytes": os.path.getsize(dst) if ok else 0,
            "stderr_tail": err.strip()[-300:], "stdout_tail": out.strip()[-120:]}

def cmd_export(workers=2):
    boards = load_boards()
    logpath = os.path.join(BASE, "export_log.jsonl")
    done = {}
    if os.path.exists(logpath):
        for line in open(logpath):
            r = json.loads(line); done[(r["source"], r["board_id"])] = r
    todo = [b for b in boards
            if not (os.path.exists(dsn_path(b)) and os.path.getsize(dsn_path(b)) > 0)
            and not (done.get((b["source"], b["id"]), {}).get("ok") is False and done.get((b["source"], b["id"]), {}).get("final"))]
    print("export todo", len(todo), "of", len(boards), flush=True)
    out = open(logpath, "a"); n = ok = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for fut in as_completed([ex.submit(export_one, b) for b in todo]):
            r = fut.result(); n += 1; ok += bool(r["ok"])
            out.write(json.dumps(r, ensure_ascii=False) + "\n"); out.flush()
            if n % 20 == 0 or not r["ok"]:
                print(n, "/", len(todo), "ok", ok, r["source"], r["board_id"], r["ok"],
                      r.get("stderr_tail", "")[-100:], flush=True)
    print("EXPORT DONE", n, "ok", ok, flush=True)

# ---------- labeling ----------
def wait_for_pilot():
    """Block while pilot freerouting processes (noise_floor) are running."""
    while True:
        p = subprocess.run(["pgrep", "-af", "freerouting"], capture_output=True, text=True)
        lines = [l for l in p.stdout.splitlines() if "nf_kicad9" in l or "run_kicad9" in l]
        if not lines:
            return
        print("waiting pilot:", len(lines), "procs", time.strftime("%H:%M:%S"), flush=True)
        time.sleep(60)

def label_task(task):
    b, profile = task
    rec = {"board_id": b["id"], "source": b["source"], "repo": b.get("repo"),
           "genealogy_group": b["genealogy_group"], "density": b.get("density"),
           "density_tier": b.get("density_tier"), "parts": b.get("parts"),
           "connections": b.get("connections"),
           "layout_hash": hashlib.sha256(open(dsn_path(b), "rb").read()).hexdigest()[:16]}
    rec.update(run_router(dsn_path(b), f"{board_key(b)}__{profile}__s0", profile, 0))
    return rec

def cmd_label(workers=4, profiles=("fast", "high"), wait=True):
    if wait: wait_for_pilot()
    boards = [b for b in load_boards()
              if os.path.exists(dsn_path(b)) and os.path.getsize(dsn_path(b)) > 0]
    # deterministic interleaved order: density tier round-robin, seeded shuffle in tier
    rng = random.Random(20261224)
    by_tier = {}
    for b in boards: by_tier.setdefault(b.get("density_tier"), []).append(b)
    for v in by_tier.values(): rng.shuffle(v)
    ordered = []
    tiers = sorted(by_tier, key=lambda x: (x is None, x))
    while any(by_tier.values()):
        for t in tiers:
            if by_tier[t]: ordered.append(by_tier[t].pop())
    outpath = os.path.join(BASE, "labels.jsonl")
    done = set()
    if os.path.exists(outpath):
        for line in open(outpath):
            r = json.loads(line); done.add((r["source"], r["board_id"], r["profile"]))
    tasks = []
    for b in ordered:
        for prof in profiles:
            if (b["source"], b["id"], prof) not in done:
                tasks.append((b, prof))
    print("label tasks", len(tasks), "already", len(done), "boards", len(ordered), flush=True)
    out = open(outpath, "a"); n = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for fut in as_completed([ex.submit(label_task, t) for t in tasks]):
            rec = fut.result()
            out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush(); n += 1
            if n % 10 == 0:
                print(n, "/", len(tasks), time.strftime("%H:%M:%S"), flush=True)
    print("LABEL DONE", n, flush=True)

# ---------- candidates ----------
PLACE_RE = re.compile(r"(\(place\s+\S+\s+)(-?[\d.]+)(\s+)(-?[\d.]+)(\s+)")

def boundary_bbox(txt):
    m = re.search(r"\(boundary\s*\((?:path|rect)\s+pcb\s+([\d.\s-]+)\)", txt)
    if not m: return None
    nums = [float(x) for x in m.group(1).split()]
    if len(nums) >= 5 and nums[0] == int(nums[0]) and len(nums) % 2 == 1:
        nums = nums[1:]  # path width
    xs, ys = nums[0::2], nums[1::2]
    return min(xs), min(ys), max(xs), max(ys), m

def make_candidate(b, kind):
    src = dsn_path(b)
    dst = os.path.join(CAND_DSN_DIR, f"{board_key(b)}__{kind}.dsn")
    if os.path.exists(dst) and os.path.getsize(dst) > 0:
        return dst
    txt = open(src).read()
    bb = boundary_bbox(txt)
    seed = int(hashlib.sha256(b["id"].encode()).hexdigest()[:8], 16)
    if kind == "jitter":
        rng = random.Random(seed + 1)
        def repl(m):
            x, y = float(m.group(2)), float(m.group(4))
            dx = max(-3000, min(3000, rng.gauss(0, 1000)))  # um
            dy = max(-3000, min(3000, rng.gauss(0, 1000)))
            x, y = x + dx, y + dy
            if bb:
                x = max(bb[0] + 1000, min(bb[2] - 1000, x))
                y = max(bb[1] + 1000, min(bb[3] - 1000, y))
            return f"{m.group(1)}{x:.1f}{m.group(3)}{y:.1f}{m.group(5)}"
        txt = PLACE_RE.sub(repl, txt)
    elif kind == "shrink92":
        if not bb:
            return None
        cx, cy = (bb[0] + bb[2]) / 2, (bb[1] + bb[3]) / 2
        s = 0.92
        def repl(m):
            x, y = float(m.group(2)), float(m.group(4))
            return f"{m.group(1)}{cx + (x - cx) * s:.1f}{m.group(3)}{cy + (y - cy) * s:.1f}{m.group(5)}"
        txt = PLACE_RE.sub(repl, txt)
        # scale boundary path/rect coords
        m = bb[4]
        inner = m.group(1)
        nums = inner.split()
        lead = []
        if len(nums) % 2 == 1:
            lead, nums = nums[:1], nums[1:]
        scaled = []
        for i in range(0, len(nums), 2):
            x, y = float(nums[i]), float(nums[i + 1])
            scaled += [f"{cx + (x - cx) * s:.1f}", f"{cy + (y - cy) * s:.1f}"]
        txt = txt[:m.start(1)] + " ".join(lead + scaled) + txt[m.end(1):]
    else:
        raise ValueError(kind)
    with open(dst, "w") as f: f.write(txt)
    return dst

def cand_task(task):
    b, kind = task
    dst = make_candidate(b, kind)
    if dst is None:
        return {"board_id": b["id"], "source": b["source"], "candidate": kind,
                "error": "no boundary in DSN"}
    seed = int(hashlib.sha256(b["id"].encode()).hexdigest()[:8], 16) + (1 if kind == "jitter" else 2)
    rec = {"board_id": b["id"], "source": b["source"], "candidate": kind,
           "perturbation": ("placement jitter gauss sigma=1.0mm cap3mm clamp bbox-1mm"
                            if kind == "jitter" else
                            "placements+boundary scaled 0.92 about boundary centroid"),
           "repo": b.get("repo"), "genealogy_group": b["genealogy_group"],
           "density": b.get("density"), "density_tier": b.get("density_tier"),
           "parts": b.get("parts"), "connections": b.get("connections"),
           "layout_hash": hashlib.sha256(open(dst, "rb").read()).hexdigest()[:16],
           "base_layout_hash": hashlib.sha256(open(dsn_path(b), "rb").read()).hexdigest()[:16]}
    rec.update(run_router(dst, f"{board_key(b)}__{kind}__fast", "fast", seed))
    rec["seed"] = seed
    return rec

def cmd_candidates(workers=4):
    boards = [b for b in load_boards()
              if os.path.exists(dsn_path(b)) and os.path.getsize(dsn_path(b)) > 0]
    outpath = os.path.join(BASE, "candidates.jsonl")
    done = set()
    if os.path.exists(outpath):
        for line in open(outpath):
            r = json.loads(line); done.add((r["source"], r["board_id"], r["candidate"]))
    rng = random.Random(20261225); rng.shuffle(boards)
    tasks = [(b, k) for b in boards for k in ("jitter", "shrink92")
             if (b["source"], b["id"], k) not in done]
    print("candidate tasks", len(tasks), "already", len(done), flush=True)
    out = open(outpath, "a"); n = 0
    with ThreadPoolExecutor(max_workers=workers) as ex:
        for fut in as_completed([ex.submit(cand_task, t) for t in tasks]):
            rec = fut.result()
            out.write(json.dumps(rec, ensure_ascii=False) + "\n"); out.flush(); n += 1
            if n % 20 == 0:
                print(n, "/", len(tasks), time.strftime("%H:%M:%S"), flush=True)
    print("CANDIDATES DONE", n, flush=True)

def cmd_density():
    """Unified density from exported DSN: sum(pins-1)/boundary bbox cm^2."""
    data = json.load(open(os.path.join(BASE, "boards.json")))
    boards = data["boards"]
    for b in boards:
        p = dsn_path(b)
        if not (os.path.exists(p) and os.path.getsize(p) > 0):
            b["dsn_ok"] = False; continue
        txt = open(p).read()
        conns = 0; nets = 0
        for m in re.finditer(r"\(pins\s+([^)]*)\)", txt):
            k = len(m.group(1).split())
            if k >= 2:
                conns += k - 1; nets += 1
        bb = boundary_bbox(txt)
        b["dsn_ok"] = True
        b["connections_dsn"] = conns; b["nets_dsn"] = nets
        if bb and conns:
            area_cm2 = ((bb[2] - bb[0]) / 10000) * ((bb[3] - bb[1]) / 10000)
            b["density_pre"] = b.get("density")
            b["density"] = round(conns / area_cm2, 4) if area_cm2 else None
            b["connections"] = conns
    ok = [b for b in boards if b.get("dsn_ok") and b.get("density")]
    ds = sorted(b["density"] for b in ok)
    t1, t2 = ds[len(ds) // 3], ds[2 * len(ds) // 3]
    for b in ok:
        b["density_tier"] = "low" if b["density"] <= t1 else ("mid" if b["density"] <= t2 else "high")
    data["summary"]["dsn_ok"] = len(ok)
    data["summary"]["density_def"] = "DSN sum(pins-1)/boundary bbox cm^2 (unified)"
    data["summary"]["density_tertile_bounds"] = [t1, t2]
    import collections
    data["summary"]["tier_counts"] = dict(collections.Counter(b["density_tier"] for b in ok))
    data["summary"]["tier_counts_by_source"] = {
        s: dict(collections.Counter(b["density_tier"] for b in ok if b["source"] == s))
        for s in ("corpus", "pcbench")}
    with open(os.path.join(BASE, "boards.json"), "w") as f:
        json.dump(data, f, ensure_ascii=False, indent=1)
    print("density updated", len(ok), "tertiles", t1, t2, data["summary"]["tier_counts"], flush=True)

if __name__ == "__main__":
    cmd = sys.argv[1] if len(sys.argv) > 1 else "label"
    workers = int(sys.argv[2]) if len(sys.argv) > 2 else 4
    if cmd == "export": cmd_export(workers)
    elif cmd == "label": cmd_label(workers)
    elif cmd == "label-fast": cmd_label(workers, profiles=("fast",))
    elif cmd == "label-high": cmd_label(workers, profiles=("high",))
    elif cmd == "candidates": cmd_candidates(workers)
    elif cmd == "density": cmd_density()
    else: print("unknown", cmd); sys.exit(2)

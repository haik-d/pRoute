#!/usr/bin/env python3
"""导出 6 块板为插件 board 形状 + annotation, 供离线校准对比。"""
import json, os, sys
HERE = os.path.dirname(os.path.abspath(__file__)); DEL = os.path.dirname(HERE); ROOT = os.path.dirname(DEL)
sys.path.insert(0, DEL)
from qc_agent import annotate_board
from struct_features import parse_board
D = os.path.join(ROOT, "experiments/expand1000_2026-12-25/dsn_new/dsn_local294")
BOARDS = {
 "hifi": f"{D}/pcbench__HiFiAudioCodecModule_HiFiAudioCodecModule.dsn",
 "oasis": f"{D}/corpus__justbuchanan__oasis__pcb.dsn",
 "sample": os.path.join(DEL, "examples/sample.dsn"),
 "loracat": f"{D}/pcbench__LoRaCatKitty_NodeLoRaGroveKitty.dsn",
 "usbc": f"{D}/corpus__bentwire__USB-C-FUSB302-PI__USB-C-FUSB302-PI.dsn",
 "starfish": f"{D}/pcbench__starfish_starfish.dsn",
}
out = {}
for name, path in BOARDS.items():
    b = parse_board(path); ann = annotate_board(b, "dsn", name)
    pin_net = {}
    for net, pins in b["nets"].items():
        for p in pins: pin_net[p] = net
    comps = [{"id": k, "designator": k, "x": v[1], "y": v[2]} for k, v in b["places"].items()]
    pins = [{"comp": pid.rsplit("-", 1)[0].split("@")[0], "x": x, "y": y,
             "net": pin_net.get(pid, "")} for pid, (x, y) in b["pin_xy"].items()]
    out[name] = {"board": {"components": comps, "pins": pins, "boundary": b["boundary"],
                           "layers": len(b["layers"]) or 2},
                 "ann": {"p_fast_success": ann["p_fast_success"],
                         "conformal_set": ann["conformal_set"], "verdict": ann["verdict"],
                         "findings": ann["findings"]}}
    print(name, "comps", len(comps), "pins", len(pins), "p", ann["p_fast_success"])
json.dump(out, open(os.path.join(HERE, "boards.json"), "w"))
print("bytes", os.path.getsize(os.path.join(HERE, "boards.json")))

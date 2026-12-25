#!/usr/bin/env python3
"""三张数据图重绘为 SVG(纯 python+numpy 手写, 无 matplotlib)。
数据源: data/oof_struct.json(AUC/risk-coverage)、data/pareto_curves.json(Pareto 全曲线)。
数字与原 PNG 一致。case_low/mid/high 板图为矢量重绘版, 原始板文件不随仓库
分发, 不在此脚本内重生成。用法: python3 make_figures_svg.py"""
import json, os
import numpy as np
from oof_data import load_oof

HERE = os.path.dirname(os.path.abspath(__file__))
FIG = os.path.join(HERE, "figures")
FONT = "font-family='Helvetica Neue,Arial,sans-serif'"
# 医学顶刊风: 白底细线, muted 三色(深蓝/赭黄/砖红), 灰为基线
INK="#1a1a1a"; GREY="#8a8a8a"; BLUE="#2c5f8a"; OCHRE="#c9a227"; BRICK="#b04a3a"; TEAL="#4a7a72"


def esc(s):
    return s.replace("&", "&amp;").replace("<", "&lt;")


class Plot:
    def __init__(self, w, h, x0, x1, y0, y1, ml=78, mr=24, mt=48, mb=64):
        self.w, self.h, self.x0, self.x1, self.y0, self.y1 = w, h, x0, x1, y0, y1
        self.ml, self.mr, self.mt, self.mb = ml, mr, mt, mb
        self.parts = [f"<svg xmlns='http://www.w3.org/2000/svg' width='{w}' height='{h}' "
                      f"viewBox='0 0 {w} {h}' {FONT}>",
                      f"<rect width='{w}' height='{h}' fill='white'/>"]

    def X(self, x):
        return self.ml + (x - self.x0) / (self.x1 - self.x0) * (self.w - self.ml - self.mr)

    def Y(self, y):
        return self.h - self.mb - (y - self.y0) / (self.y1 - self.y0) * (self.h - self.mt - self.mb)

    def axes(self, xticks, yticks, xlabel, ylabel, title, xfmt="{:g}", yfmt="{:g}"):
        p = self.parts
        for t in xticks:
            x = self.X(t)
            p.append(f"<line x1='{x:.1f}' y1='{self.mt}' x2='{x:.1f}' y2='{self.h-self.mb}' stroke='#eeeeee'/>")
            p.append(f"<text x='{x:.1f}' y='{self.h-self.mb+22}' font-size='15' text-anchor='middle'>{xfmt.format(t)}</text>")
        for t in yticks:
            y = self.Y(t)
            p.append(f"<line x1='{self.ml}' y1='{y:.1f}' x2='{self.w-self.mr}' y2='{y:.1f}' stroke='#eeeeee'/>")
            p.append(f"<text x='{self.ml-9}' y='{y+5:.1f}' font-size='15' text-anchor='end'>{yfmt.format(t)}</text>")
        # 只留左/下细轴(顶刊风), 无上/右框
        p.append(f"<line x1='{self.ml}' y1='{self.mt}' x2='{self.ml}' y2='{self.h-self.mb}' stroke='{INK}' stroke-width='0.8'/>")
        p.append(f"<line x1='{self.ml}' y1='{self.h-self.mb}' x2='{self.w-self.mr}' y2='{self.h-self.mb}' stroke='{INK}' stroke-width='0.8'/>")
        p.append(f"<text x='{(self.ml+self.w-self.mr)/2:.0f}' y='{self.h-14}' font-size='17' text-anchor='middle'>{esc(xlabel)}</text>")
        cy = (self.mt + self.h - self.mb) / 2
        p.append(f"<text x='22' y='{cy:.0f}' font-size='17' text-anchor='middle' "
                 f"transform='rotate(-90 22 {cy:.0f})'>{esc(ylabel)}</text>")
        p.append(f"<text x='{self.ml}' y='28' font-size='15' font-weight='600' fill='{INK}'>{esc(title)}</text>")

    def polyline(self, xs, ys, color, width=2.2, dash=None, dots=False):
        pts = " ".join(f"{self.X(x):.1f},{self.Y(y):.1f}" for x, y in zip(xs, ys))
        d = f" stroke-dasharray='{dash}'" if dash else ""
        self.parts.append(f"<polyline points='{pts}' fill='none' stroke='{color}' stroke-width='{width}'{d}/>")
        if dots:
            for x, y in zip(xs, ys):
                self.parts.append(f"<circle cx='{self.X(x):.1f}' cy='{self.Y(y):.1f}' r='3' fill='{color}'/>")

    def legend(self, items, x, y):
        # items: (label, color, dash)
        w = max(len(s) for s, _, _ in items) * 8.2 + 52
        h = len(items) * 24 + 12
        self.parts.append(f"<rect x='{x}' y='{y}' width='{w:.0f}' height='{h}' fill='white' fill-opacity='0.85' stroke='#dddddd'/>")
        for i, (label, color, dash) in enumerate(items):
            yy = y + 22 + i * 24
            d = f" stroke-dasharray='{dash}'" if dash else ""
            self.parts.append(f"<line x1='{x+10}' y1='{yy-5}' x2='{x+42}' y2='{yy-5}' stroke='{color}' stroke-width='2.2'{d}/>")
            self.parts.append(f"<text x='{x+50}' y='{yy}' font-size='14.5'>{esc(label)}</text>")

    def save(self, name):
        self.parts.append("</svg>")
        path = os.path.join(FIG, name)
        with open(path, "w") as f:
            f.write("\n".join(self.parts) + "\n")
        print(name, os.path.getsize(path))


def auc(y, s):
    o = np.argsort(s, kind="stable"); r = np.empty(len(s), float); r[o] = np.arange(1, len(s) + 1)
    ss = s[o]; i = 0
    while i < len(ss):
        j = i
        while j + 1 < len(ss) and ss[j + 1] == ss[i]:
            j += 1
        if j > i:
            r[o[i:j + 1]] = r[o[i:j + 1]].mean()
        i = j + 1
    n1 = int(y.sum()); n0 = len(y) - n1
    return (r[y == 1].sum() - n1 * (n1 + 1) / 2) / (n1 * n0)


def ablation(d):
    bars = [("Density\nbaseline", "oof_density_logreg", GREY),
            ("Old full9\n(with scale)", "oof_gbm_full9", OCHRE),
            ("Struct GBM\n(no scale)", "oof_gbm_struct", BLUE),
            ("Full9+struct", "oof_gbm_full9_struct", TEAL),
            ("U-Net", "oof_unet", BRICK)]
    vals = [auc(d["y"], d[k]) for _, k, _ in bars]
    pl = Plot(900, 600, 0, 5, 0.50, 0.90)
    pl.axes([], [0.50, 0.55, 0.60, 0.65, 0.70, 0.75, 0.80, 0.85, 0.90],
            "", "AUC (OOF, n=247)",
            f"Scale-shortcut ablation: gain +{vals[2]-vals[0]:.3f} is vs density {vals[0]:.3f}",
            yfmt="{:.2f}")
    for i, ((label, _, color), v) in enumerate(zip(bars, vals)):
        x = pl.X(i + 0.18); w = pl.X(i + 0.82) - x
        pl.parts.append(f"<rect x='{x:.1f}' y='{pl.Y(v):.1f}' width='{w:.1f}' "
                        f"height='{pl.Y(0.50)-pl.Y(v):.1f}' fill='{color}'/>")
        pl.parts.append(f"<text x='{pl.X(i+0.5):.1f}' y='{pl.Y(v)-9:.1f}' font-size='17' text-anchor='middle'>{v:.3f}</text>")
        for j, line in enumerate(label.split("\n")):
            pl.parts.append(f"<text x='{pl.X(i+0.5):.1f}' y='{pl.h-pl.mb+24+j*20}' font-size='15.5' text-anchor='middle'>{esc(line)}</text>")
    pl.save("ablation.svg")
    print("ablation AUC", [round(v, 3) for v in vals])


def risk_coverage(d):
    y, p = d["y"], d["oof_gbm_struct"]
    pts = []
    for thr in np.arange(0.95, 0.049, -0.01):  # 阈值扫描, 与原图同口径
        m = p >= thr
        if m.sum():
            pt = (float(m.mean()), float(1 - y[m].mean()))
            if not pts or pts[-1] != pt:
                pts.append(pt)
    pl = Plot(900, 600, 0, 1.0, 0.05, 1.05)
    pl.axes([0, 0.2, 0.4, 0.6, 0.8, 1.0], [0.2, 0.4, 0.6, 0.8, 1.0],
            "Coverage (fraction recommended)", "Selective risk (failure rate)",
            "Risk-coverage, gbm_struct OOF (n=247)", xfmt="{:.1f}", yfmt="{:.1f}")
    pl.polyline([0, 1.0], [0.10, 0.10], BRICK, dash="7,5")
    pl.polyline([a for a, _ in pts], [b for _, b in pts], BLUE, dots=True)
    pl.legend([("10% risk target", BRICK, "7,5")], 640, 66)
    pl.save("risk_coverage.svg")
    print("risk-coverage pts", len(pts), "first", pts[0], "last", pts[-1])


def pareto():
    raw = json.load(open(os.path.join(HERE, "data", "pareto_curves.json")))
    colors = {"conformal_setsize_struct": BLUE, "conformal_setsize_only": OCHRE,
              "margin_band_struct": TEAL, "margin_band_full9_old": BRICK}
    pl = Plot(900, 640, 85, 325, 114, 202)
    pl.axes([100, 150, 200, 250, 300], [120, 130, 140, 150, 160, 170, 180, 190, 200],
            "mean cost s/board (fast all + upgrades)", "success boards /247",
            "Cascade triage Pareto: conformal set-size vs margin band")
    ah = raw["all_high"]
    pl.polyline([85, 325], [ah["success"], ah["success"]], GREY, 1.2, dash="6,5")
    pl.polyline([ah["mean_cost_s"]] * 2, [114, 202], GREY, 1.2, dash="6,5")
    for name, c in raw["curves"].items():
        pl.polyline(c["mean_cost_s"], c["success"], colors[name])
    pl.legend([(n, colors[n], None) for n in raw["curves"]], 545, 468)
    pl.save("pareto_conformal.svg")
    print("pareto all_high", ah)


if __name__ == "__main__":
    d = load_oof()
    ablation(d)
    risk_coverage(d)
    pareto()

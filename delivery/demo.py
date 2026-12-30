#!/usr/bin/env python3
"""一键演示: 不用装 EDA、不用账号, 一条命令看三态 + 现场跑样本板。

用法: python3 demo.py [--out DIR]
三态为嘉立创 EDA 实机记录 (2026-12-29 新权重); 样本板为本机现场预测。
同时导出证据报告 (md/html/json) 到 --out (默认 demo-out/)。
退出码 0 = 演示跑通 (与 CI 门禁退出码分开, 见 jlc_entry.py --ci)。
"""
import json, os, subprocess, sys
HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, HERE)

REAL_DEVICE = [  # 实机记录, 非本机重算; 来源 README 千板节
    ("denbit", 0.870, "{1}", "大概率布通"),
    ("USB-C", 0.138, "{0}", "快速档大概率布不通"),
    ("LoRaCatKitty", 0.613, "{0,1}", "弃权: 这项我拿不准, 你自己留个心, 先跑快速档实测"),
]

def main():
    out = sys.argv[sys.argv.index("--out") + 1] if "--out" in sys.argv else os.path.join(HERE, "demo-out")
    print("pRoute 一键演示 (布线前预测 + 校准 + 弃权)")
    print("\n三态 (嘉立创 EDA 实机记录):")
    for name, p, pset, advice in REAL_DEVICE:
        print(f"  {name:14s} p={p:.3f} 预测集 {pset:6s} {advice}")
    sample = os.path.join(HERE, "examples", "sample.dsn")
    r = subprocess.run([sys.executable, os.path.join(HERE, "jlc_entry.py"), sample],
                       capture_output=True, text=True)
    result = json.loads(r.stdout[:r.stdout.rindex("}") + 1])
    print(f"\n现场样本板 examples/sample.dsn: p={result['p_fast_success']} "
          f"预测集 {result['conformal_set']} {result['triage_advice']}")
    from report_export import export
    paths = export(result, out)
    print("证据报告:", ", ".join(paths.values()))
    print("千板口径: test231 AUC 0.851, 覆盖 0.883 (名义 0.90), 弃权 26.4%, triage 省 22.8%")
    return 0

if __name__ == "__main__":
    sys.exit(main())

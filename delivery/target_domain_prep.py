#!/usr/bin/env python3
"""目标域对照准备: 批量 annotate 公开 .eprj3/DSN, 生成待填对照跑表。
真值(嘉立创自动布线/FreeRouting同板)须在 Bot Linux EDA 或 HK Windows 实机填,
本脚本不编造真值。用法:
  python3 target_domain_prep.py <板1> [板2 ...] --out data/target_domain_runsheet.json
每块记录 p/预测集/OOD/verdict/findings 数; jlc_*/freerouting_* 字段留空待实机。
分析口径(预注册): n<20 只报对照表与一致率不报 AUC; OOD 单列不混覆盖率;
对照前冻结板单, 不按结果删板, 失败/超时如实记。"""
import argparse, csv, json, os, sys
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from qc_agent import annotate
FIELDS=["board","source_url","license","components","p","prediction_set","ood","verdict",
"findings","jlc_autoroute","jlc_drc","jlc_seconds","freerouting_fast","freerouting_drc","notes"]
def main():
    ap=argparse.ArgumentParser(); ap.add_argument("boards",nargs="+")
    ap.add_argument("--out",default=os.path.join(HERE,"data/target_domain_runsheet.json"))
    a=ap.parse_args(); rows=[]
    for b in a.boards:
        r=annotate(b)
        rows.append({"board":os.path.basename(b.rstrip("/")), "source_url":"", "license":"",
          "components":r.get("components"), "p":round(r["p_fast_success"],4),
          "prediction_set":r["conformal_set"], "ood":bool(r["ood"]["ood"]),
          "verdict":r["verdict"], "findings":len(r["findings"]),
          "jlc_autoroute":"", "jlc_drc":"", "jlc_seconds":"",
          "freerouting_fast":"", "freerouting_drc":"", "notes":"真值待实机填"})
        print(rows[-1])
    json.dump(rows,open(a.out,"w"),ensure_ascii=False,indent=1)
    csvp=a.out.rsplit(".",1)[0]+".csv"
    with open(csvp,"w",newline="") as f:
        w=csv.DictWriter(f,fieldnames=FIELDS); w.writeheader(); w.writerows(rows)
    print("wrote",a.out,csvp)
if __name__=="__main__": main()

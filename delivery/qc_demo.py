#!/usr/bin/env python3
"""质检演示(约3分钟口播脚本+实跑): AI画 -> pRoute标注 -> 按action改 -> 复检。
实跑样本板 annotate; 改版用 qc_multimodel_demo 已实跑结果(p 0.047->0.083)
作对照引用, 不现场编造。输出演示讲稿与关键数字, 供录屏照读。"""
import json, os, sys
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE)
from qc_agent import annotate
def main():
    r=annotate(os.path.join(HERE,"examples/sample.eprj3"))
    demo=json.load(open(os.path.join(HERE,"data/qc_multimodel_demo.json")))
    steps=[
     ("0:00 AI先画","画板 AI 给出布局, 不问它自己觉得行不行。"),
     ("0:30 pRoute标注",f"样本板 p={r['p_fast_success']:.3f}, 预测集 {r['conformal_set']}, "
      f"verdict={r['verdict']}, findings {len(r['findings'])} 条: "+
      "; ".join(f["kind"] for f in r["findings"])),
     ("1:30 AI带标记改","画板 AI 只读 findings[].action 改热点附近器件, 判定权不在 LLM。"),
     ("2:15 复检","已实跑三家按标注移位后 p 0.047->0.083, verdict 仍 revise, "
      "findings 未消就继续改, 不硬放行。"),
     ("2:45 弃权","OOD/预测集{0,1} 时 abstain 交人工或高努力, 这是质检员和画板 AI 的分工。")]
    for t,s in steps: print(t,s)
    json.dump({"sample_p":r["p_fast_success"],"verdict":r["verdict"],"steps":steps},
      open(os.path.join(HERE,"data/qc_demo_transcript.json"),"w"),ensure_ascii=False,indent=1)
if __name__=="__main__": main()

#!/usr/bin/env python3
"""演示 v2 (2026-12-25 定案版): 同三块真实板, 板级概率换 gbm_struct OOF,
conformal q 校准集算, 加 triage 调度建议与引脚密度拥塞图. 器件级未校准明标."""
import json, os, sys
import numpy as np
import matplotlib; matplotlib.use("Agg")
import matplotlib.pyplot as plt
from matplotlib.patches import Polygon as MplPolygon
from matplotlib.colors import ListedColormap, BoundaryNorm
from matplotlib.cm import ScalarMappable
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); sys.path.insert(0,os.path.join(HERE,".."))
from dsn_features import parse_board
from make_demo import device_confidence
DEMO=os.path.join(HERE,"demo_v2"); os.makedirs(DEMO,exist_ok=True)
CMAP=ListedColormap(["#e36c0a","#f2c94c","#56b4e9","#0053d6"]); NORM=BoundaryNorm([0,50,70,90,100],CMAP.N)
lab={}
for l in open(os.path.join(HERE,"labels.jsonl")):
    r=json.loads(l); lab.setdefault(f"{r['source']}__{r['board_id']}",{})[r["profile"]]=r
keys=sorted(lab)
d=np.load(os.path.join(HERE,"output_struct","oof_struct.npz")); assert list(d["keys"])==keys
p=dict(zip(keys,d["oof_gbm_struct"])); p_unet=dict(zip(keys,d["oof_unet"]))
ct=json.load(open(os.path.join(HERE,"output_triage","conformal_triage_results.json")))
q=ct["conformal"]["gbm_struct"]["q"]
cases=[("low","pcbench__custom_cpu--register_custom_cpu--register"),
       ("mid","corpus__UzixLS__atfblast__atfblast"),
       ("high","pcbench__stm32_ccd_camera_ccd")]
out=[]
for tier,key in cases:
    pb=float(p[key]); has1,has0=(1-pb)<=q,pb<=q
    cset="{"+",".join(s for s,h in (("0",has0),("1",has1)) if h)+"}"
    sz=int(has1)+int(has0)
    if sz==2: advice="预测集 {0,1} 不确定: 快速档先跑, 失败则优先升级高努力 (triage 第一梯队)"
    elif has1: advice="预测集 {1}: 直接快速档, 不预留高努力算力"
    else: advice="预测集 {0}: 快速档大概率失败, 预算紧可直接高努力或改布局; 级联口径下失败后排升级队尾"
    board=parse_board(os.path.join(HERE,"dsn",key+".dsn"))
    conf,_=device_confidence(board,pb)
    boundary=np.array(board["boundary"],float)
    fig,axes=plt.subplots(1,2,figsize=(15,6.5))
    ax=axes[0]; ax.add_patch(MplPolygon(boundary,closed=True,fill=False,ec="black",lw=1.5))
    bw=boundary[:,0].max()-boundary[:,0].min(); pad=0.012*bw
    pins_by_ref={}
    for name,(px,py) in board["pin_xy"].items(): pins_by_ref.setdefault(name.rsplit("-",1)[0],[]).append((px,py))
    for ref,(img,x,y,side,rot) in board["places"].items():
        pts=np.array(pins_by_ref.get(ref,[(x,y)]),float); lo,hi=pts.min(0)-pad,pts.max(0)+pad
        ax.add_patch(MplPolygon([[lo[0],lo[1]],[hi[0],lo[1]],[hi[0],hi[1]],[lo[0],hi[1]]],closed=True,
                                fc=CMAP(NORM(conf[ref])),ec="black",lw=0.4,alpha=0.9))
    pins=np.array(list(board["pin_xy"].values()),float)
    if len(pins): ax.scatter(pins[:,0],pins[:,1],s=2,c="black",alpha=0.5,lw=0)
    ax.set_aspect("equal"); ax.set_xticks([]); ax.set_yticks([])
    ax.set_title("device confidence (UNCALIBRATED heuristic, pLDDT-style)",fontsize=10)
    cb=fig.colorbar(ScalarMappable(cmap=CMAP,norm=NORM),ax=ax,ticks=[25,60,80,95],shrink=0.85)
    # 拥塞图: 引脚密度 64x64 网格 (U-Net 输入同类量, 非 U-Net 输出)
    ax2=axes[1]
    if len(pins):
        H,xe,ye=np.histogram2d(pins[:,0],pins[:,1],bins=64,
            range=[[boundary[:,0].min(),boundary[:,0].max()],[boundary[:,1].min(),boundary[:,1].max()]])
        im=ax2.imshow(H.T,origin="lower",cmap="inferno",aspect="auto",
                      extent=[xe[0],xe[-1],ye[0],ye[-1]])
        fig.colorbar(im,ax=ax2,shrink=0.85,label="pins per cell")
    ax2.set_xticks([]); ax2.set_yticks([])
    ax2.set_title("pin-density congestion map (64x64)",fontsize=10)
    f,h=lab[key]["fast"],lab[key]["high"]
    fig.suptitle(f"{tier} density {f['density']:.2f}/cm2  P(fast success)={pb:.3f}  conformal90 set={cset}  "
                 f"true fast={f.get('success')} high={h.get('success')}\n{key}",fontsize=11)
    fig.tight_layout(); png=os.path.join(DEMO,f"case_{tier}.png"); fig.savefig(png,dpi=150); plt.close(fig)
    hot=sorted(conf.items(),key=lambda kv:kv[1])[:5]
    out.append({"tier":tier,"key":key,"density":f["density"],"p_board_struct_oof":round(pb,3),
      "p_unet_oof":round(float(p_unet[key]),3),"conformal_set":cset,"set_size":sz,"triage_advice":advice,
      "true_fast":f.get("success"),"true_fast_completion":f.get("completion"),
      "true_high":h.get("success"),"true_high_completion":h.get("completion"),
      "hotspots":[{"ref":r,"conf":round(v,1)} for r,v in hot],"png":os.path.basename(png)})
    print(tier,key,round(pb,3),cset,f.get("success"),h.get("success"))
json.dump({"q":q,"model":"gbm_struct OOF","cases":out},open(os.path.join(DEMO,"demo_v2_cases.json"),"w"),ensure_ascii=False,indent=1)
print("done")

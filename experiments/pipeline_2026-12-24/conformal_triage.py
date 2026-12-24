#!/usr/bin/env python3
"""共形集大小升级信号 triage 复算 (2026-12-25).
主模型 gbm_struct OOF (output_struct). q 用 splits.json 校准集 124 板的 OOF 分数
算 (score=1-p_y, alpha=0.1 有限样本修正分位), 集大小对全 247 板算.
策略: 快速全跑, fast 失败板内按 集大小降序, 同集大小 margin 带排序 升级.
对照 margin_band (旧 full9 与新 struct 两种 p) 同口径 Pareto + 组聚类 bootstrap.
"""
import json, os
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__))
lab={}
for line in open(os.path.join(HERE,"labels.jsonl")):
    r=json.loads(line); lab.setdefault(f"{r['source']}__{r['board_id']}",{})[r["profile"]]=r
keys=sorted(lab)
group=np.array([f"{lab[k]['fast']['source']}+{lab[k]['fast']['genealogy_group'].lower()}" for k in keys])
yf=np.array([lab[k]["fast"].get("success") is True for k in keys],int)
yh=np.array([lab[k]["high"].get("success") is True for k in keys],int)
tf=np.array([lab[k]["fast"]["elapsed_s"] for k in keys],float)
th=np.array([lab[k]["high"]["elapsed_s"] for k in keys],float)
fail=yf==0
d=np.load(os.path.join(HERE,"output_struct","oof_struct.npz"))
assert list(d["keys"])==keys
p_struct=d["oof_gbm_struct"]; p_full9=d["oof_gbm_full9"]
splits=json.load(open(os.path.join(HERE,"splits.json")))
cal_keys=set(splits["calibration"]); test_keys=set(splits["test"])
cal=np.array([k in cal_keys for k in keys]); test=np.array([k in test_keys for k in keys])
print("cal/test",cal.sum(),test.sum())

def conformal_q(p,y,mask,alpha=0.1):
    s=np.where(y[mask]==1,1-p[mask],p[mask])
    n=len(s); lvl=min(1.0,np.ceil((n+1)*(1-alpha))/n)
    return float(np.quantile(s,lvl,method="higher")),n
def set_size(p,q):
    inc1=(1-p)<=q; inc0=p<=q
    return inc1.astype(int)+inc0.astype(int),inc1,inc0

out={}
for name,p in [("gbm_struct",p_struct),("gbm_full9",p_full9)]:
    q,n=conformal_q(p,yf,cal)
    sz,inc1,inc0=set_size(p,q)
    cov_test=float(np.mean(np.where(yf[test]==1,inc1[test],inc0[test])))
    out[name]={"q":q,"cal_n":n,"test_coverage":cov_test,
      "set_size_dist_all":{str(s):int((sz==s).sum()) for s in (0,1,2)},
      "set_size_dist_fastfail":{str(s):int(((sz==s)&fail).sum()) for s in (0,1,2)},
      "gap_rate_by_setsize_fail":{str(s):(float(yh[fail&(sz==s)].mean()) if (fail&(sz==s)).sum() else None) for s in (0,1,2)}}
    print(name,out[name])

# 策略排序 (fast 失败板内)
sz_s,_,_=set_size(p_struct,out["gbm_struct"]["q"])
strategies={
 "conformal_setsize_struct": sz_s*10 - np.abs(p_struct-0.5),   # 集大先, 同集 margin
 "conformal_setsize_only": sz_s.astype(float),                  # 纯集大小, 同集任意(稳定序)
 "margin_band_struct": -np.abs(p_struct-0.5),
 "margin_band_full9_old": -np.abs(p_full9-0.5),
}
def curve(score):
    idx=np.where(fail)[0]; order=idx[np.argsort(-score[idx],kind="stable")]
    succ=yf.sum()+np.concatenate([[0],np.cumsum(yh[order])])
    cost=tf.mean()+np.concatenate([[0],np.cumsum(th[order])])/len(keys)
    return order,succ,cost
curves={n:curve(s) for n,s in strategies.items()}
ks=[20,40,60,80,100,129]
table={}
for k in ks:
    table[k]={n:{"success":int(c[1][k]),"mean_cost_s":round(float(c[2][k]),1)} for n,c in curves.items()}
    print(k,table[k])
all_high_cost=float(th.mean())
for target in (170,180,190):
    row={}
    for n,c in curves.items():
        ok=np.where(c[1]>=target)[0]
        k=int(ok[0]) if len(ok) else None
        row[n]={"k":k,"cost":round(float(c[2][k]),1) if k is not None else None,
                "saving_pct":round(100*(1-c[2][k]/all_high_cost),1) if k is not None else None}
    print("target",target,row); table[f"target{target}"]=row
for frac in (0.6,0.8):
    row={}
    for n,c in curves.items():
        ok=np.where(c[2]<=frac*all_high_cost)[0]; k=int(ok[-1])
        row[n]={"k":k,"success":int(c[1][k])}
    print("budget",frac,row); table[f"budget{frac}"]=row

# 组聚类 bootstrap 配对差 conformal vs margin_struct / margin_full9
rng=np.random.default_rng(20261225)
uniq=list(sorted(set(group))); gidx={g:np.where(group==g)[0] for g in uniq}
orders={n:c[0] for n,c in curves.items()}
def boot_eval(idx,k):
    # 在重抽样本内: 快速全跑 + 按原排序升级失败板前 k 个(样本内出现次数计)
    pos={b:i for i,b in enumerate(idx)}
    res={}
    for n,order in orders.items():
        up=[b for b in order if b in pos][:k]
        succ=yf[idx].sum()+yh[up].sum() if up else yf[idx].sum()
        cost=tf[idx].mean()+(th[up].sum()/len(idx) if up else 0)
        res[n]=(succ/len(idx),cost)
    return res
boot={}
for k in (40,60,80):
    diffs={n:[] for n in strategies}
    for _ in range(1000):
        gs=rng.choice(uniq,size=len(uniq),replace=True)
        idx=np.concatenate([gidx[g] for g in gs])
        r=boot_eval(idx,k)
        for n in strategies:
            diffs[n].append(r[n][0]-r["margin_band_struct"][0])
    boot[k]={n:{"diff_vs_margin_struct":round(float(np.mean(v)),4),
                 "ci95":[round(float(np.quantile(v,0.025)),4),round(float(np.quantile(v,0.975)),4)]}
             for n,v in diffs.items()}
    print("boot k",k,boot[k])

res={"conformal":out,"pareto_table":{str(k):v for k,v in table.items()},
     "bootstrap_paired_diff_success_rate":{str(k):v for k,v in boot.items()},
     "all_fast":{"success":int(yf.sum()),"mean_cost_s":round(float(tf.mean()),1)},
     "all_high":{"success":int(yh.sum()),"mean_cost_s":round(all_high_cost,1)},
     "note":"q from calibration 124 OOF scores; set size on all 247 OOF; cost elapsed_s 4-worker wall"}
os.makedirs(os.path.join(HERE,"output_triage"),exist_ok=True)
json.dump(res,open(os.path.join(HERE,"output_triage","conformal_triage_results.json"),"w"),ensure_ascii=False,indent=1)
# Pareto 图
import matplotlib
matplotlib.use("Agg"); import matplotlib.pyplot as plt
plt.figure(figsize=(7,5))
for n,c in curves.items():
    plt.plot(c[2],c[1],label=n)
plt.axhline(197,color="gray",ls="--",lw=1); plt.axvline(all_high_cost,color="gray",ls="--",lw=1)
plt.xlabel("mean cost s/board (fast all + upgrades)"); plt.ylabel("success boards /247")
plt.title("Cascade triage Pareto: conformal set-size vs margin band"); plt.legend(fontsize=8); plt.grid(alpha=.3)
plt.tight_layout(); plt.savefig(os.path.join(HERE,"output_triage","pareto_conformal.png"),dpi=150)
print("saved")

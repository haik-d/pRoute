#!/usr/bin/env python3
"""千板版部署模型导出 + triage 复算 (2026-12-26).
部署: 主拆分 train462 拟合 GBMStumps(旧超参), cal228 算 split conformal q.
不用 train+cal 重训 (那会使 q 失效). test231 只评估 triage.
triage 主口径: test231, fast 全跑 + fast 失败按 margin(-|p-0.5|) 升级 high;
目标 = 达到 all-high 成功数的 86% (旧口径), 报相对 all-high 算力节省 + 谱系整群 bootstrap CI.
对照: random 期望, low_p. 敏感性: 921 板谱系分组 5 折 OOF 同口径.
删失: fast 或 high 任一 success=None 剔除 triage, 明报 n.
"""
import json, os, sys, collections
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); PROUTE=os.path.abspath(os.path.join(HERE,"..",".."))
sys.path.insert(0,HERE); sys.path.insert(0,os.path.join(PROUTE,"experiments","pipeline_2026-12-24"))
import retrain1000 as R
from run_formal_analysis import GBMStumps

boards=R.assemble(); feats=R.extract(boards)
res=json.load(open(os.path.join(HERE,"retrain1000_results.json")))
cols=res["cols"]; logf=sorted(c for c in cols if any(s in c for s in ("rudy","pinrudy","peak","cross")))
def X(uids):
    return np.array([[np.log1p(max(feats[u].get(c,0.0),0.0)) if c in logf else feats[u].get(c,0.0)
                      for c in cols] for u in uids],float)
splits={k:v["uids"] for k,v in res["splits"].items()}
model=GBMStumps().fit(X(splits["train"]),np.array([boards[u]["y"] for u in splits["train"]],float))
pcal=model.predict(X(splits["cal"])); ycal=np.array([boards[u]["y"] for u in splits["cal"]])
q=R.conformal_q(pcal,ycal)
print("q",q,"expected 0.6734")
assert abs(q-0.6734)<5e-4, q
# verify test AUC matches reported (sanity, not selection)
pte=model.predict(X(splits["test"])); yte=np.array([boards[u]["y"] for u in splits["test"]])
import calibration as cal; print("test AUC",cal.auc(pte,yte))

# export deployed model (same schema as before + meta)
out={"features":cols,"log_features":logf,"init":float(model.init),"lr":model.lr,
 "stumps":[{"j":int(j),"thr":float(t),"lv":float(lv),"rv":float(rv)} for j,t,lv,rv in model.stumps],
 "meta":{"version":"1000board-train462","trained_on":"train split 462 of 957 labeled (921 usable), seed 20261226",
  "conformal_q":round(float(q),4),"cal_n":len(splits["cal"]),"nominal_coverage":0.90,
  "test_n":len(splits["test"]),"test_auc":0.839,"test_auc_ci":[0.781,0.893],
  "test_coverage_main_split":0.870,"coverage_median_20repeats":0.903,
  "abstain_median_20repeats":0.342,"tierA_test_auc":0.805,"tierB_test_auc":0.915}}
json.dump(out,open(os.path.join(PROUTE,"delivery/data/gbm_struct_model.json"),"w"))
print("model exported stumps",len(out["stumps"]))

# labels both profiles
lab={}
def add(uid,r): lab.setdefault(uid,{})[r["profile"]]=r
for r in R.jl(os.path.join(PROUTE,"experiments/pipeline_2026-12-24/labels.jsonl")): add(f"{r['source']}__{r['board_id']}",r)
for r in R.jl(os.path.join(PROUTE,"experiments/pcbench_preexp_2026-12-25/labels100.jsonl")): add(f"pcbench__{r['board_id']}",r)
for f in ("labels_local294.jsonl","labels_missing359.jsonl"):
    for r in R.jl(os.path.join(HERE,f)): add(r["board_id"],r)

def triage(uids,p,seed=20261226,nboot=2000,include_censored=False):
    keep=list(range(len(uids))) if include_censored else [i for i,u in enumerate(uids) if lab[u]["fast"].get("success") is not None and lab[u]["high"].get("success") is not None]
    u=[uids[i] for i in keep]; p=np.asarray(p)[keep]
    yf=np.array([lab[x]["fast"].get("success") is True for x in u],int)
    yh=np.array([lab[x]["high"].get("success") is True for x in u],int)
    tf=np.array([lab[x]["fast"]["elapsed_s"] for x in u],float)
    th=np.array([lab[x]["high"]["elapsed_s"] for x in u],float)
    gap=((yf==0)&(yh==1)).astype(int); groups=[boards[x]["group"] for x in u]
    def evaluate(idx,score):
        yf_,yh_,tf_,th_,gap_,s_=yf[idx],yh[idx],tf[idx],th[idx],gap[idx],score[idx]
        fail=np.where(yf_==0)[0]; order=fail[np.argsort(-s_[fail],kind="stable")]
        succ=yf_.sum()+np.concatenate([[0],np.cumsum(gap_[order])])
        cost=tf_.mean()+np.concatenate([[0],np.cumsum(th_[order])])/len(idx)
        allhigh_cost=th_.mean(); target=0.86*yh_.sum()
        hit=np.where(succ>=target)[0]; k=int(hit[0]) if len(hit) else len(order)
        return dict(k=k,success=float(succ[k]),target=float(target),all_high_success=int(yh_.sum()),
            mean_cost_s=float(cost[k]),all_high_mean_cost_s=float(allhigh_cost),
            saving_pct=float(100*(1-cost[k]/allhigh_cost)))
    scores={"margin_band":-np.abs(p-0.5),"low_p":-p}
    idx=np.arange(len(u)); out={"n":len(u),"n_excluded_censored":len(uids)-len(u),
        "fast_success":int(yf.sum()),"high_success":int(yh.sum()),"gap":int(gap.sum()),
        "mean_cost_fast_s":float(tf.mean()),"mean_cost_high_s":float(th.mean()),"strategies":{}}
    # random expected analytic
    nf=int((yf==0).sum()); target=0.86*yh.sum()
    k_rand=max(0.0,(target-yf.sum())*nf/max(gap.sum(),1))
    cost_rand=tf.mean()+k_rand*th[yf==0].mean()/len(u)
    out["strategies"]["random_expected"]={"k":float(k_rand),"mean_cost_s":float(cost_rand),
        "saving_pct":float(100*(1-cost_rand/th.mean()))}
    rng=np.random.default_rng(seed); uniq=sorted(set(groups))
    gidx={g:np.where(np.array(groups)==g)[0] for g in uniq}
    for name,score in scores.items():
        r=evaluate(idx,score)
        vals=[]
        for _ in range(nboot):
            pick=rng.choice(len(uniq),len(uniq),replace=True)
            bidx=np.concatenate([gidx[uniq[i]] for i in pick])
            vals.append(evaluate(bidx,score)["saving_pct"])
        r["saving_ci95_group_boot"]=[float(np.percentile(vals,2.5)),float(np.percentile(vals,97.5))]
        out["strategies"][name]=r
    return out

test_tri=triage(splits["test"],pte)
print("TEST triage",json.dumps(test_tri,indent=1))
# OOF sensitivity 921
usable=[u for u in sorted(boards) if u in feats and not boards[u]["censored"]]
# grouped 5-fold greedy by group
rng=np.random.default_rng(20261226); gmap=collections.defaultdict(list)
for u in usable: gmap[boards[u]["group"]].append(u)
glist=list(gmap.values()); rng.shuffle(glist); glist.sort(key=len,reverse=True)
folds=[[] for _ in range(5)]
for g in glist: folds[int(np.argmin([len(f) for f in folds]))]+=g
poof=np.zeros(len(usable)); pos={u:i for i,u in enumerate(usable)}
for f in folds:
    tr=[u for u in usable if u not in set(f)]
    m=GBMStumps().fit(X(tr),np.array([boards[u]["y"] for u in tr],float))
    for u,v in zip(f,m.predict(X(f))): poof[pos[u]]=v
yall=np.array([boards[u]["y"] for u in usable]); print("OOF921 AUC",cal.auc(poof,yall))
oof_tri=triage(usable,poof)
print("OOF triage",json.dumps(oof_tri,indent=1))
result={"q":round(float(q),4),"test231_triage":test_tri,"test231_triage_incl_censored_cost":triage(splits["test"],pte,include_censored=True),"oof921_auc":float(cal.auc(poof,yall)),"oof921_triage":oof_tri,"oof921_triage_incl_censored_cost":triage(usable,poof,include_censored=True),
 "note":"margin 主口径; 86% all-high 成功目标同旧; 成本 elapsed_s 实测含并行争抢, 跨批次主机不同(VM/Windows)明标"}
json.dump(result,open(os.path.join(HERE,"triage1000_results.json"),"w"),ensure_ascii=False,indent=1)

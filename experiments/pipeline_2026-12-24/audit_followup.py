#!/usr/bin/env python3
"""审计剩余项复算: Mondrian共形 / 嵌套CV / AUC CI / 单特征差距CI / 导出结构GBM.
口径: 247板 fast标签, 谱系分组, splits校准124/测试123不重切, 密度三档按全集三分位.
"""
import json, os, sys
import numpy as np
HERE=os.path.dirname(os.path.abspath(__file__)); sys.path.insert(0,HERE); sys.path.insert(0,os.path.join(HERE,".."))
import calibration as cal
from run_formal_analysis import GBMStumps, make_folds, design, LOGF
from struct_boost import struct_one  # noqa (确保特征定义同源)

def load_jsonl(p): return [json.loads(l) for l in open(p)]
feats={r["board_id"]:r for r in load_jsonl(os.path.join(HERE,"output_formal/board_features_formal.jsonl"))}
labels=load_jsonl(os.path.join(HERE,"labels.jsonl")); splits=json.load(open(os.path.join(HERE,"splits.json")))
lab={}
for r in labels: lab.setdefault(f"{r['source']}__{r['board_id']}",{})[r["profile"]]=r
keys=sorted(lab); kidx={k:i for i,k in enumerate(keys)}
group=np.array([f"{lab[k]['fast']['source']}+{lab[k]['fast']['genealogy_group'].lower()}" for k in keys])
y=np.array([1 if lab[k]["fast"].get("success") is True else 0 for k in keys])
oof=np.load(os.path.expanduser("~/workspace/proute/delivery/data/oof_struct.npz"))
assert list(oof["keys"])==keys
p=oof["oof_gbm_struct"]; dens=np.array([feats[k]["density_conn_per_cm2"] for k in keys])
cal_idx=np.array([kidx[k] for k in splits["calibration"]]); test_idx=np.array([kidx[k] for k in splits["test"]])
edges=np.quantile(dens,[1/3,2/3]); tier=np.digitize(dens,edges)  # 0低1中2高
res={}

def boot_group(stat_fn, idx, n=2000, seed=7):
    rng=np.random.default_rng(seed); units={}
    for i in idx: units.setdefault(group[i],[]).append(i)
    us=list(units.values()); vals=[]
    for _ in range(n):
        pick=rng.integers(0,len(us),len(us)); ii=np.concatenate([us[j] for j in pick])
        v=stat_fn(ii)
        if v is not None and np.isfinite(v): vals.append(v)
    return [round(float(np.percentile(vals,2.5)),3),round(float(np.percentile(vals,97.5)),3)]

# 1 Mondrian: 每档校准集算q_tier, 测试集覆盖; 对照全局q
def conf_q(scores, alpha=0.10):
    s=np.sort(scores); k=int(np.ceil((len(s)+1)*(1-alpha)))-1
    return float(s[min(k,len(s)-1)])
score=np.where(y==1,1-p,p)
q_global=conf_q(score[cal_idx])
def cover(idx,q): return float(np.mean(score[idx]<=q))
mond={"q_global":round(q_global,3),"global_test_coverage":round(cover(test_idx,q_global),3),
      "global_test_n":int(len(test_idx)),"tiers":{}}
for t,nm in [(0,"low"),(1,"mid"),(2,"high")]:
    ci_=cal_idx[tier[cal_idx]==t]; ti=test_idx[tier[test_idx]==t]
    q=conf_q(score[ci_])
    mond["tiers"][nm]={"cal_n":int(len(ci_)),"test_n":int(len(ti)),"q_mondrian":round(q,3),
      "coverage_global_q":round(cover(ti,q_global),3),
      "coverage_mondrian":round(cover(ti,q),3),
      "coverage_mondrian_ci95_groupboot":boot_group(lambda ii,q=q: float(np.mean(score[ii]<=q)),ti),
      "set_size_mondrian":round(float(np.mean((p[ti]<=q).astype(int)+(p[ti]>=1-q).astype(int))),3)}
allq=np.array([conf_q(score[cal_idx[tier[cal_idx]==tier[i]]]) for i in test_idx])
mond["mondrian_test_coverage"]=round(float(np.mean(score[test_idx]<=allq)),3)
mond["mondrian_set_size"]=round(float(np.mean((p[test_idx]<=allq).astype(int)+(p[test_idx]>=1-allq).astype(int))),3)
mond["global_set_size"]=round(float(np.mean((p[test_idx]<=q_global).astype(int)+(p[test_idx]>=1-q_global).astype(int))),3)
res["mondrian"]=mond

# 2 AUC自身CI (247 OOF, 谱系组聚类) + 单特征差距CI
sfeats=np.load(os.path.join(HERE,"output_struct/struct_boards.npz"),allow_pickle=True)["feats"].item()
single=np.array([sfeats[k]["pindens_smooth_peak"] for k in keys],float)
# 单特征方向: 密度峰值越高越难布通 -> 取负
single_p=-single
res["auc_ci"]={
 "gbm_struct_247":round(cal.auc(p,y),3),
 "gbm_struct_247_ci95":boot_group(lambda ii: cal.auc(p[ii],y[ii]) if len(set(y[ii]))>1 else None,np.arange(len(y))),
 "single_pindens_smooth_peak":round(cal.auc(single_p,y),3),
 "single_ci95":boot_group(lambda ii: cal.auc(single_p[ii],y[ii]) if len(set(y[ii]))>1 else None,np.arange(len(y))),
 "gap_model_minus_single":round(cal.auc(p,y)-cal.auc(single_p,y),3),
 "gap_ci95_paired_groupboot":boot_group(lambda ii: cal.auc(p[ii],y[ii])-cal.auc(single_p[ii],y[ii]) if len(set(y[ii]))>1 else None,np.arange(len(y)))}

# 3 0.793差值CI: 预实验100样本外概率 (analyze_preexp产物)
pre=json.load(open(os.path.expanduser("~/workspace/proute/experiments/pcbench_preexp_2026-12-25/preexp_results.json")))
res["preexp_keys"]=list(pre.keys())[:20]

# 4 嵌套CV: 外层谱系5折(1重复), 内层选 n_iter/lr/min_leaf 网格, 与固定超参对照
for k in keys: feats[k].update(sfeats.get(k,{}))
struct_cols=json.load(open(os.path.join(HERE,"output_struct/struct_results.json")))["struct_cols"]
LOGF.update([c for c in struct_cols if any(s in c for s in ("rudy","pinrudy","peak","cross"))])
X=design(feats,keys,struct_cols)
grid=[(80,0.1,3),(40,0.1,3),(120,0.05,3),(80,0.1,8),(40,0.05,8)]
outer=make_folds(y,list(group),repeats=1)[0]
p_nested=np.full(len(y),np.nan); p_fixed=np.full(len(y),np.nan); chosen=[]
for f in range(5):
    te,tr=outer==f,outer!=f
    inner=make_folds(y[tr],list(group[tr]),repeats=1,seed=99)[0]
    best=None
    for cfg in grid:
        pp=np.full(tr.sum(),np.nan)
        for g in range(5):
            itr,ite=inner!=g,inner==g
            m=GBMStumps(n_iter=cfg[0],lr=cfg[1],min_leaf=cfg[2]).fit(X[tr][itr],y[tr][itr])
            pp[ite]=m.predict(X[tr][ite])
        a=cal.auc(pp,y[tr])
        if best is None or a>best[0]: best=(a,cfg)
    chosen.append(best[1])
    m=GBMStumps(n_iter=best[1][0],lr=best[1][1],min_leaf=best[1][2]).fit(X[tr],y[tr])
    p_nested[te]=m.predict(X[te])
    p_fixed[te]=GBMStumps().fit(X[tr],y[tr]).predict(X[te])
    print("outer",f,"chosen",best,flush=True)
res["nested_cv"]={"grid":[list(g) for g in grid],"chosen_per_outer":[list(c) for c in chosen],
 "nested_auc":round(cal.auc(p_nested,y),3),
 "nested_ci95":boot_group(lambda ii: cal.auc(p_nested[ii],y[ii]) if len(set(y[ii]))>1 else None,np.arange(len(y))),
 "fixed_same_outer_auc":round(cal.auc(p_fixed,y),3),
 "oof_reported_auc":round(cal.auc(p,y),3),
 "note":"外层单重复5折; 报告OOF为50重复平均, 口径不同只比量级"}

# 5 全量训练结构GBM导出stumps JSON给入口
m=GBMStumps().fit(X,y)
model={"features":struct_cols,"log_features":sorted(LOGF & set(struct_cols)),
 "init":float(m.init),"lr":m.lr,
 "stumps":[{"j":int(s[0]),"thr":float(s[1]),"lv":float(s[2]),"rv":float(s[3])} for s in m.stumps],
 "train_auc_insample":round(cal.auc(m.predict(X),y),3),"n_train":int(len(y))}
out=os.path.expanduser("~/workspace/proute/delivery/data/gbm_struct_model.json")
json.dump(model,open(out,"w"),ensure_ascii=False)
res["exported_model"]={"path":"delivery/data/gbm_struct_model.json","n_stumps":len(m.stumps),
 "insample_auc":model["train_auc_insample"]}
json.dump(res,open(os.path.join(HERE,"output_struct/audit_followup.json"),"w"),ensure_ascii=False,indent=1)
print(json.dumps(res,ensure_ascii=False,indent=1))

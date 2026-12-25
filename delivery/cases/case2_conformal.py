"""案例2 共形覆盖与弃权。固定种子 20261225。"""
import numpy as np, os, sys, json
np.random.seed(20261225)
base=os.path.join(os.path.dirname(__file__),'..','data')
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from oof_data import load_oof
d=load_oof(); y=d['y']; p=d['oof_gbm_struct']
cases=json.load(open(base+'/demo_v2_cases.json'))
q=cases['q']; print(f"共形分位数 q={q:.3f} 名义覆盖=0.90")
# 预测集: p>1-q 含1, p<q 含0
size=((p>1-q).astype(int)+(p<q).astype(int))
cover=np.where(y==1,p>1-q,p<q)
print(f"OOF覆盖={cover.mean():.3f} n={len(y)} 集大小2占比={(size==2).mean():.3f}")
for thr in [0.5,0.7,0.8]:
    m=p>=thr
    if m.sum(): print(f"阈值{thr} 推荐{m.sum()}块 风险(推荐中快速失败)={1-y[m].mean():.3f} 覆盖={m.mean():.3f}")

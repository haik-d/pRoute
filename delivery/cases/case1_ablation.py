"""案例1 去规模消融。固定种子 20261225。期望输出见 README。"""
import numpy as np, os, sys
np.random.seed(20261225)
sys.path.insert(0,os.path.join(os.path.dirname(__file__),'..'))
from oof_data import load_oof
d=load_oof()
y=d['y']
def auc(y,s):
    o=np.argsort(s,kind='stable'); r=np.empty(len(s),float); r[o]=np.arange(1,len(s)+1)
    ss=s[o]; i=0
    while i<len(ss):
        j=i
        while j+1<len(ss) and ss[j+1]==ss[i]: j+=1
        if j>i: r[o[i:j+1]]=r[o[i:j+1]].mean()
        i=j+1
    n1=int(y.sum()); n0=len(y)-n1
    return (r[y==1].sum()-n1*(n1+1)/2)/(n1*n0)
for name,key in [('密度基线','oof_density_logreg'),('旧full9含规模','oof_gbm_full9'),('去规模结构GBM','oof_gbm_struct'),('U-Net','oof_unet')]:
    print(f"{name} AUC={auc(y,d[key]):.3f} n={len(y)} 正类={int(y.sum())}")
print(f"结构相对密度基线增益={auc(y,d['oof_gbm_struct'])-auc(y,d['oof_density_logreg']):+.3f}")

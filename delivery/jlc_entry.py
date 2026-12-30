"""JLCEDA 入口(工具生态): 读 .eprj3 工程目录或 DSN 文件, 输出 triage 判定+置信度+拥塞热点。

用法: python3 jlc_entry.py <工程.eprj3目录|board.dsn> [--png out.png] [--report DIR] [--ci]
--ci 退出码: {1}=0 放行, {0}=1 不放行, {0,1}/OOD=2 弃权交人工, 用法错误=3。
--report DIR 导出证据报告 md/html/json。
DSN 与 .eprj3 工程目录(pcb/*.epcb2)均走结构 GBM(44 拥塞特征,
data/gbm_struct_model.json, 千板版 train462 拟合, test231 AUC 0.851 [0.790,0.904], A档0.828);
.eprj3 解析见 eprj3.py, 失败时回退密度基线并明标。
共形集按 q=0.6879(cal228 split conformal, test231 覆盖 0.883, 名义 0.90; 20次重复中位 0.897)。
OOD 板强制弃权 {0,1}(见 ood.py)。规则特征为辅助量, 不进 GBM。
"""
import sys, os, re, json, math
Q=0.6879
def parse_dsn(path):
    t=open(path,errors='ignore').read()
    pins=len(re.findall(r'\(pin\s',t)); comps=len(re.findall(r'\(component\s',t)); nets=len(re.findall(r'\(net\s',t))
    res=re.search(r'\(resolution\s+um\s+(\d+)\)',t); scale=(int(res.group(1))*100) if res else 1
    pts=[(float(a)/scale,float(b)/scale) for a,b in re.findall(r'\(place\s+\S+\s+([-\d.]+)\s+([-\d.]+)',t)]
    m=re.search(r'\(boundary\s+\(path pcb [\d.]+ ([\d.\- \s]+)\)',t,re.S)
    if m:
        nums=[float(x)/scale for x in m.group(1).split()]
        bx,by=nums[0::2],nums[1::2]
        area=max((max(bx)-min(bx))*(max(by)-min(by)),1.0)
    else:
        xs=[p[0] for p in pts] or [0,100]; ys=[p[1] for p in pts] or [0,100]
        area=max((max(xs)-min(xs))*(max(ys)-min(ys)),1.0)
    return comps,nets,area,pts
def main():
    if len(sys.argv)<2: print(__doc__); return 3 if '--ci' in sys.argv else 2
    path=sys.argv[1]
    is_eprj3=os.path.isdir(path) or path.endswith('.epcb2')
    if is_eprj3:
        comps=pins=0; area=10000.0; pts=[]
    else:
        comps,pins,area,pts=parse_dsn(path)
    density=pins/(area/100) if area else 0
    ood_info=None; rule_info=None; board_obj=None
    model_name='density-baseline(回退)'
    z=0.6-0.55*density; p=1/(1+math.exp(-z))
    if True:
        try:
            from struct_features import struct_one, struct_from_board, parse_board, rule_features
            from ood import assess as ood_assess
            if is_eprj3:
                from eprj3 import parse_eprj3
                board=parse_eprj3(path)
                comps=len(board['places']); pins=len(board['pin_xy'])
                pts=list(board['pin_xy'].values())
                xs=[q[0] for q in board['boundary']]; ys=[q[1] for q in board['boundary']]
                area=max((max(xs)-min(xs))*(max(ys)-min(ys))/1e6,1.0)  # mm^2
                density=pins/(area/100) if area else 0
                board_obj=board; feats=struct_from_board(board)
            else:
                board_obj=parse_board(path); feats=struct_from_board(board_obj)
            M=json.load(open(os.path.join(os.path.dirname(os.path.abspath(__file__)),'data/gbm_struct_model.json')))
            F=M['init']
            for st in M['stumps']:
                c=M['features'][st['j']]; v=feats.get(c,0.0)
                if c in M['log_features']: v=math.log1p(max(v,0.0))
                F+=M['lr']*(st['lv'] if v<=st['thr'] else st['rv'])
            p=1/(1+math.exp(-F)); model_name='gbm_struct(44特征,千板版train462)'+(' via .eprj3' if is_eprj3 else ' via DSN')
            bx=[q[0] for q in board_obj['boundary']]; by=[q[1] for q in board_obj['boundary']]
            w_mm=(max(bx)-min(bx))/1000; h_mm=(max(by)-min(by))/1000
            geo={'aspect': max(w_mm,h_mm)/max(min(w_mm,h_mm),1e-9),
                 'cell_um': max(w_mm,h_mm)*1000/124}
            ood_info=ood_assess(feats, geometry=geo); rule_info=rule_features(board_obj)
        except Exception as e:
            model_name=f'density-baseline(结构特征失败:{e})'
    pset='{0,1}' if 1-Q<p<Q else ('{1}' if p>=Q else '{0}')
    advice={'{0,1}':'不确定: 快速档先跑, 失败优先升级高努力','{1}':'快速档大概率成功','{0}':'快速档大概率失败, 直接高努力或改布局'}[pset]
    if ood_info and ood_info['ood']:
        pset='{0,1}'
        advice='OOD 弃权: 特征超出 OOD 参考分布(247板), p 仅供参考, 不做 triage 判定'
    result={'input':path,'components':comps,'pins':pins,'density':round(density,3),
      'p_fast_success':round(p,3),'confidence_0_100':round(p*100,1),'conformal_set':pset,
      'triage_advice':advice,'model':model_name,'q':Q,
      'conformal_coverage_test':0.883,'conformal_coverage_median20':0.897,
      'ood':ood_info,'rule_features':rule_info}
    print(json.dumps(result,ensure_ascii=False,indent=1))
    if '--report' in sys.argv:
        from report_export import export
        print('证据报告:', export(result, sys.argv[sys.argv.index('--report')+1]))
    if '--png' in sys.argv and pts:
        try:
            import matplotlib; matplotlib.use('Agg'); import matplotlib.pyplot as plt
            plt.hexbin([x for x,_ in pts],[y for _,y in pts],gridsize=24,cmap='hot')
            plt.colorbar(label='器件密度'); plt.savefig(sys.argv[sys.argv.index('--png')+1],dpi=120)
            print('拥塞图已写')
        except ImportError: print('无 matplotlib, 跳过拥塞图')
    if '--ci' in sys.argv:
        return {'{1}':0,'{0}':1,'{0,1}':2}[pset]
    return 0
if __name__=='__main__': sys.exit(main())

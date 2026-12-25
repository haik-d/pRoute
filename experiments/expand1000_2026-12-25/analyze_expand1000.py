import json, collections, pathlib, statistics
B=pathlib.Path(__file__).parent; P=B.parent
def jl(p): return [json.loads(l) for l in open(p) if l.strip()]
batches={
 "old247": jl(P/"pipeline_2026-12-24/labels.jsonl"),
 "preexp100": jl(P/"pcbench_preexp_2026-12-25/labels100.jsonl"),
 "local294": jl(B/"labels_local294.jsonl"),
 "missing359": jl(B/"labels_missing359.jsonl"),
}
frozen={}
for fn in ["frozen_local294.json","frozen_missing359.json"]:
    for b in json.load(open(B/fn))["boards"]:
        frozen[b["id"]]=b; frozen["corpus__"+b["id"]]=b; frozen["pcbench__"+b["id"]]=b
def summ(rows):
    out={}
    for prof in ["fast","high"]:
        r=[x for x in rows if x["profile"]==prof]
        out[prof]={"n":len(r),"success":sum(x.get("success") is True for x in r),
          "fail":sum(x.get("success") is False for x in r),"censored_none":sum(x.get("success") is None for x in r),
          "timeout":sum(bool(x.get("timeout")) for x in r),
          "success_rate_all":round(sum(x.get("success") is True for x in r)/len(r),4) if r else None,
          "success_rate_uncensored":round(sum(x.get("success") is True for x in r)/max(sum(x.get("success") is not None for x in r),1),4),
          "elapsed_mean_s":round(statistics.mean(x["elapsed_s"] for x in r),1) if r else None,
          "elapsed_total_h":round(sum(x["elapsed_s"] for x in r)/3600,2)}
    boards={}
    for x in rows: boards.setdefault(x["board_id"],{})[x["profile"]]=x
    paired=[v for v in boards.values() if "fast" in v and "high" in v]
    out["boards"]=len(boards); out["paired"]=len(paired)
    out["gap_fastfail_highsuccess"]=sum(v["fast"].get("success") is False and v["high"].get("success") is True for v in paired)
    out["gap_fastnotsuccess_highsuccess"]=sum(v["fast"].get("success") is not True and v["high"].get("success") is True for v in paired)
    out["both_success"]=sum(v["fast"].get("success") is True and v["high"].get("success") is True for v in paired)
    out["neither_success"]=sum(v["fast"].get("success") is not True and v["high"].get("success") is not True for v in paired)
    # cascade: fast all + upgrade fast non-success to high (actual elapsed)
    casc=sum(v["fast"]["elapsed_s"]+(v["high"]["elapsed_s"] if v["fast"].get("success") is not True else 0) for v in paired)
    allhigh=sum(v["high"]["elapsed_s"] for v in paired)
    out["cascade_elapsed_h"]=round(casc/3600,2); out["allhigh_elapsed_h"]=round(allhigh/3600,2)
    out["cascade_vs_allhigh_elapsed_ratio"]=round(casc/allhigh,4) if allhigh else None
    return out
res={k:summ(v) for k,v in batches.items()}
new=batches["local294"]+batches["missing359"]
res["new653_labelled_boards"]=summ(new)
res["all_labelled"]=summ(sum(batches.values(),[]))
# exports
for name,fn in [("local294","export_local294.jsonl"),("missing359","export_missing359.jsonl")]:
    rows=jl(B/fn); res[name]["export_rows"]=len(rows)
    res[name]["export_ok_rows"]=sum(bool(r.get("ok",r.get("success"))) for r in rows)
    res[name]["export_ok_unique_boards"]=len({r["board"] for r in rows if r.get("ok")})
    res[name]["export_unique_boards"]=len({r["board"] for r in rows})
    res[name]["export_fail_unique_boards"]=res[name]["export_unique_boards"]-res[name]["export_ok_unique_boards"]
    res[name]["export_sample_keys"]=list(rows[0].keys()) if rows else []
# stratified new by tier/layers
strat={}
for keyfn,label in [(lambda b:b.get("tier"),"tier"),(lambda b:b.get("layers"),"layers"),
                    (lambda b:"10-60" if 10<=b.get("parts",0)<=60 else ("<10" if b.get("parts",0)<10 else ">60"),"parts")]:
    groups=collections.defaultdict(list)
    for x in new:
        b=frozen.get(x["board_id"])
        if b: groups[str(keyfn(b))].append(x)
    strat[label]={k:summ(v) for k,v in sorted(groups.items())}
res["new_stratified"]=strat
res["frozen_total"]=1000
res["labelled_boards_total"]=res["all_labelled"]["boards"]
json.dump(res,open(B/"expand1000_analysis.json","w"),ensure_ascii=False,indent=1)
print(json.dumps(res,ensure_ascii=False,indent=1))

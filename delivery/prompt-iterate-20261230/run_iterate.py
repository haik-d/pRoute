#!/usr/bin/env python3
import json,os,re,subprocess,sys,time,urllib.request,urllib.error
HERE=os.path.dirname(os.path.abspath(__file__)); DEL=os.path.dirname(HERE); ROOT=os.path.dirname(DEL)
sys.path.insert(0,DEL); sys.path.insert(0,"/opt/muse/skills/custom-connector-setup/bin")
from dynamic_credentials import add_surrogate_to_request, read_json_response
from qc_agent import annotate_board
from qc_multimodel_demo import apply_moves
from struct_features import parse_board

BOARDS={
 "hifi": os.path.join(ROOT,"experiments/expand1000_2026-12-25/dsn_new/dsn_local294/pcbench__HiFiAudioCodecModule_HiFiAudioCodecModule.dsn"),
 "oasis": os.path.join(ROOT,"experiments/expand1000_2026-12-25/dsn_new/dsn_local294/corpus__justbuchanan__oasis__pcb.dsn"),
 "sample": os.path.join(DEL,"examples/sample.dsn"),
}
def plugin_board(b):
    pin_net={}
    for net,pins in b["nets"].items():
        for p in pins: pin_net[p]=net
    comps=[{"id":k,"designator":k,"x":v[1],"y":v[2]} for k,v in b["places"].items()]
    pins=[]
    for pid,(x,y) in b["pin_xy"].items():
        comp=pid.rsplit("-",1)[0].split("@")[0]
        pins.append({"comp":comp,"x":x,"y":y,"net":pin_net.get(pid,"")})
    return {"components":comps,"pins":pins,"boundary":b["boundary"],"layers":len(b["layers"]) or 2}
def node_prompt(pb,ann):
    inp={"board":pb,"ann":{"p_fast_success":ann["p_fast_success"],"conformal_set":ann["conformal_set"],"verdict":ann["verdict"],"findings":ann["findings"]}}
    js=f"""
const ai=require({json.dumps(os.path.join(ROOT,'plugin/src/ai.js'))});
const pr=require({json.dumps(os.path.join(ROOT,'plugin/src/predict.js'))});
const model=require({json.dumps(os.path.join(DEL,'data/gbm_struct_model.json'))});
let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{{const o=JSON.parse(d);
const plan=ai.buildEvacuationPlan(o.board,o.ann,pr.predict,model);
console.log(JSON.stringify({{prompt:ai.buildAiPrompt(o.board,o.ann,plan),plan}}));}});"""
    out=subprocess.run(["node","-e",js],input=json.dumps(inp),capture_output=True,text=True,timeout=60)
    if out.returncode: raise RuntimeError(out.stderr)
    return json.loads(out.stdout)
def node_validate(pb,plan,moves):
    inp={"board":pb,"plan":plan,"moves":moves}
    js=f"""
const ai=require({json.dumps(os.path.join(ROOT,'plugin/src/ai.js'))});
let d='';process.stdin.on('data',c=>d+=c).on('end',()=>{{const o=JSON.parse(d);
console.log(JSON.stringify(ai.validateAiMoves(o.board,o.moves,o.plan)));}});"""
    out=subprocess.run(["node","-e",js],input=json.dumps(inp),capture_output=True,text=True,timeout=60)
    if out.returncode: raise RuntimeError(out.stderr)
    return json.loads(out.stdout)
def ask_grok(prompt):
    t0=time.time(); payload={"model":"grok-4.6","messages":[{"role":"system","content":"你只输出 JSON 数组，不解释。"},{"role":"user","content":prompt}],"max_tokens":8000,"reasoning_effort":"low","temperature":0.2}
    req=urllib.request.Request("https://api.x.ai/v1/chat/completions",data=json.dumps(payload).encode(),headers={"Content-Type":"application/json"})
    add_surrogate_to_request(req,"custom.grok",allowed_hosts=["api.x.ai"])
    try:
        with urllib.request.urlopen(req,timeout=300) as r: out=read_json_response(r); st=r.status
    except urllib.error.HTTPError as e: return e.code,e.read().decode(errors="replace")[:500],{},round(time.time()-t0,1)
    return st,out["choices"][0]["message"].get("content") or "",out.get("usage",{}),round(time.time()-t0,1)
def ask_teamo(model,prompt):
    helper=os.path.expanduser("~/workspace/custom-connectors/custom.teamorouter/bin/teamorouter.py")
    t0=time.time(); out=subprocess.run(["python3",helper,"chat",model,prompt,"6000"],capture_output=True,text=True,timeout=300)
    lines=out.stdout.strip().splitlines(); usage={}; body=[]
    for ln in lines[1:]:
        if ln.startswith("USAGE "):
            try: usage=json.loads(ln[6:])
            except: pass
        else: body.append(ln)
    return (lines[0] if lines else "?"),"\n".join(body),usage,round(time.time()-t0,1)

VARIANTS={
 "plugin-B": lambda p:p,
 "conservative4": lambda p:p+"\n保守版: 只移4个器件, 单轴1-3mm, 小步疏散, 不要大移。",
 "big6": lambda p:p+"\n幅度版: 6个全移, 主方向尽量4-6mm, 彼此错开至少1.5mm。",
 "few3": lambda p:p+"\n只移离热点最近的3个器件, 其余不动, 主方向3-6mm。",
}
def run(provider,model,board_name,variant):
    b=parse_board(BOARDS[board_name]); before=annotate_board(b,"dsn",board_name)
    pb=plugin_board(b); np=node_prompt(pb,before); prompt=VARIANTS[variant](np["prompt"])
    st,text,usage,secs=ask_grok(prompt) if provider=="grok" else ask_teamo(model,prompt)
    m=re.search(r"\[.*\]",text,re.S)
    try: moves=json.loads(m.group(0)) if m else []
    except: moves=[]
    if not isinstance(moves,list): moves=[]
    val=node_validate(pb,np["plan"],moves)
    pmoves=[{"comp":a["designator"],"dx_mm":a["dx_mm"],"dy_mm":a["dy_mm"]} for a in val["applied"]]
    nb,applied,rejected=apply_moves(b,pmoves); after=annotate_board(nb,"dsn",board_name+"+moves")
    row={"provider":provider,"model":model,"board":board_name,"variant":variant,"http":st,"seconds":secs,"usage":usage,
         "plan_candidates":[c["designator"] for c in np["plan"]["candidates"]],"plan_direction":np["plan"]["evacuation_direction"],"plan_preview":np["plan"].get("preview"),"plan_preview_search":np["plan"].get("preview_search"),
         "moves_proposed":len(moves),"moves_validated":len(val["applied"]),"moves_applied":len(applied),
         "rejected":val["rejected"],"applied_detail":applied,"p_before":before["p_fast_success"],"p_after":after["p_fast_success"],
         "pass":bool(str(st)=="200" and len(applied)>=1 and after["p_fast_success"]>before["p_fast_success"]),"raw_excerpt":text[:400]}
    print(provider,model,board_name,variant,st,"applied",len(applied),"p",row["p_before"],"->",row["p_after"],"PASS" if row["pass"] else "fail",secs,flush=True)
    path=os.path.join(HERE,"results.json"); doc=json.load(open(path)) if os.path.exists(path) else {"date":"2026-12-30","rows":[]}
    doc["rows"].append(row); json.dump(doc,open(path,"w"),ensure_ascii=False,indent=1)
    return row
if __name__=="__main__":
    # args: provider model board variant
    run(sys.argv[1],sys.argv[2],sys.argv[3],sys.argv[4])

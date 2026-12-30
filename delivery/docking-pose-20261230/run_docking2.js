#!/usr/bin/env node
/* 对接版 v2: 终选池扩大 (束内全验 + 单簇代表集 + top5 删一子集) 再稳健验收,
   修 v1 中心分前15全是尖峰、稳健集被挤掉。lite 版: 网格1.6mm+随机15+top3+束12。
   贪心数读 results.json 不重跑。 */
const fs = require('fs'), path = require('path');
const ROOT = path.join(__dirname, '..', '..');
const ai = require(path.join(ROOT, 'plugin/src/ai.js'));
const pr = require(path.join(ROOT, 'plugin/src/predict.js'));
const model = require(path.join(ROOT, 'delivery/data/gbm_struct_model.json'));
const boards = JSON.parse(fs.readFileSync(path.join(__dirname, 'boards.json'), 'utf8'));
const prev = JSON.parse(fs.readFileSync(path.join(__dirname, 'results.json'), 'utf8'));
function rng(seed){let s=seed>>>0;return()=>(s=(s*1664525+1013904223)>>>0)/4294967296;}
const r2=v=>+v.toFixed(2), r3=v=>+v.toFixed(3);
function makeScorer(board,plan,pBefore){
  const cache=new Map();let evals=0;
  const center=moves=>{const nz=moves.filter(m=>m.dx_mm||m.dy_mm);
    if(!nz.length)return pBefore;
    const key=nz.map(m=>m.id+':'+m.dx_mm+','+m.dy_mm).sort().join('|');
    if(cache.has(key))return cache.get(key); evals++;
    const val=ai.validateAiMoves(board,nz,plan);let p=-1;
    if(val.applied.length===nz.length)
      p=pr.predict(ai.applyMovesToBoard(board,val.applied),model).p_fast_success;
    cache.set(key,p);return p;};
  const robust=moves=>{let w=center(moves);if(w<0)return w;
    for(let i=0;i<moves.length;i++){if(!moves[i].dx_mm&&!moves[i].dy_mm)continue;
      for(const[ddx,ddy]of[[0.4,0],[-0.4,0],[0,0.4],[0,-0.4]]){
        const t=moves.slice();t[i]={...moves[i],dx_mm:r2(moves[i].dx_mm+ddx),dy_mm:r2(moves[i].dy_mm+ddy)};
        const p=center(t);if(p>=0&&p<w)w=p;}}return w;};
  return{center,robust,evals:()=>evals};
}
function docking(board,plan,pBefore,opt){
  const t0=process.hrtime.bigint();const sc=makeScorer(board,plan,pBefore);const rand=rng(1);
  const repsPerCand=plan.candidates.map(c=>{
    const poses=new Map();
    const axis=r=>{const v=[];for(let x=r[0];x<=r[1]+1e-9;x+=opt.step)v.push(r2(x));
      if(v[v.length-1]!==r2(r[1]))v.push(r2(r[1]));return v;};
    for(const dx of axis(c.dx_mm_range))for(const dy of axis(c.dy_mm_range))
      if(dx||dy)poses.set(dx+','+dy,{id:c.id,dx_mm:dx,dy_mm:dy});
    for(let i=0;i<opt.randN;i++){
      const dx=r2(c.dx_mm_range[0]+rand()*(c.dx_mm_range[1]-c.dx_mm_range[0]));
      const dy=r2(c.dy_mm_range[0]+rand()*(c.dy_mm_range[1]-c.dy_mm_range[0]));
      if(dx||dy)poses.set(dx+','+dy,{id:c.id,dx_mm:dx,dy_mm:dy});}
    const scored=[...poses.values()].map(m=>({m,p:sc.center([m])}))
      .filter(e=>e.p>=0).sort((a,b)=>b.p-a.p);
    const reps=[];
    for(const e of scored){
      if(reps.some(r=>Math.hypot(r.m.dx_mm-e.m.dx_mm,r.m.dy_mm-e.m.dy_mm)<1.2))continue;
      reps.push(e);if(reps.length>=opt.reps)break;}
    return reps.map(e=>e.m);});
  let beam=[{moves:[],p:pBefore}];
  plan.candidates.forEach((c,i)=>{
    const next=[];
    for(const st of beam){next.push(st);
      for(const rep of repsPerCand[i]){const moves=[...st.moves,rep];
        next.push({moves,p:sc.center(moves)});}}
    next.sort((a,b)=>b.p-a.p);
    const perSet=new Map();beam=[];
    for(const st of next){if(st.p<0)continue;
      const k=st.moves.map(m=>m.id).sort().join(',');
      if((perSet.get(k)||0)>=3)continue;
      perSet.set(k,(perSet.get(k)||0)+1);beam.push(st);
      if(beam.length>=opt.beamW)break;}});
  // v2 终选池
  const pool=new Map();
  const add=moves=>{if(!moves.length)return;
    pool.set(moves.map(m=>m.id+':'+m.dx_mm+','+m.dy_mm).sort().join('|'),moves);};
  beam.forEach(st=>add(st.moves));
  repsPerCand.flat().forEach(m=>add([m]));
  beam.slice(0,5).forEach(st=>st.moves.forEach((_,i)=>add(st.moves.filter((__,j)=>j!==i))));
  let best=null;
  for(const moves of pool.values()){
    const rp=sc.robust(moves);
    if(!best||rp>best.robustP)best={moves,centerP:sc.center(moves),robustP:rp};}
  if(!best)best={moves:[],centerP:pBefore,robustP:pBefore};
  return{robust_p:r3(best.robustP),center_p:r3(best.centerP),
    delta_robust:r3(best.robustP-pBefore),calibrated:best.robustP>pBefore+0.005,
    moves:best.moves,pool_size:pool.size,evals:sc.evals(),
    ms:Math.round(Number(process.hrtime.bigint()-t0)/1e6)};
}
const rows=[];
for(const name of['hifi','oasis','sample','loracat','usbc','starfish']){
  const{board,ann}=boards[name];
  const pBefore=pr.predict(board,model).p_fast_success;
  const wide=ai.buildEvacuationPlan(board,ann);
  const v2=docking(board,wide,pBefore,{step:0.8,randN:40,reps:6,beamW:24});
  const lite=docking(board,wide,pBefore,{step:1.6,randN:15,reps:3,beamW:12});
  const g=prev.rows.find(r=>r.board===name).greedy;
  rows.push({board:name,p_before:r3(pBefore),greedy:g,docking_v2:v2,docking_lite:lite});
  console.log(name,'p',r3(pBefore),'| greedy',g.robust_p,g.evals+'eval',g.ms+'ms',
    '| v2',v2.robust_p,'center',v2.center_p,v2.evals+'eval',v2.ms+'ms',
    '| lite',lite.robust_p,lite.evals+'eval',lite.ms+'ms');
}
fs.writeFileSync(path.join(__dirname,'results2.json'),
  JSON.stringify({date:'2026-12-30',rows},null,1));
console.log('wrote results2.json');

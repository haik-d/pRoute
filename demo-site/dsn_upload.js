// 用户上传 DSN 本地预测: 文件只在浏览器里读, 不发服务器. 解析口径同 delivery/struct_features.py parse_board.
function dsnTokenize(text){const toks=[];let i=0;const n=text.length;
 while(i<n){const c=text[i];
  if(' \t\r\n'.includes(c))i++;
  else if(c==='('||c===')'){toks.push(c);i++;}
  else if(c==='"'){const j=text.indexOf('"',i+1);if(j<0)throw new Error('引号没闭合');toks.push(text.slice(i+1,j));i=j+1;}
  else{let j=i;while(j<n&&!' \t\r\n()'.includes(text[j]))j++;toks.push(text.slice(i,j));i=j;}}
 return toks;}
function dsnParse(text){const stack=[[]];
 for(const t of dsnTokenize(text)){
  if(t==='('){const node=[];stack[stack.length-1].push(node);stack.push(node);}
  else if(t===')'){if(stack.length<2)throw new Error('括号对不上');stack.pop();}
  else stack[stack.length-1].push(t);}
 if(stack.length!==1||!stack[0].length)throw new Error('不是完整的 DSN 文件');
 return stack[0][0];}
const dsnChildren=(node,name)=>Array.isArray(node)?node.slice(1).filter(c=>Array.isArray(c)&&c[0]===name):[];
const dsnChild=(node,name)=>dsnChildren(node,name)[0]||null;
const dsnNums=(node,start)=>node.slice(start).filter(x=>!Array.isArray(x)).map(Number).filter(Number.isFinite);
function parseDSN(text){
 const root=dsnParse(text),struct=dsnChild(root,'structure');
 const layers=struct?dsnChildren(struct,'layer').length:2;
 let boundary=[];
 if(struct){const b=dsnChild(struct,'boundary');
  if(b){const p=dsnChild(b,'path'),r=dsnChild(b,'rect');
   if(p){const v=dsnNums(p,3);for(let i=0;i+1<v.length;i+=2)boundary.push([v[i],v[i+1]]);}
   else if(r){const v=dsnNums(r,2);if(v.length>=4)boundary=[[v[0],v[1]],[v[2],v[1]],[v[2],v[3]],[v[0],v[3]]];}}}
 const images={},lib=dsnChild(root,'library');
 if(lib)for(const img of dsnChildren(lib,'image')){
  const pins={},xs=[],ys=[];
  for(const pin of dsnChildren(img,'pin')){
   const toks=pin.slice(2).filter(t=>!Array.isArray(t));
   const v=[Number(toks[1]),Number(toks[2])];
   if(toks.length>=3&&v.every(Number.isFinite)){pins[String(toks[0])]=v;xs.push(v[0]);ys.push(v[1]);}}
  for(const ol of dsnChildren(img,'outline')){const p=dsnChild(ol,'path');
   if(p){const v=dsnNums(p,3);xs.push(...v.filter((_,i)=>i%2===0));ys.push(...v.filter((_,i)=>i%2===1));}}
  images[String(img[1])]={pins,bbox:xs.length?[Math.min(...xs),Math.min(...ys),Math.max(...xs),Math.max(...ys)]:[0,0,0,0]};}
 const places={},pl=dsnChild(root,'placement');
 if(pl)for(const comp of dsnChildren(pl,'component')){
  const img=String(comp[1]);
  for(const p of dsnChildren(comp,'place')){const v=dsnNums(p,2);
   if(v.length>=2)places[String(p[1])]={img,x:v[0],y:v[1],
    side:(p.length>4&&!Array.isArray(p[4]))?p[4]:'front',
    rot:(p.length>5&&Number.isFinite(Number(p[5])))?Number(p[5]):0};}}
 const pins=[],pinByKey={},components=[];
 for(const[ref,pl2]of Object.entries(places)){
  const im=images[pl2.img]||{pins:{},bbox:[0,0,0,0]};
  const a=pl2.rot*Math.PI/180,ca=Math.cos(a),sa=Math.sin(a);
  const hw=(Math.abs(im.bbox[2]-im.bbox[0])*Math.abs(ca)+Math.abs(im.bbox[3]-im.bbox[1])*Math.abs(sa))/2;
  const hh=(Math.abs(im.bbox[2]-im.bbox[0])*Math.abs(sa)+Math.abs(im.bbox[3]-im.bbox[1])*Math.abs(ca))/2;
  components.push({id:ref,x:pl2.x,y:pl2.y,bbox:[pl2.x-hw,pl2.y-hh,pl2.x+hw,pl2.y+hh]});
  for(const[pid,xy]of Object.entries(im.pins)){
   let px=xy[0];const py=xy[1];if(pl2.side==='back')px=-px;
   const pin={comp:ref,num:pid,x:pl2.x+px*ca-py*sa,y:pl2.y+px*sa+py*ca,net:null};
   pins.push(pin);pinByKey[ref+'-'+pid]=pin;}}
 const netw=dsnChild(root,'network');let netCount=0;const nets={};
 if(netw)for(const net of dsnChildren(netw,'net')){netCount++;nets[String(net[1])]=[];
  const p=dsnChild(net,'pins');
  if(p)for(const t of p.slice(1))if(!Array.isArray(t)&&pinByKey[String(t)]){
   pinByKey[String(t)].net=String(net[1]);
   nets[String(net[1])].push([pinByKey[String(t)].x,pinByKey[String(t)].y]);}}
 if(!boundary.length&&pins.length){
  const xs=pins.map(p=>p.x),ys=pins.map(p=>p.y);
  boundary=[[Math.min(...xs),Math.min(...ys)],[Math.max(...xs),Math.max(...ys)]];}
 if(components.length<1||pins.length<2)throw new Error('没读到器件和焊盘, 确认是 Specctra DSN 文件');
 return{layers:Math.max(layers,1),boundary,components,pins,nets,netCount};}
function drawHeat(canvas,rudy,cap){
 const ctx=canvas.getContext('2d'),img=ctx.createImageData(64,64);
 const mx=Math.max(...rudy,cap,1e-9);
 const stops=[[0,0,4],[87,16,110],[188,55,84],[249,142,9],[252,255,164]];
 for(let r=0;r<64;r++)for(let c=0;c<64;c++){
  const t=Math.min(rudy[r*64+c]/mx,1),x=t*(stops.length-1),i=Math.min(Math.floor(x),stops.length-2),f=x-i;
  const o=((63-r)*64+c)*4;
  for(let k=0;k<3;k++)img.data[o+k]=stops[i][k]+(stops[i+1][k]-stops[i][k])*f;
  img.data[o+3]=255;}
 const tmp=document.createElement('canvas');tmp.width=tmp.height=64;
 tmp.getContext('2d').putImageData(img,0,0);
 ctx.imageSmoothingEnabled=true;ctx.drawImage(tmp,0,0,canvas.width,canvas.height);}
function drawBoard(canvas,board){
 const ctx=canvas.getContext('2d'),W=canvas.width,H=canvas.height;
 ctx.fillStyle='#0a0a0e';ctx.fillRect(0,0,W,H);
 const pts=[...board.boundary,...board.pins.map(p=>[p.x,p.y])];
 board.components.forEach(c=>pts.push([c.bbox[0],c.bbox[1]],[c.bbox[2],c.bbox[3]]));
 let x0=Math.min(...pts.map(p=>p[0])),x1=Math.max(...pts.map(p=>p[0]));
 let y0=Math.min(...pts.map(p=>p[1])),y1=Math.max(...pts.map(p=>p[1]));
 if(x1-x0<1e-6){x0-=1;x1+=1;} if(y1-y0<1e-6){y0-=1;y1+=1;}
 const pad=26,s=Math.min((W-2*pad)/(x1-x0),(H-2*pad)/(y1-y0));
 const ox=(W-(x1-x0)*s)/2,oy=(H-(y1-y0)*s)/2;
 const X=x=>ox+(x-x0)*s,Y=y=>H-oy-(y-y0)*s;
 // 板框
 if(board.boundary.length>2){ctx.beginPath();
  board.boundary.forEach((p,i)=>i?ctx.lineTo(X(p[0]),Y(p[1])):ctx.moveTo(X(p[0]),Y(p[1])));
  ctx.closePath();ctx.fillStyle='#0d2b1f';ctx.fill();
  ctx.strokeStyle='#30d158';ctx.lineWidth=2;ctx.stroke();}
 // 网络飞线: 同网络焊盘依次相连, 太多时抽样
 const segs=[];
 for(const[name,ps]of Object.entries(board.nets))
  for(let i=1;i<ps.length;i++)segs.push([name,ps[i-1],ps[i]]);
 const stride=Math.max(1,Math.ceil(segs.length/3000));
 ctx.lineWidth=1;
 segs.forEach((sg,i)=>{if(i%stride)return;
  let h=0;for(const ch of sg[0])h=(h*31+ch.charCodeAt(0))%360;
  ctx.strokeStyle='hsla('+h+',85%,65%,0.38)';ctx.beginPath();
  ctx.moveTo(X(sg[1][0]),Y(sg[1][1]));ctx.lineTo(X(sg[2][0]),Y(sg[2][1]));ctx.stroke();});
 // 器件框 + 位号
 ctx.font='11px -apple-system,"PingFang SC",sans-serif';ctx.textAlign='center';
 for(const c of board.components){
  const bx=X(c.bbox[0]),by=Y(c.bbox[3]),bw=Math.max((c.bbox[2]-c.bbox[0])*s,3),bh=Math.max((c.bbox[3]-c.bbox[1])*s,3);
  ctx.fillStyle='rgba(10,10,14,0.82)';ctx.fillRect(bx,by,bw,bh);
  ctx.strokeStyle='#e8e8ed';ctx.lineWidth=1.2;ctx.strokeRect(bx,by,bw,bh);
  if(bw>26&&bh>14){ctx.fillStyle='#fff';ctx.fillText(c.id,bx+bw/2,by+bh/2+4,bw-2);}}
 // 焊盘
 ctx.fillStyle='#ffd60a';
 const pr=board.pins.length>800?1.2:2;
 for(const p of board.pins){ctx.beginPath();ctx.arc(X(p.x),Y(p.y),pr,0,7);ctx.fill();}
 // 尺寸标注
 ctx.fillStyle='#c7c7cc';ctx.textAlign='left';ctx.font='12px -apple-system,"PingFang SC",sans-serif';
 ctx.fillText(((x1-x0)/1000).toFixed(1)+' × '+((y1-y0)/1000).toFixed(1)+' mm',10,H-10);}
function handleDSNFile(file){
 const out=document.getElementById('up-result'),err=document.getElementById('up-err');
 err.textContent='';out.style.display='none';
 if(!file)return;
 if(file.size>20*1024*1024){err.textContent='文件超过 20MB, 先压缩布局或用插件跑。';return;}
 file.text().then(text=>{
  const board=parseDSN(text),res=predict(board,MODEL);
  const p=res.p_fast_success;
  const verdict=res.ood.ood?'超出经验范围, 不给判定':res.conformal_set==='{1}'?'大概率布通':res.conformal_set==='{0}'?'大概率布不通':'拿不准, 弃权';
  const color=res.ood.ood?'#8e8e93':res.conformal_set==='{1}'?'#30d158':res.conformal_set==='{0}'?'#ff453a':'#ff9f0a';
  document.getElementById('up-name').textContent=file.name;
  const pe=document.getElementById('up-p');pe.textContent=p.toFixed(3);pe.style.color=color;
  document.getElementById('up-verdict').textContent=verdict;
  document.getElementById('up-meta').textContent=
   board.components.length+' 个器件 · '+board.pins.length+' 个焊盘 · '+board.netCount+' 个网络 · '+board.layers+' 层'+
   ' · 预测集 '+res.conformal_set+
   (res.ood.ood?' · '+oodReasonText(res.ood):'')+
   ' · 热点峰值 '+res.hotspot.rudy.toFixed(2)+' / 容量 '+res.cap.toFixed(2);
  document.getElementById('up-advice').textContent=res.triage_advice;
  document.getElementById('up-dot').style.left=(p*100)+'%';
  drawBoard(document.getElementById('up-board'),board);
  drawHeat(document.getElementById('up-heat'),res.rudy64,res.cap);
  out.style.display='grid';
 }).catch(e=>{err.textContent='读不了: '+e.message;});}
document.querySelectorAll('.up-example').forEach(btn=>btn.addEventListener('click',()=>{
 fetch(btn.dataset.file).then(r=>{if(!r.ok)throw new Error('示例没取到');return r.text();})
  .then(t=>handleDSNFile(new File([t],btn.dataset.name,{type:'text/plain'})))
  .catch(e=>{document.getElementById('up-err').textContent='示例直接试不了: '+e.message+'。先下载示例, 再拖进来。';});}));
const upInput=document.getElementById('up-file'),upDrop=document.getElementById('up-drop');
upInput.addEventListener('change',()=>handleDSNFile(upInput.files[0]));
upDrop.addEventListener('click',()=>upInput.click());
['dragover','dragleave','drop'].forEach(ev=>upDrop.addEventListener(ev,e=>{
 e.preventDefault();upDrop.classList.toggle('over',ev==='dragover');
 if(ev==='drop')handleDSNFile(e.dataTransfer.files[0]);}));

// Unified UI 0.8.1: clean-geometry Mangekyou Sharingan identity.
// Artwork: /static/assets/mangekyou.png rendered by scripts/make_mangekyou.py
// from exact vector geometry (static/assets/mangekyou.svg): one connected
// black three-blade pinwheel (exact 120-degree rotations), flat crimson
// disc, thin inner ring, small red centre dot. No texture/rim/glow baked in.
// Animation is LAYER-wise, never whole-eye spinner rotation:
//  idle      breathing glow + micro sway
//  listening crimson pulse rings + dilation
//  thinking  rotating tick ring + light sweep arc (artwork stays put)
//  speaking  synchronized light pulses
//  error     restrained amber warning ring
// States from body[data-orb]: idle/listening/thinking/speaking/executing/error.
(function(){
const cv=document.getElementById('mangekyouCanvas');
const stateLabel=document.getElementById('eyeStateLabel');
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
const art=new Image(); let artReady=false;
art.onload=()=>{artReady=true;draw(performance.now());};
art.src='/static/assets/mangekyou.png';
let raf=0,last=0;
const STATES={
 idle:{glow:.45,label:'Idle — ready'},
 listening:{glow:.95,label:'Listening…'},
 thinking:{glow:.8,label:'Processing…'},
 executing:{glow:.8,label:'Processing…'},
 speaking:{glow:.7,label:'Speaking…'},
 error:{glow:.9,label:'Error — check status'}};
function draw(t){
 if(!cv)return;
 const ctx=cv.getContext('2d'),W=cv.width,C=W/2,R=W*.40;
 const state=document.body.dataset.orb||'idle';
 const cfg=STATES[state]||STATES.idle;
 const err=state==='error';
 ctx.clearRect(0,0,W,W);ctx.save();ctx.translate(C,C);
 // Layer 1: breathing halo (idle/speaking pulse, listening stronger).
 const breathe=reduced?0:Math.sin(t/ (state==='speaking'?160:1400));
 const haloA=cfg.glow*(.30+.12*breathe);
 const halo=ctx.createRadialGradient(0,0,R*.65,0,0,R*1.30);
 const gc=err?'255,170,0':'255,38,63';
 halo.addColorStop(0,`rgba(${gc},${haloA})`);halo.addColorStop(1,`rgba(${gc},0)`);
 ctx.fillStyle=halo;ctx.beginPath();ctx.arc(0,0,R*1.30,0,7);ctx.fill();
 // Layer 2: listening pulse rings expanding outward.
 if(state==='listening'&&!reduced){for(let i=0;i<2;i++){const p=((t/1100)+i/2)%1;
  ctx.strokeStyle=`rgba(255,38,63,${(1-p)*.6})`;ctx.lineWidth=3;
  ctx.beginPath();ctx.arc(0,0,R*(1.03+p*.24),0,7);ctx.stroke();}}
 // Layer 3: artwork itself — micro sway/scale only, never spinner.
 const sway=reduced?0:Math.sin(t/2600)*.022;
 const dilate=state==='listening'?1.035:state==='thinking'||state==='executing'?.985:1;
 const scale=dilate*(1+(reduced?0:breathe*.008));
 ctx.save();ctx.rotate(sway);ctx.scale(scale,scale);
 if(artReady){ctx.drawImage(art,-R,-R,R*2,R*2);}
 else{const g=ctx.createRadialGradient(-R*.25,-R*.3,R*.08,0,0,R);
  g.addColorStop(0,'#ff4354');g.addColorStop(.5,'#e50922');g.addColorStop(1,'#650a18');
  ctx.fillStyle=g;ctx.beginPath();ctx.arc(0,0,R,0,7);ctx.fill();
  ctx.fillStyle='#050103';ctx.beginPath();ctx.arc(0,0,R*.2,0,7);ctx.fill();}
 ctx.restore();
 // Layer 4: thinking — rotating tick ring + light sweep (pattern stays).
 if((state==='thinking'||state==='executing')&&!reduced){
  const a=t/900;
  ctx.save();ctx.rotate(a);ctx.strokeStyle='rgba(255,67,84,.85)';
  for(let i=0;i<36;i++){ctx.rotate(Math.PI/18);
   ctx.lineWidth=i%3?2:4;ctx.beginPath();
   ctx.moveTo(0,-R*1.06);ctx.lineTo(0,-R*(i%3?1.11:1.16));ctx.stroke();}
  ctx.restore();
  const sweep=ctx.createConicGradient?null:null;
  ctx.save();ctx.rotate(-a*1.6);ctx.strokeStyle='rgba(255,120,135,.9)';
  ctx.lineWidth=R*.035;ctx.lineCap='round';ctx.beginPath();
  ctx.arc(0,0,R*.97,-.5,.5);ctx.stroke();ctx.restore();}
 // Layer 5: speaking light pulses on rim; error amber warning ring.
 if(state==='speaking'&&!reduced){
  ctx.strokeStyle=`rgba(255,67,84,${.35+.3*Math.abs(Math.sin(t/160))})`;
  ctx.lineWidth=R*.03;ctx.beginPath();ctx.arc(0,0,R*1.01,0,7);ctx.stroke();}
 if(err){ctx.strokeStyle='rgba(255,170,0,.9)';ctx.lineWidth=R*.035;
  ctx.beginPath();ctx.arc(0,0,R*1.02,0,7);ctx.stroke();}
 // Layer 6: fixed specular sheen (light source does not rotate).
 const sheen=ctx.createRadialGradient(-R*.45,-R*.55,0,-R*.45,-R*.55,R*.9);
 sheen.addColorStop(0,'rgba(255,255,255,.16)');sheen.addColorStop(1,'rgba(255,255,255,0)');
 ctx.fillStyle=sheen;ctx.beginPath();ctx.arc(0,0,R,0,7);ctx.fill();
 ctx.restore();
 if(stateLabel&&stateLabel.textContent!==cfg.label)stateLabel.textContent=cfg.label;
 if(!document.hidden&&!reduced)raf=requestAnimationFrame(draw);}
function sync(){cancelAnimationFrame(raf);
 if(!document.hidden&&!reduced)raf=requestAnimationFrame(draw);
 else draw(performance.now());}
document.addEventListener('visibilitychange',sync);
new MutationObserver(()=>{if(reduced||document.hidden)draw(performance.now());})
 .observe(document.body,{attributes:true,attributeFilter:['data-orb']});
sync();
window.bottomSend=function(){const i=document.getElementById('bottomChatInput'),h=document.getElementById('hudInput');
if(!i||!i.value.trim())return;if(h)h.value=i.value;i.value='';
document.getElementById('bottomTask').textContent='Task: sending…';
Promise.resolve(window.hudSend&&hudSend()).finally(()=>document.getElementById('bottomTask').textContent='Task: idle');};
async function load(){try{const r=await fetch('/api/status');if(!r.ok)throw 0;const d=await r.json();
const s=d.system||{};const set=(id,t)=>{const e=document.getElementById(id);if(e)e.textContent=t};
set('unifiedStatus','Assistant status: backend connected · mode '+(d.active_mode||'—'));
const cpu=s.cpu_cores?.length?Math.round(s.cpu_cores.reduce((a,c)=>a+c.busy_pct,0)/s.cpu_cores.length):'—';const ram=s.ram_total_mb?Math.round(100*(1-s.ram_available_mb/s.ram_total_mb)):'—';set('unifiedSystem',`CPU ${cpu}% · RAM ${ram}% · pending tasks ${d.pending_tasks??'—'}`);
set('unifiedProvider',`${d.providers_enabled??0}/${d.providers_configured??0} providers enabled`+(d.providers_enabled?'':' — configuration required'));
set('unifiedActivity',`Memory ${d.memory_count??'—'} · agents ${(d.agents||[]).length} · emergency stop ${d.emergency_stop?'ON':'off'}`);
}catch(e){const e2=document.getElementById('unifiedStatus');if(e2)e2.textContent='Assistant status: backend disconnected';}}
load();setInterval(()=>{if(!document.hidden)load()},15000);
})();

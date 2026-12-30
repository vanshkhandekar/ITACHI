// Unified UI 0.8.0 Phase 1 (dev branch, not published): premium Mangekyou
// hero eye with real assistant states, real status only.
// States come from body[data-orb] set by setOrb() in app.js:
// idle / listening / thinking / speaking / executing / error.
(function(){
const cv=document.getElementById('mangekyouCanvas');
const stateLabel=document.getElementById('eyeStateLabel');
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
let angle=0,raf=0,last=0,speed=0,pulse=0;
// Target angular speed (rad/frame at 60fps) + glow per state.
const STATES={
 idle:{speed:.0035,glow:.45,label:'Idle — ready'},
 listening:{speed:.0012,glow:.95,label:'Listening…'},
 thinking:{speed:.030,glow:.75,label:'Processing…'},
 executing:{speed:.030,glow:.75,label:'Processing…'},
 speaking:{speed:.010,glow:.65,label:'Speaking…'},
 error:{speed:0,glow:.9,label:'Error — check status'}};
function blade(ctx,R){
 // One curved Mangekyou blade: thick root at pupil, sweeping tapered tip
 // that curls back toward the rim (pinwheel geometry, 3x rotational).
 ctx.beginPath();
 ctx.moveTo(R*.16,-R*.10);
 ctx.bezierCurveTo(R*.58,-R*.16,R*.88,-R*.48,R*.84,-R*.82);
 ctx.bezierCurveTo(R*.58,-R*.60,R*.26,-R*.48,-R*.02,-R*.30);
 ctx.bezierCurveTo(-R*.10,-R*.20,R*.02,-R*.12,R*.16,-R*.10);
 ctx.closePath();ctx.fill();}
function irisTexture(ctx,R,t){
 // Radial fibre streaks for dimensional iris material.
 ctx.save();ctx.beginPath();ctx.arc(0,0,R,0,7);ctx.clip();
 for(let i=0;i<72;i++){const a=i/72*Math.PI*2+Math.sin(i*12.9898)*.03;
  const inner=R*(.22+((i*37)%10)/90),outer=R*(.86+((i*53)%10)/70);
  ctx.strokeStyle=i%3?'rgba(101,10,24,.35)':'rgba(255,38,63,.28)';
  ctx.lineWidth=R*.012;ctx.beginPath();
  ctx.moveTo(Math.cos(a)*inner,Math.sin(a)*inner);
  ctx.lineTo(Math.cos(a+.05)*outer,Math.sin(a+.05)*outer);ctx.stroke();}
 // Vignette depth at rim.
 const v=ctx.createRadialGradient(0,0,R*.55,0,0,R);
 v.addColorStop(0,'rgba(0,0,0,0)');v.addColorStop(1,'rgba(0,0,0,.55)');
 ctx.fillStyle=v;ctx.fillRect(-R,-R,R*2,R*2);ctx.restore();}
function draw(t){
 if(!cv)return;
 const ctx=cv.getContext('2d'),W=cv.width,C=W/2,R=W*.40;
 const state=document.body.dataset.orb||'idle';
 const cfg=STATES[state]||STATES.idle;
 const dt=Math.min(50,t-last||16);last=t;
 // Smooth speed interpolation: no jarring spin-up/down between states.
 const target=reduced?0:cfg.speed;
 speed+=(target-speed)*Math.min(1,dt/220);
 angle+=speed*dt/16;
 pulse=reduced?0:(pulse+dt/900)%1;
 ctx.clearRect(0,0,W,W);ctx.save();ctx.translate(C,C);
 // Speaking: gentle reactive breathing scale. Listening: dilation.
 const breathe=state==='speaking'&&!reduced?1+Math.sin(t/140)*.018:1;
 const dilate=state==='listening'?1.06:state==='thinking'||state==='executing'?.94:1;
 ctx.scale(breathe,breathe);
 // Outer glow halo.
 const halo=ctx.createRadialGradient(0,0,R*.7,0,0,R*1.28);
 const glowCol=state==='error'?'255,170,0':'255,38,63';
 halo.addColorStop(0,`rgba(${glowCol},${.34*cfg.glow})`);
 halo.addColorStop(1,`rgba(${glowCol},0)`);
 ctx.fillStyle=halo;ctx.beginPath();ctx.arc(0,0,R*1.28,0,7);ctx.fill();
 // Listening pulse rings expanding outward.
 if(state==='listening'&&!reduced){for(let i=0;i<2;i++){const p=(pulse+i/2)%1;
  ctx.strokeStyle=`rgba(255,38,63,${(1-p)*.55})`;ctx.lineWidth=2.5;
  ctx.beginPath();ctx.arc(0,0,R*(1.04+p*.22),0,7);ctx.stroke();}}
 // Iris base.
 let g=ctx.createRadialGradient(-R*.25,-R*.3,R*.08,0,0,R);
 g.addColorStop(0,'#ff4354');g.addColorStop(.45,'#e50922');
 g.addColorStop(.8,'#8f0a1c');g.addColorStop(1,'#650a18');
 ctx.fillStyle=g;ctx.beginPath();ctx.arc(0,0,R,0,7);ctx.fill();
 if(!cv._iris){cv._iris=document.createElement('canvas');cv._iris.width=cv._iris.height=R*2;const ic=cv._iris.getContext('2d');ic.translate(R,R);irisTexture(ic,R,0);}ctx.drawImage(cv._iris,-R,-R);
 // Thin orbit ring through blade roots.
 ctx.strokeStyle='rgba(5,1,3,.85)';ctx.lineWidth=R*.022;
 ctx.beginPath();ctx.arc(0,0,R*.60,0,7);ctx.stroke();
 // Rotating Mangekyou blades + pupil.
 ctx.save();ctx.rotate(angle);ctx.fillStyle='#050103';
 for(let i=0;i<3;i++){ctx.save();ctx.rotate(i*Math.PI*2/3);blade(ctx,R);ctx.restore();}
 ctx.beginPath();ctx.arc(0,0,R*.21*dilate,0,7);ctx.fill();ctx.restore();
 // Crimson core + specular highlights (fixed light source, not rotating).
 ctx.fillStyle=state==='error'?'#ffb300':'#e50922';
 ctx.beginPath();ctx.arc(0,0,R*.075*dilate,0,7);ctx.fill();
 ctx.fillStyle='rgba(255,255,255,.9)';
 ctx.beginPath();ctx.ellipse(-R*.36,-R*.50,R*.17,R*.05,-.6,0,7);ctx.fill();
 ctx.fillStyle='rgba(255,255,255,.35)';
 ctx.beginPath();ctx.ellipse(R*.42,R*.55,R*.10,R*.03,-.6,0,7);ctx.fill();
 // Thick black rim.
 ctx.lineWidth=R*.065;ctx.strokeStyle='#050103';
 ctx.beginPath();ctx.arc(0,0,R,0,7);ctx.stroke();
 ctx.restore();
 if(stateLabel&&stateLabel.textContent!==cfg.label)stateLabel.textContent=cfg.label;
 if(!document.hidden&&!reduced)raf=requestAnimationFrame(draw);}
function sync(){cancelAnimationFrame(raf);
 if(!document.hidden&&!reduced)raf=requestAnimationFrame(draw);
 else draw(performance.now());}
document.addEventListener('visibilitychange',sync);
// Redraw once on state change even when reduced-motion (static frame update).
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

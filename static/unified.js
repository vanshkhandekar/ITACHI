// Unified UI candidate: Mangekyou hero (user explicitly requested 2026-12-30;
// screenshot approval pending, not published), real status only.
(function(){
const cv=document.getElementById('mangekyouCanvas');let angle=0,raf=0,last=0;
const reduced=matchMedia('(prefers-reduced-motion: reduce)').matches;
function blade(ctx,R){ctx.beginPath();ctx.moveTo(0,-R*.18);
ctx.bezierCurveTo(R*.55,-R*.25,R*.82,-R*.72,R*.78,-R*.95);
ctx.bezierCurveTo(R*.45,-R*.62,R*.18,-R*.55,0,-R*.18);ctx.closePath();ctx.fill();}
function draw(t){if(!cv)return;const ctx=cv.getContext('2d'),W=cv.width,C=W/2,R=W*.42;
const state=document.body.dataset.orb||'idle';
const speed=reduced?0:state==='thinking'||state==='executing'?.012:state==='speaking'?.007:.0025;
angle+=speed*(t-last||16)/16;last=t;ctx.clearRect(0,0,W,W);ctx.save();ctx.translate(C,C);
let g=ctx.createRadialGradient(0,0,R*.1,0,0,R);g.addColorStop(0,'#ff263f');g.addColorStop(.7,'#e50922');g.addColorStop(1,'#650a18');
ctx.fillStyle=g;ctx.beginPath();ctx.arc(0,0,R,0,7);ctx.fill();
ctx.lineWidth=R*.07;ctx.strokeStyle='#050103';ctx.stroke();
ctx.save();ctx.rotate(angle);ctx.fillStyle='#050103';
for(let i=0;i<3;i++){ctx.save();ctx.rotate(i*Math.PI*2/3);blade(ctx,R);ctx.restore();}
ctx.beginPath();ctx.arc(0,0,R*.20,0,7);ctx.fill();ctx.restore();
ctx.fillStyle='#e50922';ctx.beginPath();ctx.arc(0,0,R*.085,0,7);ctx.fill();
ctx.fillStyle='rgba(255,255,255,.85)';ctx.beginPath();ctx.ellipse(-R*.35,-R*.48,R*.16,R*.05,-.6,0,7);ctx.fill();
ctx.restore();
if(!document.hidden&&!reduced)raf=requestAnimationFrame(draw);}
function sync(){cancelAnimationFrame(raf);if(!document.hidden)raf=requestAnimationFrame(draw);else draw(performance.now());}
document.addEventListener('visibilitychange',sync);sync();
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

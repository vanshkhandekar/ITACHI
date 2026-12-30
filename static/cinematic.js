/* ITACHI 0.6.4 command center — every value from real backend APIs, dash = unavailable */
(function(){
"use strict";
function esc(s){return String(s==null?"—":s).replace(/[&<>"']/g,function(c){return{"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]})}
function greeting(){var h=new Date().getHours();return h<12?"Good morning":h<17?"Good afternoon":"Good evening"}
async function jget(u){try{var r=await fetch(u);if(!r.ok)return null;return await r.json()}catch(e){return null}}
async function loadCC(){
  var el=document.getElementById("commandCenter");if(!el)return;
  var st=await jget("/api/status"),prov=await jget("/api/providers"),tasks=await jget("/api/tasks");
  var sys=(st&&st.system)||{};var cores=sys.cpu_cores||[];var cpu=cores.length?cores.reduce(function(a,c){return a+(c.busy_pct||0)},0)/cores.length:null;var ram=(sys.ram_total_mb&&sys.ram_available_mb!=null)?(100*(1-sys.ram_available_mb/sys.ram_total_mb)):null;
  var providers=Array.isArray(prov)?prov:((prov&&prov.providers)||[]);
  var ready=providers.filter(function(p){return p&&(p.has_key||p.configured||p.status==="connected")}).length;
  var taskList=Array.isArray(tasks)?tasks:((tasks&&tasks.tasks)||[]);
  var pending=taskList.filter(function(t){return t&&!t.done&&t.status!=="done"&&t.status!=="completed"}).length;
  var name=(st&&st.user_name)||"Cyber Franky";
  el.innerHTML='<div class="cc-grid"><div><div class="cc-eyebrow">ITACHI Command Center · v'+esc((st&&st.version)||"0.6.4")+'</div>'+
  '<h2 class="cc-title">'+esc(greeting())+', '+esc(name)+'</h2>'+
  '<p class="cc-sub">Your Intelligence. Your Control. No Limits. Personal AI and authorized bug-bounty workstation — live values below come from this machine, nothing is invented.</p>'+
  '<div class="cc-actions"><button onclick="showPage(\'chat\')">Start Chat</button><button onclick="showPage(\'voice\')">Voice Mode</button>'+
  '<button onclick="showPage(\'pentest\')">Bug Bounty</button><button onclick="showPage(\'pc\')">PC Control</button><button onclick="showPage(\'tools\')">Open Tools</button></div></div>'+
  '<div class="cc-stats">'+
  '<div class="cc-stat"><label>CPU</label><b>'+(cpu==null?"—":esc(Math.round(cpu))+"%")+'</b><span>'+(cpu==null?"not reported":"live /api/status")+'</span></div>'+
  '<div class="cc-stat"><label>RAM</label><b>'+(ram==null?"—":esc(Math.round(ram))+"%")+'</b><span>'+(ram==null?"not reported":"live /api/status")+'</span></div>'+
  '<div class="cc-stat"><label>AI Providers</label><b>'+esc(ready)+'</b><span>'+(ready?"configured":"configuration required")+'</span></div>'+
  '<div class="cc-stat"><label>Pending Tasks</label><b>'+esc(pending)+'</b><span>from /api/tasks</span></div>'+
  '</div></div>';
}
function eyeTilt(){
  var c=document.getElementById("orbCanvas");if(!c)return;
  if(window.matchMedia&&matchMedia("(prefers-reduced-motion: reduce)").matches)return;
  var wrap=c.parentElement;if(!wrap)return;
  wrap.addEventListener("pointermove",function(e){var r=wrap.getBoundingClientRect();
    var x=(e.clientX-r.left)/r.width-.5,y=(e.clientY-r.top)/r.height-.5;
    c.style.transform="rotateY("+(x*10)+"deg) rotateX("+(-y*10)+"deg) scale(1.02)"});
  wrap.addEventListener("pointerleave",function(){c.style.transform=""});
  document.addEventListener("visibilitychange",function(){if(document.hidden)c.style.transform=""});
}
document.addEventListener("DOMContentLoaded",function(){loadCC();eyeTilt();setInterval(function(){if(!document.hidden)loadCC()},30000)});
window.loadCommandCenter=loadCC;
})();

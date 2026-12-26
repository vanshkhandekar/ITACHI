/* ITACHI simple navigation layer. No feature removed: every old page
   stays reachable from Tools, every old setting stays in a named tab. */
(function(){
"use strict";
const $=id=>document.getElementById(id);
const NAMES={dashboard:"Home",chat:"Chat",voice:"Voice",tools:"Tools",settings:"Settings",
focus:"Deep Focus",vision:"Vision",agents:"Agents",models:"API Keys — AI Providers",
studio:"Voice Studio",memory:"Memory",automation:"Reminders & Automation",pc:"PC Control",
"computer-use":"Computer Use",browser:"Browser",files:"Files",system:"System",
security:"Security",cyber:"Cybersecurity",pentest:"Website Pentest",
orchestration:"Orchestration",skills:"Skills"};
const TABS=[["api","API Keys"],["voice","Voice"],["appearance","Appearance"],
["phone","Phone / PC"],["about","About & Updates"],["advanced","Advanced"]];
let currentTab="api";
function renameNav(){
  const map={dashboard:"Home",chat:"Chat",voice:"Voice",settings:"Settings"};
  document.querySelectorAll("nav#tabs button").forEach(b=>{
    const l=b.querySelector(".nav-label");
    if(l&&map[b.dataset.page])l.textContent=map[b.dataset.page];
  });
  const nav=$("tabs"),set=nav.querySelector('[data-page="settings"]');
  if(nav&&set&&!nav.querySelector('[data-page="tools"]')){
    const t=document.createElement("button");t.dataset.page="tools";
    t.innerHTML='<span class="nav-label">Tools</span>';
    t.onclick=()=>showPage("tools");nav.insertBefore(t,set);
  }
  const h=document.querySelector("#page-settings .pagehead h2");
  if(h)h.textContent="Settings";
  const p=document.querySelector("#page-settings .pagehead p");
  if(p)p.textContent="Pick one tab. API keys, voice, look, phone/PC, about and updates are separate now.";
}
function breadcrumb(page){
  let b=$("breadcrumb");
  if(!b){b=document.createElement("div");b.id="breadcrumb";
    $("mainArea").insertBefore(b,$("mainArea").children[2]||null);}
  const name=NAMES[page]||page;
  b.innerHTML=page==="settings"
    ?"Home &nbsp;›&nbsp; <b>Settings</b> &nbsp;›&nbsp; <b>"+(TABS.find(t=>t[0]===currentTab)||[])[1]+"</b>"
    :"Home"+(page==="dashboard"?"":" &nbsp;›&nbsp; <b>"+name+"</b>");
  document.querySelectorAll("nav#tabs button").forEach(x=>{
    const main=["dashboard","chat","voice","tools","settings"].includes(page)?page:"tools";
    x.classList.toggle("active",x.dataset.page===main);});
}
function cardTab(card){
  const h=(card.querySelector("h3")||{}).textContent||"";
  if(/^About/.test(h))return"about";
  if(/Integrations/.test(h))return"phone";
  if(/Controls|Live background/.test(h))return"appearance";
  if(/Voice commands/.test(h))return"voice";
  return"advanced";
}
function hub(id,tab,title,body,buttons){
  if($(id))return $(id);
  const c=document.createElement("div");c.className="card";c.id=id;c.dataset.tab=tab;
  c.innerHTML="<h3>"+title+"</h3><p class='muted'>"+body+"</p><div class='btnrow'>"+
    buttons.map(b=>"<button class='"+(b[2]||"")+"' onclick=\""+b[1]+"\">"+b[0]+"</button>").join("")+"</div>";
  $("page-settings").appendChild(c);return c;
}
function buildSettings(){
  const page=$("page-settings");if(!page||$("settingsTabs"))return;
  page.querySelectorAll(":scope > .card").forEach(c=>c.dataset.tab=cardTab(c));
  hub("hubApi","api","API Keys — start here",
    "Chat keys (Groq / Gemini / Colab) and the Fish voice key live here. Keys stay on this device, encrypted and masked. They are never uploaded to GitHub.",
    [["Add chat API key","showPage('models')","act"],["Add Fish voice key","showPage('studio')","act"],
     ["Setup guide","openSetupGuide()",""]]);
  hub("hubVoice","voice","Voice",
    "Choose and preview the speaking voice, test the microphone, and see every voice command.",
    [["Open Voice Studio","showPage('studio')","act"],["Talk to ITACHI","showPage('voice')",""]]);
  hub("hubPhone","phone","Phone / PC",
    "Control this PC, pair a laptop, or connect calendar and email below.",
    [["PC Control","showPage('pc')","act"],["Computer Use","showPage('computer-use')",""],
     ["System status","showPage('system')",""]]);
  const wrap=document.createElement("div");wrap.className="card";wrap.id="settingsNavCard";
  wrap.innerHTML='<label for="settingsSearch">Search settings</label>'+
    '<input id="settingsSearch" type="search" placeholder="Try: api key, update, wallpaper, voice, calendar…">'+
    '<div class="settings-tabs" id="settingsTabs" role="tablist">'+
    TABS.map(t=>'<button role="tab" data-tab="'+t[0]+'" onclick="showSettingsTab(\''+t[0]+'\')">'+t[1]+"</button>").join("")+"</div>"+
    '<p class="muted" style="margin:0">Nothing was removed. Advanced holds diagnostics, resource mode and backend details.</p>';
  page.insertBefore(wrap,page.children[1]||null);
  $("settingsSearch").addEventListener("input",e=>{
    const q=e.target.value.trim().toLowerCase();
    page.querySelectorAll(":scope > .card").forEach(c=>{
      if(c.id==="settingsNavCard")return;
      c.style.display=(!q?c.dataset.tab===currentTab:c.textContent.toLowerCase().includes(q))?"":"none";});
  });
  showSettingsTab("api");
}
window.showSettingsTab=function(tab){
  currentTab=tab;
  document.querySelectorAll("#settingsTabs button").forEach(b=>
    b.classList.toggle("active",b.dataset.tab===tab));
  const s=$("settingsSearch");if(s)s.value="";
  document.querySelectorAll("#page-settings > .card").forEach(c=>{
    if(c.id!=="settingsNavCard")c.style.display=c.dataset.tab===tab?"":"none";});
  if(document.body.dataset.page==="settings")breadcrumb("settings");
};
window.openSettingsTab=function(tab){showPage("settings");setTimeout(()=>showSettingsTab(tab),60);};
const steps=[
 ["Step 1 of 3 — Add an API key","ITACHI needs one chat key to answer with AI. Groq or Gemini free keys work. Your key stays on this device.",
  "Add API key",()=>{closeSetup();showPage("models");}],
 ["Step 2 of 3 — Set the voice","Add a Fish Audio key for the neel voice, or skip and use the device voice.",
  "Set voice",()=>{closeSetup();showPage("studio");}],
 ["Step 3 of 3 — Start","That is all. Talk or type. Updates are in Settings → About & Updates.",
  "Start chatting",()=>{closeSetup();showPage("chat");}]];
let step=0;
function closeSetup(){const o=$("setupOverlay");if(o)o.remove();
  try{localStorage.setItem("itachi_setup_done","1");}catch(e){}}
window.openSetupGuide=function(){step=0;renderSetup();};
function renderSetup(){
  closeSetupKeep();const s=steps[step];
  const o=document.createElement("div");o.className="setup-overlay";o.id="setupOverlay";
  o.innerHTML='<div class="setup-box" role="dialog" aria-modal="true" aria-label="ITACHI setup">'+
   '<div class="small">ITACHI — Created by Cyber Franky</div><h2>Simple setup</h2>'+
   '<div class="setup-dots">'+steps.map((_,i)=>'<i class="'+(i<=step?"on":"")+'"></i>').join("")+"</div>"+
   '<p class="setup-step"><b>'+s[0]+"</b><br>"+s[1]+"</p>"+
   '<div class="btnrow"><button class="act" id="setupGo">'+s[2]+"</button>"+
   (step<2?'<button id="setupNext">Next</button>':"")+
   '<button id="setupSkip">Skip for now</button></div></div>';
  document.body.appendChild(o);
  $("setupGo").onclick=s[3];
  if($("setupNext"))$("setupNext").onclick=()=>{step++;renderSetup();};
  $("setupSkip").onclick=closeSetup;
}
function closeSetupKeep(){const o=$("setupOverlay");if(o)o.remove();}
async function maybeSetup(){
  try{if(localStorage.getItem("itachi_setup_done")==="1")return;}catch(e){return;}
  try{const r=await fetch("/api/status");const st=await r.json();
    if(!st.providers_configured)renderSetup();
    else localStorage.setItem("itachi_setup_done","1");
  }catch(e){/* Android local-core answers /api/status too; stay quiet on failure */}
}
function init(){
  renameNav();buildSettings();breadcrumb(document.body.dataset.page||"dashboard");
  const orig=window.showPage;
  window.showPage=function(name){orig(name);breadcrumb(name);};
  setTimeout(maybeSetup,900);
}
if(document.readyState==="loading")document.addEventListener("DOMContentLoaded",init);
else init();
})();

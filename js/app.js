const $=s=>document.querySelector(s),esc=s=>String(s).replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const COL={Critical:"var(--hi)",High:"var(--hi)",Medium:"var(--med)",Low:"var(--lo)"};
const DEPTS=["Water Supply","Electricity","Roads and Transportation","Sanitation","Public Health","Public Safety","Municipal Administration","Other"];
const URGS=["Critical","High","Medium","Low"];
const I18={en:{n1:"File a petition",n2:"Clerk desk",n3:"Hotspots",n4:"Outcomes",h1:"Every petition, read and routed.",hp:"Move the lens over the pile. CivicLens sorts each complaint by department and urgency, so clerks decide faster.",fh:"Tell us what is wrong",fs:"Type or speak in Tamil or English. You get a tracking ID right away.",fl:"Your complaint",mic:"🎙 Speak in Tamil",att:"📎 Add photo",al:"Area",send:"Send petition",rh:"What CivicLens does",rs:"Your petition is read, translated, sorted and checked for repeats in about a second. Clerks can always overrule it.",th:"Track a petition",tb:"Check status",eh:"Escalation alerts",ft:"AI assists. Officials make the final decision. Demo data is synthetic."},
ta:{n1:"மனு அளிக்க",n2:"எழுத்தர் மேசை",n3:"பிரச்சினை பகுதிகள்",n4:"விளைவுகள்",h1:"ஒவ்வொரு மனுவும் படிக்கப்பட்டு சரியான துறைக்கு.",hp:"குவியலின் மேல் லென்ஸை நகர்த்துங்கள். துறை மற்றும் அவசரத்தை CivicLens தானாக பிரிக்கும்.",fh:"என்ன பிரச்சினை?",fs:"தமிழில் அல்லது ஆங்கிலத்தில் எழுதவும் அல்லது பேசவும். உடனே கண்காணிப்பு எண் கிடைக்கும்.",fl:"உங்கள் புகார்",mic:"🎙 தமிழில் பேசுங்கள்",att:"📎 புகைப்படம்",al:"பகுதி",send:"மனுவை அனுப்பு",rh:"CivicLens என்ன செய்கிறது",rs:"உங்கள் மனு படிக்கப்பட்டு, மொழிபெயர்க்கப்பட்டு, வகைப்படுத்தப்படும். எழுத்தர் எப்போதும் மாற்றலாம்.",th:"மனு நிலையை அறிய",tb:"நிலையை பார்",eh:"உயர்த்தல் எச்சரிக்கைகள்",ft:"AI உதவுகிறது. இறுதி முடிவு அதிகாரிகளுடையது. மாதிரி தரவு."}};
let L="en";
function tr(){document.documentElement.lang=L;document.querySelectorAll("[data-k]").forEach(e=>e.textContent=I18[L][e.dataset.k]);$("#lang").textContent=L=="en"?"தமிழ்":"English"}
$("#lang").onclick=()=>{L=L=="en"?"ta":"en";tr()};

/* Hero lens */
const PILES=[["No water in our street for 4 days","Water Supply","High",4,8],["Streetlight out near school gate","Electricity","Medium",52,4],["குப்பை அகற்றப்படவில்லை","Sanitation","Medium",6,48],["Pothole on 100 ft road, bikes skidding","Roads and Transportation","High",40,30],["Open manhole near bus stop","Public Safety","Critical",62,58],["Stray dogs near park","Public Health","Low",4,76],["Live wire hanging after rain","Electricity","Critical",30,62],["Bench broken in library garden","Municipal Administration","Low",70,16],["தெருவில் கழிவுநீர்","Sanitation","High",72,80],["Noise from late-night works","Public Safety","Low",34,86]];
const mk=(on)=>PILES.map(([t,d,u,x,y])=>`<div class="pc" style="left:${x}%;top:${y}%;--c:${COL[u]}">${esc(t)}${on?`<b>${d} · ${u}</b>`:""}</div>`).join("");
$("#base").innerHTML=mk(0);$("#lensL").innerHTML=mk(1);
const F=$("#field");let held=false;
const setXY=(x,y)=>{F.style.setProperty("--x",x+"px");F.style.setProperty("--y",y+"px")};
F.addEventListener("pointermove",e=>{held=true;const r=F.getBoundingClientRect();setXY(e.clientX-r.left,e.clientY-r.top)});
F.addEventListener("pointerleave",()=>held=false);
const rm=matchMedia("(prefers-reduced-motion:reduce)").matches;
(function idle(t){if(!held){const w=F.clientWidth,h=F.clientHeight;setXY(w/2+Math.sin(t/1700)*w*.32,h/2+Math.sin(t/1100)*h*.3)}if(!rm)requestAnimationFrame(idle)})(0);
if(rm)setXY(F.clientWidth/2,F.clientHeight/2);

/* Fallback mock + live Flask API integration */
const DEPT={"Water Supply":["water","tap","pipe","sewage","தண்ணீர்","நீர்","கழிவு"],"Roads and Transportation":["road","pothole","bridge","footpath","சாலை"],"Electricity":["light","wire","power","electric","மின்"],"Sanitation":["garbage","waste","drain","dog","குப்பை"],"Public Safety":["manhole","accident","fire","unsafe","danger"]};
let DB=[
{id:"CL-2041",text:"No water in Velachery 2nd street for 4 days",area:"Velachery",dept:"Water Supply",urg:"High",conf:.93,dup:6,st:2,why:"Phrases ‘no water’ and ‘4 days’ signal a supply outage."},
{id:"CL-2042",text:"Live wire hanging near T. Nagar bus stop after rain",area:"T. Nagar",dept:"Electricity",urg:"Critical",conf:.96,dup:2,st:1,why:"‘Live wire’ and ‘rain’ imply an immediate safety risk."},
{id:"CL-2043",text:"Pothole outside Adyar signal causing skids",area:"Adyar",dept:"Roads and Transportation",urg:"Medium",conf:.88,dup:3,st:1,why:"Road surface damage with accident mentions."},
{id:"CL-2044",text:"Something smells and the street looks bad",area:"Tambaram",dept:"Sanitation",urg:"Low",conf:.46,dup:0,st:0,why:"Vague wording. Confidence is low, so a clerk should review."},
{id:"CL-2045",text:"குப்பை அகற்றப்படவில்லை ஒரு வாரமாக",area:"Anna Nagar",dept:"Sanitation",urg:"High",conf:.87,dup:4,st:1,why:"Tamil ‘garbage not cleared’ plus ‘one week’."},
{id:"CL-2046",text:"Streetlights not working on Tambaram main road",area:"Tambaram",dept:"Electricity",urg:"Medium",conf:.9,dup:5,st:3,why:"Repeated lighting failure on one road."}];
let ANALYTICS=null,HOTSPOTS=null,backendOnline=false,leafletInstance=null,leafletLayer=null;

function classifyMock(t,area){const s=t.toLowerCase();let best="Other",n=0;for(const d in DEPT){const h=DEPT[d].filter(k=>s.includes(k)).length;if(h>n){n=h;best=d}}
 const urg=/live wire|manhole|fire|accident/.test(s)?"Critical":/days|week|no water|danger|நாள்|நாட்க|வாரம்/.test(s)?"High":/pothole|broken|not working|garbage|குப்பை/.test(s)?"Medium":"Low";
 const conf=n?Math.min(.97,.62+.14*n+(urg=="High"||urg=="Critical"?.06:0)):.42;
 const dup=DB.filter(p=>p.dept==best&&p.area==area).length;
 const why=n?`Matched ${DEPT[best].filter(k=>s.includes(k)).map(k=>"‘"+k+"’").join(", ")} for ${best}; urgency set by wording such as duration or danger.`:"No clear keywords found. Sent to clerk review.";
 return{dept:best,urg,conf,dup,why,matching_ids:[]}}

const API_BASE=location.protocol==='file:'?'http://127.0.0.1:5000':'';
async function apiFetch(path,opts={}){
 const c=new AbortController();const timeoutMs=opts.timeoutMs||15000;const timer=setTimeout(()=>c.abort(),timeoutMs);
 try{const headers=Object.assign({"X-CivicLens-Client":"web"},opts.headers||{});
 const r=await fetch(API_BASE+path,Object.assign({},opts,{headers,signal:c.signal}));
 clearTimeout(timer);if(!r.ok){let msg="Request failed";try{const err=await r.json();if(err.error)msg=err.error}catch(_){}throw new Error(msg)}
 return await r.json()}catch(e){clearTimeout(timer);if(e.name==="AbortError")throw new Error("Request timed out");if(e.message==="Failed to fetch")throw new Error("Backend server unreachable. Run 'python app.py' and open http://127.0.0.1:5000");throw e}}

async function tryApiSubmit(text,area,fileObj){
 try{
  if(fileObj){const fd=new FormData();fd.append("text",text);fd.append("area",area);fd.append("file",fileObj);
   return await apiFetch('/api/petitions',{method:'POST',body:fd})}
  return await apiFetch('/api/classify',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({text,area})})
 }catch(e){return null}}

async function syncBackend(){
 try{
  const [q,h,a]=await Promise.all([apiFetch('/api/clerk/petitions?limit=500'),apiFetch('/api/hotspots'),apiFetch('/api/analytics')]);
  if(q&&Array.isArray(q.petitions)){DB=q.petitions;backendOnline=true}
  if(h&&Array.isArray(h.hotspots)){HOTSPOTS=h}
  if(a&&a.actual_statistics){ANALYTICS=a}
  renderList();drawMap();drawOut();trk()
 }catch(_){backendOnline=false}}

const STEPS=["Hear and transcribe","Translate to English","Classify and rate urgency","Look for repeats"];
let voice=false,heardTranslation="";
$("#mic").onclick=function(){
 const b=this;const SR=window.SpeechRecognition||window.webkitSpeechRecognition;
 if(SR){
  const r=new SR();r.lang=L=='ta'?'ta-IN':'en-IN';b.classList.add("rec");b.textContent="● Listening…";
  r.onresult=e=>{const trText=e.results[0][0].transcript;$("#txt").value=trText;voice=true;heardTranslation=trText;toast("Heard: "+trText)};
  r.onend=()=>{b.classList.remove("rec");b.textContent=I18[L].mic};
  r.onerror=()=>{b.classList.remove("rec");b.textContent=I18[L].mic;$("#txt").value="நான்கு நாட்களாக தண்ணீர் வரவில்லை";voice=true;heardTranslation="No water for four days";toast("Demo voice sample loaded")};
  r.start();return;
 }
 b.classList.add("rec");b.textContent="● Listening…";
 setTimeout(()=>{b.classList.remove("rec");b.textContent=I18[L].mic;$("#txt").value="நான்கு நாட்களாக தண்ணீர் வரவில்லை";voice=true;heardTranslation="No water for four days";toast("Heard: ‘No water for four days’")},1400)
};

$("#file").onchange=async e=>{
 const f=e.target.files[0];$("#fname").textContent=f?f.name:"";
 if(!f)return;
 try{
  const fd=new FormData();fd.append("file",f);
  const res=await apiFetch('/api/ocr',{method:'POST',body:fd,timeoutMs:25000});
  if(res&&res.text){if(!$("#txt").value.trim())$("#txt").value=res.text;toast(`OCR extracted text (${res.backend})`)}
  else if(res&&res.message){toast(res.message)}
 }catch(err){toast(err.message||"Image attached (OCR unavailable)")}
};

$("#send").onclick=()=>{
 const t=$("#txt").value.trim(),fileObj=$("#file").files[0]||null;
 if(!t&&!fileObj){toast("Write or speak your complaint first.");$("#txt").focus();return}
 const area=$("#area").value;$("#result").innerHTML="";const ul=$("#steps");
 ul.innerHTML=STEPS.map((s,i)=>`<li id="s${i}"><i></i>${s}</li>`).join("");let i=0;
 (function next(){if(i>0){$("#s"+(i-1)).className="done"}if(i>=STEPS.length){finish();return}$("#s"+i).className="run";i++;setTimeout(next,rm?0:450)})();
 async function finish(){
  const apiRes=await tryApiSubmit(t,area,fileObj);
  const r=apiRes||classifyMock(t,area);
  const id=r.id||("CL-"+(2047+DB.length));
  if(!apiRes){DB.unshift({id,text:t,area,dept:r.dept,urg:r.urg,conf:r.conf,dup:r.dup,st:0,why:r.why,matching_ids:[]})}
  else{syncBackend()}
  const low=r.conf<.6,matches=Array.isArray(r.matching_ids)?r.matching_ids:[];
  const repText=r.dup?`${r.dup} similar complaints in ${esc(area)}${matches.length?` (${matches.slice(0,3).join(", ")})`:""}`:"No similar complaints yet";
  $("#result").innerHTML=`<div class="res ${r.urg}"><div class="row"><span class="chip ${r.urg}" style="--c:${COL[r.urg]||"var(--med)"}">${r.urg} urgency</span><strong>${esc(r.dept)}</strong></div>
  <dl class="kv"><dt>Tracking ID</dt><dd>${esc(id)}</dd><dt>Confidence</dt><dd><div class="row"><div class="bar ${low?"low":""}" style="flex:1"><span style="width:${r.conf*100}%"></span></div>${Math.round(r.conf*100)}%</div></dd><dt>Repeats</dt><dd>${repText}</dd>${voice||r.translated_text&&r.language&&r.language!=="en"?`<dt>Translated</dt><dd>${esc(r.translated_text||heardTranslation)}</dd>`:""}</dl>
  <p class="sub" style="margin:0">${esc(r.why)}</p>${low?`<p style="color:var(--med);font-weight:600;margin:.5rem 0 0">Low confidence. A clerk will review this before routing.</p>`:""}</div>`;
  $("#tid").value=id;voice=false;heardTranslation="";$("#txt").value="";$("#file").value="";$("#fname").textContent="";
  if(!apiRes){renderList();trk()}
 }
};

const STG=["Received","Assigned","In progress","Resolved"];
async function trk(){
 const val=$("#tid").value.trim();
 if(!val){$("#tout").innerHTML=`<p class="sub" style="margin:.8rem 0 0">Enter your tracking ID to see where your petition is.</p>`;return}
 let p=null;
 try{p=await apiFetch('/api/petitions/'+encodeURIComponent(val)+'/track')}catch(_){p=DB.find(x=>x.id.toLowerCase()==val.toLowerCase())}
 $("#tout").innerHTML=p?`<div class="track">${STG.map((s,i)=>`<div class="${i<=p.st?"ok":""}">${s}</div>`).join("")}</div><p class="sub" style="margin:0">${esc(p.dept)} · ${esc(p.area)}${p.created_at?` · Filed ${esc(String(p.created_at).slice(0,10))}`:""}</p>`:`<p class="sub" style="margin:.8rem 0 0">No petition with that ID. Check the number on your receipt, for example CL-2041.</p>`
}
$("#tbtn").onclick=trk;$("#tid").onkeydown=e=>e.key=="Enter"&&trk();

/* Clerk desk */
let flt="All",sel=null,routedBanner={id:null,msg:""};
function renderList(){const fs=["All","Needs review","Critical","High","Medium","Low"];
 $("#filters").innerHTML=fs.map(f=>`<button type="button" aria-pressed="${f==flt}" data-f="${f}">${f}</button>`).join("");
 const rows=DB.filter(p=>flt=="All"||(flt=="Needs review"?(p.needs_human_review||p.conf<.6):p.urg==flt));
 $("#list").innerHTML=rows.length?rows.slice(0,120).map(p=>`<button class="it ${p.urg}" type="button" data-id="${p.id}" aria-pressed="${sel==p.id}" style="--c:${COL[p.urg]||"var(--med)"}"><div><div class="t">${esc(p.text)}</div><small>${p.id} · ${esc(p.area)} · ${esc(p.dept)}${p.dup?` · ${p.dup} repeats`:""}</small></div><div style="text-align:right"><span class="chip" style="--c:${COL[p.urg]||"var(--med)"}">${p.urg}</span>${p.conf<.6?`<div class="flag">Review</div>`:`<small>${Math.round(p.conf*100)}%</small>`}</div></button>`).join(""):`<p class="sub">Nothing here. Pick another filter.</p>`;
 renderDetail();drawOut()}

function drawOut(){
 const stats=ANALYTICS?.actual_statistics;
 const n=stats?stats.total_petitions:DB.length;
 const urgCounts=stats?stats.by_urgency:{Critical:DB.filter(p=>p.urg=="Critical").length,High:DB.filter(p=>p.urg=="High").length,Medium:DB.filter(p=>p.urg=="Medium").length,Low:DB.filter(p=>p.urg=="Low").length};
 const hiTotal=(urgCounts.Critical||0)+(urgCounts.High||0);
 const rv=stats?stats.needs_human_review:DB.filter(p=>p.conf<.6).length;
 const rp=stats?stats.duplicate_links:DB.reduce((a,p)=>a+p.dup,0);
 $("#ostats").innerHTML=[[n,"Petitions in the queue"],[hiTotal,"Critical & high urgency"],[rv,"Waiting for clerk review"],[rp,"Repeats grouped into cases"]].map(([v,l])=>`<div class="card stat"><b>${v}</b><span>${l}</span></div>`).join("");
 $("#ubar").innerHTML=`<div class="ub" role="img" aria-label="Urgency mix">${URGS.map(u=>`<span style="flex:${urgCounts[u]||.001};background:${COL[u]}">${urgCounts[u]||""}</span>`).join("")}</div><div class="sub" style="margin:-.8rem 0 1rem"><span style="color:var(--hi)">■</span> Critical (${urgCounts.Critical||0}) &amp; High (${urgCounts.High||0}) &nbsp;<span style="color:var(--med)">■</span> Medium (${urgCounts.Medium||0}) &nbsp;<span style="color:var(--lo)">■</span> Low (${urgCounts.Low||0})</div>`;
 const ds={};
 if(stats&&Array.isArray(stats.by_department)){stats.by_department.forEach(x=>ds[x.department]=x.count)}
 else{DB.forEach(p=>ds[p.dept]=(ds[p.dept]||0)+1)}
 const mx=Math.max(1,...Object.values(ds));
 $("#dbars").innerHTML=Object.entries(ds).sort((a,b)=>b[1]-a[1]).map(([d,v])=>`<div class="br"><span>${esc(d)}</span><div class="bar"><span style="width:${v/mx*100}%"></span></div><b>${v}</b></div>`).join("")
}

function drawArch(){const a=[["Input","text, voice, image","raw data"],["Pre-process","STT, OCR, translate","clean text"],["AI models","classify + urgency","labels"],["Matching","find duplicates","cluster"],["Clerk","review dashboard","ticket"]],b=[["Assign","to department","ticket"],["Track","status + deadline","timer"],["Escalate","if overdue","alert"],["Analyse","map + trends","insights"],["Resolve","citizen feedback",""]];
 const row=(r,y,col)=>r.map(([t,s,w],i)=>{const x=20+i*195;return `<rect x="${x}" y="${y}" width="150" height="64" rx="12" fill="var(--card)" stroke="${col}" stroke-width="2.5"/><text x="${x+75}" y="${y+28}" text-anchor="middle" font-weight="700" font-size="15" fill="var(--ink)">${t}</text><text x="${x+75}" y="${y+48}" text-anchor="middle" font-size="11" fill="var(--mut)">${s}</text>`+(i<4?`<path d="M${x+152} ${y+32}h38" stroke="var(--mut)" stroke-width="2" marker-end="url(#ah)"/><text x="${x+171}" y="${y+22}" text-anchor="middle" font-size="10" font-weight="600" fill="var(--med)">${w}</text>`:"")}).join("");
 $("#arch").innerHTML=`<defs><marker id="ah" markerWidth="8" markerHeight="8" refX="7" refY="4" orient="auto"><path d="M0 0L8 4L0 8Z" fill="var(--mut)"/></marker></defs>`+row(a,20,"var(--lens)")+row(b,160,"var(--lo)")+`<path d="M875 84v38H95v34" fill="none" stroke="var(--mut)" stroke-width="2" marker-end="url(#ah)"/><text x="485" y="114" text-anchor="middle" font-size="10" font-weight="600" fill="var(--med)">routed ticket</text><text x="20" y="242" font-size="12" fill="var(--mut)">AI assists. Officials make the final decision.</text>`}

function renderDetail(){const p=DB.find(x=>x.id==sel),d=$("#detail");
 if(!p){d.innerHTML=`<h2>Pick a petition</h2><p class="sub" style="margin:0">Select a petition from the queue to see why CivicLens sorted it that way.</p>`;return}
 const opt=(a,v)=>a.map(x=>`<option ${x==v?"selected":""}>${x}</option>`).join("");
 const matches=Array.isArray(p.matching_ids)&&p.matching_ids.length?` (${p.matching_ids.slice(0,4).join(", ")})`:"";
 const banner=routedBanner.id===p.id?`<div class="alert" style="--c:var(--lo);margin:.8rem 0 0"><strong>Routed &amp; saved</strong><div class="sub" style="margin:.2rem 0 0">${esc(routedBanner.msg)}</div></div>`:"";
 d.innerHTML=`<h2>${p.id}</h2><p class="sub">${esc(p.text)}</p>
 <dl class="kv"><dt>Confidence</dt><dd><div class="row"><div class="bar ${p.conf<.6?"low":""}" style="flex:1"><span style="width:${p.conf*100}%"></span></div>${Math.round(p.conf*100)}%</div></dd><dt>Why</dt><dd>${esc(p.why)}</dd><dt>Repeats</dt><dd>${p.dup?`${p.dup} similar complaints grouped${esc(matches)}`:"None found"}</dd><dt>Status</dt><dd>${STG[p.st]||p.status}</dd></dl>
 <label for="od">Department</label><select id="od">${opt(DEPTS,p.dept)}</select>
 <label for="ou">Urgency</label><select id="ou">${opt(URGS,p.urg)}</select>
 <div class="row" style="margin-top:1rem"><button class="btn go" id="ok" type="button">Confirm and route</button></div>${banner}`;
 $("#ok").onclick=async()=>{
  const nd=$("#od").value,nu=$("#ou").value;
  try{
   if(backendOnline){
    const updated=await apiFetch('/api/clerk/petitions/'+encodeURIComponent(p.id)+'/override',{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({department:nd,urgency:nu})});
    const officer=updated.assigned_to?` · Assigned to ${updated.assigned_to}`:"";
    routedBanner={id:p.id,msg:`Routed to ${nd} (${nu} urgency)${officer} · Status: ${updated.status||"Assigned"}. Track it on File a petition -> Track.`};
    if(flt!=="All"&&flt!==nu){flt="All"}
    await syncBackend();
    $("#tid").value=p.id;trk();
   }else{
    p.dept=nd;p.urg=nu;p.conf=1;p.st=Math.max(p.st,1);
    routedBanner={id:p.id,msg:`Routed to ${nd} (${nu} urgency) · Status: ${STG[p.st]}.`};
    if(flt!=="All"&&flt!==nu){flt="All"}
    renderList();drawMap();
   }
   toast(`${p.id} routed to ${nd}`)
  }catch(err){toast(err.message||"Could not update petition")}
 }}

$("#filters").onclick=e=>{if(e.target.dataset.f){flt=e.target.dataset.f;renderList()}};
$("#list").onclick=e=>{const b=e.target.closest(".it");if(b){sel=b.dataset.id;renderList()}};

/* Hotspots (Leaflet + OpenStreetMap with SVG fallback) */
const SP_FALLBACK=[{area:"Velachery",svg_x:150,svg_y:220,lat:12.9756,lng:80.2207,top_department:"Water Supply",active_count:12,critical_count:2,overdue_count:3,severity:"High"},{area:"T. Nagar",svg_x:230,svg_y:140,lat:13.0418,lng:80.2341,top_department:"Electricity",active_count:7,critical_count:3,overdue_count:2,severity:"Critical"},{area:"Adyar",svg_x:330,svg_y:250,lat:13.0012,lng:80.2565,top_department:"Roads and Transportation",active_count:5,critical_count:0,overdue_count:1,severity:"Medium"},{area:"Tambaram",svg_x:90,svg_y:330,lat:12.9249,lng:80.1000,top_department:"Sanitation",active_count:9,critical_count:0,overdue_count:2,severity:"Medium"},{area:"Anna Nagar",svg_x:170,svg_y:60,lat:13.0850,lng:80.2101,top_department:"Sanitation",active_count:3,critical_count:0,overdue_count:0,severity:"Low"}];
function renderLeaflet(spots){
 const mapEl=$("#leafletMap"),svgEl=$("#svgmap");
 if(!window.L||!mapEl)return;
 try{
  mapEl.hidden=false;svgEl.style.display="none";
  if(!leafletInstance){
   leafletInstance=window.L.map("leafletMap").setView([13.01,80.21],11);
   window.L.tileLayer("https://{s}.tile.openstreetmap.org/{z}/{x}/{y}.png",{attribution:"&copy; OpenStreetMap contributors"}).addTo(leafletInstance);
   leafletLayer=window.L.layerGroup().addTo(leafletInstance);
  }
  leafletLayer.clearLayers();
  spots.forEach(s=>{
   const color=s.severity==="Critical"||s.severity==="High"?"#d62839":s.severity==="Medium"?"#c77d00":"#1f8a7a";
   window.L.circleMarker([s.lat,s.lng],{radius:8+Math.min(18,s.active_count*0.8),color:"#fff",weight:2,fillColor:color,fillOpacity:.85})
    .bindPopup(`<b>${esc(s.area)}</b><br>${esc(s.top_department)}<br>Active: ${s.active_count} · Overdue: ${s.overdue_count}`).addTo(leafletLayer);
  });
  setTimeout(()=>leafletInstance.invalidateSize(),80);
 }catch(_){mapEl.hidden=true;svgEl.style.display="block"}
}

function drawMap(){
 const spots=(HOTSPOTS&&HOTSPOTS.hotspots)?HOTSPOTS.hotspots:SP_FALLBACK;
 const alerts=(HOTSPOTS&&HOTSPOTS.alerts)?HOTSPOTS.alerts:SP_FALLBACK;
 $("#spots").innerHTML=spots.map(s=>`<g class="hs"><circle class="p" cx="${s.svg_x}" cy="${s.svg_y}" r="${12+Math.min(20,s.active_count)*1.6}" fill="${COL[s.severity]||"var(--med)"}"/><circle cx="${s.svg_x}" cy="${s.svg_y}" r="${8+Math.min(14,s.active_count*.7)}" fill="${COL[s.severity]||"var(--med)"}" stroke="#fff" stroke-width="3"/><text x="${s.svg_x}" y="${s.svg_y+4}" text-anchor="middle" fill="#fff" font-size="11" font-weight="700">${s.active_count}</text><text x="${s.svg_x}" y="${s.svg_y+30}" text-anchor="middle" fill="#0d1b2a" font-size="12" font-weight="600">${esc(s.area)}</text></g>`).join("");
$("#alerts").innerHTML=alerts.slice(0,4).map((a,i)=>`<div class="alert" style="--c:${COL[a.severity]||"var(--med)"}"><strong>${esc(a.department||a.top_department)} in ${esc(a.area)}</strong><div class="sub" style="margin:.2rem 0 .5rem">${a.active_count} active complaints${a.overdue_count?` · ${a.overdue_count} overdue`:""}.${a.escalated?" <b>Escalated to Duty Officer.</b>":""}</div><button class="btn ${a.escalated?"ghost":(i?"ghost":"")}" type="button" data-n="${esc(a.area)}" ${a.escalated?"disabled":""}>${a.escalated?"Escalated to Officer":"Escalate to officer"}</button></div>`).join("");
 if(!$("#map").hidden)renderLeaflet(spots);
}

$("#alerts").onclick=async e=>{
 const btn=e.target.closest("button[data-n]");if(!btn)return;
 const n=btn.dataset.n;
 btn.disabled=true;btn.textContent="Escalating...";
 try{
  let msg=`Alert escalated to Duty Officer for ${n}`;
  if(backendOnline){
   const res=await apiFetch('/api/alerts/'+encodeURIComponent(n)+'/escalate',{method:'POST'});
   if(res&&res.escalated_count!==undefined)msg=`Escalated ${res.escalated_count} active complaints in ${n} to Duty Officer`;
   await syncBackend();
  }else{
   btn.textContent="Escalated to Officer";
  }
  const spot=(HOTSPOTS?.hotspots||SP_FALLBACK).find(s=>s.area===n);
  if(spot&&leafletInstance){leafletInstance.setView([spot.lat,spot.lng],13)}
  toast(msg);
 }catch(err){
  btn.disabled=false;btn.textContent="Escalate to officer";
  toast(err.message||"Could not escalate alert");
 }
};

/* Assistant */
const JV=$('#jv'),JP=$('#jp'),JL=$('#jlog');let busy=false,speak=false,greeted=false;
const sleep=ms=>new Promise(r=>setTimeout(r,ms));
function say(m,me){const d=document.createElement('div');d.className='jl'+(me?' me':'');d.textContent=m;JL.appendChild(d);JL.scrollTop=JL.scrollHeight;if(speak&&!me&&window.speechSynthesis){speechSynthesis.cancel();speechSynthesis.speak(new SpeechSynthesisUtterance(m))}}
const go=h=>{location.hash=h;return sleep(550)};
function toggleJ(open){JP.hidden=!open;JV.setAttribute('aria-expanded',open);if(open&&!greeted){greeted=true;say('Hello. I can run the whole CivicLens demo for you, or open any view. Tap Run full demo.')}}
JV.onclick=()=>toggleJ(JP.hidden);$('#jd').onclick=()=>{toggleJ(true);document.body.classList.toggle('dock')};
addEventListener('keydown',e=>{if(e.ctrlKey&&e.key.toLowerCase()=='j'){e.preventDefault();toggleJ(JP.hidden)}});
if(new URLSearchParams(location.search).has('jarvis')){toggleJ(true);document.body.classList.add('dock')}
$('#jx').onclick=()=>{toggleJ(false);JV.focus()};
addEventListener('keydown',e=>{if(e.key=='Escape'&&!JP.hidden)toggleJ(false)});
$('#jsp').onchange=e=>{speak=e.target.checked;if(!speak&&window.speechSynthesis)speechSynthesis.cancel()};
async function demo(){if(busy){say('The demo is already running.');return}busy=true;JV.classList.add('busy');
 try{
 say('Step 1. A citizen speaks a Tamil complaint.');await go('citizen');$('#area').value='Velachery';$('#mic').click();await sleep(1900);
 say('Heard: No water for four days. Running the pipeline.');$('#send').click();await sleep(2800);
 const a=DB[0];say(`Sorted: ${a.dept}, ${a.urg} urgency, ${Math.round(a.conf*100)}% confident. ${a.dup} similar complaints found. Tracking ID ${a.id}.`);await sleep(1500);
 say('Step 2. A vague complaint, to test the failure case.');$('#txt').value='Something smells and the street looks bad';$('#area').value='Tambaram';$('#send').click();await sleep(2800);
 const b=DB[0];say(`Confidence is ${Math.round(b.conf*100)}%, so it goes to clerk review instead of being routed.`);await sleep(1500);
 say('Step 3. The clerk reviews and routes both petitions.');await go('clerk');flt='Needs review';sel=b.id;renderList();await sleep(1500);
 $('#od').value='Sanitation';$('#ou').value='Medium';$('#ok').click();await sleep(1200);
 flt='All';sel=a.id;renderList();await sleep(1000);$('#ok').click();await sleep(1300);
 say('Step 4. The officer sees the hotspots and escalates.');await go('map');await sleep(1200);
 const eb=$('#alerts button');if(eb&&!eb.disabled)eb.click();await sleep(1300);
 say(`Step 5. Outcomes: ${DB.length} petitions handled, ${DB.filter(p=>p.urg=='High'||p.urg=='Critical').length} urgent, ${DB.reduce((s,p)=>s+p.dup,0)} repeats grouped.`);await go('outcomes');window.scrollTo({top:0,behavior:'smooth'});
 }catch(e){say('Something stopped the demo. Try again.')}
 busy=false;JV.classList.remove('busy')}
function cmd(t){t=t.trim().replace(/^(hey\s+)?jarvis[,\s]*/i,'');if(!t)return;say(t,1);const s=t.toLowerCase(),m=s.match(/cl-\d{4}/);
 if(/demo|everything|execute|run/.test(s))demo();
 else if(m){go('citizen').then(()=>{$('#tid').value=m[0].toUpperCase();trk();say('Showing the status of '+m[0].toUpperCase()+'.')})}
 else if(/outcome|result|impact/.test(s)){go('outcomes');say('Here are the outcomes.')}
 else if(/clerk|desk|queue/.test(s)){go('clerk');say('Opening the clerk desk.')}
 else if(/map|hotspot|alert/.test(s)){go('map');say('Showing hotspots and escalation alerts.')}
 else if(/file|petition|citizen|complain/.test(s)){go('citizen');say('Opening the citizen page.')}
 else if(/tamil|தமிழ்/.test(s)){if(L!='ta')$('#lang').click();say('Switched to Tamil.')}
 else if(/english/.test(s)){if(L!='en')$('#lang').click();say('Switched to English.')}
 else if(/summary|status|how many|stats/.test(s)){say(`${DB.length} petitions in the queue, ${DB.filter(p=>p.urg=='High'||p.urg=='Critical').length} urgent, ${DB.filter(p=>p.conf<.6).length} waiting for clerk review.`)}
 else say('Try: run full demo, show outcomes, open clerk desk, show hotspots, track CL-2041, or summary.')}
JP.querySelectorAll('[data-c]').forEach(b=>b.onclick=()=>cmd(b.dataset.c));
$('#jgo').onclick=()=>{cmd($('#jt').value);$('#jt').value=''};$('#jt').onkeydown=e=>{if(e.key=='Enter')$('#jgo').click()};
const SR=window.SpeechRecognition||window.webkitSpeechRecognition,jm=$('#jmic');
if(SR){jm.onclick=()=>{const r=new SR();r.lang=L=='ta'?'ta-IN':'en-IN';jm.classList.add('rec');r.onresult=e=>cmd(e.results[0][0].transcript);r.onend=()=>jm.classList.remove('rec');r.onerror=()=>say('I could not hear that. Type a command instead.');r.start()}}else jm.hidden=true;

/* Router, toast */
function route(){const h=location.hash.slice(1);const k=["citizen","clerk","map","outcomes"].includes(h)?h:"citizen";
 ["citizen","clerk","map","outcomes"].forEach(s=>$("#"+s).hidden=s!=k);
 document.querySelectorAll("nav a").forEach(a=>a.removeAttribute("aria-current"));document.querySelector(`nav a[href="#${k}"]`)?.setAttribute("aria-current","page");
 if(k==="map")renderLeaflet((HOTSPOTS&&HOTSPOTS.hotspots)?HOTSPOTS.hotspots:SP_FALLBACK);}
addEventListener("hashchange",route);
let tt;function toast(m){const t=$("#toast");t.textContent=m;t.classList.add("show");clearTimeout(tt);tt=setTimeout(()=>t.classList.remove("show"),2600)}
route();tr();drawArch();renderList();drawMap();$("#tid").value="CL-2041";trk();syncBackend();

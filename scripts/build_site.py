#!/usr/bin/env python3
"""Erzeugt index.html aus data/depot.json (ohne externe Abhängigkeiten).

Aufruf (im Repo-Root):  python3 scripts/build_site.py

Das Datenformat von data/depot.json ist in README.md beschrieben.
Die Seite ist eine einzige statische Datei: die Daten werden als JSON
eingebettet, die Darstellung (Umschalter, Filter, Sortierung, Diagramme)
baut JavaScript im Browser auf. Chart.js kommt von cdn.jsdelivr.net.
"""
import html
import json
import pathlib

ROOT = pathlib.Path(__file__).resolve().parent.parent
DATA = ROOT / "data" / "depot.json"
OUT = ROOT / "index.html"

CSS = r"""
:root{--bg:#f6f7f9;--card:#fff;--fg:#1b1f24;--mut:#6b7280;--line:#e5e7eb;--soft:#f1f3f6;--pos:#0f7b3f;--neg:#b42318;
--acc:#2563eb;--acc2:#d97706;--acc3:#0f766e;--bench:#7c3aed;--warnbg:rgba(217,119,6,.12)}
@media (prefers-color-scheme:dark){:root{--bg:#0f1115;--card:#171a21;--fg:#e6e8eb;--mut:#9aa3af;--line:#2a2f3a;--soft:#1e222b;
--pos:#4ade80;--neg:#f87171;--acc:#60a5fa;--acc2:#fbbf24;--acc3:#2dd4bf;--bench:#a78bfa;--warnbg:rgba(251,191,36,.12)}}
*{box-sizing:border-box}html{scroll-padding-top:70px}
body{margin:0;background:var(--bg);color:var(--fg);font:15px/1.5 system-ui,-apple-system,Segoe UI,Roboto,sans-serif}
header{padding:28px 20px 6px;max-width:1280px;margin:auto}h1{margin:0;font-size:26px}
.sub{color:var(--mut);margin-top:4px}.warn{display:inline-block;margin-top:10px;padding:4px 10px;border-radius:999px;background:var(--warnbg);color:var(--acc2);font-size:13px}
.bar{position:sticky;top:0;z-index:5;background:var(--bg);border-bottom:1px solid var(--line)}
.bar-in{max-width:1280px;margin:auto;padding:10px 20px;display:flex;gap:12px;align-items:center;flex-wrap:wrap}
.seg{display:inline-flex;background:var(--soft);border:1px solid var(--line);border-radius:10px;padding:3px;gap:2px}
.seg button{border:0;background:transparent;color:var(--mut);font:inherit;font-size:14px;padding:6px 14px;border-radius:7px;cursor:pointer;white-space:nowrap}
.seg button[aria-pressed=true]{background:var(--card);color:var(--fg);font-weight:600;box-shadow:0 1px 2px rgba(0,0,0,.12)}
.seg.sm button{font-size:12.5px;padding:4px 10px}
.bar .nav{display:flex;gap:14px;font-size:13px;margin-left:auto}.bar .nav a{color:var(--mut);text-decoration:none}.bar .nav a:hover{color:var(--fg)}
main{max-width:1280px;margin:auto;padding:16px 20px 40px;display:grid;grid-template-columns:minmax(0,1fr);gap:18px}
.card{background:var(--card);border:1px solid var(--line);border-radius:14px;padding:18px 20px;min-width:0}
h2{margin:0 0 14px;font-size:18px}h3{margin:0 0 10px;font-size:15px}
.grid2{display:grid;gap:18px;grid-template-columns:repeat(auto-fit,minmax(min(380px,100%),1fr))}.grid2>*{min-width:0}
.tiles{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:10px}
.tile{border:1px solid var(--line);border-radius:10px;padding:10px 12px}.lbl{color:var(--mut);font-size:12px;text-transform:uppercase;letter-spacing:.04em}
.val{font-size:17px;font-weight:600;font-variant-numeric:tabular-nums}.tile.big .val{font-size:22px}
.pos{color:var(--pos)}.neg{color:var(--neg)}.muted{color:var(--mut)}.small{font-size:12px}.nw{white-space:nowrap}
.news{display:grid;gap:14px;grid-template-columns:minmax(220px,300px) minmax(0,1fr)}
.delta{font-size:26px;font-weight:700;font-variant-numeric:tabular-nums;line-height:1.2}
.alert{border:1px solid var(--acc2);background:var(--warnbg);color:var(--fg);border-radius:10px;padding:8px 12px;font-size:14px}
.list{list-style:none;margin:0;padding:0}.list li{padding:7px 0;border-bottom:1px solid var(--line)}.list li:last-child{border-bottom:0}
.ctrl{display:flex;flex-wrap:wrap;gap:10px;align-items:center;margin-bottom:12px}
.ctrl label{display:inline-flex;gap:6px;align-items:center;font-size:13px;color:var(--mut);cursor:pointer}
input[type=search],select{font:inherit;font-size:14px;color:var(--fg);background:var(--card);border:1px solid var(--line);border-radius:8px;padding:6px 10px}
input[type=search]{min-width:200px;flex:1 1 200px}
.chartbox{position:relative;height:320px}canvas{max-width:100%}
.tw{overflow-x:auto}table{border-collapse:collapse;width:100%;font-variant-numeric:tabular-nums}
th,td{padding:8px 10px;border-bottom:1px solid var(--line);text-align:left;vertical-align:top}
th{font-size:12px;color:var(--mut);text-transform:uppercase;letter-spacing:.04em;white-space:nowrap;font-weight:600}
th button{all:unset;cursor:pointer}th button:hover{color:var(--fg)}th button:focus-visible{outline:2px solid var(--acc);border-radius:3px}
th .arr{display:inline-block;width:1em;text-align:center}
.r{text-align:right;white-space:nowrap}.these{min-width:170px;max-width:460px}
tr.click{cursor:pointer}tr.click:hover td{background:var(--soft)}
.split{display:flex;gap:20px;flex-wrap:wrap;align-items:flex-start}.donut{width:200px;max-width:100%}.grow{flex:1 1 320px;min-width:0}
.tag{font-size:12px;padding:2px 8px;border-radius:999px;background:var(--line);white-space:nowrap}
.t-kauf,.b-blue{background:rgba(37,99,235,.15);color:var(--acc)}.t-verkauf,.b-amber{background:rgba(217,119,6,.15);color:var(--acc2)}
.t-dividende,.b-green{background:rgba(15,123,63,.15);color:var(--pos)}.b-grey{background:var(--line);color:var(--mut)}
.dot{display:inline-block;width:9px;height:9px;border-radius:50%;margin-right:6px;vertical-align:baseline}
.d-green{background:var(--pos)}.d-amber{background:var(--acc2)}.d-red{background:var(--neg)}
.sums{display:flex;flex-wrap:wrap;gap:8px 18px;font-size:13px;color:var(--mut);margin:0 0 10px}.sums b{color:var(--fg);font-variant-numeric:tabular-nums}
.clamp{display:-webkit-box;-webkit-line-clamp:3;-webkit-box-orient:vertical;overflow:hidden}.open .clamp{display:block}
.more{all:unset;cursor:pointer;color:var(--acc);font-size:13px;margin-top:2px}
.journal{list-style:none;margin:0;padding:0}.journal li{padding:10px 0;border-bottom:1px solid var(--line)}.jh{color:var(--mut);font-size:13px}
.wh{display:flex;gap:8px;align-items:baseline;flex-wrap:wrap}.wl{margin-top:4px}.wl .lbl{display:block;font-size:11px}
.hint{font-size:12px;color:var(--mut);margin:8px 0 0}
dialog{border:1px solid var(--line);border-radius:14px;background:var(--card);color:var(--fg);padding:0;width:min(760px,94vw);max-height:90vh}
dialog::backdrop{background:rgba(0,0,0,.45)}
.dlg-h{display:flex;justify-content:space-between;gap:12px;align-items:flex-start;padding:18px 20px 10px;border-bottom:1px solid var(--line);position:sticky;top:0;background:var(--card)}
.dlg-b{padding:14px 20px 20px;display:grid;gap:16px}
.x{all:unset;cursor:pointer;font-size:22px;line-height:1;color:var(--mut);padding:2px 6px}.x:hover{color:var(--fg)}
.kv{display:grid;grid-template-columns:repeat(auto-fit,minmax(150px,1fr));gap:8px}
.hidden{display:none!important}
footer{color:var(--mut);font-size:12px;text-align:center;padding:0 20px 30px}
@media (max-width:860px){
 body{font-size:14px}header{padding:18px 14px 4px}h1{font-size:21px}main{padding:12px 10px 28px;gap:12px}
 .bar-in{padding:8px 10px}.bar .nav{display:none}.seg{width:100%}.seg button{flex:1}
 .card{padding:14px 12px;border-radius:12px}h2{font-size:16px;margin-bottom:10px}
 .tiles{grid-template-columns:1fr 1fr;gap:8px}.tile{padding:8px 10px}.val{font-size:15px}.tile.big .val{font-size:18px}
 .news{grid-template-columns:1fr}.delta{font-size:22px}
 .split{flex-direction:column;gap:12px}.donut{width:190px;margin:0 auto}
 .chartbox{height:240px}
 .tw{overflow:visible}.tw table,.tw tbody,.tw tr,.tw td{display:block;width:100%}.tw thead{display:none}
 .tw tr{display:flex;flex-direction:column;border:1px solid var(--line);border-radius:10px;padding:6px 12px;margin-bottom:10px}
 .tw td{display:flex;justify-content:space-between;align-items:baseline;gap:14px;padding:5px 0;border:0;text-align:right;white-space:normal}
 .tw td::before{content:attr(data-label);color:var(--mut);font-size:11px;text-transform:uppercase;letter-spacing:.04em;text-align:left;flex-shrink:0}
 .tw td.title{display:block;text-align:left;font-size:15px;padding:6px 0 8px;margin-bottom:2px;border-bottom:1px solid var(--line);order:-1}
 .tw td.title::before{content:none}
 .tw td.these{display:block;text-align:left;min-width:0;max-width:none}.tw td.these::before{display:block;margin-bottom:2px}
 .tw td.empty{display:none}.tw td>.cv{min-width:0}.tw td.r>.cv{text-align:right}
 .msort{display:flex!important}
}
.msort{display:none;gap:8px;align-items:center;font-size:13px;color:var(--mut);margin-bottom:10px}
"""

JS = r"""
(function(){
'use strict';
const D=JSON.parse(document.getElementById('depot-data').textContent);
const U=D.uebersicht||{},P=D.positionen||{};
const STAND=D.stand||'';
const DEPOTS=[['aktien','Aktien-Depot','Sektor'],['etf','ETF-Depot','Rolle']];
const NAMES={gesamt:'Gesamt',aktien:'Aktien-Depot',etf:'ETF-Depot'};
const num=v=>{const n=typeof v==='number'?v:parseFloat(v);return Number.isFinite(n)?n:null};
const esc=s=>String(s==null?'':s).replace(/[&<>"']/g,c=>({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const fE=new Intl.NumberFormat('de-AT',{style:'currency',currency:'EUR'});
const fN=new Intl.NumberFormat('de-AT',{maximumFractionDigits:0});
const eur=v=>{v=num(v);return v==null?'–':fE.format(v)};
const pct=(v,s)=>{v=num(v);if(v==null)return'–';const t=(v*100).toFixed(2).replace('.',',')+' %';return s&&v>0?'+'+t:t};
const qty=v=>{v=num(v);return v==null?'–':fN.format(v)};
const cls=v=>{v=num(v);return v==null||Math.abs(v)<1e-9?'':(v>0?'pos':'neg')};
const dt=s=>{const m=/^(\d{4})-(\d{2})-(\d{2})/.exec(s||'');return m?`${m[3]}.${m[2]}.${m[1]}`:esc(s)};
const toDate=s=>{const m=/^(\d{4})-(\d{2})-(\d{2})/.exec(s||'');return m?new Date(+m[1],+m[2]-1,+m[3]):null};
const iso=d=>`${d.getFullYear()}-${String(d.getMonth()+1).padStart(2,'0')}-${String(d.getDate()).padStart(2,'0')}`;
const keyOf=dep=>/^akt/i.test(dep||'')?'aktien':/^etf/i.test(dep||'')?'etf':'beide';
const css=n=>getComputedStyle(document.documentElement).getPropertyValue(n).trim();
const $=s=>document.querySelector(s);
const hasChart=typeof Chart!=='undefined';
const charts={};
function mkChart(id,cfg){if(!hasChart)return null;if(charts[id])charts[id].destroy();const el=document.getElementById(id);if(!el)return null;charts[id]=new Chart(el,cfg);return charts[id]}

// Daten vorbereiten: Originalreihenfolge merken (Sheet ist chronologisch)
const TX=(D.transaktionen||[]).map((t,i)=>Object.assign({},t,{_i:i,_k:keyOf(t.depot)}));
const JR=(D.journal||[]).map((j,i)=>Object.assign({},j,{_i:i,_k:keyOf(j.depot)}));
const WL=(D.watchlist||[]).map((w,i)=>Object.assign({},w,{_i:i,_k:keyOf(w.depot)}));
const VL=(D.verlauf||[]).slice().sort((a,b)=>String(a.datum).localeCompare(String(b.datum))).map(r=>Object.assign({},r,{
  aktien:num(r.aktien),etf:num(r.etf),gesamt:num(r.gesamt)!=null?num(r.gesamt):((num(r.aktien)||0)+(num(r.etf)||0)),benchmark:num(r.benchmark)}));
const newestFirst=(a,b)=>String(b.datum||'').localeCompare(String(a.datum||''))||b._i-a._i;
const POS={};for(const[k]of DEPOTS)POS[k]=(P[k]||[]).map((p,i)=>Object.assign({},p,{_i:i,_k:k}));

const S={view:'gesamt',range:'all',unit:'pct',txAll:false,bench:true,txType:'',txQ:'',sort:{aktien:{k:'marktwert',d:-1},etf:{k:'marktwert',d:-1}}};
const inView=k=>S.view==='gesamt'||k===S.view||k==='beide';

// ---------- Kennzahlen ----------
function tiles(k,big){k=k||{};const t=[
 ['Depotwert',eur(k.depotwert),''],['Performance',`${eur(k.perf_eur)} · ${pct(k.perf_pct,true)}`,cls(k.perf_eur)],
 ['Cash',eur(k.cash),''],['Investiert',pct(k.invest_quote),''],['Gebühren',eur(k.gebuehren),''],['KESt',eur(k.kest),''],
 ['Realisiert',eur(k.realisiert),cls(k.realisiert)],['Orders / Positionen',`${qty(k.orders)} / ${qty(k.positionen)}`,'']];
 return `<div class="tiles">${t.map(([l,v,c],i)=>`<div class="tile${big&&i<2?' big':''}"><div class="lbl">${esc(l)}</div><div class="val ${c}">${esc(v)}</div></div>`).join('')}</div>`}
function renderKpis(){
 const el=$('#kpis');
 if(S.view==='gesamt'){el.innerHTML=`<section class="card"><h2>Gesamt (beide Depots)</h2>${tiles(U.gesamt,true)}</section>
  <div class="grid2">${DEPOTS.map(([k,t])=>`<section class="card"><h2>${t}</h2>${tiles(U[k])}</section>`).join('')}</div>`}
 else el.innerHTML=`<section class="card"><h2>${NAMES[S.view]}</h2>${tiles(U[S.view],true)}</section>`;
}

// ---------- Neu seit dem letzten Lauf ----------
function weekdaysBetween(a,b){let n=0;const d=new Date(a);d.setDate(d.getDate()+1);while(d<b){const w=d.getDay();if(w>0&&w<6)n++;d.setDate(d.getDate()+1)}return n}
function renderNews(){
 const k=S.view,last=VL[VL.length-1],prev=VL[VL.length-2];
 let delta='',sub='';
 if(last&&last[k]!=null){
  const base=prev&&prev[k]!=null?prev[k]:num((U[k]||{}).startkapital);
  if(base){const d=last[k]-base;delta=`<div class="delta ${cls(d)}">${d>0?'+':''}${eur(d)}</div><div class="${cls(d)}">${pct(d/base,true)}</div>`;
   sub=prev?`seit dem letzten Lauf (${dt(prev.datum)})`:'seit Start (Gebühren der ersten Käufe)'}
 }
 const today=new Date(),sd=toDate(STAND);let stale='';
 if(sd){const t0=new Date(today.getFullYear(),today.getMonth(),today.getDate());
  const missed=weekdaysBetween(sd,t0)+((t0>sd&&t0.getDay()>0&&t0.getDay()<6&&today.getHours()>=22)?1:0);
  if(missed>=1)stale=`<div class="alert">Datenstand ${dt(STAND)} – seitdem ${missed===1?'ist ein Lauf':`sind ${missed} Läufe`} ausgeblieben (oder es war ein Börsenfeiertag).</div>`}
 const tx=TX.filter(t=>t.datum===STAND&&/kauf|verkauf|dividende/i.test(t.typ||'')&&inView(t._k)).sort((a,b)=>a._i-b._i);
 const jr=JR.filter(j=>j.datum===STAND&&inView(j._k)).sort((a,b)=>a._i-b._i);
 const txl=tx.length?`<ul class="list">${tx.map(t=>`<li><span class="tag t-${esc(String(t.typ).toLowerCase())}">${esc(t.typ)}</span> ${qty(t.stueck)} × <strong>${esc(t.name)}</strong> zu ${eur(t.kurs)} <span class="muted small">· ${esc(t.depot)} · ${eur(t.kurswert)}</span></li>`).join('')}</ul>`:'<p class="muted">Keine Orders an diesem Tag.</p>';
 const jl=jr.length?`<ul class="journal">${jr.map(j=>clampItem(`<div class="jh">${esc(j.depot)} · <strong>${esc(j.entscheidung)}</strong></div>`,j.text)).join('')}</ul>`:'';
 $('#news').innerHTML=`<h2>Neu am ${dt(STAND)}</h2>${stale}<div class="news" style="${stale?'margin-top:12px':''}">
  <div><div class="lbl">${esc(NAMES[k])}</div>${delta||'<p class="muted">Noch kein Verlauf.</p>'}<div class="muted small">${sub}</div></div>
  <div><h3>Orders</h3>${txl}${jl?`<h3 style="margin-top:14px">Entscheidung des Agenten</h3>${jl}`:''}</div></div>`;
}
function clampItem(head,text){const long=String(text||'').length>260;
 return `<li>${head}<div class="clamp">${esc(text)}</div>${long?'<button class="more" type="button">mehr anzeigen</button>':''}</li>`}

// ---------- Verlauf ----------
function renderVerlauf(){
 const sd=toDate(STAND)||new Date();let from=null;
 if(S.range==='1w'){from=new Date(sd);from.setDate(from.getDate()-7)}
 else if(S.range==='1m'){from=new Date(sd);from.setMonth(from.getMonth()-1)}
 else if(S.range==='3m'){from=new Date(sd);from.setMonth(from.getMonth()-3)}
 else if(S.range==='ytd'){from=new Date(sd.getFullYear(),0,1)}
 let rows=from?VL.filter(r=>r.datum>=iso(from)):VL.slice();
 if(!rows.length&&VL.length)rows=[VL[VL.length-1]];
 const keys=S.view!=='gesamt'?[S.view]:(S.unit==='pct'?['aktien','etf','gesamt']:['gesamt']);
 const col={aktien:css('--acc'),etf:css('--acc2'),gesamt:css('--acc3'),bench:css('--bench')};
 const lab={aktien:'Aktien-Depot',etf:'ETF-Depot',gesamt:'Gesamt'};
 const all=S.range==='all',pctMode=S.unit==='pct';
 const start=k=>k==='gesamt'?(num((U.aktien||{}).startkapital)||0)+(num((U.etf||{}).startkapital)||0):num((U[k]||{}).startkapital);
 const base=k=>{const s=all?start(k):null;if(s)return s;const r=rows.find(r=>r[k]!=null);return r?r[k]:null};
 const ds=keys.map(k=>{const b=base(k);return{label:lab[k],key:k,borderColor:col[k],backgroundColor:col[k],tension:.2,spanGaps:true,
  borderWidth:k==='gesamt'&&keys.length>1?3:2,data:rows.map(r=>r[k]==null||!b?null:(pctMode?r[k]/b-1:r[k]))}});
 const b0row=rows.find(r=>r.benchmark!=null);
 const benchOk=!!b0row;
 $('#benchwrap').classList.toggle('hidden',!benchOk);
 $('#benchnote').textContent=benchOk?'Vergleich: derselbe Betrag zu Beginn des Zeitraums in den iShares Core MSCI World (EUNL) angelegt, ohne Gebühren.':'Der Vergleich mit dem MSCI World erscheint, sobald der Agent den Vergleichskurs aufzeichnet.';
 if(benchOk&&S.bench){const ref=keys.includes('gesamt')?'gesamt':keys[0];const b=base(ref);
  ds.push({label:'MSCI World (Vergleich)',key:'bench',borderColor:col.bench,backgroundColor:col.bench,borderDash:[6,4],tension:.2,spanGaps:true,borderWidth:2,
   data:rows.map(r=>r.benchmark==null||!b?null:(pctMode?r.benchmark/b0row.benchmark-1:b*r.benchmark/b0row.benchmark))})}
 const pr=rows.length>40?0:3;ds.forEach(d=>d.pointRadius=pr);
 const fmt=v=>pctMode?pct(v,true):eur(v);
 mkChart('verlauf',{type:'line',data:{labels:rows.map(r=>dt(r.datum)),datasets:ds},
  options:{maintainAspectRatio:false,animation:{duration:250},interaction:{mode:'index',intersect:false},
   plugins:{legend:{labels:{usePointStyle:true,boxHeight:6}},tooltip:{callbacks:{label:c=>`${c.dataset.label}: ${fmt(c.parsed.y)}`}}},
   scales:{y:Object.assign({ticks:{callback:v=>pctMode?pct(v):fE.format(v).replace(/,00\s?€/,' €')}},pctMode?{suggestedMin:-0.01,suggestedMax:0.01}:{})}}});
 $('#benchnote').textContent+=rows.length<2?' Der Verlauf füllt sich mit jedem Lauf des Agenten.':'';
}

// ---------- Positionen ----------
const COLS={aktien:[['name','Name',''],['stueck','Stück','r'],['kaufkurs','Ø Kaufkurs','r'],['kurs','Kurs','r'],['marktwert','Marktwert','r'],
  ['gv_eur','G/V €','r'],['gv_pct','G/V %','r'],['gewicht','Gewicht','r'],['review','Review-Abstand','r'],['kategorie','Sektor','']],
 etf:[['name','Name',''],['stueck','Stück','r'],['kaufkurs','Ø Kaufkurs','r'],['kurs','Kurs','r'],['marktwert','Marktwert','r'],
  ['gv_eur','G/V €','r'],['gv_pct','G/V %','r'],['gewicht','Gewicht','r'],['kategorie','Rolle',''],['region','Index','']]};
function review(p){const k=num(p.kaufkurs),c=num(p.kurs);if(p._k!=='aktien'||!k||c==null)return null;const lim=k*.75;return{lim,dist:c/lim-1}}
function amp(d){return d==null?'':d>=.2?'d-green':d>=.1?'d-amber':'d-red'}
const NUMK=new Set(['stueck','kaufkurs','kurs','marktwert','gv_eur','gv_pct','gewicht']);
function sortVal(p,k){if(k==='review'){const r=review(p);return r?r.dist:null}return NUMK.has(k)?num(p[k]):String(p[k]||'').toLowerCase()}
function cell(label,content,klass){return `<td class="${klass||''}${content===''?' empty':''}" data-label="${esc(label)}"><div class="cv">${content}</div></td>`}
function posCell(p,k){
 switch(k){
  case'name':return cell('Name',`<strong>${esc(p.name)}</strong><div class="muted small">${esc(p.isin)} · ${esc(p.handelsplatz)}</div>`,'title');
  case'stueck':return cell('Stück',qty(p.stueck),'r');
  case'kaufkurs':return cell('Ø Kaufkurs',eur(p.kaufkurs),'r');
  case'kurs':return cell('Kurs',`${eur(p.kurs)}<div class="muted small">${dt(p.kursdatum)}</div>`,'r');
  case'marktwert':return cell('Marktwert',`<strong>${eur(p.marktwert)}</strong>`,'r');
  case'gv_eur':return cell('G/V €',eur(p.gv_eur),'r '+cls(p.gv_eur));
  case'gv_pct':return cell('G/V %',pct(p.gv_pct,true),'r '+cls(p.gv_pct));
  case'gewicht':return cell('Gewicht',pct(p.gewicht),'r');
  case'review':{const r=review(p);return cell('Review-Abstand',r?`<span class="dot ${amp(r.dist)}"></span>${pct(r.dist,true)}<div class="muted small">Grenze ${eur(r.lim)}</div>`:'–','r')}
  case'kategorie':return cell(p._k==='aktien'?'Sektor':'Rolle',esc(p.kategorie));
  case'region':return cell('Index',esc(p.region));
 }}
function renderPositions(){
 const out=[];
 for(const[k,title]of DEPOTS){if(!inView(k))continue;const rows=POS[k],cols=COLS[k],so=S.sort[k];
  let body;
  if(!rows.length)body='<p class="muted">Noch keine Positionen – Kapital liegt als Cash bereit.</p>';
  else{const sorted=rows.slice().sort((a,b)=>{const x=sortVal(a,so.k),y=sortVal(b,so.k);if(x==null&&y==null)return 0;if(x==null)return 1;if(y==null)return-1;return(x<y?-1:x>y?1:0)*so.d});
   const head=cols.map(([c,l,kl])=>`<th class="${kl}" aria-sort="${so.k===c?(so.d>0?'ascending':'descending'):'none'}"><button type="button" data-sort="${k}:${c}">${esc(l)}<span class="arr">${so.k===c?(so.d>0?'▲':'▼'):''}</span></button></th>`).join('');
   const msort=`<div class="msort">Sortieren: <select data-msort="${k}">${cols.map(([c,l])=>`<option value="${c}" ${so.k===c?'selected':''}>${esc(l)}</option>`).join('')}</select>
    <button type="button" class="more" data-mdir="${k}">${so.d>0?'aufsteigend ▲':'absteigend ▼'}</button></div>`;
   body=`${msort}<div class="tw"><table><thead><tr>${head}</tr></thead><tbody>${sorted.map(p=>`<tr class="click" tabindex="0" data-pos="${k}:${p._i}">${cols.map(([c])=>posCell(p,c)).join('')}</tr>`).join('')}</tbody></table></div>
    <p class="hint">Zeile antippen für These, Haltedauer und alle Buchungen zur Position.</p>`}
  out.push(`<section class="card" id="pos-${k}"><h2>${title}: Positionen</h2><div class="split"><div class="donut"><canvas id="donut-${k}"></canvas></div><div class="grow">${body}</div></div></section>`)}
 $('#positions').innerHTML=out.join('');
 const pal=['#2563eb','#d97706','#0f766e','#9333ea','#dc2626','#0891b2','#65a30d','#db2777','#4f46e5','#ca8a04','#059669','#7c3aed','#ea580c','#0284c7','#16a34a','#be123c','#6d28d9','#b45309','#0e7490','#4d7c0f'];
 for(const[k]of DEPOTS){if(!inView(k)){if(charts['donut-'+k]){charts['donut-'+k].destroy();delete charts['donut-'+k]}continue}
  const rows=POS[k].slice().sort((a,b)=>(num(b.marktwert)||0)-(num(a.marktwert)||0));
  const labels=rows.map(p=>p.name).concat(['Cash']),vals=rows.map(p=>Math.round((num(p.marktwert)||0)*100)/100).concat([Math.round((num((U[k]||{}).cash)||0)*100)/100]);
  mkChart('donut-'+k,{type:'doughnut',data:{labels,datasets:[{data:vals,backgroundColor:labels.map((l,i)=>l==='Cash'?css('--line'):pal[i%pal.length]),borderWidth:0}]},
   options:{cutout:'62%',plugins:{legend:{display:false},tooltip:{callbacks:{label:c=>{const s=c.dataset.data.reduce((a,b)=>a+b,0);return `${c.label}: ${eur(c.parsed)} (${pct(s?c.parsed/s:0)})`}}}},
    onClick:(e,els)=>{if(els.length&&els[0].index<rows.length)openDetail(k,rows[els[0].index]._i)},
    onHover:(e,els)=>{e.native.target.style.cursor=els.length&&els[0].index<rows.length?'pointer':'default'}}})}
}

// ---------- Detail einer Position ----------
function shortName(n){const stop=/^(ishares|core|ucits|etf|\(acc\)|\(dist\)|inc\.?|corp\.?|ag|se|plc|n\.?v\.?|co\.?|&|class|a|b|c|the|bank)$/i;
 const t=String(n||'').split(/\s+/).filter(w=>!stop.test(w));return t.slice(0,2).join(' ')}
function openDetail(k,i){const p=POS[k].find(x=>x._i===i);if(!p)return;
 const kd=toDate(p.kaufdatum),sd=toDate(STAND);const held=kd&&sd?Math.round((sd-kd)/864e5):null;
 const r=review(p);const sn=shortName(p.name).toLowerCase();
 const tx=TX.filter(t=>t.isin&&t.isin===p.isin).sort(newestFirst);
 const jr=sn?JR.filter(j=>String(j.text||'').toLowerCase().includes(sn)).sort(newestFirst):[];
 const kv=[['Stück',qty(p.stueck)],['Ø Kaufkurs',eur(p.kaufkurs)],['Kurs',`${eur(p.kurs)} <span class="muted small">${dt(p.kursdatum)}</span>`],
  ['Marktwert',eur(p.marktwert)],['G/V',`<span class="${cls(p.gv_eur)}">${eur(p.gv_eur)} · ${pct(p.gv_pct,true)}</span>`],['Gewicht',pct(p.gewicht)],
  ['Kaufdatum',dt(p.kaufdatum)],['Haltedauer',held==null?'–':`${held} Tage ${held>=30?'<span class="muted small">(Mindesthaltedauer erreicht)</span>':`<span class="muted small">(noch ${30-held} bis 30)</span>`}`]];
 if(r)kv.push(['Review-Kurs (−25 %)',`<span class="dot ${amp(r.dist)}"></span>${eur(r.lim)} <span class="muted small">Abstand ${pct(r.dist,true)}</span>`]);
 $('#dlg-title').innerHTML=`<h2 style="margin:0">${esc(p.name)}</h2><div class="muted small">${esc(p.isin)} · ${esc(p.ticker)} · ${esc(p.handelsplatz)} · ${esc(p.kategorie)} · ${esc(p.region)}</div>`;
 $('#dlg-body').innerHTML=`<div class="kv">${kv.map(([l,v])=>`<div class="tile"><div class="lbl">${esc(l)}</div><div>${v}</div></div>`).join('')}</div>
  <div><h3>These</h3><div>${esc(p.these)||'<span class="muted">–</span>'}</div></div>
  <div><h3>Buchungen</h3>${tx.length?`<ul class="list">${tx.map(t=>`<li><span class="nw">${dt(t.datum)}</span> · <span class="tag t-${esc(String(t.typ).toLowerCase())}">${esc(t.typ)}</span> ${qty(t.stueck)} × ${eur(t.kurs)} = ${eur(t.kurswert)}<div class="muted small">${esc(t.begruendung)}</div></li>`).join('')}</ul>`:'<p class="muted">Keine.</p>'}</div>
  <div><h3>Im Journal erwähnt</h3>${jr.length?`<ul class="journal">${jr.map(j=>clampItem(`<div class="jh">${dt(j.datum)} · ${esc(j.depot)} · <strong>${esc(j.entscheidung)}</strong></div>`,j.text)).join('')}</ul>`:'<p class="muted">Keine Einträge.</p>'}</div>`;
 const d=$('#detail');if(typeof d.showModal==='function')d.showModal();else d.setAttribute('open','');
}

// ---------- Transaktionen ----------
function renderTx(){
 const q=S.txQ.trim().toLowerCase();
 const rows=TX.filter(t=>inView(t._k)&&(!S.txType||t.typ===S.txType)&&(!q||[t.name,t.isin,t.begruendung,t.handelsplatz].join(' ').toLowerCase().includes(q))).sort(newestFirst);
 const sum=f=>rows.reduce((a,t)=>a+(f(t)||0),0);
 const fees=sum(t=>(num(t.ordergebuehr)||0)+(num(t.fremdspesen)||0)),kest=sum(t=>num(t.kest)),div=sum(t=>t.typ==='Dividende'?num(t.kurswert):0);
 $('#tx-sums').innerHTML=`<span>Buchungen <b>${rows.length}</b></span><span>Gebühren <b>${eur(fees)}</b></span><span>KESt <b>${eur(kest)}</b></span><span>Dividenden brutto <b>${eur(div)}</b></span>`;
 if(!rows.length){$('#tx-table').innerHTML='<p class="muted">Keine passenden Buchungen.</p>';return}
 const shown=S.txAll?rows:rows.slice(0,10);
 const head=['Datum','Depot','Typ','Name','Stück','Kurs','Kurswert','Gebühren','KESt','Cash-Wirkung','Begründung'];
 const rc=new Set(['Stück','Kurs','Kurswert','Gebühren','KESt','Cash-Wirkung']);
 $('#tx-table').innerHTML=`<div class="tw"><table><thead><tr>${head.map(h=>`<th class="${rc.has(h)?'r':''}">${h}</th>`).join('')}</tr></thead><tbody>${shown.map(t=>{
  const fee=(num(t.ordergebuehr)||0)+(num(t.fremdspesen)||0),long=String(t.begruendung||'').length>160;
  return `<tr>${cell('Datum',dt(t.datum),'nw')}${cell('Depot',esc(t.depot))}${cell('Typ',`<span class="tag t-${esc(String(t.typ).toLowerCase())}">${esc(t.typ)}</span>`)}
   ${cell('Name',`${esc(t.name)}<div class="muted small">${esc(t.isin)} ${esc(t.handelsplatz)}</div>`,'title')}
   ${cell('Stück',t.stueck?qty(t.stueck):'','r')}${cell('Kurs',t.kurs?eur(t.kurs):'','r')}${cell('Kurswert',eur(t.kurswert),'r')}
   ${cell('Gebühren',fee?eur(fee):'','r')}${cell('KESt',num(t.kest)?eur(t.kest):'','r '+cls(-num(t.kest)))}${cell('Cash-Wirkung',eur(t.cash),'r '+cls(t.cash))}
   ${cell('Begründung',t.begruendung?`<div class="clamp">${esc(t.begruendung)}</div>${long?'<button class="more" type="button">mehr anzeigen</button>':''}`:'','these')}</tr>`}).join('')}</tbody></table></div>
  ${rows.length>10?`<button type="button" class="more" data-txall="1">${S.txAll?'Nur die letzten 10 zeigen':`Alle ${rows.length} Buchungen zeigen`}</button>`:''}`;
}

// ---------- Journal und Watchlist ----------
function renderJournal(){
 const rows=JR.filter(j=>inView(j._k)).sort(newestFirst).slice(0,30);
 $('#journal').innerHTML=rows.length?`<ul class="journal">${rows.map(j=>clampItem(`<div class="jh"><span class="nw">${dt(j.datum)}</span> · ${esc(j.depot)} · <strong>${esc(j.entscheidung)}</strong></div>`,j.text)).join('')}</ul>`:'<p class="muted">Noch keine Einträge.</p>';
}
function badge(s){s=String(s||'');const c=/gekauft|im depot/i.test(s)?'b-green':/verworfen|gestrichen|entfernt/i.test(s)?'b-grey':/beobacht/i.test(s)?'b-amber':/kandidat/i.test(s)?'b-blue':'b-grey';
 return s?`<span class="tag ${c}">${esc(s)}</span>`:''}
function renderWatch(){
 const rows=WL.filter(w=>inView(w._k)).sort(newestFirst);
 if(!rows.length){$('#watchlist').innerHTML='<p class="muted">Watchlist ist leer.</p>';return}
 $('#watchlist').innerHTML=`<ul class="journal">${rows.map(w=>`<li><div class="wh"><strong>${esc(w.name)}</strong> ${badge(w.status)}</div>
  <div class="muted small">${esc(w.isin)} · ${esc(w.depot)} · seit ${dt(w.datum)}</div>
  <div class="wl"><span class="lbl">These</span>${esc(w.these)}</div><div class="wl"><span class="lbl">Einstieg</span>${esc(w.einstieg)}</div></li>`).join('')}</ul>`;
}

// ---------- Steuerung ----------
function setPressed(sel,attr,val){document.querySelectorAll(sel).forEach(b=>b.setAttribute('aria-pressed',String(b.dataset[attr]===val)))}
function renderAll(){
 setPressed('[data-view]','view',S.view);setPressed('[data-range]','range',S.range);setPressed('[data-unit]','unit',S.unit);
 document.title=`Börsen-Depot Simulation – ${NAMES[S.view]} – Stand ${dt(STAND)}`;
 renderNews();renderKpis();renderVerlauf();renderPositions();renderTx();renderJournal();renderWatch();
}
function fromHash(){const h=(location.hash||'').replace('#','');S.view=['aktien','etf'].includes(h)?h:'gesamt'}
document.addEventListener('click',e=>{
 const b=e.target.closest('button');
 if(b){
  if(b.dataset.view){const v=b.dataset.view;history.replaceState(null,'',v==='gesamt'?location.pathname+location.search:'#'+v);S.view=v;renderAll();return}
  if(b.dataset.range){S.range=b.dataset.range;setPressed('[data-range]','range',S.range);renderVerlauf();return}
  if(b.dataset.unit){S.unit=b.dataset.unit;setPressed('[data-unit]','unit',S.unit);renderVerlauf();return}
  if(b.dataset.sort){const[k,c]=b.dataset.sort.split(':');const so=S.sort[k];so.d=so.k===c?-so.d:(COLS[k].find(x=>x[0]===c)[2]==='r'?-1:1);so.k=c;renderPositions();return}
  if(b.dataset.txall){S.txAll=!S.txAll;renderTx();return}
  if(b.dataset.mdir){const so=S.sort[b.dataset.mdir];so.d=-so.d;renderPositions();return}
  if(b.classList.contains('more')){const li=b.parentElement;li.classList.toggle('open');b.textContent=li.classList.contains('open')?'weniger':'mehr anzeigen';return}
  if(b.classList.contains('x')){$('#detail').close?$('#detail').close():$('#detail').removeAttribute('open');return}
 }
 const tr=e.target.closest('tr[data-pos]');if(tr){const[k,i]=tr.dataset.pos.split(':');openDetail(k,+i)}
});
document.addEventListener('keydown',e=>{if((e.key==='Enter'||e.key===' ')&&e.target.matches&&e.target.matches('tr[data-pos]')){e.preventDefault();const[k,i]=e.target.dataset.pos.split(':');openDetail(k,+i)}});
document.addEventListener('change',e=>{
 if(e.target.id==='bench'){S.bench=e.target.checked;renderVerlauf()}
 else if(e.target.id==='tx-type'){S.txType=e.target.value;renderTx()}
 else if(e.target.dataset.msort){const so=S.sort[e.target.dataset.msort];so.k=e.target.value;renderPositions()}
});
$('#tx-q').addEventListener('input',e=>{S.txQ=e.target.value;renderTx()});
$('#detail').addEventListener('click',e=>{if(e.target.id==='detail')e.target.close()});
window.addEventListener('hashchange',()=>{fromHash();renderAll()});
if(hasChart){Chart.defaults.color=css('--mut');Chart.defaults.borderColor=css('--line');Chart.defaults.font.family=getComputedStyle(document.body).fontFamily}
else document.querySelectorAll('.chartbox,.donut').forEach(el=>el.innerHTML='<p class="muted small">Diagramme konnten nicht geladen werden.</p>');
const types=[...new Set(TX.map(t=>t.typ).filter(Boolean))];
$('#tx-type').innerHTML='<option value="">Alle Typen</option>'+types.map(t=>`<option>${esc(t)}</option>`).join('');
fromHash();renderAll();
})();
"""

PAGE = """<!DOCTYPE html>
<html lang="de"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<meta name="color-scheme" content="light dark">
<title>Börsen-Depot Simulation – Stand __STAND__</title>
<style>__CSS__</style></head><body>
<header><h1>Börsen-Depot Simulation</h1>
<div class="sub">2 Depots à 100.000 € Startkapital · Gebühren und KESt nach flatex Österreich · Stand: <strong>__STAND__</strong></div>
<div class="warn">Simulation – keine echten Orders, keine Anlageberatung</div></header>
<div class="bar"><div class="bar-in">
<div class="seg" role="group" aria-label="Depot wählen"><button type="button" data-view="gesamt">Gesamt</button><button type="button" data-view="aktien">Aktien</button><button type="button" data-view="etf">ETF</button></div>
<nav class="nav"><a href="#verlauf-card">Verlauf</a><a href="#positions">Positionen</a><a href="#tx-card">Transaktionen</a><a href="#journal-card">Journal</a><a href="#watch-card">Watchlist</a></nav>
</div></div>
<main>
<noscript><section class="card">Für diese Seite wird JavaScript benötigt. Die Rohdaten liegen in data/depot.json im Repository.</section></noscript>
<section class="card" id="news"></section>
<div id="kpis" style="display:grid;gap:18px"></div>
<section class="card" id="verlauf-card"><h2>Wertverlauf</h2>
<div class="ctrl">
<div class="seg sm" role="group" aria-label="Zeitraum"><button type="button" data-range="1w">1W</button><button type="button" data-range="1m">1M</button><button type="button" data-range="3m">3M</button><button type="button" data-range="ytd">YTD</button><button type="button" data-range="all">Alles</button></div>
<div class="seg sm" role="group" aria-label="Einheit"><button type="button" data-unit="eur">€</button><button type="button" data-unit="pct">%</button></div>
<label id="benchwrap"><input type="checkbox" id="bench" checked> Vergleich MSCI World</label>
</div>
<div class="chartbox"><canvas id="verlauf"></canvas></div>
<p class="hint" id="benchnote"></p></section>
<div id="positions" style="display:grid;gap:18px"></div>
<section class="card" id="tx-card"><h2>Transaktionen</h2>
<div class="ctrl"><select id="tx-type" aria-label="Typ filtern"></select><input type="search" id="tx-q" placeholder="Suche nach Name, ISIN oder Begründung" aria-label="Transaktionen durchsuchen"></div>
<div class="sums" id="tx-sums"></div><div id="tx-table"></div></section>
<div class="grid2"><section class="card" id="journal-card"><h2>Journal</h2><div id="journal"></div></section>
<section class="card" id="watch-card"><h2>Watchlist</h2><div id="watchlist"></div></section></div>
</main>
<dialog id="detail" aria-labelledby="dlg-title"><div class="dlg-h"><div id="dlg-title"></div><button type="button" class="x" aria-label="Schließen">×</button></div><div class="dlg-b" id="dlg-body"></div></dialog>
<footer>Automatisch erzeugt vom Börsen-Depot-Agent · Kurse aus öffentlichen Quellen zum Zeitpunkt des Laufs</footer>
<script type="application/json" id="depot-data">__DATA__</script>
<script src="https://cdn.jsdelivr.net/npm/chart.js@4.4.1/dist/chart.umd.min.js"></script>
<script>__JS__</script>
</body></html>
"""


def main():
    d = json.loads(DATA.read_text(encoding="utf-8"))
    # "<" als \\u003c, damit eingebettete Texte das <script>-Element nie beenden können
    blob = (json.dumps(d, ensure_ascii=False)
            .replace("<", "\\u003c").replace("\u2028", "\\u2028").replace("\u2029", "\\u2029"))
    stand = str(d.get("stand", ""))
    parts = stand.split("-")
    stand_de = f"{parts[2]}.{parts[1]}.{parts[0]}" if len(parts) == 3 else stand
    page = (PAGE.replace("__CSS__", CSS).replace("__JS__", JS)
            .replace("__STAND__", html.escape(stand_de)).replace("__DATA__", blob))
    OUT.write_text(page, encoding="utf-8")
    print(f"index.html geschrieben ({len(page):,} Bytes)")


if __name__ == "__main__":
    main()

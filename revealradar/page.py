"""The dashboard page, written for someone who has never followed Pokémon cards.

The name is PokeWatch; the favicon is an original mark (an eye in a rounded red square).
All pictures are drawn here (inline SVG): icons, and a small abstract pattern per card made
from its name. No official card art or characters are used; each card links to its sources."""

TEMPLATE = r"""<!DOCTYPE html>
<html lang="en"><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1">
<title>PokeWatch · What's confirmed about the next Pokémon card set</title>
<link rel="icon" type="image/svg+xml" href="__FAVICON__">
<style>
:root{--bg:#f7f5f0;--panel:#fff;--panel2:#f2efe8;--line:#e6e1d6;--ink:#1d1b18;--ink2:#4f4a42;--muted:#857e72;
--confirmed:#1f9d55;--japan:#2f6fde;--reported:#6b7385;--rumor:#d98a00;--accent:#e2483d;--hero1:#fff4e3;--hero2:#ffe9e4}
[data-theme=dark]{--bg:#121316;--panel:#1b1d22;--panel2:#23262d;--line:#30343d;--ink:#f1efe9;--ink2:#c3bfb6;--muted:#8d887e;
--confirmed:#3cc777;--japan:#6b9dff;--reported:#9aa2b3;--rumor:#f5b13d;--accent:#ff6a5e;--hero1:#2a2219;--hero2:#2b1d1f}
*{box-sizing:border-box}body{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,BlinkMacSystemFont,"Inter","Segoe UI",sans-serif}
a{color:inherit}h1,h2,h3{margin:0;letter-spacing:-.015em}
.wrap{max-width:1180px;margin:0 auto;padding:0 24px}
header{display:flex;align-items:center;gap:12px;padding:16px 0}
header .brand{font-weight:750;font-size:17px}header .tag{font-size:12px;border:1px solid var(--line);border-radius:999px;padding:3px 10px;color:var(--ink2)}
header .tag.sample{border-color:var(--rumor);color:var(--rumor)}header .sp{margin-left:auto;display:flex;gap:8px;align-items:center;color:var(--muted);font-size:13px}
button{font:inherit;cursor:pointer;background:var(--panel);color:var(--ink2);border:1px solid var(--line);border-radius:999px;padding:6px 13px;font-size:13px}
button.on{background:var(--ink);color:var(--bg);border-color:var(--ink)}
.hero{display:grid;grid-template-columns:1.5fr 1fr;gap:22px;background:linear-gradient(120deg,var(--hero1),var(--hero2));border:1px solid var(--line);border-radius:22px;padding:32px;margin:6px 0 26px;position:relative;overflow:hidden}
.hero .kicker{text-transform:uppercase;letter-spacing:.08em;font-size:12px;font-weight:650;color:var(--accent)}
.hero h1{font-size:40px;line-height:1.1;margin:6px 0 12px}.hero p{color:var(--ink2);margin:0 0 10px;max-width:640px}
.hero .facts{display:flex;gap:8px;flex-wrap:wrap;margin-top:14px}.pill{background:var(--panel);border:1px solid var(--line);border-radius:999px;padding:4px 11px;font-size:13px;color:var(--ink2)}
.count{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:22px;display:flex;flex-direction:column;align-items:center;justify-content:center;text-align:center;gap:4px;z-index:1}
.count .n{font-size:64px;font-weight:780;letter-spacing:-.04em;line-height:1}.count .l{color:var(--ink2)}.count .w{margin-top:8px;font-size:13px;color:var(--rumor);display:flex;gap:6px;align-items:center}
.deco{position:absolute;right:-60px;top:-60px;width:260px;height:260px;opacity:.5;pointer-events:none}
section{margin:0 0 30px}.sh{display:flex;align-items:baseline;gap:12px;margin-bottom:12px}.sh h2{font-size:22px}.sh p{margin:0;color:var(--muted);font-size:14px}
.ladder{display:grid;grid-template-columns:repeat(4,1fr);gap:14px}
.step{background:var(--panel);border:1px solid var(--line);border-radius:16px;padding:16px;cursor:pointer;transition:transform .12s,border-color .12s;text-align:left;color:var(--ink);font-size:15px;border-radius:16px}
.step:hover{transform:translateY(-2px)}.step.on{border-color:var(--c);box-shadow:0 0 0 2px color-mix(in srgb,var(--c) 30%,transparent)}
.step .top{display:flex;align-items:center;gap:10px}.step .ic{width:42px;height:42px;border-radius:12px;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 14%,transparent);color:var(--c)}
.step .num{margin-left:auto;font-size:28px;font-weight:750}.step h3{font-size:16px;margin-top:10px}.step p{margin:3px 0 0;color:var(--ink2);font-size:13.5px}
.meter{display:flex;height:10px;border-radius:6px;overflow:hidden;margin-top:14px;background:var(--panel2);gap:2px}.meter span{display:block}
.timeline{background:var(--panel);border:1px solid var(--line);border-radius:18px;padding:26px 28px 20px}
.track{margin:0}.tl{display:grid;gap:0}.ms{text-align:center;padding:0 8px}.ms .d{font-size:13px;color:var(--muted);font-weight:600}
.ms .rail{position:relative;height:40px}.ms .rail:before{content:"";position:absolute;left:0;right:0;top:18px;height:4px;background:var(--panel2)}
.ms:first-child .rail:before{left:50%}.ms:last-child .rail:before{right:50%}.ms.today .rail:before{background:linear-gradient(90deg,transparent 50%,var(--panel2) 50%)}
.ms .dot{position:absolute;left:50%;top:10px;width:20px;height:20px;margin-left:-10px;border-radius:50%;background:var(--panel);border:5px solid var(--c)}
.ms.today .dot{background:var(--c)}.ms .gap{position:absolute;left:0;top:-2px;transform:translateX(-50%);font-size:11.5px;color:var(--muted);background:var(--panel);padding:0 6px;white-space:nowrap}
.ms b{display:block;font-size:15px}.ms .s{font-size:12.5px;color:var(--muted);display:flex;gap:4px;justify-content:center;align-items:flex-start}.ms .s svg{flex:none;margin-top:1px}
.track-old{position:relative;height:120px;margin:0 10px}.track .line{position:absolute;left:0;right:0;top:46px;height:4px;border-radius:2px;background:var(--panel2)}
.track .done{position:absolute;left:0;top:46px;height:4px;border-radius:2px;background:var(--accent)}
.mk{position:absolute;top:0;transform:translateX(-50%);text-align:center;width:150px}
.mk .d{font-size:12.5px;color:var(--muted);height:22px}.mk .dot{width:16px;height:16px;border-radius:50%;margin:16px auto 8px;background:var(--panel);border:4px solid var(--c,var(--accent))}
.mk.today .dot{background:var(--accent);border-color:var(--accent)}.mk b{display:block;font-size:13.5px}.mk .s{font-size:12px;color:var(--muted)}
.mk.alt .dot{border-style:dashed}
.tlnote{color:var(--ink2);font-size:13.5px;margin-top:6px;display:flex;gap:8px;align-items:flex-start}
.bar{display:flex;gap:8px;flex-wrap:wrap;align-items:center;margin-bottom:14px}.bar input{margin-left:auto;font:inherit;font-size:14px;background:var(--panel);color:var(--ink);border:1px solid var(--line);border-radius:999px;padding:7px 14px;width:220px}
.grid{display:grid;grid-template-columns:repeat(auto-fill,minmax(178px,1fr));gap:16px}
.tile{background:var(--panel);border:1px solid var(--line);border-radius:16px;overflow:hidden;cursor:pointer;transition:transform .12s;display:flex;flex-direction:column}
.tile:hover{transform:translateY(-3px)}.art{aspect-ratio:5/4;position:relative;display:block}.art svg{width:100%;height:100%;display:block}
.ribbon{position:absolute;left:10px;top:10px;display:flex;align-items:center;gap:5px;background:rgba(255,255,255,.92);color:#1d1b18;border-radius:999px;padding:3px 9px 3px 5px;font-size:12px;font-weight:600}
.ribbon i{width:16px;height:16px;border-radius:50%;display:grid;place-items:center;color:#fff;font-style:normal;font-size:10px;background:var(--c)}
.art .pic{position:absolute;inset:0;width:100%;height:100%;object-fit:contain;padding:10px;filter:drop-shadow(0 4px 10px rgba(0,0,0,.25))}
.sheet .art.tall{aspect-ratio:auto;height:min(52vh,460px)}
.tile .body{padding:11px 13px 13px}.tile h3{font-size:15.5px}.tile .what{color:var(--muted);font-size:12.5px;margin-top:2px}
.modal{position:fixed;inset:0;background:rgba(10,10,12,.55);display:none;align-items:center;justify-content:center;padding:20px;z-index:20}
.modal.on{display:flex}.sheet{background:var(--panel);border-radius:20px;max-width:640px;width:100%;max-height:88vh;overflow:auto;border:1px solid var(--line)}
.sheet .art{aspect-ratio:3/1}.sheet .in{padding:20px 24px 24px}.sheet h2{font-size:24px}.sheet .close{float:right}
.decode{display:flex;flex-wrap:wrap;gap:8px;margin:12px 0 4px}.decode div{background:var(--panel2);border-radius:10px;padding:7px 11px;font-size:13px;color:var(--ink2)}.decode b{color:var(--ink)}
.src{border:1px solid var(--line);border-radius:12px;padding:10px 12px;margin-top:10px;font-size:14px}.src .q{color:var(--ink2);font-size:13.5px;margin-top:4px;font-style:italic}.src .m{color:var(--muted);font-size:12.5px}
.two{display:grid;grid-template-columns:1.4fr 1fr;gap:18px}
.panel{background:var(--panel);border:1px solid var(--line);border-radius:18px;overflow:hidden}
.news{max-height:620px;overflow:auto}.item{display:flex;gap:12px;padding:14px 18px;border-bottom:1px solid var(--line)}.item:last-child{border-bottom:0}
.item .ic{width:34px;height:34px;flex:none;border-radius:10px;display:grid;place-items:center;background:color-mix(in srgb,var(--c) 14%,transparent);color:var(--c)}
.item b{display:block;font-weight:600}.item .m{color:var(--muted);font-size:12.5px}.item p{margin:2px 0 0;color:var(--ink2);font-size:13.5px}
.gloss{padding:6px 20px 14px}.gloss dt{font-weight:650;margin-top:12px}.gloss dd{margin:2px 0 0;color:var(--ink2);font-size:14px}
.empty{padding:26px;color:var(--muted);text-align:center}
footer{color:var(--muted);font-size:12.5px;padding:10px 0 40px;line-height:1.6}
header .telem{display:inline-flex;align-items:center;gap:6px;background:var(--accent);color:#fff;font-size:13px;font-weight:650;text-decoration:none;border-radius:999px;padding:6px 14px;box-shadow:0 2px 10px color-mix(in srgb,var(--accent) 35%,transparent);transition:transform .15s,box-shadow .15s}
header .telem:hover{transform:translateY(-1px);box-shadow:0 4px 16px color-mix(in srgb,var(--accent) 50%,transparent)}header .telem b{font-weight:800}
@media(max-width:600px){header{flex-wrap:wrap}}
@media(max-width:900px){.hero{grid-template-columns:1fr}.ladder{grid-template-columns:repeat(2,1fr)}.two{grid-template-columns:1fr}.hero h1{font-size:32px}}
</style></head><body><div class="wrap">
<header><img src="__FAVICON__" width="30" height="30" alt="" style="border-radius:8px"><span class="brand">PokeWatch</span><a class="telem" href="https://telem.ai" target="_blank" rel="noopener">Built with <b>Telem</b> <span aria-hidden="true">↗</span></a><span id="sample"></span><span class="sp"><span id="updated"></span><button id="theme">Dark mode</button></span></header>

<div class="hero"><svg class="deco" viewBox="0 0 200 200" aria-hidden="true"><g fill="none" stroke="var(--accent)" stroke-width="2" opacity=".35"><circle cx="100" cy="100" r="30"/><circle cx="100" cy="100" r="55"/><circle cx="100" cy="100" r="80"/></g><path d="M100 100 L170 60" stroke="var(--accent)" stroke-width="3" opacity=".5"/></svg>
<div><div class="kicker">Pokémon trading cards · next set</div><h1 id="title"></h1>
<p>Pokémon cards are a collectible card game: people buy sealed packs, open them to see which cards they got, and play or trade them. A few times a year a new <b>set</b> of cards comes out.</p>
<p>Before a set comes out, its cards are revealed a few at a time: some by the company that makes the game, many first in Japan (sets come out there months earlier), and some through leaks. <b>This page keeps track of which reveals are confirmed and which are still rumors</b>, and links to where each one came from.</p>
<div class="facts" id="pills"></div></div>
<div class="count" id="count"></div></div>

<section><div class="sh"><h2>How sure are we?</h2><p>Every card is sorted by its most trustworthy source. Click one to filter the cards below.</p></div>
<div class="ladder" id="ladder"></div><div class="meter" id="meter" title="Share of cards at each level"></div></section>

<section><div class="sh"><h2>Key dates</h2><p>From today to the day it's in stores.</p></div><div class="timeline"><div class="track" id="track"></div><div id="tlnote"></div></div></section>

<section><div class="sh"><h2>The cards so far</h2><p id="cardsub"></p></div><div class="bar" id="filters"></div><div class="grid" id="grid"></div></section>

<section class="two"><div><div class="sh"><h2>What's new</h2><p>Most recent first.</p></div><div class="panel news" id="news"></div></div>
<div><div class="sh"><h2>Words you'll see</h2></div><div class="panel"><dl class="gloss">
<dt>Set</dt><dd>A batch of new cards released together, sold in sealed packs and boxes.</dd>
<dt>ex</dt><dd>A stronger kind of card. Knocking one out in a game is worth extra points.</dd>
<dt>Mega</dt><dd>A powered-up form of a Pokémon. Mega cards are always "ex" cards.</dd>
<dt>Z (as in "Mega Lucario Z")</dt><dd>A new kind of Mega form that makes its card-game debut in this set.</dd>
<dt>Japanese set</dt><dd>Sets come out in Japan first, under a different name. This one is <b id="jpname"></b>, so cards shown there are expected in the English set.</dd>
<dt>Prerelease</dt><dd>Events at local game stores, a week or two before release, where people play with the new cards early.</dd>
<dt>Pokémon TCG Live</dt><dd>The free digital version of the game, which usually gets new sets a couple of days before stores.</dd>
<dt>Leak</dt><dd>Card pictures or lists shared before an official reveal. Often right, sometimes fake.</dd>
</dl></div></div></section>

<footer>Card names and dates are collected automatically from official sites, news sites, card-list sites and community posts, and can be wrong. Open a card to see each source's exact words.
Card pictures are found automatically on the source pages (open a card to see where from) or added by hand; cards without one show an original illustration. Not affiliated with The Pokémon Company or Nintendo.</footer>
</div>
<div class="modal" id="modal"><div class="sheet" id="sheet"></div></div>
<script>
const D=__DATA__;const $=s=>document.querySelector(s);const esc=s=>String(s??"").replace(/[&<>"]/g,c=>({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;"}[c]));
const ago=t=>{if(!t)return"never";const m=(Date.now()-new Date(t))/6e4;return m<1?"just now":m<60?Math.round(m)+" min ago":m<1440?Math.round(m/60)+" hours ago":Math.round(m/1440)+" days ago"};
const nd=(v,o={weekday:"short",month:"short",day:"numeric"})=>{const d=new Date(v+"T12:00:00");return isNaN(d)?v:d.toLocaleDateString("en-US",o)};
const LV={official_en:{name:"Confirmed",c:"var(--confirmed)",line:"Shown by the company that makes the game.",short:"Confirmed by the official source"},
 japan:{name:"Shown in Japan",c:"var(--japan)",line:"Officially shown for the Japanese version, so it's very likely coming.",short:"Shown in the Japanese version"},
 reported:{name:"Reported",c:"var(--reported)",line:"Listed by news or fan sites that didn't say where they got it.",short:"Listed by news or fan sites"},
 leak:{name:"Rumor",c:"var(--rumor)",line:"Only from leaks or community posts. Could be wrong.",short:"Only rumored so far"}};
const ORDER=["official_en","japan","reported","leak"];
const IC={official_en:'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M12 2l2.4 2.1 3.2-.3.9 3.1 2.8 1.6-1 3 1 3-2.8 1.6-.9 3.1-3.2-.3L12 22l-2.4-2.1-3.2.3-.9-3.1L2.7 15.5l1-3-1-3 2.8-1.6.9-3.1 3.2.3z"/><path d="M8.5 12.2l2.4 2.3 4.6-4.8"/></svg>',
 japan:'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><rect x="3" y="5" width="18" height="14" rx="2"/><circle cx="12" cy="12" r="3.2" fill="currentColor"/></svg>',
 reported:'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h13v14H6a2 2 0 0 1-2-2z"/><path d="M17 9h3v8a2 2 0 0 1-2 2"/><path d="M7.5 9h6M7.5 12.5h6M7.5 16h4"/></svg>',
 leak:'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round"><path d="M4 5h16v11H9l-5 4z"/><path d="M10.2 8.8a1.9 1.9 0 1 1 2.6 1.8c-.5.2-.8.7-.8 1.2v.4"/><circle cx="12" cy="14.3" r=".4" fill="currentColor"/></svg>',
 date:'<svg width="22" height="22" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><rect x="3" y="5" width="18" height="16" rx="2"/><path d="M3 10h18M8 3v4M16 3v4"/></svg>',
 warn:'<svg width="16" height="16" viewBox="0 0 24 24" fill="none" stroke="currentColor" stroke-width="2.2" stroke-linecap="round"><path d="M12 3l10 18H2z"/><path d="M12 10v4M12 17.5v.5"/></svg>'};
const RIB={official_en:"✓",japan:"●",reported:"i",leak:"?"};

// Original abstract art per card, seeded by its name: soft shapes in the status color.
function hash(s){let h=2166136261;for(const ch of s){h^=ch.charCodeAt(0);h=Math.imul(h,16777619)}return h>>>0}
function rnd(seed){return()=>{seed=Math.imul(seed^seed>>>15,seed|1);seed^=seed+Math.imul(seed^seed>>>7,seed|61);return((seed^seed>>>14)>>>0)/4294967296}}
const HUES={official_en:[145,165],japan:[215,235],reported:[220,250],leak:[32,48]};
function art(c,w=250,h=200){const r=rnd(hash(c.name));const [h1,h2]=HUES[c.level];const hue=h1+r()*(h2-h1);const sat=c.level=="reported"?14:62;
 const dark=document.documentElement.dataset.theme=="dark";const L1=dark?26:88,L2=dark?36:76;
 let s=`<svg viewBox="0 0 ${w} ${h}" preserveAspectRatio="xMidYMid slice" aria-hidden="true"><defs><linearGradient id="g${hash(c.key)}" x1="0" y1="0" x2="1" y2="1"><stop offset="0" stop-color="hsl(${hue} ${sat}% ${L1}%)"/><stop offset="1" stop-color="hsl(${(hue+30)%360} ${sat}% ${L2}%)"/></linearGradient></defs><rect width="${w}" height="${h}" fill="url(#g${hash(c.key)})"/>`;
 for(let i=0;i<5;i++){const x=r()*w,y=r()*h,rad=18+r()*70;s+=`<circle cx="${x.toFixed(1)}" cy="${y.toFixed(1)}" r="${rad.toFixed(1)}" fill="hsl(${(hue+r()*60-30+360)%360} ${sat+10}% ${dark?45:96}%)" opacity="${(.18+r()*.3).toFixed(2)}"/>`}
 const amp=10+r()*18,yy=h*(.55+r()*.25);s+=`<path d="M0 ${yy} C ${w*.3} ${yy-amp}, ${w*.6} ${yy+amp}, ${w} ${yy-amp/2} L ${w} ${h} L 0 ${h} Z" fill="hsl(${hue} ${sat}% ${dark?18:97}%)" opacity=".55"/>`;
 const mono=c.name.replace(/^Mega /,"").replace(/ ex$/,"").split(" ").map(x=>x[0]).join("").slice(0,2);
 s+=`<text x="${w/2}" y="${h*.5}" text-anchor="middle" dominant-baseline="middle" font-size="${h*.34}" font-weight="800" fill="hsl(${hue} ${sat+10}% ${dark?70:30}%)" opacity=".85" font-family="-apple-system,Inter,sans-serif">${esc(mono)}</text>`;
 if(/ ex$/.test(c.name))s+=`<text x="${w-12}" y="${h-14}" text-anchor="end" font-size="15" font-weight="800" font-style="italic" fill="hsl(${hue} ${sat}% ${dark?80:25}%)" opacity=".8" font-family="-apple-system,Inter,sans-serif">ex</text>`;
 return s+"</svg>"}

// The card's picture (yours, or the best one found on a source page), shown whole on top of the pattern.
function pic(c){return c.image?`<img class="pic" src="${esc(c.image)}" alt="${esc(c.name)}" loading="lazy" onerror="this.remove()">`:""}
function decode(name){const out=[];if(/^Mega /.test(name))out.push(["Mega","a powered-up form"]);if(/ Z( |$)/.test(name))out.push(["Z","a new Mega form debuting in this set"]);
 if(/ ex$/.test(name))out.push(["ex","a stronger card, worth extra points"]);const base=name.replace(/^Mega /,"").replace(/ (Z|X|Y)?( ex)?$/,"").replace(/ ex$/,"");
 out.unshift(["Pokémon",base]);return out}
function what(c){const d=decode(c.name).slice(1).map(x=>x[1]);return d.length?d[0][0].toUpperCase()+d.join(", ").slice(1):"A regular Pokémon card"}

let theme="light";$("#theme").onclick=()=>{theme=theme=="light"?"dark":"light";document.documentElement.dataset.theme=theme;$("#theme").textContent=theme=="light"?"Dark mode":"Light mode";grid()};
if(D.sample)$("#sample").innerHTML='<span class="tag sample">Sample data</span>';
$("#updated").textContent="Updated "+ago(D.pages.last_run);
$("#title").textContent=D.set.short;$("#jpname").textContent=D.set.japanese;
const F=Object.fromEntries(D.facts.map(f=>[f.key,f]));
const pills=[`The full name is <b>${esc(D.set.name)}</b>`,`Set code ${esc(D.set.code)}`,`Japanese version: ${esc(D.set.japanese)}`];
if(F.card_count)pills.push(`${esc(F.card_count.leading.value)} cards`);
$("#pills").innerHTML=pills.map(p=>`<span class="pill">${p}</span>`).join("");
const rel=F.release_date;
if(rel){const n=Math.ceil((new Date(rel.leading.value+"T00:00:00")-new Date())/864e5);
 $("#count").innerHTML=`<div class="l">${n>0?"In stores in":"In stores"}</div><div class="n">${n>0?n:"Now"}</div><div class="l">${n>0?"days · "+nd(rel.leading.value,{weekday:"long",month:"long",day:"numeric",year:"numeric"}):""}</div>
 ${rel.conflict?`<div class="w">${IC.warn}<span>Sources disagree: some say ${rel.alternates.map(v=>esc(nd(v.value,{month:"long",day:"numeric"}))).join(" or ")}</span></div>`:""}`}
else $("#count").innerHTML='<div class="l">Release date</div><div class="n" style="font-size:30px">Not announced</div>';

const C=D.counts,total=D.cards.length||1;let filt="all",q="";
$("#ladder").innerHTML=ORDER.map(k=>`<button class="step" data-k="${k}" style="--c:${LV[k].c}"><div class="top"><div class="ic">${IC[k]}</div><div class="num">${C[k]}</div></div><h3>${LV[k].name}</h3><p>${LV[k].line}</p></button>`).join("");
document.querySelectorAll(".step").forEach(b=>b.onclick=()=>{filt=filt==b.dataset.k?"all":b.dataset.k;sync()});
$("#meter").innerHTML=ORDER.filter(k=>C[k]).map(k=>`<span style="flex:${C[k]};background:${LV[k].c}" title="${LV[k].name}: ${C[k]}"></span>`).join("");

// Timeline: milestones evenly spaced, with the wait between them written out.
(function(){const _t=new Date();const today=`${_t.getFullYear()}-${String(_t.getMonth()+1).padStart(2,"0")}-${String(_t.getDate()).padStart(2,"0")}`;const pts=[{d:today,b:"Today",s:"",c:"var(--accent)",today:1}];
 if(F.prerelease_start)pts.push({d:F.prerelease_start.leading.value,b:"Early events",s:"Prereleases at game stores"+(F.prerelease_end?", until "+nd(F.prerelease_end.leading.value,{month:"short",day:"numeric"}):""),c:"var(--japan)"});
 if(F.tcg_live_date)pts.push({d:F.tcg_live_date.leading.value,b:"Digital game",s:"Playable in Pokémon TCG Live",c:"var(--reported)"});
 if(rel)pts.push({d:rel.leading.value,b:"In stores",s:rel.conflict?"Or "+rel.alternates.map(v=>nd(v.value)).join(" / ")+"? Sources disagree":LV[rel.leading.level].short,c:"var(--accent)",warn:rel.conflict});
 if(pts.length<2){$("#track").innerHTML='<div class="empty">No dates found yet.</div>';return}
 pts.sort((a,b)=>a.d.localeCompare(b.d));
 const days=(a,b)=>Math.round((new Date(b+"T12:00:00")-new Date(a+"T12:00:00"))/864e5);
 const n=pts.length;
 $("#track").innerHTML=`<div class="tl" style="grid-template-columns:repeat(${n},1fr)">`+pts.map((p,i)=>`<div class="ms ${p.today?"today":""}" style="--c:${p.c}">
   <div class="d">${esc(nd(p.d))}</div><div class="rail">${i?`<span class="gap">${days(pts[i-1].d,p.d)} days</span>`:""}<div class="dot"></div></div>
   <b>${esc(p.b)}</b><div class="s" ${p.warn?'style="color:var(--rumor)"':""}>${p.warn?IC.warn+" ":""}${esc(p.s)}</div></div>`).join("")+"</div>";
 if(rel&&rel.conflict)$("#tlnote").innerHTML=`<div class="tlnote" style="color:var(--rumor)">${IC.warn}<span style="color:var(--ink2)">The store date isn't settled: ${[rel.leading,...rel.alternates].map(v=>`<b>${esc(nd(v.value,{weekday:"long",month:"long",day:"numeric"}))}</b> (${esc(LV[v.level].name.toLowerCase())}, ${v.n_sources} source${v.n_sources>1?"s":""})`).join(" vs ")}.</span></div>`})();

function sync(){document.querySelectorAll(".step").forEach(b=>b.classList.toggle("on",b.dataset.k==filt));filters();grid()}
function filters(){$("#filters").innerHTML=[["all","All cards",D.cards.length],...ORDER.map(k=>[k,LV[k].name,C[k]])].map(([k,l,n])=>`<button class="${filt==k?"on":""}" data-k="${k}">${esc(l)} · ${n}</button>`).join("")+`<input id="q" placeholder="Search a card name" value="${esc(q)}">`;
 document.querySelectorAll("#filters button").forEach(b=>b.onclick=()=>{filt=b.dataset.k;sync()});
 const qi=$("#q");qi.oninput=e=>{q=e.target.value.toLowerCase();grid()};}
$("#cardsub").textContent=`${D.cards.length} cards spotted so far, from ${D.pages.ok} pages plus searches and monitoring.`;
function grid(){const list=D.cards.filter(c=>(filt=="all"||c.level==filt)&&(!q||c.name.toLowerCase().includes(q)));
 $("#grid").innerHTML=list.length?list.map(c=>`<div class="tile" data-k="${esc(c.key)}" style="--c:${LV[c.level].c}"><div class="art">${art(c)}${pic(c)}<span class="ribbon"><i>${RIB[c.level]}</i>${LV[c.level].name}</span></div>
 <div class="body"><h3>${esc(c.name)}</h3><div class="what">${esc(what(c))}</div><div class="what">${c.n_sources} source${c.n_sources>1?"s":""} · first seen ${ago(c.first_seen)}</div></div></div>`).join("")
 :'<div class="empty">No cards here yet.</div>';
 document.querySelectorAll(".tile").forEach(t=>t.onclick=()=>show(t.dataset.k))}
const TIER={official_en:"Official (English)",official_jp:"Official (Japan)",press:"News site",tracker:"Card-list site",community:"Community post"};
function show(k){const c=D.cards.find(x=>x.key==k);if(!c)return;
 $("#sheet").innerHTML=`<div class="art ${c.image?"tall":""}" style="--c:${LV[c.level].c}">${art(c,600,200)}${pic(c)}<span class="ribbon"><i>${RIB[c.level]}</i>${LV[c.level].name}</span></div><div class="in">
 <button class="close" onclick="document.getElementById('modal').classList.remove('on')">Close</button><h2>${esc(c.name)}</h2>
 <div style="color:var(--ink2);margin-top:4px">${esc(LV[c.level].short)}.${c.en_number?` Card number ${esc(c.en_number)}.`:""}${c.jp_number?` Card ${esc(c.jp_number)} in the Japanese set.`:""}</div>
 <div class="decode">${decode(c.name).map(([a,b])=>`<div><b>${esc(a)}</b>: ${esc(b)}</div>`).join("")}</div>
 <h3 style="margin-top:16px;font-size:16px">Where this comes from</h3>
 ${c.sources.map(s=>`<div class="src"><div><b>${esc(s.domain)}</b> <span class="m">· ${esc(TIER[s.tier]||s.tier)}</span> · <a href="${esc(s.url)}" target="_blank" rel="noopener">open page ↗</a></div>${s.quote?`<div class="q">“${esc(s.quote)}”</div>`:""}</div>`).join("")}
 ${c.image_from?`<p class="m" style="color:var(--muted);font-size:12.5px;margin-top:14px">Picture found automatically on <a href="${esc(c.image_from.url)}" target="_blank" rel="noopener">${esc(c.image_from.domain)}</a>. It may be wrong; add your own in the images/ folder to replace it.</p>`:c.image?"":`<p class="m" style="color:var(--muted);font-size:12.5px;margin-top:14px">The picture is an original illustration, not the card's art. Open a source to see the real card.</p>`}</div>`;
 $("#modal").classList.add("on")}
$("#modal").onclick=e=>{if(e.target.id=="modal")$("#modal").classList.remove("on")};document.addEventListener("keydown",e=>{if(e.key=="Escape")$("#modal").classList.remove("on")});
sync();

// News, in plain sentences
const nm=l=>LV[l]?LV[l].name.toLowerCase():l;
function plain(e){const d=e.detail||{};
 if(e.kind=="new_card")return{ic:d.level,b:`New card spotted: ${e.subject}`,p:`${LV[d.level]?LV[d.level].short:""}, via ${d.domain}.`};
 if(e.kind=="confirmed")return{ic:"official_en",b:`${e.subject} is now confirmed`,p:`It was ${nm(d.from)} before. Confirmed via ${d.domain}.`};
 if(e.kind=="upgraded")return{ic:d.to,b:`${e.subject}: now ${nm(d.to)}`,p:`It was ${nm(d.from)} before.`};
 if(e.kind=="new_value"){const v=d.key=="card_count"?d.value+" cards":nd(d.value,{weekday:"long",month:"long",day:"numeric",year:"numeric"});
  return{ic:"date",b:`${e.subject}: ${v}`,p:`${LV[d.level]?LV[d.level].short:""}, via ${d.domain}.${d.others&&d.others.length?" Other sources give a different answer.":""}`}}
 return{ic:"reported",b:e.text,p:""}}
// Same run: confirmations first, then the release date, new cards, other dates, card counts.
const PR=e=>e.kind=="confirmed"?0:e.kind=="new_value"&&e.detail.key=="release_date"?1:e.kind=="new_card"?2:e.kind=="upgraded"?2:e.detail&&e.detail.key=="card_count"?5:3;
const news=[...D.events.map(e=>({...plain(e),at:e.at,url:e.url,pr:PR(e)})),
 ...D.changes.map(c=>({ic:c.monitor=="leaks"?"leak":c.monitor=="japan"?"japan":c.monitor=="dates"?"date":"reported",pr:2,b:c.subject,p:(c.text&&c.text!=c.subject?c.text:"")+` (found by the "${c.label}" monitor)`,at:c.at,url:c.url}))]
 .sort((a,b)=>(b.at||"").slice(0,16).localeCompare((a.at||"").slice(0,16))||a.pr-b.pr);
const col=k=>LV[k]?LV[k].c:"var(--accent)";
$("#news").innerHTML=news.length?news.slice(0,80).map(n=>`<div class="item" style="--c:${col(n.ic)}"><div class="ic">${IC[n.ic]||IC.reported}</div><div><b>${esc(n.b)}</b>${n.p?`<p>${esc(n.p)}</p>`:""}<div class="m">${ago(n.at)}${n.url?` · <a href="${esc(n.url)}" target="_blank" rel="noopener">source ↗</a>`:""}</div></div></div>`).join("")
 :'<div class="empty">Nothing yet. News shows up here after the first run.</div>';
</script></body></html>"""

FAVICON = 'data:image/svg+xml,%3Csvg%20xmlns%3D%22http%3A//www.w3.org/2000/svg%22%20viewBox%3D%220%200%2064%2064%22%3E%3Cdefs%3E%3ClinearGradient%20id%3D%22g%22%20x1%3D%220%22%20y1%3D%220%22%20x2%3D%221%22%20y2%3D%221%22%3E%3Cstop%20offset%3D%220%22%20stop-color%3D%22%23ff6b4a%22/%3E%3Cstop%20offset%3D%221%22%20stop-color%3D%22%23c2255c%22/%3E%3C/linearGradient%3E%3C/defs%3E%3Crect%20width%3D%2264%22%20height%3D%2264%22%20rx%3D%2216%22%20fill%3D%22url%28%23g%29%22/%3E%3Cpath%20d%3D%22M8%2032%20C%2018%2016%2C%2046%2016%2C%2056%2032%20C%2046%2048%2C%2018%2048%2C%208%2032%20Z%22%20fill%3D%22%23fff%22/%3E%3Ccircle%20cx%3D%2232%22%20cy%3D%2232%22%20r%3D%2211%22%20fill%3D%22%23c2255c%22/%3E%3Ccircle%20cx%3D%2232%22%20cy%3D%2232%22%20r%3D%224.5%22%20fill%3D%22%23fff%22/%3E%3Cpath%20d%3D%22M32%2032%20L%2040%2024%22%20stroke%3D%22%23fff%22%20stroke-width%3D%223%22%20stroke-linecap%3D%22round%22/%3E%3C/svg%3E'
TEMPLATE = TEMPLATE.replace("__FAVICON__", FAVICON)

/* 一个大项目 · 静态快照版前端（无依赖，数据来自 data/*.json） */
"use strict";
const $ = (s, el=document) => el.querySelector(s);
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => ({"&":"&amp;","<":"&lt;",">":"&gt;",'"':"&quot;","'":"&#39;"}[c]));
const fmt = (n, d=2) => n == null || isNaN(n) ? "—" : Number(n).toLocaleString("zh-CN",{minimumFractionDigits:d,maximumFractionDigits:d});
const sign = n => (n > 0 ? "+" : "") + fmt(n) + "%";
const stars = r => `<span class="stars" aria-label="${r||0}星">${"★".repeat(r||0)}<span class="off">${"★".repeat(5-(r||0))}</span></span>`;

/* 本地状态：收藏 / 已领 / 已试 / 灵感状态 */
const LS_KEY = "big-project-state-v1";
let state = {fav:{}, claimed:{}, tried:{}, ideaStatus:{}};
try { state = {...state, ...JSON.parse(localStorage.getItem(LS_KEY) || "{}")}; } catch(e) {}
const save = () => localStorage.setItem(LS_KEY, JSON.stringify(state));
const toggle = (bucket, key) => { state[bucket][key] = !state[bucket][key]; if (!state[bucket][key]) delete state[bucket][key]; save(); };

/* 模块分组：金融量化 / 创业链路（雷达→热点→灵感，有先后）/ 福利羊毛 */
const GROUPS = [
  {id:"finance", label:"金融量化", desc:"看市场方向与节奏：指数信号 + 选股扫描 + 季节性轮动。",
   modules:[{id:"tech", label:"技术分析"}, {id:"stocks", label:"全市场选股雷达"},
            {id:"calendar", label:"炒作年历"}]},
  {id:"startup", label:"创业链路", desc:"先用雷达发现新工具，再看市场热点，最后沉淀成灵感。",
   chain:true,
   modules:[{id:"tools", label:"AI工具雷达", step:"1 · 发现"},
            {id:"hotspots", label:"市场热点", step:"2 · 看市场"},
            {id:"ideas", label:"创业灵感库", step:"3 · 挖灵感"}]},
  {id:"perks", label:"福利羊毛", desc:"免费额度与促销活动，能领的别错过。",
   modules:[{id:"benefits", label:"全球羊毛"}]},
];
const MODULES = [{id:"home", label:"首页"}, ...GROUPS.flatMap(g => g.modules)];
const DATA = {};
async function load(name){
  if (DATA[name]) return DATA[name];
  const r = await fetch(`data/${name}.json`);
  if (!r.ok) throw new Error(name + " 数据加载失败");
  return DATA[name] = await r.json();
}

/* ---------- 路由 ---------- */
function closeNav(except){
  document.querySelectorAll("#nav .nav-group.open").forEach(g => {
    if (g === except) return;
    g.classList.remove("open");
    g.querySelector(".nav-group-btn").setAttribute("aria-expanded", "false");
  });
}
function route(){
  const id = (location.hash.replace("#","") || "home");
  const cur = MODULES.some(m => m.id === id) ? id : "home";
  MODULES.forEach(m => { const v = $("#view-"+m.id); if (v) v.hidden = m.id !== cur; });
  document.querySelectorAll("#nav a").forEach(a => {
    const on = a.dataset.id === cur;
    a.classList.toggle("active", on);
    if (on) a.setAttribute("aria-current", "page"); else a.removeAttribute("aria-current");
  });
  /* 一级组高亮 + 组名旁显示当前模块小字 */
  document.querySelectorAll("#nav [data-group]").forEach(el => {
    const g = GROUPS.find(x => x.id === el.dataset.group);
    const m = g.modules.find(x => x.id === cur);
    el.classList.toggle("active", !!m);
    const tag = el.querySelector(".nav-current");
    tag.textContent = m ? `· ${m.label}` : "";
    tag.hidden = !m;
  });
  closeNav();
  RENDER[cur] && RENDER[cur]();
  window.scrollTo({top:0});
}
/* 一级导航：首页｜金融量化▾｜创业链路▾｜福利羊毛（单模块直达），子导航默认收起 */
$("#nav").innerHTML = `<a class="nav-item" href="#home" data-id="home">首页</a>` + GROUPS.map(g => {
  if (g.modules.length === 1) {
    const m = g.modules[0];
    return `<a class="nav-item" href="#${m.id}" data-id="${m.id}" data-group="${g.id}">` +
      `<span>${g.label}</span><span class="nav-current" hidden></span></a>`;
  }
  return `<span class="nav-group" data-group="${g.id}">
    <button type="button" class="nav-item nav-group-btn" aria-haspopup="true" aria-expanded="false">
      <span>${g.label}</span><span class="nav-current" hidden></span>` +
      `<span class="nav-chevron" aria-hidden="true">▾</span></button>
    <span class="nav-submenu" role="menu">${g.modules.map((m,i) =>
      (g.chain && i ? `<span class="nav-arrow" aria-hidden="true">→</span>` : "") +
      `<a href="#${m.id}" data-id="${m.id}" role="menuitem">${m.label}</a>`).join("")}</span>
  </span>`;
}).join("") + `<a class="nav-item" href="capability.html">能力分层图</a>`;
$("#nav").addEventListener("click", e => {
  const btn = e.target.closest(".nav-group-btn");
  if (btn) {
    const g = btn.closest(".nav-group"), willOpen = !g.classList.contains("open");
    closeNav(g);
    g.classList.toggle("open", willOpen);
    btn.setAttribute("aria-expanded", String(willOpen));
    return;
  }
  if (e.target.closest("a")) closeNav();
});
document.addEventListener("click", e => { if (!e.target.closest("#nav")) closeNav(); });
document.addEventListener("keydown", e => {
  if (e.key !== "Escape") return;
  const open = $("#nav .nav-group.open");
  if (open) { closeNav(); open.querySelector(".nav-group-btn").focus(); }
});
window.addEventListener("hashchange", route);

/* ---------- 首页 ---------- */
async function renderHome(){
  const el = $("#view-home");
  el.innerHTML = `<h1>一个大项目</h1><p class="sub">所有每日任务的统一入口。静态快照版，数据日期见各模块。</p>
    <div class="grid">${"<div class='skeleton'></div>".repeat(7)}</div>`;
  const [tech, hot, ben, tools, ideas, cal, stocks] = await Promise.all(
    ["tech","hotspots","benefits","ai-tools","ideas","calendar","stocks"].map(n => load(n).catch(()=>null)));
  const topDir = ideas ? Object.entries(ideas.items.reduce((a,i)=>(a[i.direction]=(a[i.direction]||0)+1,a),{}))
    .sort((a,b)=>b[1]-a[1])[0] : null;
  const calCur = cal ? cal.months[new Date().getMonth()] : null;
  const cards = {
    tech:["技术分析", tech ? `${tech.tradeDate} · ${tech.headline}` : "数据缺失",
     tech ? `最强 ${tech.strongestName}（${tech.strongestSignal}）· 最弱 ${tech.weakestName}（${tech.weakestSignal}）` : ""],
    stocks:["全市场选股雷达", stocks ? `${stocks.tradeDate} · 候选 ${stocks.candidates.length} 只` : "数据缺失",
     stocks?.candidates?.[0] ? `最高分 ${stocks.candidates[0].name}（${stocks.candidates[0].totalScore}分）· 未回测验证` : ""],
    calendar:["板块轮动 · 炒作年历", calCur ? `本月 ${calCur.month}月 · ${calCur.theme}（真实性 ${calCur.rating}）` : "数据缺失",
     calCur ? `关注：${calCur.focus.slice(0,3).join(" / ")}` : ""],
    tools:["AI工具雷达", tools ? `收录 ${tools.count} 个 · 值得试 ${tools.items.filter(i=>i.verdict==="值得试").length} 个` : "数据缺失",
     "新发布的 AI 工具与模型"],
    hotspots:["市场热点", hot ? `${hot.reportDate} · ${hot.summary}` : "数据缺失",
     hot ? `${hot.hotspots.length} 个热点 · ${hot.ideas.length} 条当日灵感` : ""],
    ideas:["创业灵感库", ideas ? `已存 ${ideas.count} 条灵感` : "数据缺失",
     topDir ? `最热方向：${topDir[0]}（出现 ${topDir[1]} 次）` : ""],
    benefits:["全球羊毛", ben ? `共 ${ben.count} 条（AI羊毛 ${ben.items.filter(i=>i.category==="ai").length} · 购物大促 ${ben.items.filter(i=>i.category!=="ai").length}）` : "数据缺失",
     "免费层、免费额度与返现活动"],
  };
  el.innerHTML = `<h1>一个大项目</h1><p class="sub">所有每日任务的统一入口。静态快照版，数据日期见各模块。</p>
    ${GROUPS.map(g => `
    <section class="module-group" aria-label="${g.label}">
      <div class="group-head"><h2>${g.label}</h2><p class="group-desc">${g.desc}</p></div>
      <div class="grid">${g.modules.map(m => { const [t,s,d] = cards[m.id]; return `
        <a class="card module-card" href="#${m.id}">
          ${m.step ? `<span class="badge secondary step-badge">${m.step}</span>` : ""}
          <h3>${t}</h3>
          <p class="status">${esc(s)}</p><p class="muted">${esc(d)}</p></a>`; }).join("")}
      </div>
    </section>`).join("")}
    <section class="module-group" aria-label="学习成长">
      <div class="group-head"><h2>学习成长</h2><p class="group-desc">从整体看自己：完整体系分层，查漏补缺。</p></div>
      <div class="grid"><a class="card module-card" href="capability.html">
        <h3>能力分层图</h3>
        <p class="status">13 层 · 105 个能力块 · 374 个概念小题</p>
        <p class="muted">绿色填充是熟练度，答对小题算掌握；进度存浏览器本地</p></a></div>
    </section>
    <div class="card new-module-card"><h3 class="muted">＋ 新模块</h3><p class="muted">以后新任务按类别加进上面的分组。</p></div>`;
  $("#snapshotNote").textContent = "快照 2026-12-16";
}

/* ---------- 技术分析 ---------- */
const SIGNAL_BADGE = {"买入":"signal signal-buy","偏多":"signal signal-bull","中性":"signal signal-neutral","偏空":"signal signal-bear","卖出":"signal signal-sell"};
const SIGNAL_EDGE = {"买入":"signal-edge-bull","偏多":"signal-edge-bull","中性":"signal-edge-neutral","偏空":"signal-edge-bear","卖出":"signal-edge-bear"};
const SIGNAL_ACTION = {"买入":"可积极关注","偏多":"偏多，可逢低关注","中性":"观望等待","偏空":"偏空，不追高","卖出":"回避 / 减仓参考"};
function meter(label, val, hotAt=70, coldAt=30){
  const v = Math.max(0, Math.min(100, val ?? 0));
  const cls = v >= hotAt ? "hot" : v <= coldAt ? "cold" : "";
  return `<div class="meter"><div class="meter-label"><span>${label}</span><span class="num ${cls}">${fmt(val)}</span></div>
    <div class="meter-track"><div class="meter-fill ${cls}" style="width:${v}%"></div><div class="meter-mid"></div></div></div>`;
}
function sparkline(points){
  if (!points || points.length < 2) return "";
  const w=300,h=34,min=Math.min(...points),max=Math.max(...points),rg=(max-min)||1;
  const pts = points.map((p,i)=>`${(i/(points.length-1)*w).toFixed(1)},${(h-3-(p-min)/rg*(h-6)).toFixed(1)}`).join(" ");
  const up = points[points.length-1] >= points[0];
  const col = up ? "#dc2626" : "#16a34a";
  return `<svg class="spark" viewBox="0 0 ${w} ${h}" preserveAspectRatio="none" role="img"
    aria-label="近30日走势，低 ${fmt(min)}，高 ${fmt(max)}">
    <polygon points="0,${h} ${pts} ${w},${h}" fill="${col}" opacity="0.05"/>
    <polyline points="${pts}" fill="none" stroke="${col}" stroke-width="1.4" opacity="0.75"/></svg>`;
}
/* 技术分析分组：A股宽基 / 红利策略 / 全球股市 / 贵金属 / 关注标的（旧数据无 group 时全部归 A股宽基） */
const TECH_GROUPS = [
  {id:"a-share", label:"A股宽基", desc:"大盘方向与风格：大盘 / 成长 / 中小盘"},
  {id:"dividend", label:"红利策略", desc:"高股息与低波动，偏防御"},
  {id:"global", label:"全球股市", desc:"美股、日股、韩股的风险偏好"},
  {id:"metals", label:"贵金属", desc:"避险与通胀预期"},
  {id:"watchlist", label:"关注标的", desc:"自选个股，单独盯信号"},
];
function techCounts(items){
  const c = {buy:0,bull:0,neutral:0,bear:0,sell:0};
  const key = {"买入":"buy","偏多":"bull","中性":"neutral","偏空":"bear","卖出":"sell"};
  items.forEach(i => { if (key[i.signal]) c[key[i.signal]]++; });
  return c;
}
function techSummary(items){
  const ok = items.filter(i => i.signal);
  const c = techCounts(ok);
  const up = ok.filter(i => i.changePct > 0).length;
  const down = ok.filter(i => i.changePct < 0).length;
  const flat = ok.length - up - down;
  const ranked = [...ok].sort((a,b) => ((b.score??0)-(a.score??0)) || ((b.rsi??0)-(a.rsi??0)));
  const temps = ok.filter(i => i.sentiment).map(i => i.sentiment.temp);
  const caps = ok.filter(i => i.capital && i.capital.score != null).map(i => i.capital.score);
  return {c, bullN:c.buy+c.bull, bearN:c.bear+c.sell, up, down, flat,
          avgTemp: temps.length ? Math.round(temps.reduce((a,b)=>a+b,0)/temps.length) : null,
          avgCapital: caps.length ? Math.round(caps.reduce((a,b)=>a+b,0)/caps.length) : null,
          strongest:ranked[0], weakest:ranked[ranked.length-1]};
}
/* 人性面 / 资金面（专家视角：不信指标，信人性和资金） */
function scRows(i){
  const s = i.sentiment, c = i.capital;
  if (!s && !c) return "";
  const streakTxt = s && s.streak ? (s.streak > 0 ? `连涨${s.streak}天` : `连跌${-s.streak}天`) : "";
  const capBar = c && c.score != null
    ? `<span class="sc-track sc-cap"><span class="sc-cap-fill ${c.score>=0?"in":"out"}" style="${c.score>=0?`left:50%;width:${c.score/2}%`:`right:50%;width:${-c.score/2}%`}"></span><span class="sc-mid"></span></span>`
    : `<span class="sc-track sc-empty"></span>`;
  return `<div class="sc-block">
    ${s ? `<div class="sc-row"><span class="sc-label">人性</span>
      <span class="sc-track sc-temp"><span class="sc-temp-marker" style="left:${s.temp}%"></span></span>
      <span class="sc-val num">${s.temp} ${esc(s.label)}</span></div>
    <p class="sc-meta num">距一年高点 ${sign(s.drawdown250)}${streakTxt ? " · " + streakTxt : ""} · 20日 ${sign(s.ret20)}</p>` : ""}
    ${c ? `<div class="sc-row"><span class="sc-label">资金</span>${capBar}
      <span class="sc-val num">${c.score != null ? (c.score>0?"+":"") + c.score + " " : ""}${esc(c.label)}</span></div>
    <p class="sc-meta num">${c.pattern ? esc(c.pattern) + " · 量能趋势 " + fmt(c.volTrend) + " · OBV" + esc(c.obv) : esc(c.note)}</p>` : ""}
    ${s && s.brake ? `<p class="sc-brake">⚠ ${esc(s.brake)}</p>` : ""}
  </div>`;
}
function scOverview(d){
  const sc = d.sentimentCapital;
  if (!sc || sc.avgTemp == null) return "";
  const brakes = (sc.brakes || []).map(b =>
    `<span class="badge amber">${esc(b.name)} · ${esc(b.brake)}</span>`).join("");
  return `<div class="headline-card sc-overview">
    <p class="decision-eyebrow">人性与资金 · 专家视角（A股宽基）</p>
    <p class="headline">${esc(sc.verdict)}</p>
    <div class="sc-overview-grid">
      <div class="sc-row"><span class="sc-label">人性</span>
        <span class="sc-track sc-temp"><span class="sc-temp-marker" style="left:${sc.avgTemp}%"></span></span>
        <span class="sc-val num">${sc.avgTemp} ${esc(sc.tempLabel)}</span></div>
      <div class="sc-row"><span class="sc-label">资金</span>
        <span class="sc-track sc-cap">${sc.avgCapital != null ? `<span class="sc-cap-fill ${sc.avgCapital>=0?"in":"out"}" style="${sc.avgCapital>=0?`left:50%;width:${sc.avgCapital/2}%`:`right:50%;width:${-sc.avgCapital/2}%`}"></span>` : ""}<span class="sc-mid"></span></span>
        <span class="sc-val num">${sc.avgCapital != null ? (sc.avgCapital>0?"+":"") + sc.avgCapital : "—"}</span></div>
    </div>
    ${brakes ? `<div class="row" style="margin-top:10px">${brakes}</div>` : `<p class="muted small" style="margin-top:10px">今日无口诀刹车触发。</p>`}
    ${sc.coverage && !sc.coverage.startsWith(sc.coverage.split("/")[1]) ? `<p class="muted small">人性/资金覆盖 ${esc(sc.coverage)} 个品种，其余数据源暂时取不到，下次更新补齐。</p>` : ""}
    <details class="tech-details"><summary>口径：人性和资金怎么算</summary>
      <p class="muted small">人性温度 0-100 = 一年位置45% + 20日动量35% + 量能热度20%（无量品种位置55%+动量45%），分冰点/恐惧/平静/贪婪/狂热，越热越危险、越冷越有机会。资金分 -100..100 = 当日量价配合 + 5/20日量能趋势 + 20日OBV累积，放量涨是进场、放量跌是出逃；这是量价推断，不是主力净流入数据。刹车标签来自炒股八句口诀量化。阈值未回测，仅供参考，不构成投资建议。</p>
    </details>
  </div>`;
}
function techCard(i, tradeDate){
  if (!i.signal) return `
      <article class="card tech-card">
        <div class="row"><h3>${esc(i.name)}</h3><span class="muted small num">${esc(i.code)}</span></div>
        <p class="muted tech-reason">${esc(i.reason || "数据暂缺，下次更新重试。")}</p>
      </article>`;
  return `
      <article class="card tech-card ${SIGNAL_EDGE[i.signal]||""}">
        <div class="row signal-row">
          <span class="badge signal-lg ${SIGNAL_BADGE[i.signal]||"secondary"}">${esc(i.signal)}</span>
          <span class="signal-action">${esc(SIGNAL_ACTION[i.signal]||"")}</span>
        </div>
        <div class="row"><h3>${esc(i.name)}</h3><span class="muted small num">${esc(i.code)}</span>
          ${i.dataDate && i.dataDate !== tradeDate ? `<span class="muted small num">${esc(i.dataDate)}</span>` : ""}
          <span class="spacer"></span>
          <span class="big-num num">${fmt(i.close)}</span>
          ${i.unit && i.unit !== "点" ? `<span class="muted small">${esc(i.unit)}</span>` : ""}
          <span class="num chg ${i.changePct>0?"up":i.changePct<0?"down":"muted"}">${i.changePct>0?"▲":i.changePct<0?"▼":"—"} ${sign(i.changePct)}</span></div>
        <p class="muted tech-reason">${esc(i.reason)}</p>
        ${scRows(i)}
        ${sparkline(i.spark)}
        <details class="tech-details">
          <summary>指标细节</summary>
          ${meter("RSI(14)", i.rsi)}${meter("KDJ · K", i.kdjK, 80, 20)}
          <div class="tech-meta num">
            <span>量比 ${fmt(i.volumeRatio)}${i.volumeLabel ? " " + esc(i.volumeLabel) : ""}</span>
            <span>MACD ${esc(i.macdState)} · ${esc(i.macdHistTrend)}</span>
            <span>DIF ${fmt(i.macdDif)} / DEA ${fmt(i.macdDea)}</span>
            <span>K ${fmt(i.kdjK)} · D ${fmt(i.kdjD)} · J ${fmt(i.kdjJ)} ${esc(i.kdjState)}</span>
            ${i.sentiment ? `<span>一年位置 ${fmt(i.sentiment.pos250,0)}% · 5日 ${sign(i.sentiment.ret5)} · 振幅比 ${fmt(i.sentiment.ampRatio)}</span>` : ""}
          </div>
          ${i.sentiment ? `<p class="muted small">人性：${esc(i.sentiment.note)}</p>` : ""}
          ${i.capital ? `<p class="muted small">资金：${esc(i.capital.note)}</p>` : ""}
        </details>
      </article>`;
}
async function renderTech(){
  const el = $("#view-tech"); const d = await load("tech");
  const items = d.indices || [];
  const grouped = TECH_GROUPS.map(g => ({...g,
    items: items.filter(i => (i.group || "a-share") === g.id)}))
    .filter(g => g.items.length);
  /* 决策横幅以 A股宽基组为主（无分组旧数据即全部） */
  const core = grouped.find(g => g.id === "a-share") || grouped[0];
  const s = techSummary(core.items);
  const total = s.bullN + s.c.neutral + s.bearN || 1;
  const decision = s.bullN > total/2 ? ["bull","A股整体偏多 · 可积极关注"]
                 : s.bearN > total/2 ? ["bear","A股整体偏空 · 今天以观望为主"]
                 : ["mixed","A股信号分化 · 挑强的做"];
  const seg = (n,color)=> n?`<span style="width:${n/total*100}%;background:${color}"></span>`:"";
  const others = grouped.filter(g => g !== core).map(g => {
    const gs = techSummary(g.items);
    return `${g.label} 偏多${gs.bullN}/偏空${gs.bearN}`;
  }).join(" · ");
  el.innerHTML = `<h1>技术分析</h1><p class="sub">${d.tradeDate} 收盘 · 数据来源：${esc(d.sourceLabel)} · 共 ${items.length} 个品种</p>
    <div class="decision-card decision-${decision[0]}">
      <p class="decision-eyebrow">今日决策 · A股宽基</p>
      <p class="decision-title">${decision[1]}</p>
      <p class="decision-sub">${esc(d.headline)} · 偏多 ${s.bullN} / 中性 ${s.c.neutral} / 偏空 ${s.bearN}
        ${s.strongest ? `· 最强 ${esc(s.strongest.name)}（${esc(s.strongest.signal)}）· 最弱 ${esc(s.weakest.name)}（${esc(s.weakest.signal)}）` : ""}</p>
      ${others ? `<p class="decision-sub decision-groups">${esc(others)}</p>` : ""}
      <div class="dist">${seg(s.bullN,"#dc2626")}${seg(s.c.neutral,"#d4d4d8")}${seg(s.bearN,"#16a34a")}</div>
    </div>
    ${scOverview(d)}
    ${grouped.map(g => { const gs = techSummary(g.items); return `
    <section class="module-group tech-group" aria-label="${g.label}">
      <div class="group-head"><h2>${g.label}</h2><p class="group-desc">${g.desc}</p>
        <p class="tech-group-summary">${gs.up}涨${gs.down}跌${gs.flat?gs.flat+"平":""} · 偏多 ${gs.bullN} / 中性 ${gs.c.neutral} / 偏空 ${gs.bearN}${gs.avgTemp != null ? ` · 人性温度 ${gs.avgTemp}` : ""}${gs.avgCapital != null ? ` · 资金 ${gs.avgCapital>0?"+":""}${gs.avgCapital}` : ""}${gs.strongest ? ` · 最强 ${esc(gs.strongest.name)}（${esc(gs.strongest.signal)}）` : ""}</p></div>
      <div class="grid grid-2">${g.items.map(i => techCard(i, d.tradeDate)).join("")}</div>
    </section>`; }).join("")}
    <p class="muted small" style="margin-top:16px">口径：量比（对5日均量，无成交量品种显示 —）/ MACD(12,26,9) / KDJ(9,3,3) / RSI(14)。海外品种为当地最近一个交易日收盘。更新机制：Muse 版每个交易日 15:30 自动更新；仓库版可用 scripts/tech_analysis.py 重新生成 data/tech.json。技术指标是概率工具；人性温度与资金分是量价推断、阈值未回测。信号仅供参考，不构成投资建议。</p>`;
}

/* ---------- 市场热点 ---------- */
const TAG_BADGE = {"产业趋势":"dark","政策驱动":"amber","交易热点":"red","资金动向":"secondary","海外映射":"secondary"};
async function renderHotspots(){
  const el = $("#view-hotspots"); const d = await load("hotspots");
  el.innerHTML = `<h1>市场热点</h1><p class="sub">${d.reportDate} · 每天 20:00 更新（Muse 版）</p>
    <div class="headline-card"><p class="headline">${esc(d.summary)}</p></div>
    <h2>今日热点</h2><div class="grid grid-2">${d.hotspots.map(h => `
      <article class="card"><div class="row"><h3>${esc(h.title)}</h3><span class="spacer"></span>
        <span class="badge ${TAG_BADGE[h.tag]||"secondary"}">${esc(h.tag)}</span></div>
        ${h.lines.map(l=>`<p>${esc(l)}</p>`).join("")}</article>`).join("")}</div>
    <h2>当日创业灵感</h2><div class="grid grid-2">${d.ideas.map(ideaCard).join("")}</div>
    ${d.sources?.length?`<h2>来源</h2><p class="muted small">${d.sources.map(s=>`<a href="${esc(s.url)}" target="_blank" rel="noopener">${esc(s.title)}</a>`).join(" · ")}</p>`:""}`;
}
function ideaCard(i){
  return `<article class="card"><h3>${esc(i.name)}</h3>
    <p class="kv"><b>切入点</b>${esc(i.entry)}</p>
    <p class="kv"><b>谁会买</b>${esc(i.audience)}</p>
    <p class="kv"><b>为什么是现在</b>${esc(i.whyNow)}</p>
    <p class="kv"><b>先怎么验证</b>${esc(i.validate)}</p>
    <p class="kv"><b>主要风险</b>${esc(i.risk)}</p></article>`;
}

/* ---------- 通用筛选列表（羊毛 / 雷达） ---------- */
function filterBar(id, cats){
  return `<div class="toolbar">
    <div class="tabs" data-tabs="${id}">${cats.map((c,i)=>`<button data-cat="${esc(c[0])}" class="${i===0?"active":""}">${esc(c[1])}</button>`).join("")}</div>
    <input class="input" type="search" data-search="${id}" placeholder="搜索…" aria-label="搜索">
    <span class="muted small" data-count="${id}"></span></div>`;
}
function bindFilter(id, apply){
  const tabs = document.querySelector(`[data-tabs="${id}"]`);
  const search = document.querySelector(`[data-search="${id}"]`);
  let cat = tabs.querySelector("button").dataset.cat, q = "";
  tabs.addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    tabs.querySelectorAll("button").forEach(x=>x.classList.toggle("active", x===b));
    cat = b.dataset.cat; apply(cat, q);
  });
  search.addEventListener("input", () => { q = search.value.trim().toLowerCase(); apply(cat, q); });
  return () => apply(cat, q);
}
const match = (q, ...fields) => !q || fields.join(" ").toLowerCase().includes(q);

/* ---------- 全球羊毛 ---------- */
async function renderBenefits(){
  const el = $("#view-benefits"); const d = await load("benefits");
  const ai = d.items.filter(i=>i.category==="ai").length;
  el.innerHTML = `<h1>全球羊毛</h1><p class="sub">共 ${d.count} 条 · 核实于 ${esc(d.generatedAt)} · Muse 版每 6 小时刷新</p>
    ${filterBar("ben", [["all",`全部 ${d.count}`],["ai",`AI羊毛 ${ai}`],["shopping",`购物大促 ${d.count-ai}`],["mine","我的"]])}
    <div class="toolbar" id="benChips">
      <button class="chip" data-f="noCard">免绑卡</button>
      <button class="chip" data-f="direct">我能直接领</button>
      <button class="chip" data-f="soon">7天内截止</button>
    </div><div class="grid grid-2" id="benList"></div>`;
  const flags = {noCard:false, direct:false, soon:false};
  const soon = i => i.deadline && (new Date(i.deadline) - new Date(d.generatedAt)) <= 7*864e5
                     && (new Date(i.deadline) - new Date(d.generatedAt)) >= 0;
  const draw = (cat, q) => {
    const list = d.items.filter(i =>
      (cat==="all" || (cat==="mine" ? (state.fav[i.key]||state.claimed[i.key]) : i.category===cat)) &&
      (!flags.noCard || i.noCard==="yes") && (!flags.direct || i.directClaim) && (!flags.soon || soon(i)) &&
      match(q, i.platform, i.title, i.quota, i.type, (i.tags||[]).join(" ")));
    document.querySelector('[data-count="ben"]').textContent = `${list.length} 条`;
    $("#benList").innerHTML = list.length ? list.map(i => `
      <article class="card">
        <div class="row"><span class="badge secondary">${esc(i.platform)}</span><h3>${esc(i.title)}</h3>
          <span class="spacer"></span>${stars(i.rating)}</div>
        <p><strong>${esc(i.quota)}</strong></p>
        <p class="muted">谁能领：${esc(i.eligibility)}</p>
        <div class="row">${(i.tags||[]).map(t=>`<span class="badge">${esc(t)}</span>`).join("")}
          <span class="badge secondary">核实于 ${esc(i.verifiedAt||"")}</span></div>
        <p class="muted small">${i.deadline ? "截止 "+esc(i.deadline) : "长期活动，未公布截止日期"}</p>
        ${i.detail?`<p class="muted small">${esc(i.detail)}</p>`:""}
        <div class="row" style="margin-top:auto">
          <a class="btn primary" href="${esc(i.claimUrl)}" target="_blank" rel="noopener">去领取 ↗</a>
          <span class="muted small">${i.isOfficial?"官方来源":"第三方来源"}</span><span class="spacer"></span>
          <button class="btn ${state.fav[i.key]?"on":""}" data-act="fav" data-key="${esc(i.key)}">${state.fav[i.key]?"★ 已收藏":"☆ 收藏"}</button>
          <button class="btn ${state.claimed[i.key]?"on":""}" data-act="claimed" data-key="${esc(i.key)}">${state.claimed[i.key]?"✓ 已领":"已领"}</button>
        </div></article>`).join("")
      : `<div class="empty">没有符合条件的条目，换个筛选试试。</div>`;
  };
  const rerun = bindFilter("ben", draw);
  $("#benChips").addEventListener("click", e => {
    const b = e.target.closest("[data-f]"); if (!b) return;
    flags[b.dataset.f] = !flags[b.dataset.f]; b.classList.toggle("on", flags[b.dataset.f]); rerun();
  });
  $("#benList").addEventListener("click", e => {
    const b = e.target.closest("[data-act]"); if (!b) return;
    toggle(b.dataset.act, b.dataset.key); rerun();
  });
  draw("all", "");
}

/* ---------- AI工具雷达 ---------- */
const VERDICT_BADGE = {"值得试":"green","观望":"amber","跳过":"secondary"};
async function renderTools(){
  const el = $("#view-tools"); const d = await load("ai-tools");
  const cats = [...new Set(d.items.map(i=>i.category))];
  el.innerHTML = `<h1>AI工具雷达</h1><p class="sub">收录 ${d.count} 个 · 值得试 ${d.items.filter(i=>i.verdict==="值得试").length} 个 · Muse 版每天 09:00 扫描</p>
    ${filterBar("tools", [["all","全部"], ...cats.map(c=>[c,c]), ["mine","我的"]])}
    <div class="toolbar"><button class="chip" id="toolFree">只看有免费额度</button></div>
    <div class="grid grid-2" id="toolList"></div>`;
  let freeOnly = false;
  const draw = (cat, q) => {
    const list = d.items.filter(i =>
      (cat==="all" || (cat==="mine" ? (state.fav[i.key]||state.tried[i.key]) : i.category===cat)) &&
      (!freeOnly || i.hasFree) &&
      match(q, i.name, i.vendor, i.summary, i.highlight, i.category));
    document.querySelector('[data-count="tools"]').textContent = `${list.length} 个`;
    $("#toolList").innerHTML = list.length ? list.map(i => `
      <article class="card">
        <div class="row"><h3>${esc(i.name)}</h3>${i.vendor?`<span class="muted small">${esc(i.vendor)}</span>`:""}
          <span class="spacer"></span>${stars(i.rating)}</div>
        <p>${esc(i.summary)}</p><p class="muted">${esc(i.highlight)}</p>
        <div class="row"><span class="badge ${VERDICT_BADGE[i.verdict]||"secondary"}">${esc(i.verdict)}</span>
          <span class="badge secondary">${esc(i.category)}</span>
          ${i.hasFree?'<span class="badge green">有免费额度</span>':""}
          <span class="muted small">${esc(i.pricing||"")}${i.releasedAt?" · 发布 "+esc(i.releasedAt):""}</span></div>
        ${i.detail?`<p class="muted small">${esc(i.detail)}</p>`:""}
        <div class="row" style="margin-top:auto">
          <a class="btn primary" href="${esc(i.officialUrl||i.sourceUrl)}" target="_blank" rel="noopener">去看看 ↗</a>
          <span class="muted small">${i.isOfficial?"官方链接":"第三方来源"}</span><span class="spacer"></span>
          <button class="btn ${state.fav[i.key]?"on":""}" data-act="fav" data-key="${esc(i.key)}">${state.fav[i.key]?"★ 已收藏":"☆ 收藏"}</button>
          <button class="btn ${state.tried[i.key]?"on":""}" data-act="tried" data-key="${esc(i.key)}">${state.tried[i.key]?"✓ 已试":"已试"}</button>
        </div></article>`).join("")
      : `<div class="empty">没有符合条件的工具，换个筛选试试。</div>`;
  };
  const rerun = bindFilter("tools", draw);
  $("#toolFree").addEventListener("click", e => { freeOnly = !freeOnly; e.target.classList.toggle("on", freeOnly); rerun(); });
  $("#toolList").addEventListener("click", e => {
    const b = e.target.closest("[data-act]"); if (!b) return;
    toggle(b.dataset.act, b.dataset.key); rerun();
  });
  draw("all", "");
}

/* ---------- 创业灵感库 ---------- */
async function renderIdeas(){
  const el = $("#view-ideas"); const d = await load("ideas");
  const dirs = Object.entries(d.items.reduce((a,i)=>{
    const x = a[i.direction] ||= {n:0,last:""}; x.n++;
    if (i.sourceDate > x.last) x.last = i.sourceDate; return a;
  },{})).sort((a,b)=>b[1].n-a[1].n || b[1].last.localeCompare(a[1].last));
  const max = dirs[0]?.[1].n || 1;
  el.innerHTML = `<h1>创业灵感库</h1><p class="sub">已存 ${d.count} 条 · 每天 20:30 归档热点灵感，每周一主动挖掘（Muse 版）</p>
    <div class="headline-card heat-card"><div class="row"><h3 style="margin:0">方向热度榜</h3><span class="muted small">点方向筛选，再点取消</span></div>
      <div class="heat-chips">${dirs.map(([dir,x])=>`<button class="heat-chip" data-dir="${esc(dir)}" title="最近 ${esc(x.last)}">
        <span>${esc(dir)}</span><span class="heat-count num">${x.n}</span>
        <span class="heat-mini"><span style="width:${x.n/max*100}%"></span></span></button>`).join("")}</div>
    </div>
    ${filterBar("ideas", [["all","全部方向"], ...dirs.map(([dir])=>[dir,dir])])}
    <div class="grid grid-2" id="ideaList"></div>`;
  const draw = (cat, q) => {
    const list = d.items.filter(i => (cat==="all" || i.direction===cat) &&
      match(q, i.name, i.entry, i.audience, i.direction));
    document.querySelector('[data-count="ideas"]').textContent = `${list.length} 条`;
    $("#ideaList").innerHTML = list.length ? list.map(i => {
      const st = state.ideaStatus[i.key] || "";
      return `<article class="card">
        <div class="row"><h3>${esc(i.name)}</h3><span class="spacer"></span>
          <span class="badge secondary">${esc(i.direction)}</span></div>
        <p class="kv"><b>切入点</b>${esc(i.entry)}</p>
        <p class="kv"><b>谁会买</b>${esc(i.audience)}</p>
        <p class="kv"><b>为什么是现在</b>${esc(i.whyNow)}</p>
        <p class="kv"><b>先怎么验证</b>${esc(i.validate)}</p>
        <p class="kv"><b>主要风险</b>${esc(i.risk)}</p>
        <div class="row" style="margin-top:auto">
          <span class="muted small">${esc(i.sourceDate)} · ${esc(i.source)}</span><span class="spacer"></span>
          <button class="btn ${state.fav[i.key]?"on":""}" data-act="fav" data-key="${esc(i.key)}">${state.fav[i.key]?"★":"☆"}</button>
          ${["观察中","验证中","已放弃"].map(s=>`<button class="chip ${st===s?"on":""}" data-status="${s}" data-key="${esc(i.key)}">${s}</button>`).join("")}
        </div></article>`;
    }).join("") : `<div class="empty">没有符合条件的灵感，换个方向试试。</div>`;
  };
  const rerun = bindFilter("ideas", draw);
  const chips = el.querySelectorAll(".heat-chip");
  const syncChips = cat => chips.forEach(c => c.classList.toggle("on", c.dataset.dir === cat));
  document.querySelector('[data-tabs="ideas"]').addEventListener("click", e => {
    const b = e.target.closest("button"); if (b) syncChips(b.dataset.cat);
  });
  chips.forEach(r => r.addEventListener("click", () => {
    const target = r.classList.contains("on") ? "all" : r.dataset.dir;
    const b = document.querySelector(`[data-tabs="ideas"] button[data-cat="${CSS.escape(target)}"]`);
    b && b.click();
  }));
  $("#ideaList").addEventListener("click", e => {
    const fav = e.target.closest("[data-act='fav']");
    const st = e.target.closest("[data-status]");
    if (fav) { toggle("fav", fav.dataset.key); rerun(); }
    if (st) {
      const k = st.dataset.key;
      state.ideaStatus[k] = state.ideaStatus[k] === st.dataset.status ? "" : st.dataset.status;
      if (!state.ideaStatus[k]) delete state.ideaStatus[k];
      save(); rerun();
    }
  });
  draw("all", "");
}

/* ---------- 板块轮动 · 炒作年历 ---------- */
const RATING_BADGE = {"强":"dark","中":"amber","弱":"secondary"};
function calDetail(m, legend){
  return `<div class="row"><span class="cal-month-num num">${m.month}月</span><h3>${esc(m.theme)}</h3>
      <span class="badge ${RATING_BADGE[m.rating]||"secondary"}">真实性 ${esc(m.rating)}</span>
      <span class="muted small">${esc(legend[m.rating]||"")}</span></div>
    <p class="kv"><b>核心逻辑</b>${esc(m.logic)}</p>
    <div class="row">${m.focus.map(f=>`<span class="badge">${esc(f)}</span>`).join("")}</div>
    <p class="kv"><b>评级依据</b>${esc(m.basis)}</p>
    <p class="kv"><b>风险提醒</b>${esc(m.risk)}</p>`;
}
async function renderCalendar(){
  const el = $("#view-calendar"); const d = await load("calendar");
  const curIdx = new Date().getMonth();
  const cur = d.months[curIdx], next = d.months[(curIdx+1)%12];
  el.innerHTML = `<h1>${esc(d.title)}</h1><p class="sub">${esc(d.subtitle)}</p>
    <div class="headline-card cal-hero">
      <p class="decision-eyebrow">本月重点 · ${cur.month}月</p>
      <p class="headline">${esc(cur.theme)} <span class="badge ${RATING_BADGE[cur.rating]||"secondary"}">真实性 ${esc(cur.rating)}</span></p>
      <p>${esc(cur.logic)}</p>
      <div class="row">${cur.focus.map(f=>`<span class="badge">${esc(f)}</span>`).join("")}</div>
      <p class="muted small">下月预告：${next.month}月 · ${esc(next.theme)}（真实性 ${esc(next.rating)}）——${esc(next.logic)}</p>
    </div>
    <div class="cal-grid">${d.months.map((m,i)=>`
      <button class="cal-cell${i===curIdx?" current":""}${i===curIdx?" selected":""}" data-month="${i}"
        aria-label="${m.month}月 ${esc(m.theme)}，真实性${esc(m.rating)}">
        <span class="cal-cell-top"><span class="num">${m.month}月</span>
        ${i===curIdx?'<span class="badge dark">本月</span>':`<span class="badge ${RATING_BADGE[m.rating]||"secondary"}">${esc(m.rating)}</span>`}</span>
        <span class="cal-cell-theme">${esc(m.theme)}</span>
      </button>`).join("")}</div>
    <article class="card cal-detail" id="calDetail">${calDetail(cur, d.ratingLegend)}</article>
    <p class="muted small" style="margin-top:16px">${esc(d.disclaimer)}</p>`;
  const cells = el.querySelectorAll(".cal-cell");
  cells.forEach(c => c.addEventListener("click", () => {
    cells.forEach(x => x.classList.toggle("selected", x === c));
    $("#calDetail").innerHTML = calDetail(d.months[Number(c.dataset.month)], d.ratingLegend);
  }));
}

/* ---------- 全市场选股雷达 ---------- */
const VOTE_BADGE = {"1":"signal signal-bull","0":"signal signal-neutral","-1":"signal signal-bear"};
const VOTE_LABEL = {"1":"偏多","0":"中性","-1":"偏空"};
function scoreBar(label, val, full){
  const pct = Math.max(0, Math.min(100, val / full * 100));
  return `<div class="score-row"><span class="score-label">${label}</span>
    <span class="score-track"><span class="score-fill" style="width:${pct}%"></span></span>
    <span class="num score-val">${fmt(val,1)}/${full}</span></div>`;
}
function stockCard(c, rank){
  const s = c.scores, votes = c.tech?.groupVotes || {};
  const capm = c.capm, ddm = c.ddm;
  return `<article class="card stock-card">
    <div class="row"><span class="rank-badge num">${rank}</span><h3>${esc(c.name)}</h3>
      <span class="muted small num">${esc(c.code)}</span>
      ${c.industry ? `<span class="badge secondary">${esc(c.industry)}</span>` : ""}
      <span class="spacer"></span>
      <span class="big-num num">${fmt(c.price)}</span>
      <span class="num chg ${c.changePct>0?"up":c.changePct<0?"down":"muted"}">${c.changePct>0?"▲":c.changePct<0?"▼":"—"} ${sign(c.changePct)}</span></div>
    <div class="row"><span class="badge signal-lg ${c.totalScore>=60?"signal-bull":c.totalScore>=45?"signal-neutral":"signal-bear"}">总分 ${fmt(c.totalScore,1)}</span>
      <span class="muted small num">PE ${fmt(c.peTtm,1)} · PB ${fmt(c.pb)} · ROE ${fmt(c.roe,1)}% · 市值 ${fmt(c.marketCapYi,0)}亿</span></div>
    ${scoreBar("价值", s.value, 30)}${scoreBar("质量", s.quality, 25)}
    ${scoreBar("成长", s.growth, 20)}${scoreBar("技术", s.tech, 15)}
    ${c.riskDeduction ? `<p class="risk-line">风险扣分 −${fmt(c.riskDeduction,1)}</p>` : ""}
    <p class="kv"><b>入选理由</b>${c.reasons.map(esc).join("；")}</p>
    <p class="kv"><b>风险提示</b>${c.riskNotes.map(esc).join("；")}</p>
    <div class="row">${Object.entries(votes).map(([g,v]) =>
      `<span class="badge ${v==null?"secondary":VOTE_BADGE[String(v)]}">${g} ${v==null?"—":VOTE_LABEL[String(v)]}</span>`).join("")}</div>
    <details class="tech-details"><summary>分项与指标细节</summary>
      <div class="tech-meta num">
        <span>毛利率 ${fmt(c.grossMargin,1)}%</span><span>营收同比 ${fmt(c.revGrowth,1)}%</span>
        <span>净利同比 ${fmt(c.profitGrowth,1)}%</span><span>资产负债率 ${fmt(c.debtRatio,1)}%</span>
        <span>换手 ${fmt(c.turnoverPct)}%</span><span>成交额 ${fmt(c.amountYi)}亿</span>
        ${c.missing?.length ? `<span>缺失字段：${esc(c.missing.join("、"))}（该项记0）</span>` : ""}
      </div>
      ${capm ? `<p class="kv"><b>CAPM</b>Beta ${fmt(capm.beta,2)} · Alpha年化 ${fmt(capm.alphaAnnualPct,1)}% · 年化波动 ${fmt(capm.volAnnualPct,1)}% · 期望收益 ${fmt(capm.expectedReturnPct,1)}%（Rf与溢价为假设值）</p>` : ""}
      ${ddm?.applicable
        ? `<p class="kv"><b>DDM</b>近12月股息 ${fmt(ddm.trailing12mDividend,2)}元（股息率 ${fmt(ddm.dividendYieldPct,1)}%）· 价值区间 g0% ${fmt(ddm.values.g0)} / g2% ${fmt(ddm.values.g2)} / g4% ${fmt(ddm.values.g4)} 元 · g2档较现价 ${ddm.vsPricePct>0?"+":""}${fmt(ddm.vsPricePct,1)}%</p>`
        : `<p class="kv"><b>DDM</b>${esc(ddm?.reason || "不适用")}</p>`}
      <div class="tech-meta">${Object.entries(c.tech?.indicators || {}).map(([n,i]) =>
        `<span>${n} ${i.value==null?"":fmt(i.value)} ${esc(i.note)}</span>`).join("")}</div>
    </details></article>`;
}
async function renderStocks(){
  const el = $("#view-stocks"); const d = await load("stocks");
  const p = d.portfolio;
  el.innerHTML = `<h1>全市场选股雷达</h1>
    <p class="sub">${esc(d.tradeDate)} · ${esc(d.dataNote)} · ${esc(d.universe.scope)} · 财务 ${esc(d.financeReport.reportName || "")}</p>
    <div class="decision-card decision-mixed">
      <p class="decision-eyebrow">今日结论 · 错定价候选（不是真套利）</p>
      <p class="decision-title">${esc(d.headline)}</p>
      <p class="decision-sub">扫描 ${d.universe.scanned} 只 → 过滤后 ${d.universe.poolAfterFilter} 只 → Top20。未回测验证，不构成投资建议。</p>
    </div>
    <div class="toolbar"><div class="tabs" data-tabs="stocks">
      ${[["totalScore","总分"],["value","价值"],["quality","质量"],["growth","成长"],["tech","技术"]]
        .map(([k,l],i)=>`<button data-cat="${k}" class="${i===0?"active":""}">按${l}排序</button>`).join("")}
    </div><span class="muted small" data-count="stocks"></span></div>
    <div class="grid grid-2" id="stockList"></div>
    ${p ? `<h2>组合层（Top20 假设组合）</h2>
    <article class="card">
      <p class="kv"><b>等权组合</b>Beta ${fmt(p.equalWeightBeta,2)} · 年化波动 ${fmt(p.equalWeightVolAnnualPct,1)}% · 与沪深300相关性 ${fmt(p.corrWithHs300,2)}（近${p.windowDays}日实算）</p>
      <p class="kv"><b>行业集中度</b>${p.industryCount} 个行业 · 最多 ${esc(p.topIndustry.name)} ${p.topIndustry.count} 只（${fmt(p.topIndustry.sharePct,0)}%）</p>
      <p class="kv"><b>逆波动参考权重</b>${p.riskParityWeights.map(w=>`${esc(w.name)} ${fmt(w.weightPct,1)}%`).join(" · ")}</p>
      <p class="muted small">${esc(p.note)}</p></article>` : ""}
    <details class="card method-card"><summary>方法与口径（点开看）</summary>
      <p class="kv"><b>评分</b>价值30（PE/PB全市场分位，负PE不给分）+ 质量25（ROE/毛利率）+ 成长20（营收/净利增速）+ 技术15 − 风险扣分（高换手/追高/负PE/业绩下滑/高负债/高Beta）。字段缺失记0并标注。</p>
      <p class="kv"><b>过滤</b>剔除ST、停牌、当日涨跌停、上市不足60日、成交额低于3000万。本次剔除：${Object.entries(d.universe.excluded).map(([k,v])=>`${k} ${v}`).join(" · ")}。</p>
      <p class="kv"><b>技术面</b>13指标五组投票，每组一票防重复计数：趋势 MA/MACD/JS/GDX、震荡 KDJ/RSI/WR/UOS、通道 MIKE/XS/GDX、量价 VOL/OBV、波动 ATR（只提示不投票）。GDX鬼道线无可靠通行公式，v1标注未实现、不投票。</p>
      <p class="kv"><b>理论层 · CAPM</b>E(R)=Rf+Beta×市场风险溢价。Beta用近250日对沪深300回归。Rf ${fmt(d.assumptions.riskFreeRatePct,1)}%、溢价 ${fmt(d.assumptions.marketPremiumPct,1)}% 为假设值；溢价每±1%，E(R)约±Beta%。局限：单因子、Beta不稳定。</p>
      <p class="kv"><b>理论层 · DDM</b>V=D1/(r−g)，只对稳定分红股适用，g取0%/2%/4%三档。局限：对g极敏感，不分红股不适用。</p>
      <p class="kv"><b>理论层 · 资产组合</b>v1给等权组合Beta/波动/相关性与逆波动权重。有效前沿/均值方差优化列二期：收益估计误差大，需收缩估计。</p>
      <p class="kv"><b>三大坑</b>未来函数（财报按披露日）、幸存者偏差（退市股未纳入）、交易摩擦（T+1/涨跌停/滑点未计）。</p>
      <p class="muted small">${esc(d.source)}。${esc(d.disclaimer)}</p>
    </details>`;
  const draw = cat => {
    const list = [...d.candidates].sort((a,b) =>
      cat === "totalScore" ? b.totalScore - a.totalScore
                           : b.scores[cat] - a.scores[cat]);
    document.querySelector('[data-count="stocks"]').textContent = `${list.length} 只候选`;
    $("#stockList").innerHTML = list.map((c,i) => stockCard(c, i+1)).join("");
  };
  document.querySelector('[data-tabs="stocks"]').addEventListener("click", e => {
    const b = e.target.closest("button"); if (!b) return;
    document.querySelectorAll('[data-tabs="stocks"] button')
      .forEach(x => x.classList.toggle("active", x === b));
    draw(b.dataset.cat);
  });
  draw("totalScore");
}

const RENDER = {home:renderHome, tech:renderTech, stocks:renderStocks,
                hotspots:renderHotspots, benefits:renderBenefits,
                tools:renderTools, ideas:renderIdeas, calendar:renderCalendar};
route();

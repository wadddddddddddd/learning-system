let WORLD = null;
let KP_BY_CODE = {};
const state = { current: null, filter: "all", q: "", tab: "overview", drawerKp: null, drawerCtx: null, rulesExpanded: false };
const $ = (s, el=document) => el.querySelector(s);
const esc = s => String(s == null ? "" : s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]));
const rich = s => esc(s).replace(/&lt;(\/?u)&gt;/g, "<$1>");
const fmt = n => Number(n || 0).toLocaleString("zh-CN");
const pct = v => Math.round(v * 10) / 10;
const DIM_ORDER = ["语音","词汇","语法","交际","读写"];
const BLOCK_ORDER = ["语音","词汇","语法","交际","阅读"];
const BLOCK_MARK = {"语音":"音","词汇":"词","语法":"法","交际":"交","阅读":"读"};
const LV_COLOR = {1:"#627d98", 2:"#2563a8", 3:"#6b4fc2", 4:"#b7791f"};
const DIM_DESC = {
  "语音":"字母音、长短元音、辅音连缀这类听读打底的东西",
  "词汇":"词义、词形、拼写与固定搭配",
  "语法":"词法、句法、时态这些结构规则",
  "交际":"问答对话、情景应答、功能句",
  "读写":"篇章阅读与书面表达"
};

/* ================= 信息卡：凡看起来能点的，点了就出东西 ================= */
function curStu(){
  return (WORLD && WORLD.students.find(s => s.name === state.current)) || null;
}
function closeInfo(){
  const c = $("#infoCard"); if (!c) return;
  c.classList.remove("on"); c.setAttribute("aria-hidden", "true");
  const b = $("#infoBackdrop"); if (b) b.classList.remove("on");
}
function openInfo(title, sub, bodyHtml, actions){
  const card = $("#infoCard"); if (!card) return;
  const acts = (actions || []).map((a, i) =>
    `<button class="info-btn ${a.ghost ? 'ghost' : ''}" data-infoact="${i}">${esc(a.label)}</button>`).join("");
  card.innerHTML = `<div class="info-head">
      <div><div class="info-title">${esc(title)}</div>${sub ? `<div class="info-sub">${esc(sub)}</div>` : ""}</div>
      <button class="info-close" data-infoclose="1" aria-label="关闭">×</button>
    </div>
    <div class="info-body">${bodyHtml}</div>
    ${acts ? `<div class="info-acts">${acts}</div>` : ""}`;
  card._acts = actions || [];
  card.classList.add("on"); card.setAttribute("aria-hidden", "false");
  $("#infoBackdrop").classList.add("on");
}

/* 五维 / 档位 */
function openDimInfo(dim, stu){
  const avg = (WORLD.class_overview.dim_avg || {})[dim];
  const v = stu ? (((stu.dims || []).find(x => x[0] === dim)) || [])[1] : null;
  const block = dim === "读写" ? "阅读" : dim;
  const kps = (WORLD.kp_nodes || []).filter(k => k.block === block);
  const clsName = (WORLD.rules.class_by_dim || {})[dim] || "—";
  const mine = stu ? (stu.kps || []).filter(k => k.block === block) : [];
  const chips = (stu ? mine : kps).map(k =>
    `<span class="info-chip" data-kp="${esc(k.code)}" data-student="${stu ? esc(stu.name) : ''}">${esc(k.name)}${k.rate != null ? ' · ' + k.rate + '%' : ''}</span>`
  ).join("") || `<span class="info-chip plain">这一维暂无挂载考点</span>`;
  const body = `
    <p><b>档位 1–4 不是分数，是全班名次四等分。</b>把全班在这一维上的表现从高到低排，前 25% 记 4 档，接着 3 档、2 档，后 25% 记 1 档。所以「1/4」= 这一维排在班里后四分之一。</p>
    <dl class="info-kv">
      <dt>这一维管什么</dt><dd>${esc(DIM_DESC[dim] || dim)}</dd>
      <dt>最强职业</dt><dd>${esc(clsName)}（${esc(dim)}最强即归入此职业）</dd>
      <dt>全班平均档位</dt><dd>${avg != null ? Number(avg).toFixed(2) + " / 4" : "—"}</dd>
      ${stu ? `<dt>${esc(stu.name)}</dt><dd>${v != null ? v + " / 4 档" : "未测"}</dd>` : ""}
      <dt>关联考点</dt><dd>${kps.length} 个</dd>
    </dl>
    <p style="margin-top:10px">${stu ? "他这一维的考点，点一下看知识卡 / 规则 / 题库：" : "这一维的全部考点，点一下看知识卡："}</p>
    <div class="info-chips">${chips}</div>`;
  openInfo(`${dim} · 第 ${v != null ? v : "—"} 档`,
    `5 DIMENSIONS · ${block}板块 ${kps.length} 个考点`,
    body,
    [{ label: `按 ${dim} 看全班分布`, fn: () => openDimBoard(dim), ghost: true }]);
}

function openDimBoard(dim){
  const stus = WORLD.students.map(s => ({ s, v: (((s.dims || []).find(x => x[0] === dim)) || [])[1] || 0 }));
  const groups = [4,3,2,1].map(t => ({ t, list: stus.filter(x => x.v === t).map(x => x.s.name) }));
  const html = groups.map(g => `
    <p style="margin:10px 0 4px"><b>${g.t} 档</b> · ${g.list.length} 人</p>
    <div class="info-chips">${g.list.map(n => `<span class="info-chip" data-student="${esc(n)}">${esc(n)}</span>`).join("") || '<span class="info-chip plain">暂无</span>'}</div>`
  ).join("");
  openInfo(`全班 ${dim} 档位分布`, "按名次四等分 · 点名字进他的角色面板", html,
    [{ label: "返回这一维说明", fn: () => openDimInfo(dim, curStu()), ghost: true }]);
}

/* 等级 */
function openLvInfo(lv, stu){
  const levels = WORLD.rules.levels || [];
  const dist = WORLD.totals.level_dist || {};
  const rows = levels.map(L => `<dt>Lv.${L.lv} ${esc(L.name)}</dt><dd>得分率 ${L.min}% – ${L.max}% · 全班 ${dist[String(L.lv)] || 0} 人</dd>`).join("");
  const body = `
    <p><b>等级只看诊断得分率</b>，跟题量多少无关；整卷正确率落进哪一段就是哪一级。诊断样本不足 20 题时用五维档位反推，会标「估」。</p>
    <dl class="info-kv">${rows}</dl>
    ${stu ? `<p style="margin-top:10px">${esc(stu.name)} 现在 <b>Lv.${stu.lv} ${esc(stu.lv_name)}</b>，得分率 ${pct(stu.rate)}%${stu.capped ? '，已封顶，向 85% 全能大师印记进发' : `，离 Lv.${stu.next_lv} ${esc(stu.next_lv_name)} 还差 ${pct(Math.max(0, stu.thr - stu.rate))}%（达线 ${stu.thr}%）`}。</p>` : ""}
    <p style="color:var(--muted);font-size:12.5px">想按等级看人，点下面的按钮，左侧名录会只剩这一档。</p>`;
  openInfo(`Lv.${lv} ${stu && stu.lv === lv ? stu.lv_name : (levels.find(L => L.lv === lv) || {}).name || ''}`.trim(),
    "四阶段晋级 · 阈值 45 / 60 / 75", body,
    [{ label: `名录只看 Lv.${lv}`, fn: () => { state.filter = String(lv); renderFilters(); renderRoster(); setTab("overview"); window.scrollTo({top:0,behavior:"smooth"}); toast(`左侧名录已筛到 Lv.${lv}，共 ${dist[String(lv)] || 0} 人`); } },
     { label: "看全部等级", fn: () => { state.filter = "all"; renderFilters(); renderRoster(); toast(`名录已恢复全部 ${WORLD.totals.students} 人`); }, ghost: true }]);
}

/* 职业 */
function openClsInfo(name, stu){
  const byDim = WORLD.rules.class_by_dim || {};
  const dim = Object.keys(byDim).find(d => byDim[d] === name) || "—";
  const dist = (WORLD.class_overview.cls_dist || {})[name] || 0;
  const members = WORLD.students.filter(s => s.cls && s.cls.name === name);
  const body = `
    <p><b>职业由五维里最强的那一维决定</b>，不是另算的分数。${esc(dim)}这一维最强，就归入 <b>${esc(name)}</b>；几维打平取排在前面的那一维。</p>
    <dl class="info-kv">
      <dt>对应维度</dt><dd>${esc(dim)} — ${esc(DIM_DESC[dim] || "")}</dd>
      <dt>全班人数</dt><dd>${dist} 人</dd>
      ${stu ? `<dt>${esc(stu.name)}</dt><dd>${stu.cls && stu.cls.name === name ? "属于这个职业" : "不属于这个职业"}</dd>` : ""}
    </dl>
    <p style="margin-top:10px">这个职业的人，点名字进面板：</p>
    <div class="info-chips">${members.map(s => `<span class="info-chip" data-student="${esc(s.name)}">${esc(s.name)}</span>`).join("") || '<span class="info-chip plain">暂无</span>'}</div>`;
  openInfo(name, `CLASS · ${dim}最强 · ${dist} 人`, body,
    [{ label: `看 ${dim} 档位分布`, fn: () => openDimBoard(dim), ghost: true }]);
}

/* 数据源 */
function openSourcesInfo(){
  const src = WORLD.sources || [];
  const ok = src.filter(s => s.status === "connected").length;
  const rows = src.map(s => `<dt>${esc(s.name)}</dt><dd style="font-weight:500">${s.status === "connected" ? "已连接" : "未连接"} · ${fmt(s.records || 0)} 条 · ${esc(s.modified || "")}</dd>`).join("");
  openInfo(`数据源 ${ok}/${src.length} 已连接`, "本地教学资料实时接入 · 点「重新扫描数据」可刷新",
    `<p>系统启动时把下面这些文件全读一遍再算 ${WORLD.totals.students} 个人的状态，任何一个没连上都会让页面变空。</p><dl class="info-kv">${rows}</dl>`);
}

/* 经验槽四项 */
function openExpInfo(kind, stu){
  const map = {
    n: ["卷面题数", "这次成长卷一共多少题，是晋级的计算分母。"],
    expmax: ["本卷满 EXP", "整卷全对能拿到的经验总量。基础题 10 EXP、进阶题 20 EXP、挑战题 30 EXP，答对才计入。"],
    passexp: ["达线 EXP", "要晋到下一级至少要拿到的经验，由达线得分率换算而来。"],
    curexp: ["诊断折算", "按这次卷面的实际得分率折算出来的经验，等于「本卷满 EXP × 得分率」。"],
  }[kind] || ["说明", "—"];
  const body = `<p><b>${esc(map[0])}</b>：${esc(map[1])}</p>
    ${stu ? `<dl class="info-kv">
      <dt>卷面题数</dt><dd>${stu.n} 题</dd>
      <dt>本卷满 EXP</dt><dd>${stu.exp_max}</dd>
      <dt>达线 EXP</dt><dd>${stu.pass_exp || "—"}</dd>
      <dt>诊断折算</dt><dd>${stu.cur_exp} EXP</dd>
      <dt>本次得分率</dt><dd>${pct(stu.rate)}%</dd>
    </dl>` : ""}`;
  openInfo(map[0], "EXP · 经验槽", body);
}

/* 任务 */
function openQuestInfo(stu){
  if (!stu) return;
  const body = `
    <p>任务按这个人的状态自动生成，三条串起来正好是「本次晋级 → 补最弱 → 开下一张地图」。</p>
    <dl class="info-kv">
      <dt>主线 · 卷面晋档</dt><dd>答对 ${stu.need_right}/${stu.n} 题（≥ ${stu.thr}%）${stu.capped ? "，冲击 85% 全能大师印记" : `，晋 Lv.${stu.next_lv}`}</dd>
      <dt>副本 · 最弱考点</dt><dd>${esc(stu.dungeon || "—")}${stu.dungeon_code ? "（" + esc(stu.dungeon_code) + "）" : ""} · 当前 ${pct(stu.rate)}%</dd>
      <dt>解锁 · 下一张地图</dt><dd>${esc(stu.unlock || "—")}${stu.unlock_code ? "（" + esc(stu.unlock_code) + "）" : ""}</dd>
    </dl>
    <p style="margin-top:10px">点考点直接开知识卡：</p>
    <div class="info-chips">
      ${stu.dungeon_code ? `<span class="info-chip" data-kp="${esc(stu.dungeon_code)}" data-student="${esc(stu.name)}">${esc(stu.dungeon || stu.dungeon_code)}</span>` : ""}
      ${stu.unlock_code ? `<span class="info-chip" data-kp="${esc(stu.unlock_code)}" data-student="${esc(stu.name)}">${esc(stu.unlock || stu.unlock_code)}</span>` : ""}
      ${(stu.next_kps || []).map(k => `<span class="info-chip" data-kp="${esc(k.code)}" data-student="${esc(stu.name)}">${esc(k.name)}</span>`).join("")}
    </div>`;
  openInfo("本次任务怎么来的", `${esc(stu.name)} · 按个人状态生成`, body);
}

/* 数据管线里的世界状态卡 */
const PIPE_INFO = {
  "班级": "这套看板挂在哪个班。数据从本地教学资料里的班级目录读，可在 data/teaching.json 配置根目录与班级。",
  "数据根目录": "系统启动时从这个目录往下扫：诊断卷、题池、题库、知识库、成长记录。资料目录未配置或不可用时，扫描结果会是 0。",
  "题库 / 题池": "题库＝全量题目仓库，按考点挂在知识卡里，谁都能查；题池＝千人千卷生成的个人卷原题，只属于某一个人。",
  "知识库规则 / 知识卡": "规则＝某个考点下一条条能直接念给学生听的细则；知识卡＝把规则、常见题型、例词、模板压成一张卡。",
  "题库覆盖考点": "题库里查得到题的考点，占全部知识点的比例。没覆盖的考点点开只有规则、没有例题。",
  "题池覆盖考点": "千人千卷题池覆盖到的考点数。题池只存个人卷原题，所以比题库窄很多。",
  "等级分布": "全班按诊断得分率落进 Lv.1–Lv.4 的人数。去班级总览点等级条，就能按档筛人。",
  "战报覆盖 / 估算人数": "有卷尾战报的人（决定讲评时每人印几行作答区），以及诊断样本不足、只能估算等级的人数。"
};
function openPipeInfo(el){
  const k = ((el.querySelector(".k") || {}).textContent || "").trim();
  const v = ((el.querySelector(".v") || {}).textContent || "").trim();
  openInfo(k || "世界状态", v, `<p>${esc(PIPE_INFO[k] || "这个指标来自本次扫描的结果。")}</p>
    <dl class="info-kv"><dt>当前值</dt><dd>${esc(v)}</dd></dl>`);
}

/* 手札全文 */
function openTipInfo(stu){
  if (!stu || !stu.tip) { openInfo("冒险者手札", "TIP", `<p>这个人暂时没有专属小贴士。</p>`); return; }
  const t = stu.tip;
  const body = `<p>${esc(t.tip || "")}</p>
    <dl class="info-kv">
      ${t.kp_name || t.kp ? `<dt>命中考点</dt><dd>${esc(t.kp_name || t.kp)}</dd>` : ""}
      ${t.rate ? `<dt>该考点正确率</dt><dd>${t.rate}%</dd>` : ""}
      ${t.n ? `<dt>测过</dt><dd>${t.n} 题</dd>` : ""}
      <dt>来源</dt><dd>知识点知识库 · 通用规则模板</dd>
    </dl>`;
  openInfo("冒险者手札", `${esc(stu.name)} · 专属小贴士`, body,
    t.kp || t.kp_name ? [{ label: "打开这个考点的知识卡", fn: () => openDrawer(stu.kp_code || t.kp, stu.name), ghost: true }] : []);
}

let toastTimer = null;
function toast(msg, ms=3200){
  const el = $("#toast"); if (!el) return;
  el.textContent = msg; el.classList.add("show");
  clearTimeout(toastTimer); toastTimer = setTimeout(() => el.classList.remove("show"), ms);
}

async function load(force){
  const btn = $("#btnRefresh");
  btn.disabled = true; btn.textContent = force ? "扫描中…" : "重新扫描数据";
  const t0 = performance.now();
  try {
    const r = await fetch("/api/rpg/state" + (force ? "?refresh=1" : ""));
    if (!r.ok) throw new Error("HTTP " + r.status);
    WORLD = await r.json();
    KP_BY_CODE = {};
    (WORLD.kp_nodes || []).forEach(k => { KP_BY_CODE[k.code] = k; });
    if (!state.current) state.current = null;
    renderAll();
    if (force) {
      const sec = ((performance.now() - t0) / 1000).toFixed(1);
      toast(`已重新扫描本地资料：${WORLD.totals.students} 名学生 · ${WORLD.totals.sources_connected}/${WORLD.totals.sources_total} 数据源 · ${sec}s`);
    }
  } catch (e) {
    if (WORLD) {
      toast("扫描失败：" + e.message + "（仍显示上一次数据）", 4200);
    } else {
      document.querySelector(".app").innerHTML = `<div class="boot-error"><h2>暂时连不上成长 RPG 服务</h2>
        <p>这个页面要由学习系统提供数据。请先启动本机服务（<code>python server.py</code>），再打开 <code>/rpg.html</code>。</p>
        <p style="color:#627d98;font-size:12px">如果服务已启动，请确认地址栏与启动日志里的地址一致。</p></div>`;
    }
  } finally {
    btn.disabled = false; btn.textContent = "重新扫描数据";
  }
}

function renderAll(){
  const t = WORLD.totals;
  $("#subTitle").textContent = `${WORLD.class_name} · 本地教学资料实时接入`;
  $("#engText").textContent = `系统在线 · ${t.sources_connected}/${t.sources_total} 数据源已连接`;
  $("#engDot").style.background = t.sources_connected === t.sources_total ? "var(--green)" : "var(--amber)";
  $("#scanTime").textContent = "最近扫描 " + (WORLD._served_at || WORLD.generated_at.slice(11, 19));
  $("#summary").innerHTML = `
    <div class="sum-card" data-sum="students" title="点一下：去左边名录找学生（滚回顶部搜索框）"><div class="k">STUDENTS</div><div class="v">${t.students}<small>名冒险者</small></div></div>
    <div class="sum-card" data-sum="kp" title="点一下：看全部 ${t.kp_nodes} 个知识点，再点任意一条看知识卡"><div class="k">SKILL NODES</div><div class="v">${t.kp_nodes}<small>个知识点</small></div></div>
    <div class="sum-card" data-sum="bank" title="点一下：说明总题库怎么按考点查"><div class="k">QUESTION BANK</div><div class="v">${fmt(t.question_bank)}<small>道题</small></div></div>
    <div class="sum-card" data-sum="pool" title="点一下：说明千人千卷题池在哪看"><div class="k">ARENA POOL</div><div class="v">${t.pool_questions}<small>题池</small></div></div>
    <div class="sum-card" data-sum="history" title="点一下：跳到「数据管线 / 规则」看成长记录"><div class="k">HISTORY</div><div class="v">${WORLD.history.length}<small>条成长记录</small></div></div>`;
  renderFilters();
  renderRoster();
  renderView();
  if (state.drawerKp) { if (KP_BY_CODE[state.drawerKp]) renderDrawer(); else closeDrawer(); }
}

function renderFilters(){
  const opts = [["all","全部"],["1","Lv.1"],["2","Lv.2"],["3","Lv.3"],["4","Lv.4"]];
  $("#filters").innerHTML = opts.map(([v,lab]) => `<button class="fbtn ${state.filter===v?'on':''}" data-v="${v}">${lab}</button>`).join("");
  $("#filters").querySelectorAll(".fbtn").forEach(b => b.addEventListener("click", () => { state.filter = b.dataset.v; renderFilters(); renderRoster(); }));
}
$("#search").addEventListener("input", e => { state.q = e.target.value.trim(); renderRoster(); });
$("#btnRefresh").addEventListener("click", () => load(true));
$("#tabs").querySelectorAll(".tab-tabs").forEach(b => b.addEventListener("click", () => setTab(b.dataset.tab)));

function setTab(tab){
  state.tab = tab;
  if (tab === "panel" && !state.current && WORLD) state.current = WORLD.students[0]?.name || null;
  $("#tabs").querySelectorAll(".tab-tabs").forEach(x => x.classList.toggle("on", x.dataset.tab === tab));
  renderRoster();
  renderView();
}
function gotoStudent(name){
  state.current = name;
  state.filter = "all"; state.q = "";
  const si = $("#search"); if (si) si.value = "";
  renderFilters();
  setTab("panel");
  window.scrollTo({top:0, behavior:"smooth"});
}

function renderRoster(){
  const list = WORLD.students.filter(s => {
    if (state.filter !== "all" && s.lv !== Number(state.filter)) return false;
    if (state.q && !(s.name.includes(state.q) || String(s.sid).includes(state.q))) return false;
    return true;
  });
  $("#rostCount").textContent = `${list.length}/${WORLD.students.length}`;
  $("#rostList").innerHTML = list.map(s => `
    <div class="rost-item ${s.name === state.current ? "on" : ""}" data-name="${esc(s.name)}">
      <div class="avatar">${esc(s.name.slice(0,1))}</div>
      <div class="rost-meta">
        <div class="rost-name">${esc(s.name)}</div>
        <div class="rost-sub">${esc(s.group)} · ${esc(s.dungeon || "—")}</div>
      </div>
      <span class="rost-lv l${s.lv} clickable" data-level="${s.lv}" title="点一下：名录只看 Lv.${s.lv}">Lv.${s.lv}</span>
    </div>`).join("") || `<div class="empty-note" style="padding:12px">没有匹配的冒险者</div>`;
  $("#rostList").querySelectorAll(".rost-item").forEach(el => el.addEventListener("click", (ev) => {
    if (ev.target.closest("[data-level]")) return;   // 点徽章只筛等级，不切换学生
    state.current = el.dataset.name;
    setTab("panel");
    window.scrollTo({top:0, behavior:"smooth"});
  }));
}

/* ================= 班级总览 ================= */
function renderOverview(){
  const ov = WORLD.class_overview || {weak_kps: [], cls_dist: {}, untested_students: []};
  const t = WORLD.totals;
  const total = t.students || 1;
  const lvNames = {1:"Lv.1 起步", 2:"Lv.2 筑基", 3:"Lv.3 进阶", 4:"Lv.4 冲刺"};
  const lvRows = [1,2,3,4].map(lv => {
    const n = t.level_dist[String(lv)] || 0;
    const w = Math.round(n / total * 100);
    return `<div class="lv-bar-row" data-level="${lv}" title="点击查看 Lv.${lv} 的学生">
      <span class="lv-bar-name">${lvNames[lv]}</span>
      <span class="lv-bar-track"><span class="lv-bar-fill" style="width:${w}%;background:${LV_COLOR[lv]}"></span></span>
      <span class="lv-bar-num">${n}<small>人</small></span></div>`;
  }).join("");
  const classOrder = ["音律游侠","词汇猎人","语法术士","交际骑士","书页贤者"];
  const clsRows = classOrder.map(nm => {
    const n = (ov.cls_dist || {})[nm] || 0;
    const w = Math.round(n / total * 100);
    return `<div class="cls-row clickable" data-cls="${esc(nm)}" title="点一下：看这个职业怎么来的、班里有谁"><span class="cls-name">${esc(nm)}</span>
      <span class="cls-track"><span class="cls-fill" style="width:${w}%"></span></span>
      <span class="cls-num">${n}</span></div>`;
  }).join("");
  const weak = ov.weak_kps || [];
  const weakRows = weak.map((k, i) => {
    const col = k.avg_rate < 60 ? "var(--red)" : (k.avg_rate < 85 ? "var(--blue)" : "var(--green)");
    const kpNode = KP_BY_CODE[k.code];
    const grade = kpNode && kpNode.grade ? " · " + esc(kpNode.grade) : "";
    return `<div class="weak-row" data-kp="${esc(k.code)}" title="点击查看知识卡 / 规则 / 题库 / 题池">
      <span class="weak-rank">${String(i + 1).padStart(2, "0")}</span>
      <span class="weak-kp"><b>${esc(k.name)}</b><span>${esc(k.code)} · ${esc(k.block)}${grade}</span></span>
      <span class="weak-bar"><span class="weak-track"><span class="weak-fill" style="width:${k.avg_rate}%;background:${col}"></span></span><span class="weak-num" style="color:${col}">${k.avg_rate}%</span></span>
      <span class="weak-cell weak-hide">${k.danger} 人</span>
      <span class="weak-cell weak-hide">${k.tested} 人</span>
      <span class="weak-cell weak-hide"><span class="chip-mini">题池 ${k.pool_count}</span><span class="chip-mini">题库 ${k.bank_count}</span></span>
    </div>`;
  }).join("") || `<div class="empty-note">暂无足够诊断数据。</div>`;
  const focus = WORLD.students.filter(s => s.tested_count > 0).sort((a, b) => a.rate - b.rate).slice(0, 6);
  const focusRows = focus.map(s => `<div class="focus-row" data-student="${esc(s.name)}">
      <span class="avatar" style="width:28px;height:28px;font-size:12px">${esc(s.name.slice(0, 1))}</span>
      <span class="focus-meta"><span class="focus-name">${esc(s.name)}</span><span class="focus-sub">Lv.${s.lv} ${esc(s.lv_name)} · 主副本「${esc(s.dungeon || "—")}」 · 待攻克 ${s.danger_count} 个考点</span></span>
      <span class="focus-rate">${pct(s.rate)}%</span></div>`).join("");
  const untested = (ov.untested_students || []).map(nm => `<span class="name-chip" data-student="${esc(nm)}">${esc(nm)}</span>`).join("");
  const weakest = weak[0];
  const ranked = WORLD.students.filter(s => s.tested_count > 0).sort((a, b) => b.rate - a.rate);
  const strongest = ranked[0];
  $("#view").innerHTML = `
    <section class="ov-hero panel">
      <div>
        <div class="eyebrow">CLASS OVERVIEW · 本地资料 ${t.sources_connected}/${t.sources_total} 已连接</div>
        <h2>${esc(WORLD.class_name)} · 班级总览</h2>
        <div class="ov-lead">共 <b>${t.students}</b> 名冒险者，其中 <b>${ov.tested_students}</b> 人有题级诊断。${weakest ? `当前最弱考点是 <button class="linkbtn" data-kp="${esc(weakest.code)}">${esc(weakest.name)}（平均 ${weakest.avg_rate}%）</button>，` : ""}最高得分率 <b>${strongest ? esc(strongest.name) + " " + pct(strongest.rate) + "%" : "—"}</b>。系统已接入知识库、总题库和千人千卷题池，点击任意考点可以看知识卡、规则、题库样例和题池原题。</div>
      </div>
      <button class="btn ghost" data-tabbtn="pipeline">查看数据管线 →</button>
    </section>
    <div class="grid">
      <section class="panel">
        <h3 class="cardtitle">等级分布 <span class="kicker">LEVELS</span><small>点击等级查看对应学生</small></h3>
        <div class="bar-list">${lvRows}</div>
      </section>
      <section class="panel">
        <h3 class="cardtitle">职业分布 <span class="kicker">CLASSES</span><small>按五维最强一维导出</small></h3>
        <div class="bar-list">${clsRows}</div>
      </section>
      <section class="panel span2">
        <h3 class="cardtitle">班级薄弱考点排行 <span class="kicker">WEAK POINTS</span><small>测过 ≥3 人 · 点击任意一行查看知识卡 / 规则 / 题库 / 题池</small></h3>
        <div class="weak-head"><span>#</span><span>考点</span><span>班级平均正确率</span><span>待攻克</span><span>已测</span><span>可用资源</span></div>
        ${weakRows}
      </section>
      <section class="panel">
        <h3 class="cardtitle">需要关注的学生 <span class="kicker">FOCUS</span><small>按诊断得分率升序</small></h3>
        <div class="bar-list" style="gap:2px">${focusRows || `<div class="empty-note">暂无诊断数据。</div>`}</div>
      </section>
      <section class="panel">
        <h3 class="cardtitle">数据覆盖 <span class="kicker">COVERAGE</span><small>系统体检</small></h3>
        <div class="cov-line"><span>题级诊断样本</span><b>${ov.tested_students}/${t.students} 人</b></div>
        <div class="cov-line"><span>知识点被总题库覆盖</span><b>${ov.kp_covered_by_bank}/${t.kp_nodes} 个</b></div>
        <div class="cov-line"><span>知识点被题池覆盖</span><b>${ov.kp_covered_by_pool}/${t.kp_nodes} 个</b></div>
        <div class="cov-line"><span>知识卡 / 规则明细</span><b>${t.kb_cards} 张 / ${fmt(t.kb_rules)} 条</b></div>
        <div class="cov-line"><span>总题库 / 题池</span><b>${fmt(t.question_bank)} / ${t.pool_questions} 题</b></div>
        ${untested ? `<div class="cov-block">待补诊断（${(ov.untested_students || []).length} 人，等级为估算）：<br>${untested}</div>` : ""}
      </section>
    </div>`;
}

/* ================= 知识点详情抽屉 ================= */
function openDrawer(code, ctx){
  if (!KP_BY_CODE[code]) return;
  state.drawerKp = code;
  state.drawerCtx = ctx || null;
  state.rulesExpanded = false;
  renderDrawer();
  $("#drawer").classList.add("open");
  $("#drawer").setAttribute("aria-hidden", "false");
  $("#drawerBackdrop").classList.add("open");
}
/* 2026-12-24：点「SKILL NODES · N 个知识点」卡 -> 全部知识点一览（按板块分组），点任一条进知识卡 */
function openKpIndexDrawer(){
  const all = Object.values(KP_BY_CODE);
  const order = ["语音", "词汇", "语法", "交际", "阅读", "写作"];
  const groups = {};
  all.forEach(k => { const b = k.block || "未分板块"; (groups[b] = groups[b] || []).push(k); });
  const blocks = Object.keys(groups).sort((a, b) => {
    const ia = order.indexOf(a), ib = order.indexOf(b);
    return (ia < 0 ? 99 : ia) - (ib < 0 ? 99 : ib);
  });
  state.drawerKp = null; state.drawerCtx = null;
  $("#drawer").innerHTML = `
    <div class="drawer-head">
      <div>
        <div class="eyebrow">SKILL NODES · ${all.length}</div>
        <h3>全部知识点</h3>
        <div class="lv-row" style="margin-top:0"><span class="tag cls">按板块分组</span><span class="tag state" style="font-family:inherit">点任一条看知识卡 / 规则 / 题库</span></div>
      </div>
      <button class="drawer-close" id="drawerClose" aria-label="关闭">×</button>
    </div>
    <div class="drawer-body">
      ${blocks.map(b => `<div class="d-section"><h4>${esc(b)} <span class="kicker">NODES</span><small>${groups[b].length} 个</small></h4>
        <div class="d-card" style="line-height:2.2">${groups[b].map(k => `<span class="kp-link" style="cursor:pointer" data-kp="${esc(k.code)}">${esc(k.name)} · ${esc(k.code)}</span>`).join(" ")}</div>
      </div>`).join("")}
    </div>`;
  $("#drawer").classList.add("open");
  $("#drawer").setAttribute("aria-hidden", "false");
  $("#drawerBackdrop").classList.add("open");
  const cx = $("#drawerClose"); if (cx) cx.onclick = closeDrawer;
}

function closeDrawer(){
  state.drawerKp = null; state.drawerCtx = null;
  const d = $("#drawer"); if (!d) return;
  d.classList.remove("open"); d.setAttribute("aria-hidden", "true");
  $("#drawerBackdrop").classList.remove("open");
}
function kpLink(code){
  const k = KP_BY_CODE[code];
  return `<span class="kp-link" data-kp="${esc(code)}">${esc(k ? k.name : code)} · ${esc(code)}</span>`;
}
function renderDrawer(){
  const kp = KP_BY_CODE[state.drawerKp];
  if (!kp) return;
  const t = WORLD.totals || {};   // 2026-12-24 修：原来这里没定义 t，题池为空的考点一渲染就抛 t is not defined，抽屉打不开
  const card = kp.card || {};
  const cs = kp.class_stats || {};
  const rules = kp.kb_rules || [];
  const terms = kp.terms || [];
  const bank = kp.bank_samples || [];
  const pool = kp.pool_questions || [];
  const st = state.drawerCtx ? WORLD.students.find(s => s.name === state.drawerCtx) : null;
  const myKp = st ? (st.kps || []).find(k => k.code === kp.code) : null;
  const labelOf = {mastered: "已掌握", training: "修炼中", danger: "待攻克", untested: "待测", unknown: "未测"};
  const colorOf = {mastered: "var(--green)", training: "var(--blue)", danger: "var(--red)"};
  const myStatus = myKp ? myKp.status : "untested";
  const ctxHtml = st && myKp ? `<div class="d-context">
      <span><b>${esc(st.name)}</b> · 本考点 ${myKp.rate == null ? "暂无题级数据" : `正确率 <b>${myKp.rate}%</b>${myKp.n ? `（测过 ${myKp.n} 题）` : ""}`}</span>
      <span class="tag" style="background:${colorOf[myStatus] || "var(--surface2)"};color:${colorOf[myStatus] ? "#fff" : "var(--ink2)"}">${labelOf[myStatus] || myStatus}</span>
    </div>` : "";
  const template = kp.rule || card.template || "";
  const metaGrid = `<div class="d-meta-grid">
      <div class="d-meta"><div class="k">常见题型</div><div class="v" style="font-family:inherit;font-size:11.5px">${esc(card.common_types || "—")}</div></div>
      <div class="d-meta"><div class="k">适用年级</div><div class="v" style="font-family:inherit;font-size:11.5px">${esc(kp.grade || "—")}</div></div>
      <div class="d-meta"><div class="k">规则明细</div><div class="v">${rules.length} 条</div></div>
      <div class="d-meta"><div class="k">总题库题量</div><div class="v">${kp.bank_count || 0} 题</div></div>
    </div>`;
  const statGrid = `<div class="d-meta-grid" style="margin-bottom:14px">
      <div class="d-meta"><div class="k">全班已测</div><div class="v">${cs.tested || 0} 人</div></div>
      <div class="d-meta"><div class="k">平均正确率</div><div class="v">${cs.avg_rate == null ? "—" : cs.avg_rate + "%"}</div></div>
      <div class="d-meta"><div class="k">待攻克</div><div class="v" style="color:var(--red)">${cs.danger || 0} 人</div></div>
      <div class="d-meta"><div class="k">已掌握</div><div class="v" style="color:var(--green)">${cs.mastered || 0} 人</div></div>
    </div>`;
  const shownRules = state.rulesExpanded ? rules : rules.slice(0, 8);
  const rulesHtml = rules.length
    ? `<div class="d-section"><h4>知识库规则明细 <span class="kicker">RULE DETAILS</span><small>${rules.length} 条${!state.rulesExpanded && rules.length > 8 ? " · 显示前 8 条" : ""}</small></h4>
        <ul class="d-list">${shownRules.map((r, i) => `<li><span class="idx">${String(i + 1).padStart(2, "0")}</span><span>${esc(r.content)}</span></li>`).join("")}</ul>
        ${rules.length > 8 ? `<button class="more-btn" data-rules-toggle="1">${state.rulesExpanded ? "收起" : "展开全部 " + rules.length + " 条"}</button>` : ""}
      </div>`
    : `<div class="d-section"><h4>知识库规则明细</h4><div class="d-card">规则明细表中暂无该考点的记录。</div></div>`;
  const termsHtml = terms.length
    ? `<div class="d-section"><h4>术语词源 <span class="kicker">GLOSSARY</span><small>${terms.length} 条</small></h4>
        ${terms.map(t => `<div class="d-card" style="margin-bottom:6px"><b>${esc(t.term)}</b>${t.en ? ` <span style="color:var(--muted)">${esc(t.en)}</span>` : ""}
          ${t.memory ? `<br>${esc(t.memory)}` : ""}${t.example ? `<br><span style="color:var(--muted)">${esc(t.example)}</span>` : ""}${t.how ? `<br><span style="color:var(--ink2)">课堂讲法：${esc(t.how)}</span>` : ""}</div>`).join("")}
      </div>` : "";
  const bankHtml = `<div class="d-section"><h4>总题库样例 <span class="kicker">QUESTION BANK</span><small>该考点共 ${kp.bank_count || 0} 题 · 展示 ${bank.length} 道</small></h4>
      ${bank.length ? bank.map(q => `<div class="q-item">
          <div class="q-top">${q.type ? `<span class="chip-mini">题型 ${esc(q.type)}</span>` : ""}${q.diff ? `<span class="chip-mini">难度 ${esc(q.diff)}</span>` : ""}${q.unit ? `<span class="chip-mini">${esc(q.unit)}</span>` : ""}${q.book ? `<span class="chip-mini">${esc(q.book)}</span>` : ""}</div>
          <div class="q-stem">${rich(q.stem)}</div></div>`).join("") : `<div class="d-card">总题库中暂无该考点的题。</div>`}
    </div>`;
  const poolHtml = `<div class="d-section"><h4>千人千卷题池 <span class="kicker">ARENA POOL</span><small>该考点 ${pool.length} 题</small></h4>
      ${pool.length ? pool.map(q => `<div class="q-item">
          <div class="q-top">${q.section ? `<span class="chip-mini">${esc(q.section)}</span>` : ""}${q.diff ? `<span class="chip-mini">难度 ${esc(q.diff)}</span>` : ""}<span class="chip-mini">${esc(q.src || "题池")}</span></div>
          <div class="q-stem">${rich(q.stem)}</div>
          ${q.opts && q.opts.length ? `<div class="q-opts">${q.opts.map(o => `<span>${esc(o)}</span>`).join("")}</div>` : ""}
          <details><summary>查看答案与解析</summary><div class="q-ans"><b>答案：${esc(q.ans || "—")}</b>${q.explain ? "<br>" + esc(q.explain) : ""}</div></details>
        </div>`).join("") : `<div class="d-card">千人千卷题池（${t.pool_questions} 题）里暂无该考点的原题，可参考上面的总题库样例。</div>`}
    </div>`;
  const links = [...new Set([...(kp.prereq || []), ...(kp.children || [])])];
  const linksHtml = links.length ? `<div class="d-section"><h4>前置 / 后继考点 <span class="kicker">GRAPH</span></h4>${links.map(kpLink).join("")}</div>` : "";
  $("#drawer").innerHTML = `
    <div class="drawer-head">
      <div>
        <div class="eyebrow">${esc(kp.code)} · ${esc(kp.block)} · ${esc(kp.grade || "—")}</div>
        <h3>${esc(kp.name)}</h3>
        <div class="lv-row" style="margin-top:0"><span class="tag cls">${esc(kp.block)}</span>${kp.full_name && kp.full_name !== kp.name ? `<span class="tag state" style="font-family:inherit">${esc(kp.full_name)}</span>` : ""}<span class="tag state">题池 ${pool.length} 题</span><span class="tag state">题库 ${kp.bank_count || 0} 题</span></div>
      </div>
      <button class="drawer-close" id="drawerClose" aria-label="关闭">×</button>
    </div>
    <div class="drawer-body">
      ${ctxHtml}${statGrid}
      <div class="d-section"><h4>知识卡 <span class="kicker">KB CARD</span><small>知识点知识库</small></h4>
        ${template ? `<div class="d-template"><b>通用规则：</b>${esc(template)}</div>` : ""}
        <div style="margin-top:8px">${metaGrid}</div>
        ${card.rule_summary ? `<div class="d-card" style="margin-top:8px"><b>规则摘要：</b>${esc(card.rule_summary)}</div>` : ""}
        ${card.example_summary ? `<div class="d-card" style="margin-top:6px"><b>例词例句：</b>${esc(card.example_summary)}</div>` : ""}
        ${card.note ? `<div class="empty-note" style="margin-top:4px">${esc(card.note)}</div>` : ""}
      </div>
      ${poolHtml}${rulesHtml}${bankHtml}${termsHtml}${linksHtml}
    </div>`;
}

/* ================= 雷达图 ================= */
function radarSVG(dims){
  const cx = 105, cy = 105, R = 64, n = dims.length;
  const pt = (i, r) => { const a = -Math.PI/2 + i * 2 * Math.PI / n; return [cx + Math.cos(a)*r, cy + Math.sin(a)*r]; };
  let grids = "";
  [0.25,0.5,0.75,1].forEach(g => {
    const p = dims.map((_,i) => pt(i, R*g).join(",")).join(" ");
    grids += `<polygon points="${p}" fill="none" stroke="${g===1?'#b9c7d8':'#e1e8f0'}" stroke-width="1" ${g===1?'':'stroke-dasharray="2 3"'}/>`;
  });
  let axes = "";
  dims.forEach((_,i) => { const [x,y] = pt(i,R); axes += `<line x1="${cx}" y1="${cy}" x2="${x}" y2="${y}" stroke="#dfe7f0" stroke-width="1"/>`; });
  const dpts = dims.map((d,i) => pt(i, R * Math.max(0.14, d[1]/4)));
  const poly = dpts.map(p => p.join(",")).join(" ");
  let dots = "", labels = "";
  dims.forEach((d,i) => {
    const [x,y] = dpts[i];
    dots += `<circle cx="${x}" cy="${y}" r="3.2" fill="#fff" stroke="#2563a8" stroke-width="2"/>`;
    const [lx,ly] = pt(i, R + 21);
    const anchor = Math.abs(lx-cx) < 4 ? "middle" : (lx > cx ? "start" : "end");
    labels += `<text x="${lx}" y="${ly+4}" text-anchor="${anchor}" font-size="11.5" fill="#334e68" font-weight="600">${esc(d[0])}</text>`;
  });
  return `<svg viewBox="0 0 214 214" role="img" aria-label="五维属性雷达图">
    <polygon points="${poly}" fill="rgba(37,99,168,.14)" stroke="#2563a8" stroke-width="1.8" stroke-linejoin="round"/>
    ${grids}${axes}${dots}${labels}
  </svg>`;
}

/* ================= 角色面板 ================= */
function renderPanel(){
  const st = WORLD.students.find(s => s.name === state.current) || WORLD.students[0];
  if (!st) { $("#view").innerHTML = `<div class="panel">没有学生数据。</div>`; return; }
  const isEst = st.src === "估";
  const rate = pct(st.rate);
  const curExp = st.cur_exp;
  const ticks = WORLD.rules.thresholds.map(v => {
    const isNext = (!st.capped && v === st.thr);
    return `<span class="exp-tick ${isNext?'next':''}" style="left:${v}%"><b>${v}%</b></span>`;
  }).join("");
  const lvLine = st.capped
    ? `已封顶 <b>Lv.4 冲刺</b> · 向 85% 全能大师印记进发`
    : `距离 <b>Lv.${st.next_lv} ${st.next_lv_name}</b> 还差 <b>${pct(Math.max(0, st.thr - st.rate))}%</b>（达线 ${st.thr}%）`;
  const expNote = st.capped
    ? `已到最高等级，保持稳定即可守住「冲刺」；折算≥85% 可获得全能大师印记。`
    : `本次卷面共 ${st.n} 题：答对 <b>${st.need_right} 题</b>（${st.thr}%）即可晋入 Lv.${st.next_lv} ${st.next_lv_name}。`;
  const stateLabel = WORLD.rules.state_labels[st.state] || st.state || "—";

  const dimsHtml = DIM_ORDER.map(dim => {
    const found = (st.dims || []).find(x => x[0] === dim);
    const v = found ? found[1] : 0;
    const pips = [1,2,3,4].map(i => `<i class="pip ${i<=v?'on':''}"></i>`).join("");
    return `<div class="attr-row clickable" data-dim="${esc(dim)}" title="点一下：看这一维怎么算、档位什么意思、有哪些考点">
      <span class="attr-label">${esc(dim)}</span>
      <span class="attr-bar"><span class="attr-fill" style="width:${v*25}%"></span></span>
      <span class="attr-pips">${pips}</span>
      <span class="attr-val">${v}/4</span>
    </div>`;
  }).join("");

  const nextNames = (st.next_kps || []).map(k => `「${esc(k.name)}」`).join("、");
  const quests = `
    <div class="quest main clickable" data-quest="1" title="点一下：看这三条任务怎么生成的">
      <div class="qnum">1</div><div>
      <b>主线任务 · 卷面晋档</b>
      <p>本次成长卷答对 <em>${st.need_right} / ${st.n}</em> 题（≥ ${st.thr}%），${st.capped ? '冲击 <strong>85% 全能大师印记</strong>' : `晋入 <strong>Lv.${st.next_lv} ${st.next_lv_name}</strong>`}。</p></div></div>
    <div class="quest clickable" data-quest="1" title="点一下：看这三条任务怎么生成的">
      <div class="qnum">2</div><div>
      <b>副本任务 · 攻克最弱考点</b>
      <p>当前主副本 <em>「${esc(st.dungeon)}」</em>${isEst?'（估算）':''}，把正确率从 <em>${rate}%</em> 拉到 <strong>${st.thr}%</strong> 以上。</p></div></div>
    <div class="quest clickable" data-quest="1" title="点一下：看这三条任务怎么生成的">
      <div class="qnum">3</div><div>
      <b>解锁任务 · 打开下一张地图</b>
      <p>通关后解锁 <em>「${esc(st.unlock)}」</em>${st.unlock_code ? `（${st.unlock_code}）` : ''}${nextNames ? `，并点亮下一考点 ${nextNames}` : ''}。</p></div></div>`;

  const tipKp = st.tip && (st.tip.kp_name || st.tip.kp) ? `命中考点：<b>${esc(st.tip.kp_name || st.tip.kp)}</b>` : "";
  const tipRate = st.tip && st.tip.rate ? ` · 正确率 ${st.tip.rate}%` : "";
  const tipN = st.tip && st.tip.n ? ` · 测过 ${st.tip.n} 题` : "";
  const tipMeta = tipKp ? `${tipKp}${tipRate}${tipN}<br>来源：知识点知识库 · 通用规则模板` : "来源：知识点知识库 · 通用规则模板";
  const tipHtml = (st.tip && st.tip.tip)
    ? `<div class="tip-box clickable" data-tipfull="1" title="点一下：看这条贴士的完整来源">${esc(st.tip.tip)}</div><div class="tip-meta">${tipMeta}</div>`
    : `<div class="empty-note clickable" data-tipfull="1" title="点一下：看为什么没有贴士">暂无专属小贴士。</div>`;

  // 技能树
  const byBlock = {};
  (st.kps || []).forEach(k => { (byBlock[k.block] = byBlock[k.block] || []).push(k); });
  const blocks = BLOCK_ORDER.filter(b => byBlock[b]).concat(Object.keys(byBlock).filter(b => !BLOCK_ORDER.includes(b)));
  const skillsHtml = blocks.map(b => {
    const arr = byBlock[b].slice().sort((a,x) => {
      const sx = (x.rate==null?-1:x.rate), sa = (a.rate==null?-1:a.rate);
      return (sx - sa) || ((x.n||0) - (a.n||0));
    });
    const chips = arr.map(k => {
      const has = k.rate != null;
      const label = !has ? "待测" : (k.status === "mastered" ? "已掌握" : (k.status === "training" ? "修炼中" : "待攻克"));
      return `<div class="kp-chip ${k.status} ${k.is_dungeon?'is-dungeon':''} ${k.is_unlock?'is-unlock':''}" data-kp="${esc(k.code)}" data-student="${esc(st.name)}" title="点击查看：${esc(k.code)} · ${esc(k.full_name)}" tabindex="0">
        ${k.is_dungeon?'<span class="boss">主副本</span>':''}
        <div class="top"><span class="nm">${esc(k.name)}</span><span class="rt">${has ? k.rate+'%' : '—'}</span></div>
        <div class="sub"><span>${label}${has && k.n ? ` · ${k.n}题` : ''}</span><span>${esc(k.code)}</span></div>
        ${has ? `<i class="bar" style="width:${k.rate}%"></i>` : ''}
      </div>`;
    }).join("");
    const testedCnt = arr.filter(k => k.rate != null).length;
    return `<div class="block">
      <div class="block-head"><span class="block-name">${BLOCK_MARK[b]||"·"} ${esc(b)}</span><span class="block-count">${testedCnt}/${arr.length} 已测</span><span class="block-line"></span></div>
      <div class="kp-grid">${chips}</div></div>`;
  }).join("");

  const estNotice = (!st.tested_count) ? `<div class="tip-box" style="border-left-color:var(--amber);background:var(--amber-soft);margin-bottom:10px">这名冒险者的题级诊断样本不足，等级与副本为估算值；技能树目前全部为「待测」状态，等待下一次诊断点亮。</div>` : "";

  $("#view").innerHTML = `
    <section class="hero panel">
      <div class="avatar">${esc(st.name.slice(0,1))}</div>
      <div class="hero-info">
        <div class="eyebrow">学号 ${esc(st.sid)} · ${esc(st.group)} · 上次诊断 ${st.prev ? esc(st.prev)+' 分' : '—'}</div>
        <h2>${esc(st.name)}</h2>
        <div class="lv-row">
          <span class="tag lv clickable" data-lv="${st.lv}" title="点一下：看四阶段晋级规则">Lv.${st.lv} ${esc(st.lv_name)}</span>
          <span class="tag cls clickable" data-cls="${esc(st.cls.name)}" title="点一下：看职业怎么来的、同职业有谁">${esc(st.cls.name)} · ${esc(st.cls.dim)}最强</span>
          <span class="tag src ${isEst?'est':''} clickable" data-estsrc="1" title="点一下：看这一条是实测还是估算">${isEst ? '估算 · 诊断样本不足' : '诊断实测'}</span>
          <span class="tag state clickable" data-stateinfo="1" title="点一下：看卷尾战报等级">卷尾战报：${esc(stateLabel)}</span>
        </div>
      </div>
      <div class="hero-right">
        <div class="biglv clickable" data-lv="${st.lv}" title="点一下：看等级规则">Lv.${st.lv}</div>
        <div class="bigname">${esc(st.lv_name)}</div>
      </div>
    </section>

    <div class="grid">
      <section class="panel">
        <h3 class="cardtitle">五维属性 <span class="kicker">5 DIMENSIONS</span><small>按全班名次四等分 · 档位 1–4</small></h3>
        <div class="stats-flex">
          <div class="radar-wrap">${radarSVG(DIM_ORDER.map(d => [d, (st.dims||[]).find(x => x[0]===d)?.[1] || 0]))}</div>
          <div class="attr-list">${dimsHtml}</div>
        </div>
      </section>

      <section class="panel">
        <h3 class="cardtitle">成长进度 <span class="kicker">EXP</span><small>刻度 45 / 60 / 75 / 85</small></h3>
        <div class="exp-top">
          <div class="exp-rate">${rate}<small>% ${isEst?'（估）':'诊断得分率'}</small></div>
          <div class="exp-line">${lvLine}</div>
        </div>
        <div class="exp-track clickable" data-lv="${st.lv}" title="点一下：看 45 / 60 / 75 / 85 这几道刻度是什么">
          <div class="exp-fill" style="width:${Math.min(100, Math.max(0, st.rate))}%"></div>
          ${ticks}
        </div>
        <div class="exp-stats">
          <div class="stat-box clickable" data-exp="n"><div class="k">卷面题数</div><div class="v">${st.n}<small> 题</small></div></div>
          <div class="stat-box clickable" data-exp="expmax"><div class="k">本卷满 EXP</div><div class="v">${st.exp_max}</div></div>
          <div class="stat-box clickable" data-exp="passexp"><div class="k">达线 EXP</div><div class="v">${st.pass_exp || '—'}</div></div>
          <div class="stat-box clickable" data-exp="curexp"><div class="k">诊断折算</div><div class="v">${curExp}<small> EXP</small></div></div>
        </div>
        <div class="exp-note">${expNote}<br>经验规则：基础题 10 · 进阶题 20 · 挑战题 30 EXP，答对才计入。</div>
      </section>

      <section class="panel">
        <h3 class="cardtitle">本次任务 <span class="kicker">QUESTS</span><small>由系统按个人状态生成</small></h3>
        ${quests}
      </section>

      <section class="panel">
        <h3 class="cardtitle">冒险者手札 <span class="kicker">TIP</span><small>专属小贴士</small></h3>
        ${tipHtml}
        ${st.strong_kp ? `<div class="divider"></div><div class="tip-meta">当前最强考点：<b>${esc(st.strong_kp.name)}</b> · 正确率 ${st.strong_kp.rate}%${st.tested_count ? ` · 已测 ${st.tested_count} 个考点，已掌握 ${st.mastered_count} 个` : ''}</div>` : ''}
      </section>

      <section class="panel span2">
        <h3 class="cardtitle">考点技能树 <span class="kicker">SKILL TREE</span><small>${st.tested_count ? '来自题级知识点明细 · 点击任意节点看知识卡 / 规则 / 题库 / 题池' : '等待下一次诊断点亮 · 点击任意节点看知识卡 / 规则 / 题库'}</small></h3>
        ${estNotice}
        ${skillsHtml}
        <div class="skill-toolbar">
          <span><i style="background:var(--green)"></i>已掌握 ≥85%</span>
          <span><i style="background:var(--blue)"></i>修炼中 60–84%</span>
          <span><i style="background:var(--red)"></i>待攻克 &lt;60%</span>
          <span><i style="background:transparent;border:1px dashed var(--muted)"></i>待测</span>
          <span><i style="background:var(--amber)"></i>主副本（最弱考点）</span>
          <span><i style="background:var(--purple)"></i>解锁目标</span>
        </div>
      </section>
    </div>`;
}

/* ================= 管线 / 规则 ================= */
function renderPipeline(){
  const t = WORLD.totals;
  const srcRows = WORLD.sources.map(s => `
    <tr>
      <td><span class="st ${s.status==='connected'?'':s.status}"></span>${s.status === 'connected' ? '已连接' : s.status === 'error' ? '读失败' : '未找到'}</td>
      <td><b style="color:var(--ink)">${esc(s.name)}</b><div class="mono">${esc(s.note)}</div></td>
      <td class="mono" style="white-space:nowrap">${esc(s.kind)}</td>
      <td class="num">${typeof s.records === 'number' ? fmt(s.records) : esc(s.records)}</td>
      <td class="mono" style="white-space:nowrap">${esc(s.modified || '—')}</td>
      <td class="mono">${esc(s.path)}</td>
    </tr>`).join("");
  const histRows = WORLD.history.length ? WORLD.history.map(h => `
    <div class="hist-item"><span class="hist-date">${esc(h.date)}</span><span class="hist-kind">${esc(h.kind)}</span>
      <span class="hist-name" title="${esc(h.path)}">${esc(h.name)}</span><span class="hist-files">${h.files} 文件</span></div>`).join("")
    : `<div class="empty-note">未发现成长记录目录。</div>`;
  const lvDist = t.level_dist;
  const logLines = (WORLD.scan_log || []).map(x => "> " + x).join("\n");

  $("#view").innerHTML = `<div class="pipeline">
    <div class="panel">
      <h2>数据源连接 <span class="kicker">${t.sources_connected}/${t.sources_total} ONLINE</span></h2>
      <div style="overflow:auto">
        <table class="src-table">
          <thead><tr><th>状态</th><th>数据源</th><th>类型</th><th>记录数</th><th>最后修改</th><th>路径（相对资料根目录）</th></tr></thead>
          <tbody>${srcRows}</tbody>
        </table>
      </div>
    </div>

    <div class="two-col">
      <div class="panel">
        <h2>系统规则 <span class="kicker">RULES</span></h2>
        <ul class="rule-list">
          <li><b>等级</b>：由诊断得分率四阶段 <code>&lt;45 Lv.1 起步</code> / <code>45–60 Lv.2 筑基</code> / <code>60–75 Lv.3 进阶</code> / <code>≥75 Lv.4 冲刺</code>；诊断样本不足 20 题用五维档位反推并标「估」。</li>
          <li><b>经验</b>：基础题 10 / 进阶题 20 / 挑战题 30 EXP（按题池 diff），答对才计；本卷满 EXP 与达线 EXP 随卷面题目难度权重计算。</li>
          <li><b>职业</b>：五维属性里最强的一维决定（${Object.entries(WORLD.rules.class_by_dim).map(([d,n])=>d+'→'+n).join('，')}）。</li>
          <li><b>主副本</b>：卷内该生正确率最低且测过 ≥3 题的知识点；<b>解锁</b>按 kp 短名表的解锁链，缺失时回退到主表前置图后继。</li>
          <li><b>技能树</b>：知识点主表 ${t.kp_nodes} 个节点（含 ${t.kb_rules} 条规则库）全量挂载；每人按题级明细点亮，未测为待测。</li>
          <li><b>知识详情</b>：点击班级薄弱考点或技能树任意知识点，抽屉会合并主表 / 知识卡 / 规则明细 / 术语词源 / 总题库样例 / 题池原题与解析，并按班级与学生上下文给出掌握度。</li>
          <li><b>数据刷新</b>：点「重新扫描数据」重新读取全部文件并重算 ${WORLD.totals.students} 份状态；也可运行 <code>python -m engine.rpg</code> 查看扫描摘要。</li>
        </ul>
      </div>
      <div class="panel">
        <h2>世界状态 <span class="kicker">WORLD STATE</span></h2>
        <div class="exp-stats" style="grid-template-columns:repeat(2,1fr)">
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">班级</div><div class="v" style="font-size:13px">${esc(WORLD.class_name)}</div></div>
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">数据根目录</div><div class="v" style="font-size:13px;font-family:var(--mono)">${esc(WORLD.root)}</div></div>
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">题库 / 题池</div><div class="v">${fmt(t.question_bank)} / ${t.pool_questions}</div></div>
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">知识库规则 / 知识卡</div><div class="v">${fmt(t.kb_rules)} / ${t.kb_cards}</div></div>
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">题库覆盖考点</div><div class="v" style="font-size:13px">${WORLD.class_overview.kp_covered_by_bank} / ${t.kp_nodes} 个</div></div>
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">题池覆盖考点</div><div class="v" style="font-size:13px">${WORLD.class_overview.kp_covered_by_pool} / ${t.kp_nodes} 个</div></div>
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">等级分布</div><div class="v" style="font-size:13px">Lv1 ${lvDist['1']||0} · Lv2 ${lvDist['2']||0} · Lv3 ${lvDist['3']||0} · Lv4 ${lvDist['4']||0}</div></div>
          <div class="stat-box clickable" data-pipeinfo="1"><div class="k">战报覆盖 / 估算人数</div><div class="v" style="font-size:13px">${WORLD.totals.students} 人全员覆盖 · 估算 ${t.estimated_students} 人</div></div>
        </div>
        <div class="divider"></div>
        <div class="cardtitle" style="margin-bottom:6px">成长记录 <span class="kicker">AUTO-DISCOVERED</span></div>
        ${histRows}
      </div>
    </div>

    <div class="panel">
      <h2>本次扫描日志 <span class="kicker">ENGINE LOG</span></h2>
      <div class="log">${esc(logLines || '（无日志）')}</div>
    </div>
  </div>`;
}

function renderView(){
  if (!WORLD) return;
  if (state.tab === "pipeline") renderPipeline();
  else if (state.tab === "panel") {
    if (!state.current) state.current = WORLD.students[0]?.name || null;
    renderPanel();
  } else renderOverview();
}

document.addEventListener("click", e => {
  /* ---- 信息卡 ---- */
  if (e.target.closest("[data-infoclose]") || e.target.id === "infoBackdrop") { closeInfo(); return; }
  const infoAct = e.target.closest("[data-infoact]");
  if (infoAct) {
    const card = $("#infoCard");
    const acts = (card && card._acts) || [];
    const a = acts[Number(infoAct.dataset.infoact)];
    if (a && a.fn) { closeInfo(); a.fn(); }
    return;
  }
  const dimEl = e.target.closest("[data-dim]");
  if (dimEl) { openDimInfo(dimEl.dataset.dim, curStu()); return; }
  const lvTag = e.target.closest("[data-lv]");
  if (lvTag) { openLvInfo(Number(lvTag.dataset.lv), curStu()); return; }
  const clsEl = e.target.closest("[data-cls]");
  if (clsEl) { openClsInfo(clsEl.dataset.cls, curStu()); return; }
  if (e.target.closest("[data-sources]")) { openSourcesInfo(); return; }
  const expEl = e.target.closest("[data-exp]");
  if (expEl) { openExpInfo(expEl.dataset.exp, curStu()); return; }
  if (e.target.closest("[data-quest]")) { openQuestInfo(curStu()); return; }
  const pipeEl = e.target.closest("[data-pipeinfo]");
  if (pipeEl) { openPipeInfo(pipeEl); return; }
  if (e.target.closest("[data-tipfull]")) { openTipInfo(curStu()); return; }
  if (e.target.closest("[data-estsrc]")) {
    const st = curStu();
    openInfo(st && st.src === "est" ? "这一条是估算" : "这一条是实测",
      "诊断实测 / 估算",
      st && st.src === "est"
        ? `<p>这名学生的题级诊断样本不足 20 题，等级、五维和副本位置是<b>用五维档位反推出来的</b>，所以标「估算」。卷尾战报显示 ${st.n} 题作答，还没到判级门槛。</p><p>补一次完整诊断卷（≥20 题）就会自动转成实测。</p>`
        : `<p>等级、五维、副本位置都来自<b>这份诊断卷的题级明细</b>，不是估的。卷面 ${st ? st.n : "—"} 题，得分率 ${st ? pct(st.rate) : "—"}%。</p>`);
    return;
  }
  if (e.target.closest("[data-stateinfo]")) {
    const st = curStu();
    const labels = WORLD.rules.state_labels || {};
    const rows = Object.entries(labels).map(([k, v]) => `<dt>${esc(k)}</dt><dd>${esc(v)}</dd>`).join("");
    openInfo("卷尾战报等级", "卷面排版能放下几行 · 决定讲评时印多少",
      `<p>战报等级是这份卷子最后能印出几行作答区，由卷面排版决定，跟成绩无关。</p>
       <dl class="info-kv">${rows}</dl>
       ${st ? `<p style="margin-top:8px">${esc(st.name)} 这份是 <b>${esc(labels[st.state] || st.state || "—")}</b>。</p>` : ""}`);
    return;
  }
  /* ---- 原有交互 ---- */
  if (e.target.closest("#drawerClose") || e.target.id === "drawerBackdrop") { closeDrawer(); return; }
  const rulesBtn = e.target.closest("[data-rules-toggle]");
  if (rulesBtn) { state.rulesExpanded = !state.rulesExpanded; renderDrawer(); return; }
  const sumEl = e.target.closest("[data-sum]");
  if (sumEl) {
    const w = sumEl.dataset.sum;
    if (w === "kp") { openKpIndexDrawer(); return; }
    if (w === "students") {
      window.scrollTo({ top: 0, behavior: "smooth" });
      const s = $("#search"); if (s) { s.focus(); if (s.select) s.select(); }
      toast("左边名录里点名字，进那个人的角色面板");
      return;
    }
    if (w === "bank") { toast(`总题库共 ${fmt(WORLD.totals.question_bank)} 道，按考点归在知识卡的「总题库样例」段；点上面薄弱排行任一行就能看到`); return; }
    if (w === "pool") { toast(`千人千卷题池共 ${WORLD.totals.pool_questions} 道，题干在知识卡的「千人千卷题池」段`); return; }
    if (w === "history") { setTab("pipeline"); window.scrollTo({ top: 0, behavior: "smooth" }); toast("成长记录在「数据管线 / 规则」里"); return; }
  }
  const kpEl = e.target.closest("[data-kp]");
  if (kpEl) { e.preventDefault(); closeInfo(); openDrawer(kpEl.dataset.kp, kpEl.dataset.student || null); return; }
  const stuEl = e.target.closest("[data-student]");
  if (stuEl) { closeInfo(); closeDrawer(); gotoStudent(stuEl.dataset.student); return; }
  const lvEl = e.target.closest("[data-level]");
  if (lvEl) {
    const lv = lvEl.dataset.level;
    const n = (WORLD.totals.level_dist || {})[lv] || 0;
    state.filter = lv;
    renderFilters(); renderRoster();
    if (state.tab !== "overview") setTab("overview");
    window.scrollTo({top:0, behavior:"smooth"});
    toast(`左侧名录已筛到 Lv.${lv}（${n} 人），点名字进他的角色面板`);
    openLvInfo(Number(lv), curStu());
    return;
  }
  const tb = e.target.closest("[data-tabbtn]");
  if (tb) { setTab(tb.dataset.tabbtn); return; }
});
document.addEventListener("keydown", e => {
  if (e.key === "Escape") {
    const card = $("#infoCard");
    if (card && card.classList.contains("on")) { closeInfo(); return; }
    if (state.drawerKp) closeDrawer();
  }
});

load(false);
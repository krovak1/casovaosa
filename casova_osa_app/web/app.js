"use strict";
const S = {days: new Map(), photos: [], byDay: new Map(), names: new Map(), places: [], home: null, state: {}, page: "home", day: null, far: new Map(), trips: null, ytr: new Map(), t: 12 * 3600, speed: 1800};
let stopPage = null;

/* ---------------------------------------------------------------- data */
const lastDay = () => Math.max(-1e9, ...S.days.keys(), ...S.photos.slice(-1).map(p => Math.floor(p.w / DAY)));
async function loadAll() {
  const was = lastDay();
  const [st, x] = await Promise.all([api("state"), api("days")]);
  S.state = st; document.documentElement.dataset.theme = st.theme; $("#ver").textContent = "v" + st.version;
  S.days = new Map(x.days); S.names = new Map(x.names.map(n => [n.key, n]));
  S.photos = x.photos.map(([id, src, w, la, lo, name, video]) => ({id, src, w, la, lo, name, video}));
  S.byDay = new Map();
  for (const p of S.photos) { const d = Math.floor(p.w / DAY); (S.byDay.get(d) || S.byDay.set(d, []).get(d)).push(p); }
  for (const [d, s] of S.days) s.photoOnly = s.v.some(v => v.g === 2);
  if (S.day === was && lastDay() !== was) S.day = null;              // kdo měl otevřený nejnovější den, uvidí ten, který mezitím přibyl
  buildPlaces(); S.far = new Map(); S.trips = null; S.ytr = new Map(); askNames();
  /* fotka bez GPS patří tam, kde jsem v tu chvíli podle historie byl */
  for (const p of S.photos) if (p.la == null) { const v = S.days.get(Math.floor(p.w / DAY))?.v.find(v => v.g !== 2 && p.w >= v.s && p.w <= v.e); if (v) { p.la = v.la; p.lo = v.lo; } }
}

/* Stejné místo se pozná podle ID, jinak podle vzdálenosti do 120 m. */
function buildPlaces() {
  const P = [], byId = new Map(), grid = new Map(), cell = (a, b) => Math.floor(a * 500) + "_" + Math.floor(b * 330);
  const near = (la, lo, r) => { let best = null, bd = r; const a = Math.floor(la * 500), b = Math.floor(lo * 330); for (let i = -1; i < 2; i++) for (let j = -1; j < 2; j++) for (const k of grid.get(a + i + "_" + (b + j)) || []) { const x = geoDist(la, lo, P[k].la, P[k].lo); if (x < bd) { bd = x; best = k; } } return best; };
  const add = (v, key) => { const i = P.length; P.push({i, key, la: v.la, lo: v.lo, ms: 0, n: 0, first: Infinity, last: -Infinity, vis: []}); const c = cell(v.la, v.lo); (grid.get(c) || grid.set(c, []).get(c)).push(i); return i; };
  for (const pass of [1, 0]) for (const [, s] of S.days) for (const v of s.v) {
    if (!!v.pid !== !!pass) continue;
    if (v.pid) { if (!byId.has(v.pid)) byId.set(v.pid, add(v, v.pid)); v.p = byId.get(v.pid); }
    else { const k = near(v.la, v.lo, .12); v.p = k ?? add(v, `${v.la.toFixed(4)},${v.lo.toFixed(4)}`); }
  }
  for (const n of S.names.values()) if (!byId.has(n.key)) { const k = near(n.la, n.lo, .12); if (k != null && !S.names.has(P[k].key)) P[k].alias = n; }
  let prev = null;
  for (const [d, s] of S.days) for (const v of s.v) {
    const p = P[v.p];
    v.cont = !!prev && prev.p === v.p && v.s - prev.e < 60;          // pobyt pokračuje přes půlnoc
    if (!s.photoOnly) p.ms += v.e - v.s;
    if (v.cont) p.vis[p.vis.length - 1].e = v.e; else { p.n++; p.vis.push({d, s: v.s, e: v.e}); }
    p.first = Math.min(p.first, d); p.last = Math.max(p.last, d);
    for (const f of ["nm", "ad", "ty"]) if (v[f]) p[f] = v[f];
    prev = v;
  }
  S.places = P;
  const m = l => l.reduce((a, b) => !a || b.ms > a.ms ? b : a, null);
  S.home = m(P.filter(p => p.ty === "HOME")) || m(P.filter(p => p.ms > 40 * 3600));
}
const nameOf = p => S.names.get(p.key) || p.alias || {};
const pname = p => nameOf(p).name || p.nm || (p === S.home || p.ty === "HOME" ? "Domov" : p.ty === "WORK" ? "Práce" : nameOf(p).addr || p.ad || "Místo bez názvu");
const paddr = p => { const a = nameOf(p).addr || p.ad || ""; return a === pname(p) ? "" : a; };
const picon = p => p === S.home || p.ty === "HOME" ? "home" : p.ty === "WORK" ? "work" : "pin";

/* ---------------------------------------------------------------- názvy míst z OpenStreetMap, postupně na pozadí */
const NM = {on: false, left: 0, why: "", n: 0};
const unnamed = p => !nameOf(p).name && !p.nm && !nameOf(p).addr && !p.ad && p !== S.home && p.ty !== "HOME" && p.ty !== "WORK";
const askItems = l => l.filter(unnamed).map(p => [p.key, p.la, p.lo]);
function askNames() { if (!S.state.demo) api("addrq", {all: askItems([...S.places].sort((a, b) => b.ms - a.ms || b.n - a.n)).slice(0, 8000)}).then(pollNames).catch(() => {}); }
/* místa, na která se právě dívám, mají přednost */
function askFirst(l) { if (!S.state.demo) api("addrq", {first: askItems([...new Set(l)]).slice(0, 30)}).catch(() => {}); }
const named = (key, la, lo, addr) => { const o = S.names.get(key); S.names.set(key, {...o, key, la, lo, addr}); };
async function pollNames() {
  if (document.hidden) return;
  const r = await api("addrs", {n: NM.n}); for (const x of r.new) named(...x);
  const ch = r.new.length || r.left !== NM.left || r.on !== NM.on || r.why !== NM.why;
  Object.assign(NM, {on: r.on, left: r.left, why: r.why, n: r.n}); if (ch) S.onNames?.(r.new.length);
}
setInterval(() => pollNames().catch(() => {}), 4000);
const namesText = () => {
  if (!NM.left) return "Názvy míst jsou doplněné.";
  const m = Math.ceil(NM.left / 4);
  return `Bez názvu zbývá ${pl(NM.left, "místo", "místa", "míst")}. ` + (NM.why || `Doplňují se samy z OpenStreetMap, ještě asi ${m < 90 ? m + " min" : Math.round(m / 60) + " h"}${PHONE ? " s otevřenou aplikací" : " se spuštěnou aplikací"}.`);
};
const setNames = async on => { await api("set", {names: on}); S.state.names = NM.on = on; };

/* ---------------------------------------------------------------- navigace */
const PAGES = [["home", "Domů", "home"], ["day", "Den po dni", "day"], ["year", "Rok po roku", "years"], ["places", "Místa", "pin"], ["photos", "Fotky", "image"], ["stats", "Statistiky", "chart"], ["cloud", "Cloud", "cloud"], ["settings", "Nastavení", "gear"]];
const small = () => PHONE && (innerWidth < 720 || innerHeight < 520);
function go(p) {
  stopPage?.(); stopPage = null; S.onNames = null; S.page = p; closeMenu?.();
  document.body.classList.toggle("m", small()); topBar(p);
  $("#nav").innerHTML = PAGES.map(([k, n, i]) => `<button class="${k === p ? "on" : ""} ${k === "settings" ? "last" : ""}" data-k="${k}" ${k === p ? 'aria-current="page"' : ""}>${tile(i)}${n}</button>`).join("");
  $$("#nav button").forEach(b => b.onclick = () => { if (b.dataset.k === "places") S.place = null; go(b.dataset.k); });
  const m = $("#main"); m.innerHTML = ""; $("#tip").hidden = true;
  ({home: homePage, day: dayPage, year: yearPage, places: placesPage, photos: photosPage, stats: statsPage, cloud: cloudPage, settings: settingsPage})[p](m);
}
/* Horní lišta a záložky v telefonu, stejné uspořádání jako AudioForge */
function topBar(p) {
  const t = $("#top"); if (!small()) { t.innerHTML = ""; return; }
  const sub = p === "settings" || p === "cloud" || (p === "places" && S.place != null), on = Object.values(S.state.cloud || {}).some(c => c.on);
  t.innerHTML = `<div class="tbar">${sub ? `<button class="ib" data-back aria-label="Zpět">${ic("left")}</button><b>${p === "settings" ? "Nastavení" : p === "cloud" ? "Cloud" : "Místo"}</b>` : `<img src="icon.svg" alt=""><b>Časová osa</b>`}
    ${sub ? "" : `${on ? `<button class="ib" data-sy aria-label="Synchronizovat databázi">${ic("sync")}</button>` : ""}<button class="ib" data-cl aria-label="Cloud">${ic("cloud")}</button><button class="ib" data-set aria-label="Nastavení">${ic("gear")}</button>`}</div>
    ${p === "settings" || p === "cloud" ? "" : `<nav class="tabs">${PAGES.slice(0, 6).map(([k, n]) => `<button class="${k === p ? "on" : ""}" data-k="${k}" ${k === p ? 'aria-current="page"' : ""}>${{day: "Den", year: "Rok"}[k] || n}</button>`).join("")}</nav>`}`;
  $$("[data-k]", t).forEach(b => b.onclick = () => { S.place = null; go(b.dataset.k); });
  const set = $("[data-set]", t), back = $("[data-back]", t), cl = $("[data-cl]", t), sy = $("[data-sy]", t);
  if (set) set.onclick = () => { S.prev = p; go("settings"); };
  if (cl) cl.onclick = () => { S.prev = p; go("cloud"); };
  if (back) back.onclick = () => appBack();
  if (sy) sy.onclick = guard(async () => { const c = S.state.cloud, k = S.state.autosync && c[S.state.autosync]?.on ? S.state.autosync : Object.keys(c).sort((a, b) => (c[b].last || 0) - (c[a].last || 0)).find(x => c[x].on); await follow(await api("sync", {src: k})); });
}
/* systémové tlačítko zpět v telefonu; false = zavřít aplikaci */
window.appBack = () => {
  if (closeMenu) closeMenu();
  else if (!$("#modal").hidden) closeModal();
  else if ($(".mday.full")) $("[data-full]").click();
  else if ($(".mday.pick")) $(".daytitle").click();
  else if (S.page === "settings" || S.page === "cloud") go(S.prev || "home");
  else if (S.page === "places" && S.place != null) { S.place = null; go("places"); }
  else if (S.page !== "home") go("home");
  else return false;
  return true;
};
let wasSmall = small();
addEventListener("resize", () => { if (S.state.version && small() !== wasSmall) { wasSmall = small(); go(S.page); } });
function goDay(d, w) { S.day = d; S.want = w ?? null; go("day"); }

function emptyPage(main, title) {
  main.innerHTML = `<h1>${esc(title)}</h1><div class="empty"><img src="icon.svg" width="84" alt=""><h1 style="margin-top:12px">Zatím tu nic není</h1><p class="muted">Načtěte historii polohy z telefonu, nebo připojte cloud s fotkami.</p>
  <div class="card"><h2>Jak dostat historii z telefonu</h2><ol><li>${PHONE ? "Otevřete" : "V telefonu otevřete"} <b>Nastavení › Poloha › Služby určování polohy › Časová osa</b>.</li><li>Zvolte <b>Exportovat data Časové osy</b> a soubor uložte.</li><li>${PHONE ? "Soubor <b>Timeline.json</b> načtěte tady." : "Přeneste <b>Timeline.json</b> do počítače a načtěte ho tady."}</li></ol>
  <div class="row" style="justify-content:center">${PHONE ? `<button class="btn pri" data-c>${ic("cloud")}Stáhnout databázi z cloudu</button><button class="btn" data-i>${ic("plus")}Načíst soubor</button><button class="btn" data-g>${ic("gear")}Nastavení polohy</button><button class="btn" data-fon>${ic("pin")}Začít zapisovat polohu</button>` : `<button class="btn pri" data-i>${ic("plus")}Načíst soubor</button><button class="btn" data-c>${ic("cloud")}Připojit cloud</button>`}<button class="btn" data-d>Vyzkoušet na ukázce</button></div></div></div>`;
  $("[data-i]", main).onclick = importFiles; $("[data-c]", main).onclick = () => go("cloud");
  const fo = $("[data-fon]", main); if (fo) fo.onclick = turnOn;
  const gs = $("[data-g]", main); if (gs) gs.onclick = guard(() => api("open", {to: "location"}));
  $("[data-d]", main).onclick = guard(async () => { await api("demo"); S.day = null; await loadAll(); go("home"); toast("Tohle jsou vymyšlená data. Zmizí, jakmile načtete svoje."); });
}

/* ---------------------------------------------------------------- úlohy na pozadí */
let jobSeen = 0;
async function follow(r) { if (r?.job) { await watch(r.job); } }
async function watch(id) {
  const b = $("#jobbar"), T = {import: "Načítám historii", scan: "Procházím fotky", login: "Čekám na přihlášení v prohlížeči", sync: "Synchronizuji databázi", dav: "Připojuji server"};
  b.innerHTML = `<div class="row"><b class="grow"></b><button class="ib" aria-label="Zrušit" data-tip="Zrušit">${ic("x")}</button></div><div class="muted"></div><div class="prog"><i></i></div>`;
  $("button", b).onclick = () => api("cancel");
  let part = 0;
  for (;;) {
    const j = await api("job");
    if (j.id !== id) break;
    if (j.on && j.part && !part) { part = 1; await loadAll(); if ($("#modal").hidden) go(S.page); toast("Fotky už tu jsou. Čas a poloha se ještě doplňují."); }
    if (!j.on) {
      jobSeen = id; b.hidden = true;
      if (j.error && j.kind === "login") loginFailed(j.error); else if (j.error) toast(j.error, true); else { await loadAll(); if (!$("#modal").hidden) closeModal(); go(S.page); toast(j.msg); }
      return;
    }
    $("b", b).textContent = T[j.kind]; $("button", b).hidden = !["scan", "login"].includes(j.kind);
    const f = j.read ? j.done / j.read : j.f;
    $(".muted", b).textContent = j.kind === "scan" ? (j.read ? `Čtu čas a polohu: ${nf(j.done || 0)} z ${nf(j.read)}` : `Nalezeno ${nf(j.found || 0)}`) : j.name || "";
    $(".prog", b).className = "prog" + (f ? "" : " ind"); $(".prog i", b).style.width = f ? f * 100 + "%" : "";
    b.hidden = false;
    await new Promise(r => setTimeout(r, 300));
  }
  b.hidden = true;
}
/* Chyba přihlášení zůstane na obrazovce, dokud ji uživatel nezavře: vrací se k ní až z prohlížeče. */
function loginFailed(text) {
  const m = modal(`<div class="dlg" role="dialog"><h2 style="margin:0">Přihlášení se nepovedlo</h2><div style="user-select:text;overflow-wrap:anywhere">${esc(text)}</div>${PHONE ? '<div class="muted">V části Cloud zkuste „Přihlásit v aplikaci“, to prohlížeč nepotřebuje.</div>' : ""}<div class="row" style="justify-content:flex-end"><button class="btn pri" data-n>Rozumím</button></div></div>`);
  $("[data-n]", m).onclick = () => { closeModal(); go("cloud"); };
}
const importFiles = guard(async () => { const e = !S.days.size; const r = await api("import"); if (r) { if (e || S.state.demo) S.day = null; await follow(r); } });
window.nativeJob = id => guard(watch)(id);          // soubor přišel do telefonu přes Sdílet
/* tiché uložení do cloudu po změně: když z cloudu přibyla data, okno se obnoví */
setInterval(async () => {
  try { const j = await api("job"); if (j.quiet && !j.on && j.id !== jobSeen) { jobSeen = j.id; if (j.error) toast("Synchronizace: " + j.error, true); else if (/dnů|fotek|Názvů/.test(j.msg)) { await loadAll(); if ($("#modal").hidden && !$(".mday.full,.mday.pick")) go(S.page); } else { S.state = await api("state"); if (S.page === "cloud" && $("#modal").hidden) go("cloud"); } } } catch { /* aplikace se zavírá */ }
}, 10000);

/* ---------------------------------------------------------------- den po dni */
async function dayPage(main) {
  if (!S.days.size && !S.photos.length) return emptyPage(main, "Den po dni");
  if (S.day == null) S.day = lastDay();
  const mob = small(), SPEEDS = [[60, "1 min/s"], [600, "10 min/s"], [1800, "30 min/s"], [3600, "1 h/s"]], TICKS = [0, 3, 6, 9, 12, 15, 18, 21, 24].map(h => `<span style="left:${h / .24}%">${h}</span>`).join("");
  if (mob) main.innerHTML = `<div class="mday"><div class="drow"><button class="ib" data-prev aria-label="Předchozí den">${ic("left")}</button><button class="daytitle"></button><button class="chip tod" data-tod hidden>Dnes</button><button class="ib" data-next aria-label="Další den">${ic("right")}</button></div>
    <div class="mleft"><div class="mapbox"><div class="map"></div><div class="mapmsg" hidden></div><div class="mbtn"><button data-full aria-label="Mapa přes celou obrazovku">${ic("all")}</button><button data-fit aria-label="Celý den na mapě">${ic("route")}</button></div></div>
    <section class="deck"><div class="lcd"><div class="clock">12:00</div><div class="grow"><div class="where"></div><div class="sub"></div></div><button class="play"></button></div><div class="scrub"><div class="strip"></div><div class="dots"></div><input type="range" min="0" max="86399" step="1" aria-label="Čas dne"><div class="ticks">${TICKS}</div></div></section></div>
    <div class="mscroll"><div class="card cal"></div><div class="row"><div class="tags grow"></div>${ddHtml("speed", SPEEDS, S.speed, "Rychlost přehrávání")}<button class="ib" data-gpx aria-label="Uložit trasu dne jako GPX">${ic("save")}</button></div><div class="pastbox"></div><div class="card list"></div></div></div>`;
  else main.innerHTML = `<section class="deck"><div class="lcd"><div class="clock">12:00</div><div class="grow"><div class="where"></div><div class="sub"></div></div><div class="tags"></div></div>
    <div class="scrub"><div class="strip"></div><div class="dots"></div><input type="range" min="0" max="86399" step="1" aria-label="Čas dne"><div class="ticks">${TICKS}</div></div>
    <div class="ctl"><button class="ib" data-prev aria-label="Předchozí den" data-tip="Předchozí den">${ic("left")}</button><button class="play" aria-label="Přehrát den"></button><button class="ib" data-next aria-label="Další den" data-tip="Další den">${ic("right")}</button><button class="daytitle"></button><button class="chip tod" data-tod hidden>Dnes</button><span class="grow"></span>
    <button class="ib" data-fit aria-label="Celý den na mapě" data-tip="Celý den na mapě">${ic("all")}</button><button class="ib" data-gpx aria-label="Uložit trasu dne jako GPX" data-tip="Uložit trasu dne jako GPX">${ic("save")}</button>${ddHtml("speed", SPEEDS, S.speed, "Rychlost přehrávání")}</div></section>
    <div class="cols"><div class="col"><div class="card cal"></div><div class="pastbox"></div><div class="card list"></div></div><div class="mapbox"><div class="map"></div><div class="mapmsg" hidden></div></div></div>`;
  const map = newMap($(".map", main)), base = L.layerGroup().addTo(map), done = L.layerGroup().addTo(map), pl_ = new PhotoLayer(map);
  const me = L.marker([0, 0], {icon: divIcon('<div class="me"></div>', 20), zIndexOffset: 1000, interactive: false, keyboard: false});
  let rec = {segs: [], track: []}, pts = [], playing = false, raf = 0, last = 0, trail = null, seq = 0, bounds = null, calM = null, cur = -2;
  const inp = $(".scrub input", main), clock = $(".clock", main), playB = $(".play", main);

  function at(t) {                                  // poloha v čase t (absolutní místní čas)
    if (!pts.length) return null;
    let lo = 0, hi = pts.length - 1;
    if (t <= pts[0].t) return {...pts[0], n: 0}; if (t >= pts[hi].t) return {...pts[hi], n: hi};
    while (hi - lo > 1) { const m = (lo + hi) >> 1; pts[m].t <= t ? lo = m : hi = m; }
    const a = pts[lo], b = pts[hi], f = b.t > a.t ? (t - a.t) / (b.t - a.t) : 0;
    return {t, la: a.la + (b.la - a.la) * f, lo: a.lo + (b.lo - a.lo) * f, tr: a.tr === b.tr ? a.tr : b.tr, n: lo, v: a.tr === b.tr && b.t > a.t ? geoDist(a.la, a.lo, b.la, b.lo) / ((b.t - a.t) / 3600) : 0};
  }
  function seek(t, pan) {
    S.t = Math.max(0, Math.min(DAY - 1, t)); inp.value = S.t;
    const w = S.day * DAY + S.t, x = at(w); clock.textContent = hm(w);
    const tr = x && rec.track[x.tr], g = tr && rec.segs[tr.i], here = tr && w >= tr.pts[0][0] - 60 && w <= tr.pts[tr.pts.length - 1][0] + 60;
    let a = "Bez záznamu", b = "", i = -1;
    if (here) {
      i = tr.i;
      if (tr.k === "v") { const p = placeAt(g); a = p ? pname(p) : "Místo"; b = `${hm(Math.max(g.s, S.day * DAY))}–${g.e >= (S.day + 1) * DAY ? "24:00" : hm(g.e)}${p && paddr(p) ? " · " + paddr(p) : ""}`; }
      else { a = mode(tr.m)[0]; b = [x.v > .5 ? nf(x.v) + " km/h" : "", g ? km(g.km || 0) + " celkem" : ""].filter(Boolean).join(" · "); }
    } else if (!rec.track.length) b = (S.byDay.get(S.day) || []).length ? "Pro tento den jsou jen fotky" : "";
    $(".where", main).textContent = a; $(".sub", main).textContent = b;
    if (x) {
      me.setLatLng([x.la, x.lo]); if (!map.hasLayer(me)) me.addTo(map);
      trail?.setLatLngs([...pts.slice(0, x.n + 1).map(p => [p.la, p.lo]), [x.la, x.lo]]);
      if (pan && !map.getBounds().pad(-.15).contains([x.la, x.lo])) map.panTo([x.la, x.lo], {animate: true, duration: .4});
    } else me.remove();
    if (i !== cur) { cur = i; $$(".ev", main).forEach(e => { const on = +e.dataset.i === i; e.classList.toggle("on", on); if (on && playing) e.scrollIntoView({block: "nearest"}); }); }
  }
  const placeAt = g => { const s = S.days.get(S.day)?.v.find(v => v.s === Math.max(g.s, S.day * DAY)); return s && S.places[s.p]; };
  function frame(now) {
    if (!playing) return;
    const dtm = Math.min(.1, (now - last) / 1000); last = now;
    const x = at(S.day * DAY + S.t), tr = x && rec.track[x.tr], end = tr?.k === "v" ? tr.pts[1][0] - S.day * DAY : 0;
    let n = S.t + dtm * S.speed * (end - S.t > 1200 ? 8 : 1);          // dlouhé pobyty se přeskakují rychleji
    if (end > S.t + 1200) n = Math.min(n, end - 1100);
    if (n >= DAY - 1) { play(false); seek(DAY - 1); return; }
    seek(n, true); raf = requestAnimationFrame(frame);
  }
  function play(on) {
    playing = on; playB.innerHTML = ic(on ? "pause" : "play"); playB.setAttribute("aria-label", on ? "Pozastavit" : "Přehrát den"); cancelAnimationFrame(raf);
    if (on) { if (S.t > DAY - 60) S.t = 0; last = performance.now(); raf = requestAnimationFrame(frame); }
  }
  function calendar() {
    const y = calM[0], m = calM[1], a = dayNum(y, m, 1), n = dayNum(y, m + 1, 1) - a, v = [];
    for (let d = a; d < a + n; d++) if (S.days.get(d)?.km) v.push(S.days.get(d).km);
    const mx = Math.max(...v, 1);
    $(".cal", main).innerHTML = `<div class="head"><button class="ib" data-m="-1" aria-label="Předchozí měsíc">${ic("left")}</button><span>${fmt(a * DAY, D.month)}</span><button class="ib" data-m="1" aria-label="Další měsíc">${ic("right")}</button></div>
      <div class="grid7">${["po", "út", "st", "čt", "pá", "so", "ne"].map(x => `<em>${x}</em>`).join("")}${"<span></span>".repeat(wd(a))}${Array.from({length: n}, (_, i) => { const d = a + i, s = S.days.get(d), ph = (S.byDay.get(d) || []).length; return `<button data-d="${d}" class="${s ? "has" : ""} ${ph ? "ph" : ""} ${d === S.day ? "on" : ""}" ${s ? `style="--p:${Math.round(10 + Math.sqrt(s.km / mx) * 55)}%"` : ""} data-tip="${fmt(d * DAY, D.mid)}${s ? ": " + km(s.km) : ""}${ph ? ", " + pl(ph, "fotka", "fotky", "fotek") : ""}">${i + 1}</button>`; }).join("")}</div>`;
    $$("[data-m]", main).forEach(b => b.onclick = () => { const x = new Date(Date.UTC(y, m + +b.dataset.m, 1)); calM = [x.getUTCFullYear(), x.getUTCMonth()]; calendar(); });
    $$(".cal [data-d]", main).forEach(b => b.onclick = () => { $(".mday", main)?.classList.remove("pick"); open(+b.dataset.d); });
  }
  function past() {
    const y = year(S.day), m = monthOf(S.day), dd = dt(S.day * DAY).getUTCDate(), out = [];
    const first = year(Math.min(...S.days.keys(), S.photos[0] ? Math.floor(S.photos[0].w / DAY) : Infinity));
    for (let v = y - 1; v >= first; v--) { const d = dayNum(v, m, dd), s = S.days.get(d), n = (S.byDay.get(d) || []).length; if ((s || n) && dt(d * DAY).getUTCMonth() === m) out.push([d, y - v, s, n]); }
    $(".pastbox", main).innerHTML = out.length ? `<div class="muted" style="margin:0 0 5px 2px">Tento den v minulosti</div><div class="past">${out.map(([d, k, s, n]) => { const far = s?.v.map(v => S.places[v.p]).filter(p => p !== S.home).sort((a, b) => b.ms - a.ms).pop(); return `<button data-d="${d}"><b>před ${k === 1 ? "rokem" : k + " lety"}</b><span class="muted">${esc([far && pname(far), n && pl(n, "fotka", "fotky", "fotek")].filter(Boolean).join(" · ") || km(s?.km || 0))}</span></button>`; }).join("")}</div>` : "";
    $$(".past button", main).forEach(b => b.onclick = () => open(+b.dataset.d));
  }
  async function open(d) {
    const my = ++seq, want = S.want; S.want = null; play(false); S.day = d; calM = [year(d), monthOf(d)]; calendar(); past();
    $("[data-tod]", main).hidden = d === today();
    $(".daytitle", main).textContent = fmt(d * DAY, mob ? {k: "lm", o: {weekday: "long", day: "numeric", month: "numeric", year: "numeric"}} : D.long);
    const r = await api("day", {d}); if (my !== seq) return;
    rec = r; pts = []; rec.track.forEach((t, i) => t.pts.forEach(p => pts.push({t: p[0], la: p[1], lo: p[2], tr: i})));
    base.clearLayers(); done.clearLayers(); cur = -2;
    const day0 = d * DAY, sum = S.days.get(d) || {km: 0, m: {}, v: []};
    const ph = (S.byDay.get(d) || []).map(p => { if (p.la != null || !pts.length) return p; const x = at(p.w); return {...p, la: x.la, lo: x.lo}; });
    for (const t of rec.track) if (t.k === "a") {
      const l = t.pts.map(p => [p[1], p[2]]);
      L.polyline(l, {color: "#fff", weight: 8, opacity: .75, interactive: false}).addTo(base);
      L.polyline(l, {color: mode(t.m)[1], weight: 5, dashArray: t.i < 0 ? "2 9" : null}).bindTooltip(mode(t.m)[0], {sticky: true}).on("click", e => { let b = 1e9, w = t.pts[0][0]; for (const p of t.pts) { const q = geoDist(p[1], p[2], e.latlng.lat, e.latlng.lng); if (q < b) { b = q; w = p[0]; } } seek(w - day0); }).addTo(base);
    }
    const seen = new Set();
    for (const t of rec.track) if (t.k === "v") { const p = placeAt(rec.segs[t.i]); if (!p || seen.has(p.i)) continue; seen.add(p.i); L.marker([p.la, p.lo], {icon: divIcon(`<div class="pin">${ic(picon(p))}</div>`, 30), title: pname(p)}).on("click", () => { S.place = p.i; go("places"); }).addTo(base); }
    trail = L.polyline([], {color: "#0f172a", weight: 2, opacity: .55, interactive: false}).addTo(done);
    pl_.set(ph);
    $(".strip", main).innerHTML = rec.track.map(t => { const a = (t.pts[0][0] - day0) / 864, b = (t.pts[t.pts.length - 1][0] - day0) / 864, p = t.k === "v" && placeAt(rec.segs[t.i]); return `<i style="left:${a}%;width:${b - a}%;background:${t.k === "v" ? `color-mix(in srgb,var(--accent) ${p === S.home ? 28 : 60}%,transparent)` : mode(t.m)[1]}"></i>`; }).join("");
    $(".dots", main).innerHTML = ph.map(p => `<i style="left:${(p.w - day0) / 864}%"></i>`).join("");
    $(".tags", main).innerHTML = [[km(sum.km), "route"], ...Object.entries(sum.m).filter(([, x]) => x[0] > .1).sort((a, b) => b[1][0] - a[1][0]).slice(0, 4).map(([m, x]) => [km(x[0]), mode(m)[2]]), ph.length ? [ph.length, "image"] : null].filter(Boolean).map(([t, i]) => `<span class="tag">${ic(i)}${t}</span>`).join("");
    timeline(ph); askFirst(rec.segs.filter(g => g.k === "v").map(placeAt).filter(Boolean)); S.onNames = n => { if (n && my === seq) { timeline(ph); cur = -2; seek(S.t); } };
    const msg = $(".mapmsg", main); msg.hidden = !!(pts.length || ph.length); msg.textContent = "Pro tento den tu není žádný záznam.";
    const ll = [...pts.map(p => [p.la, p.lo]), ...ph.filter(p => p.la != null).map(p => [p.la, p.lo])];
    bounds = ll.length ? L.latLngBounds(ll) : null; map.invalidateSize(); fit();
    const firstMove = rec.track.find(t => t.k === "a");
    seek(want != null ? want - day0 : firstMove ? Math.max(0, firstMove.pts[0][0] - day0 - 60) : 12 * 3600);
  }
  const fit = () => bounds && map.fitBounds(bounds.pad(.12), {maxZoom: 16, animate: false});
  function timeline(ph) {
    const box = $(".list", main), day0 = S.day * DAY, used = new Set(); let h = "";
    const pen = (i, g) => g.g === 2 || S.state.demo ? "" : `<button class="ib pen" data-pen="${i}" aria-label="Opravit" data-tip="Opravit">${ic("edit")}</button>`;
    const thumbs = l => l.length ? `<div class="thumbs">${l.slice(0, 5).map((p, i) => `<button class="th ${p.video ? "v" : ""}" data-ph="${ph.indexOf(p)}" data-tip="${hm(p.w)} ${esc(p.name)}"><img loading="lazy" alt="" src="${esc(photoUrl(p.id))}">${i === 4 && l.length > 5 ? `<span class="more">+${l.length - 4}</span>` : ""}</button>`).join("")}</div>` : "";
    const between = (a, b) => ph.filter(p => p.w >= a && p.w < b && !used.has(p) && used.add(p));
    rec.segs.forEach((g, i) => {
      const s = Math.max(g.s, day0), e = Math.min(g.e, day0 + DAY), before = between(day0, s);
      h += thumbs(before);
      if (g.k === "v") { const p = placeAt(g); h += `<button class="ev" data-i="${i}" data-t="${s}"><time>${hm(s)}</time><span class="dot" style="background:var(--accent)">${ic(p ? picon(p) : "pin")}</span><span><b>${esc(p ? pname(p) : "Místo")}</b><span class="muted">${g.g === 2 ? "podle fotek" : dur(e - s)}${p && paddr(p) ? " · " + esc(paddr(p)) : ""}${g.sub?.length ? `<br>také ${esc(g.sub.join(", "))}` : ""}${g.q ? "<br><i>nejsem si jistý</i>" : ""}</span></span></button>${pen(i, g)}`; }
      else h += `<button class="ev" data-i="${i}" data-t="${s}"><time>${hm(s)}</time><span class="dot" style="background:${mode(g.m)[1]}">${ic(mode(g.m)[2])}</span><span><b>${mode(g.m)[0]}</b><span class="muted">${km(g.km || 0)} · ${dur(e - s)}${g.q ? "<br><i>nejsem si jistý</i>" : ""}</span></span></button>${pen(i, g)}`;
      h += thumbs(between(s, e));
    });
    h += thumbs(ph.filter(p => !used.has(p)));
    box.innerHTML = h || `<p class="muted" style="padding:8px">Žádný záznam.</p>`;
    $$(".ev", box).forEach(b => { b.onclick = () => { const w = +b.dataset.t; seek(w - day0 + 1, true); }; b.ondblclick = () => { const g = rec.segs[b.dataset.i], p = g.k === "v" && placeAt(g); if (p) { S.place = p.i; go("places"); } }; });
    $$("[data-pen]", box).forEach(b => b.onclick = () => fixDialog(rec.segs[b.dataset.pen]));
    $$("[data-ph]", box).forEach(b => b.onclick = () => lightbox(ph, +b.dataset.ph));
  }
  const step = k => { const all = [...new Set([...S.days.keys(), ...S.byDay.keys()])].sort((a, b) => a - b), n = k > 0 ? all.find(d => d > S.day) : all.filter(d => d < S.day).pop(); if (n != null) open(n); };
  playB.onclick = () => play(!playing); inp.oninput = () => { play(false); seek(+inp.value, true); };
  $("[data-tod]", main).onclick = goToday;
  $("[data-prev]", main).onclick = () => step(-1); $("[data-next]", main).onclick = () => step(1); $("[data-fit]", main).onclick = fit;
  $("[data-gpx]", main).onclick = guard(async () => { const r = await api("export", {d: S.day}); if (r) toast("Uloženo: " + r.saved); });
  bindDd(main, "speed", SPEEDS, v => S.speed = v);
  if (mob) {
    const box = $(".mday", main); let x0 = null, y0 = 0;
    $("[data-full]", main).onclick = () => { box.classList.toggle("full"); requestAnimationFrame(() => { map.invalidateSize({animate: false}); fit(); }); };
    for (const el of [$(".drow", main), $(".mscroll", main)]) {        // přejetí prstem = jiný den
      el.addEventListener("touchstart", e => { x0 = e.target.closest(".past,.thumbs") ? null : e.touches[0].clientX; y0 = e.touches[0].clientY; }, {passive: true});
      el.addEventListener("touchend", e => { if (x0 == null) return; const t = e.changedTouches[0], dx = t.clientX - x0; if (Math.abs(dx) > 80 && Math.abs(t.clientY - y0) < 50) step(dx > 0 ? -1 : 1); });
    }
  }
  $(".daytitle", main).onclick = () => { if (mob) $(".mday", main).classList.toggle("pick"), $(".mscroll", main).scrollTop = 0; calM = [year(S.day), monthOf(S.day)]; calendar(); };
  const keys = e => { if (!$("#modal").hidden || /INPUT|TEXTAREA/.test(e.target.tagName) && e.target !== inp) return; if (e.key === " " && e.target.tagName !== "BUTTON") { e.preventDefault(); play(!playing); } if (e.key === "PageUp") step(-1); if (e.key === "PageDown") step(1); };
  document.addEventListener("keydown", keys);
  stopPage = () => { seq++; play(false); document.removeEventListener("keydown", keys); map.remove(); };
  play(false);
  await guard(open)(S.day);
}

/* ---------------------------------------------------------------- místa */
function placesPage(main) {
  if (!S.places.length) return emptyPage(main, "Místa");
  main.innerHTML = `<h1>Místa</h1><div class="cols pcols"><div class="col" id="pp"></div><div class="mapbox"><div class="map"></div></div></div>`;
  const map = newMap($(".map", main)), g = L.layerGroup().addTo(map), max = Math.max(...S.places.map(p => p.ms), 1), dots = [];
  for (const p of [...S.places].sort((a, b) => b.ms - a.ms)) dots[p.i] = L.circleMarker([p.la, p.lo], {radius: 5 + 17 * Math.sqrt(p.ms / max), color: "#fff", weight: 1.5, fillColor: "#0d9488", fillOpacity: .75}).bindTooltip(() => esc(pname(p))).on("click", () => detail(p)).addTo(g);
  const box = $("#pp", main), SORT = [["ms", "Nejvíc času"], ["n", "Nejvíc návštěv"], ["last", "Naposledy"]]; let q = S.pq || "", sort = S.ps || "ms";
  function list() {
    if (S.place != null) { S.place = null; topBar("places"); }
    box.innerHTML = `<div class="row" style="flex-wrap:nowrap"><input type="search" class="grow" placeholder="Kdy jsem byl v…" value="${esc(q)}" aria-label="Hledat místo">${ddHtml("sort", SORT, sort, "Řadit")}</div><div class="card nm"></div><div class="card list"></div>`;
    const fill = () => {
      const nrm = s => s.toLowerCase().normalize("NFD").replace(/[\u0300-\u036f]/g, ""), k = nrm(q);
      const l = S.places.filter(p => !k || nrm(pname(p) + " " + paddr(p)).includes(k)).sort((a, b) => b[sort] - a[sort]);
      $(".list", box).innerHTML = l.slice(0, 300).map(p => `<button class="pl" data-p="${p.i}"><span class="dot" style="background:var(--accent)">${ic(picon(p))}</span><span><b>${esc(pname(p))}</b><span class="muted">naposledy ${fmt(p.last * DAY, D.short)}</span></span><span class="r">${p.n}×<br><span class="muted">${p.ms ? hours(p.ms) : ""}</span></span></button>`).join("") + (l.length > 300 ? `<p class="muted" style="padding:8px">Zobrazeno 300 z ${nf(l.length)}. Upřesněte hledání.</p>` : "") || `<p class="muted" style="padding:8px">Nic takového tu není. Názvy míst si můžete doplnit sami, nebo počkat, až se zjistí samy.</p>`;
      $$("[data-p]", box).forEach(b => b.onclick = () => detail(S.places[b.dataset.p]));
    };
    $("input", box).oninput = e => { q = S.pq = e.target.value; fill(); }; bindDd(box, "sort", SORT, v => { sort = S.ps = v; fill(); });
    const note = () => { const c = $(".nm", box); c.hidden = NM.on && !NM.left; c.innerHTML = NM.on ? `<span class="muted">${namesText()}</span>` : `<div class="row"><span class="muted grow">Názvy míst se samy nedoplňují.</span><button class="btn" data-a>${ic("pin")}Doplňovat</button></div>`; const b = $("[data-a]", c); if (b) b.onclick = guard(async () => { await setNames(true); note(); }); };
    S.onNames = n => { note(); if (n) { const l = $(".list", box), y = l.scrollTop, z = box.scrollTop; fill(); l.scrollTop = y; box.scrollTop = z; } };
    if (S.state.demo) $(".nm", box).hidden = true; else note();
    fill(); map.fitBounds(L.latLngBounds(S.places.filter(p => !k0(p)).map(p => [p.la, p.lo])).pad(.1), {maxZoom: 14, animate: false});
  }
  const k0 = p => S.home && S.places.length > 3 && geoDist(S.home.la, S.home.lo, p.la, p.lo) > 150;       // úvodní pohled: okolí domova
  async function addr(p) { const r = await api("address", {key: p.key, la: p.la, lo: p.lo}); S.names.set(p.key, {...nameOf(p), key: p.key, la: p.la, lo: p.lo, addr: r.addr}); }
  let shown = null;
  function detail(p) {
    if (S.place !== p.i) { S.place = p.i; topBar("places"); } box.scrollTop = 0; if (shown !== p) { shown = p; askFirst([p]); }
    const was = pname(p); S.onNames = () => { if (pname(p) !== was && !$("input", box).value && document.activeElement !== $("input", box)) detail(p); };
    map.setView([p.la, p.lo], Math.max(15, map.getZoom()), {animate: false});
    const ph = S.photos.filter(x => x.la != null && geoDist(x.la, x.lo, p.la, p.lo) < .3), v = [...p.vis].reverse();
    box.innerHTML = `<div class="row backrow"><button class="btn" data-b>${ic("left")}Všechna místa</button></div><div class="card"><div class="row" style="flex-wrap:nowrap"><span class="dot" style="background:var(--accent)">${ic(picon(p))}</span><input type="text" class="grow" maxlength="80" value="${esc(nameOf(p).name || "")}" placeholder="${esc(pname(p))}" aria-label="Vlastní název místa"><button class="btn pri" data-s>Uložit</button></div>
      <p class="muted" style="margin:10px 0">${esc(paddr(p) || `${p.la.toFixed(5)}, ${p.lo.toFixed(5)}`)}</p><button class="btn" data-a>${ic("pin")}Zjistit adresu z OpenStreetMap</button>
      <div class="kv" style="margin-top:12px"><span class="grow">Naposledy</span><b>${fmt(p.last * DAY, D.mid)}</b></div><div class="kv"><span class="grow">Poprvé</span><b>${fmt(p.first * DAY, D.mid)}</b></div><div class="kv" style="padding-bottom:0"><span class="grow">${pl(p.n, "návštěva", "návštěvy", "návštěv")}</span><b>${p.ms ? hours(p.ms) : ""}</b></div>
      ${ph.length ? `<div class="thumbs" style="margin:12px 0 0">${ph.slice(-7).map((x, i) => `<button class="th" data-ph="${ph.length - Math.min(7, ph.length) + i}"><img alt="" src="${esc(photoUrl(x.id))}"></button>`).join("")}</div>` : ""}</div>
      <div class="card list">${v.slice(0, 500).map(x => `<button class="vis" data-d="${x.d}" data-w="${x.s}"><span>${fmt(x.s, D.mid)}</span><span class="muted">${hm(x.s)} · ${dur(x.e - x.s)}</span></button>`).join("")}</div>`;
    $("[data-b]", box).onclick = list; $("[data-a]", box).onclick = guard(async e => { e.currentTarget.disabled = true; if (S.state.demo) throw new Error("Na ukázce se adresy nezjišťují."); await addr(p); detail(p); });
    const save = guard(async () => { const name = $("input", box).value.trim(); await api("name", {key: p.key, la: p.la, lo: p.lo, name}); S.names.set(p.key, {...nameOf(p), key: p.key, la: p.la, lo: p.lo, name}); toast("Název uložen."); detail(p); });
    $("[data-s]", box).onclick = save; $("input", box).onkeydown = e => { if (e.key === "Enter") save(); };
    $$("[data-d]", box).forEach(b => b.onclick = () => goDay(+b.dataset.d, +b.dataset.w)); $$("[data-ph]", box).forEach(b => b.onclick = () => lightbox(ph, +b.dataset.ph));
  }
  stopPage = () => map.remove();
  S.place != null && S.places[S.place] ? detail(S.places[S.place]) : list();
}

/* ---------------------------------------------------------------- fotky */
/* fotky přišly s databází z jiného zařízení, ale jejich cloud tu není připojený */
const offClouds = () => Object.entries(S.state.cloud || {}).filter(([k, c]) => !c.on && S.state.counts[k]).map(([, c]) => c.title);
function photosPage(main) {
  if (!S.photos.length) {
    main.innerHTML = `<h1>Fotky</h1><div class="empty"><h1>Připojte svoje fotky</h1><p class="muted">Vyberte složku na OneDrivu, pCloudu nebo v počítači. Fotky se samy zařadí ke dnům a na mapu.</p><button class="btn pri" style="margin:auto">${ic("cloud")}Vybrat fotky</button></div>`;
    $("button", main).onclick = () => go("cloud"); return;
  }
  const ys = [...new Set(S.photos.map(p => dt(p.w).getUTCFullYear()))].sort((a, b) => b - a), v = S.phView || (S.photos.some(p => p.la != null) ? "map" : "grid"), y = ys.includes(S.phYear) || S.phYear === "all" ? S.phYear : v === "map" ? "all" : ys[0];
  const ps = S.photos.filter(p => (y === "all" && v === "map") || dt(p.w).getUTCFullYear() === (y === "all" ? ys[0] : y)), loc = ps.filter(p => p.la != null);
  main.innerHTML = `<div class="row"><h1>Fotky</h1><span class="muted grow">${pl(ps.length, "fotka", "fotky", "fotek")}${v === "map" ? `, na mapě ${nf(loc.length)}` : ""}</span><button class="chip ${v === "map" ? "on" : ""}" data-v="map">Mapa</button><button class="chip ${v === "grid" ? "on" : ""}" data-v="grid">Mřížka</button></div>
    <div class="row">${v === "map" ? `<button class="chip ${y === "all" ? "on" : ""}" data-y="all">Vše</button>` : ""}${ys.map(x => `<button class="chip ${x === y || (y === "all" && v !== "map" && x === ys[0]) ? "on" : ""}" data-y="${x}">${x}</button>`).join("")}</div>
    ${offClouds().length ? `<div class="card row warn"><span class="grow">Některé fotky jsou v cloudu ${esc(offClouds().join(" a "))}, který tu není připojený. Bez něj se nezobrazí.</span><button class="btn pri" data-con>Připojit</button></div>` : ""}
    ${v === "map" && !loc.length ? `<div class="card">Tyhle fotky zatím nemají polohu, proto na mapě nejsou. Najdete je v Mřížce. Polohu doplní <b>Cloud › Fotky › Aktualizovat</b>, nejlépe na počítači.</div>` : ""}
    ${v === "map" ? '<div class="grow" style="min-height:0"><div class="mapbox"><div class="map"></div></div></div>' : '<div class="scroll"></div>'}`;
  const con = $("[data-con]", main); if (con) con.onclick = () => go("cloud");
  $$("[data-v]", main).forEach(b => b.onclick = () => { S.phView = b.dataset.v; go("photos"); }); $$("[data-y]", main).forEach(b => b.onclick = () => { S.phYear = b.dataset.y === "all" ? "all" : +b.dataset.y; go("photos"); });
  if (v === "map") {
    const map = newMap($(".map", main)); stopPage = () => map.remove(); map.invalidateSize();
    if (loc.length) map.fitBounds(L.latLngBounds(loc.map(p => [p.la, p.lo])).pad(.08), {maxZoom: 15, animate: false});
    new PhotoLayer(map).set(ps); return;
  }
  const by = new Map(), rev = [...ps].reverse(); rev.forEach((p, i) => { const d = Math.floor(p.w / DAY); (by.get(d) || by.set(d, []).get(d)).push(i); });
  $(".scroll", main).innerHTML = [...by].map(([d, l]) => `<button class="gal-h" data-d="${d}">${fmt(d * DAY, D.long)}</button><div class="gal">${l.reverse().map(i => `<button class="th ${rev[i].video ? "v" : ""}" data-i="${i}" aria-label="${esc(rev[i].name)}"><img loading="lazy" alt="" src="${esc(photoUrl(rev[i].id))}"></button>`).join("")}</div>`).join("");
  $(".scroll", main).onclick = e => { const b = e.target.closest("[data-i]"), h = e.target.closest("[data-d]"); if (b) lightbox(ps, ps.length - 1 - +b.dataset.i); else if (h) goDay(+h.dataset.d); };
}

/* ---------------------------------------------------------------- cloud */
/* výchozí cloud: tam se databáze ukládá sama, stejně jako v AudioForge a Kinosálu */
const mainCloud = () => S.state.cloud[S.state.autosync]?.on ? S.state.autosync : "";
const dbFolder = k => browse(k, "", {db: true, title: "Složka pro databázi", use: "Použít tuto složku", root: "Použít kořenovou složku", pick: async path => { await api("dbdir", {src: k, path}); await follow(await api("sync", {src: k})); }});
const setMain = async k => { await api("set", {autosync: k}); S.state.autosync = k; if (k !== "off") await follow(await api("sync", {src: k})); if ($("#modal").hidden) go(S.page); };
function pickMain(k) {
  if (k === "off" || S.state.cloud[k].on) return setMain(k);
  if (k === "dav") return davLogin(() => setMain(k));
  return api("login", {src: k}).then(follow).then(() => { if (S.state.cloud[k].on) return setMain(k); });
}
function mainCard() {
  const st = S.state, k = mainCloud(), c = st.cloud[k];
  return `<section class="card"><h2>Výchozí cloud</h2><p class="muted" style="margin-top:0">Sem se databáze polohy ukládá sama po každé změně. Na počítači i v telefonu vyberte stejný.</p>
    <div class="row wrap">${Object.entries(st.cloud).map(([i, x]) => `<button class="chip ${i === k ? "on" : ""}" data-mc="${i}">${x.title}</button>`).join("")}<button class="chip ${k ? "" : "on"}" data-mc="off">Vypnuto</button></div>
    ${c ? `<div class="kv"><span class="grow full">Složka: <b>/${esc(c.dir)}</b><br><span class="muted">${esc(c.user || "")}</span></span><button class="btn" data-md>${ic("folder")}Vybrat složku</button><button class="btn" data-ms>${ic("sync")}Synchronizovat</button></div>` : ""}</section>`;
}
function bindMain(main) {
  $$("[data-mc]", main).forEach(b => b.onclick = guard(() => pickMain(b.dataset.mc)));
  const d = $("[data-md]", main), s = $("[data-ms]", main);
  if (d) d.onclick = () => dbFolder(mainCloud()); if (s) s.onclick = guard(async () => follow(await api("sync", {src: mainCloud()})));
}
function cloudPage(main) {
  const st = S.state, n = k => st.counts[k] || 0, L_ = st.local;
  const ago = t => t ? fmt(t - new Date(t * 1000).getTimezoneOffset() * 60, {k: "ago", o: {day: "numeric", month: "numeric", hour: "2-digit", minute: "2-digit"}}) : "zatím ne";
  const def = mainCloud();
  const cnt = k => n(k) ? `<br><span class="muted">${pl(n(k), "fotka", "fotky", "fotek")}</span>` : "";
  const card = (k, c) => `<section class="card" data-src="${k}"><div class="svc">${tile(k === "dav" ? "server" : "cloud")}<div class="grow"><b>${c.title}${k === def ? ' <span class="tag">výchozí</span>' : ""}</b><span class="muted">${c.on ? esc(c.user || "připojeno") : k === "dav" ? "Nextcloud, NAS nebo jiný server" : "nepřipojeno"}</span></div>${c.on ? '<button class="btn" data-out>Odpojit</button>' : '<button class="btn pri" data-in>Připojit</button>'}</div>
    ${c.on ? `<div class="kv"><span class="grow full">Databáze: <b>/${esc(c.dir)}</b><br><span class="muted">synchronizováno: ${ago(c.last)}</span></span><button class="btn" data-dir>${ic("folder")}Vybrat složku</button><button class="btn" data-sync>${ic("sync")}Synchronizovat</button></div>
    ${c.photos ? `<div class="kv"><span class="grow">Fotky: <b>${esc(st.folders[k] != null ? "/" + st.folders[k] : n(k) ? "seznam z jiného zařízení" : "složka nevybrána")}</b>${cnt(k)}</span>${st.folders[k] != null ? `<button class="btn" data-re>${ic("sync")}Aktualizovat</button>` : ""}<button class="btn" data-pick>${ic("folder")}Vybrat složku</button></div>` : ""}` : `<div class="muted">${k === "dav" ? "Jen pro databázi, fotky zůstávají na OneDrivu a pCloudu." : "Přihlásíte se v prohlížeči. Aplikace heslo nikdy neuvidí."}</div>${PHONE && k !== "dav" ? `<div class="kv" style="margin-top:10px"><span class="grow muted">Když to přes prohlížeč nevyjde</span><button class="btn" data-app>Přihlásit v aplikaci</button></div>` : ""}`}</section>`;
  main.innerHTML = `<h1>Cloud</h1><div class="scroll"><div class="cards">
    <section class="card wide"><div class="svc">${tile("db")}<div class="grow"><b>Databáze ve vašem cloudu</b><span class="muted">Celá historie je v souboru casovaosa.db. Počítač i telefon ho čtou ze stejné složky a změny se sloučí.</span></div></div>
      <div class="kv"><span class="grow">Výchozí cloud, kam se ukládá sama: <b>${def ? st.cloud[def].title : "vypnuto"}</b></span><button class="btn" data-chg>${ic("gear")}Změnit</button></div></section>
    ${Object.entries(st.cloud).map(([k, c]) => card(k, c)).join("")}
    <section class="card" data-src="${L_.key}"><div class="svc">${tile(L_.key === "phone" ? "phone" : "disk")}<div class="grow"><b>${L_.title}</b><span class="muted">${L_.sub}</span></div></div><div class="kv"><span class="grow">Fotky: <b>${esc(st.folders[L_.key] ?? (L_.key === "phone" ? "nenačteny" : "složka nevybrána"))}</b>${cnt(L_.key)}</span>${st.folders[L_.key] != null ? `<button class="btn" data-un>Odebrat</button><button class="btn" data-re>${ic("sync")}Aktualizovat</button>` : ""}${L_.key === "phone" && st.folders.phone != null ? "" : `<button class="btn" data-pick>${ic(L_.key === "phone" ? "image" : "folder")}${L_.key === "phone" ? "Načíst fotky" : "Vybrat složku"}</button>`}</div></section></div></div>`;
  const re = async () => { await loadAll(); go("cloud"); };
  $$("[data-src]", main).forEach(c => {
    const k = c.dataset.src, on = (s, f) => { const b = $(`[data-${s}]`, c); if (b) b.onclick = guard(f); };
    on("in", async () => k === "dav" ? davLogin() : follow(await api("login", {src: k}))); on("app", async () => follow(await api("login", {src: k, app: true}))); on("out", async () => { await api("logout", {src: k}); await re(); });
    on("sync", async () => follow(await api("sync", {src: k}))); on("re", async () => follow(await api("scan", {src: k, path: st.folders[k]})));
    on("un", async () => { await api("unscan", {src: k}); await re(); });
    on("pick", async () => k === L_.key ? follow(await api("scan", {src: k})) : browse(k, "", {title: "Složka s fotkami", use: "Použít tuto složku", root: "Použít celý disk", pick: async path => follow(await api("scan", {src: k, path}))}));
    on("dir", async () => dbFolder(k));
  });
  $("[data-chg]", main).onclick = () => go("settings");
}
function davLogin(then) {
  const m = modal(`<form class="dlg" role="dialog"><h2 style="margin:0">Připojit server</h2><label>Adresa WebDAV<input type="text" name="u" required inputmode="url" autocapitalize="off" spellcheck="false" placeholder="https://server/remote.php/dav/files/uzivatel"></label><label>Jméno<input type="text" name="n" autocapitalize="off" spellcheck="false" autocomplete="off"></label><label>Heslo<input type="password" name="p" autocomplete="off"></label><span class="muted">U Nextcloudu si v Nastavení › Zabezpečení vytvořte heslo aplikace.</span><div class="row" style="justify-content:flex-end"><button type="button" class="btn" data-n>Zrušit</button><button class="btn pri">Připojit</button></div></form>`), f = $("form", m);
  $("[data-n]", m).onclick = closeModal; f.u.focus();
  f.onsubmit = guard(async e => { e.preventDefault(); const r = await api("login", {src: "dav", url: f.u.value, user: f.n.value, password: f.p.value}); await follow(r); if (then && S.state.cloud.dav.on) await then(); });
}
/* Procházení složek v cloudu: pro fotky i pro databázi, tam jde složku i založit. */
async function browse(src, start, o) {
  let path = start;
  const show = guard(async () => {
    const m = modal(`<div class="dlg" role="dialog"><h2 style="margin:0">${o.title}</h2><div class="row" style="flex-wrap:nowrap"><button class="btn" data-up ${path ? "" : "disabled"}>${ic("left")}Zpět</button><b class="grow" style="overflow-wrap:anywhere">/${esc(path)}</b>${o.db ? `<button class="ib" data-mk aria-label="Nová složka" data-tip="Nová složka">${ic("plus")}</button>` : ""}</div><div class="files"><p class="muted" style="padding:8px">Načítám…</p></div><div class="row" style="justify-content:flex-end"><button class="btn" data-n>Zrušit</button><button class="btn pri" data-y>${path ? o.use : o.root}</button></div></div>`);
    const my = $(".dlg", m), p = path;
    $("[data-n]", m).onclick = closeModal; $("[data-up]", m).onclick = () => { path = path.split("/").slice(0, -1).join("/"); show(); };
    $("[data-y]", m).onclick = guard(async () => { closeModal(); await o.pick(p); });
    const mk = $("[data-mk]", m); if (mk) mk.onclick = () => {
      if ($(".mk", my)) return;
      $(".files", my).insertAdjacentHTML("beforebegin", `<form class="row mk" style="flex-wrap:nowrap"><input type="text" class="grow" maxlength="80" placeholder="Název nové složky" aria-label="Název nové složky"><button class="btn">Vytvořit</button></form>`);
      const f = $(".mk", my); $("input", f).focus(); f.onsubmit = guard(async e => { e.preventDefault(); $("button", f).disabled = true; try { path = await api("mkdir", {src, path: p, name: $("input", f).value}); } finally { if (f.isConnected) $("button", f).disabled = false; } show(); });
    };
    let r; try { r = await api("folders", {src, path: p, db: !!o.db}); } catch (e) { if (my.isConnected) $(".files", my).innerHTML = `<p style="padding:8px">${esc(e.message)}</p>`; return; }
    if (!my.isConnected) return;
    const hit = x => (o.db ? /^(moje dokumenty|dokumenty|documents|datab[aá]ze|casovaosa)$/i : /^(fotky|obr[aá]zky|pictures|photos)$/i).test(x) ? 0 : 1; r.dirs.sort((a, b) => hit(a) - hit(b));
    $(".files", my).innerHTML = (r.db ? `<div class="found">${ic("db")}<span>Tady už databáze Časové osy je.</span></div>` : "") + (r.dirs.map(x => `<button data-f="${esc(x)}">${ic("folder")}<span>${esc(x)}</span></button>`).join("") || '<p class="muted" style="padding:8px">Žádné další podsložky.</p>');
    $$("[data-f]", my).forEach(b => b.onclick = () => { path = (p ? p + "/" : "") + b.dataset.f; show(); });
  });
  await show();
}

/* ---------------------------------------------------------------- nastavení */
function settingsPage(main) {
  const st = S.state, d = [...S.days.keys()];
  main.innerHTML = `<h1>Nastavení</h1><div class="scroll"><div class="cards">${followCard()}${mainCard()}
    <section class="card"><h2>Historie polohy</h2><p class="muted" style="margin-top:0">${d.length ? `${st.demo ? "Ukázková data" : pl(d.length, "den", "dny", "dnů")} od ${fmt(Math.min(...d) * DAY, D.short)} do ${fmt(Math.max(...d) * DAY, D.short)}.` : "Zatím nic není načteno."}</p>
      <ol class="steps"><li>${PHONE ? "" : "V telefonu: "}Nastavení › Poloha › Služby určování polohy › Časová osa › Exportovat data.</li><li>Soubor Timeline.json ${PHONE ? "" : "přeneste do počítače a "}načtěte${PHONE ? " tady" : " ho"}.</li><li>Příště stačí načíst nový export, sloučí se s tím, co už tu je i co zapsal telefon, a nic se nezdvojí.</li></ol><p class="muted">Umí i starší exporty Takeout, trasy GPX a zálohu .db. Jde vybrat víc souborů najednou.</p><button class="btn pri" data-i>${ic("plus")}Načíst soubory</button>${PHONE ? ` <button class="btn" data-loc>${ic("gear")}Nastavení polohy</button>` : ""}</section>
    <section class="card"><h2>Vzhled</h2><div class="row">${[["dark", "Tmavý"], ["light", "Světlý"], ["mussel", "Mušle"]].map(([k, n]) => `<button class="chip ${st.theme === k ? "on" : ""}" data-th="${k}">${n}</button>`).join("")}</div></section>
    <section class="card"><h2>Názvy míst</h2><div class="row"><button class="chip ${st.names ? "on" : ""}" data-nm="1">Doplňovat samo</button><button class="chip ${st.names ? "" : "on"}" data-nm="">Vypnuto</button></div><p class="muted nmt" style="margin-bottom:0"></p></section>
    <section class="card"><h2>Zajímavosti na Domů</h2><div class="row"><button class="chip ${st.wiki ? "on" : ""}" data-wi="1">I z Wikipedie</button><button class="chip ${st.wiki ? "" : "on"}" data-wi="">Jen z mých dat</button></div><p class="muted" style="margin-bottom:0">Wikipedie dostane přibližnou polohu jednoho místa, které jste navštívili, nikdy domova ani práce.</p></section>
    <section class="card"><h2>Záloha a data</h2><div class="kv"><span class="grow">Uložit celou databázi do souboru</span><button class="btn" data-e>${ic("save")}Zálohovat</button></div><div class="kv" style="padding-bottom:0"><span class="grow">Smazat všechna data v ${PHONE ? "tomto telefonu" : "tomto počítači"}<br><span class="muted">Soubor v cloudu ani fotky se nesmažou.</span></span><button class="btn bad" data-w>${ic("trash")}Smazat</button></div></section>
    <section class="card"><h2>Soukromí</h2><p style="margin:0">Historie je uložená jen ${PHONE ? "v tomto telefonu" : "v tomto počítači"}, a pokud chcete, ve vašem cloudu. Aplikace nepoužívá žádné služby Google. OpenStreetMap dostává žádosti o výřezy mapy, a pokud se doplňují názvy míst, tak i souřadnice míst bez názvu. Když opravujete místo, dostane jeho souřadnice i služba Overpass, která nad OpenStreetMap hledá podniky v okolí. Kvůli zajímavostem na Domů se posílá Wikipedii přibližná poloha navštíveného místa. Časy ani jména nikdy.</p></section></div></div>`;
  bindFollow(main); bindMain(main);
  $("[data-i]", main).onclick = importFiles;
  const lo = $("[data-loc]", main); if (lo) lo.onclick = guard(() => api("open", {to: "location"}));
  $$("[data-th]", main).forEach(b => b.onclick = guard(async () => { await api("set", {theme: b.dataset.th}); S.state.theme = document.documentElement.dataset.theme = b.dataset.th; go("settings"); }));
  const nt = S.onNames = () => $(".nmt", main).textContent = !S.state.names ? "Adresu pak zjistíte jen ručně u jednotlivých míst." : S.state.demo || !S.places.length ? "Po načtení historie se názvy zjistí z OpenStreetMap." : namesText() + " Pravidla OpenStreetMap dovolují 4 dotazy za minutu, otevřený den má přednost."; nt();
  $$("[data-wi]", main).forEach(b => b.onclick = guard(async () => { S.state.wiki = !!b.dataset.wi; await api("set", {wiki: S.state.wiki}); go("settings"); }));
  $$("[data-nm]", main).forEach(b => b.onclick = guard(async () => { await setNames(!!b.dataset.nm); go("settings"); }));
  $("[data-e]", main).onclick = guard(async () => { const r = await api("export"); if (r) toast("Uloženo: " + r.saved); });
  $("[data-w]", main).onclick = guard(async () => { if (await confirmBox("Smazat všechna data?", "Odtud zmizí historie polohy, názvy míst i seznam fotek. Vrátit to jde jen ze zálohy nebo z cloudu.", "Smazat vše")) { await api("wipe"); S.day = S.place = S.yr = null; await loadAll(); go("home"); } });
}

(async () => {
  try { await loadAll(); wasSmall = small(); go("home"); window.READY = "ok " + S.state.version; const j = await api("job"); if (j.on && !j.quiet) await guard(watch)(j.id); else if (PHONE && j.kind === "login" && j.error && !j.on) loginFailed(j.error); } catch (e) { toast(e.message, true); }
})();

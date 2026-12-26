"use strict";
/* Domů: vzpomínky, tento den v historii a zajímavosti. Vše se počítá z dat, která už okno má. */

/* ---- co se který den dělo */
function rnd(seed) { let a = seed >>> 0; return () => { a = a + 0x6D2B79F5 | 0; let t = Math.imul(a ^ a >>> 15, 1 | a); t = t + Math.imul(t ^ t >>> 7, 61 | t) ^ t; return ((t ^ t >>> 14) >>> 0) / 4294967296; }; }
const ago = n => n === 1 ? "před rokem" : `před ${n} lety`;
const Cap = s => s.charAt(0).toUpperCase() + s.slice(1);
/* krátký název: vlastní, z historie, nebo z adresy jen obec */
const town = p => nameOf(p).name || p.nm || (p === S.home || p.ty === "HOME" ? "Domov" : p.ty === "WORK" ? "Práce" : (nameOf(p).addr || p.ad || "").split(",").pop().replace(/^\s*\d{3} ?\d{2}\s*/, "").trim());
const away = p => S.home ? geoDist(S.home.la, S.home.lo, p.la, p.lo) : 0;
const label = p => town(p) || (away(p) > 5 ? km(Math.round(away(p))) + " od domova" : "Místo bez názvu");
/* nejvzdálenější zastávka dne */
function dayFar(d) {
  if (S.far.has(d)) return S.far.get(d);
  let r = null; for (const v of S.days.get(d)?.v || []) { const p = S.places[v.p], k = away(p); if (!r || k > r.km || (k === r.km && v.e - v.s > r.t)) r = {p, km: k, t: v.e - v.s, la: v.la, lo: v.lo}; }
  S.far.set(d, r); return r;
}
/* Výlet = dny po sobě aspoň 50 km od domova na místě, kam se nejezdí pořád. */
function trips() {
  if (S.trips) return S.trips;
  const out = []; let c = null;
  for (const d of S.days.keys()) {
    const f = dayFar(d); if (!f || f.km < 50 || f.p.n > 25) { c = null; continue; }
    if (c && d === c.b + 1) { c.b = d; if (f.km > c.f.km) c.f = f; } else out.push(c = {a: d, b: d, f});
  }
  return S.trips = out;
}
const photosOf = (a, b) => { const o = []; for (let d = a; d <= b; d++) for (const p of S.byDay.get(d) || []) o.push(p); return o; };
/* nejvýš n fotek rozprostřených v čase, fotky mají přednost před videi */
function spread(ps, n) { const l = ps.some(p => !p.video) ? ps.filter(p => !p.video) : ps; return l.length <= n ? l : Array.from({length: n}, (_, i) => l[Math.floor((i + .5) * l.length / n)]); }
const stopsOf = d => { const o = []; for (const v of S.days.get(d)?.v || []) { const p = S.places[v.p]; if (p !== S.home && !o.includes(p)) o.push(p); } return o.sort((a, b) => away(b) - away(a)); };
const range = (a, b) => a === b ? fmt(a * DAY, D.short) : `${dt(a * DAY).getUTCDate()}. ${monthOf(a) + 1}. – ${fmt(b * DAY, D.short)}`;

/* ---- vzpomínky */
function memory(kind, title, sub, a, b, o = {}) { return {kind, title, sub, a, b, ph: spread(o.ph || photosOf(a, b), 14), n: (o.ph || photosOf(a, b)).length, go: o.go, p: o.p}; }
function onThisDay(now) {
  const y = year(now), m = monthOf(now), dd = dt(now * DAY).getUTCDate(), keys = [...S.days.keys(), ...S.byDay.keys()], first = keys.length ? year(Math.min(...keys)) : y, exact = [], near = [];
  const text = d => { const l = [...new Set(stopsOf(d).map(label))].slice(0, 2); return l.join(", ") || (S.days.get(d)?.v.length ? "Den doma" : fmt(d * DAY, D.mid)); };
  for (let v = y - 1; v >= first; v--) {
    const d = dayNum(v, m, dd); if (monthOf(d) !== m) continue;
    if (S.days.has(d) || S.byDay.has(d)) exact.push(memory("otd", Cap(ago(y - v)), text(d), d, d));
    else { let b = null; for (const k of [-1, 1, -2, 2, -3, 3]) if (S.byDay.has(d + k) && (!b || S.byDay.get(d + k).length > S.byDay.get(b).length)) b = d + k; if (b) near.push(memory("near", Cap(ago(y - v)), `Tenhle týden: ${text(b)}`, b, b)); }
  }
  return [...exact, ...near].sort((a, b) => b.a - a.a);
}
function memories(now, seed) {
  const R = rnd(seed), old = now - 45, pool = {trip: [], day: [], month: [], place: []}, tr = trips(), inTrip = new Set();
  for (const t of tr) { for (let d = t.a; d <= t.b; d++) inTrip.add(d); if (t.b < old) pool.trip.push(() => { const n = t.b - t.a + 1; return memory("trip", label(t.f.p), n > 1 ? `Výlet na ${pl(n, "den", "dny", "dní")}, ${fmt(t.a * DAY, D.month)}` : `Výlet, ${fmt(t.a * DAY, D.short)}`, t.a, t.b, {p: t.f.p}); }); }
  const mon = new Map();
  for (const [d, l] of S.byDay) {
    if (d >= old) continue;
    const k = year(d) * 12 + monthOf(d); mon.set(k, (mon.get(k) || 0) + l.length);
    if (l.length > 4 && !inTrip.has(d)) pool.day.push(() => { const s = stopsOf(d)[0]; return memory("day", s ? label(s) : pl(l.length, "fotka", "fotky", "fotek"), `${Cap(fmt(d * DAY, D.mid))}`, d, d, {p: s}); });
  }
  for (const [k, n] of mon) if (n > 11) pool.month.push(() => { const y = Math.floor(k / 12), a = dayNum(y, k % 12, 1), b = dayNum(y, k % 12 + 1, 1) - 1; let s = 0; for (let d = a; d <= b; d++) s += S.days.get(d)?.km || 0; return memory("month", Cap(fmt(a * DAY, D.month)), [pl(n, "fotka", "fotky", "fotek"), s && km(s)].filter(Boolean).join(" · "), a, b); });
  for (const p of S.places) if (p !== S.home && p.n > 2 && p.last < now - 365 && p.ty !== "WORK" && !p.vis.every(v => inTrip.has(v.d))) pool.place.push(() => { const y = Math.max(1, Math.floor((now - p.last) / 365.25)); return memory("place", label(p), `Naposledy ${ago(y)}, celkem ${p.n}×`, p.last, p.last, {p, ph: spread(p.vis.flatMap(v => (S.byDay.get(v.d) || []).filter(x => x.w >= v.s && x.w <= v.e)), 14)}); });
  /* z každého druhu něco, výlety a dny častěji */
  const out = [], order = ["trip", "day", "month", "trip", "place", "day", "trip", "month"], used = new Set();
  for (let i = 0; out.length < 8 && i < 40; i++) {
    const l = pool[order[i % order.length]]; if (!l.length) continue;
    const x = l.splice(Math.floor(R() * l.length), 1)[0](), k = x.title + "|" + x.kind; if (used.has(k)) continue;
    used.add(k); out.push(x);
  }
  return out;
}

/* ---- zajímavosti ze statistik */
const DID = {walk: "nachodili", run: "naběhali", bike: "najeli na kole", car: "najeli autem", train: "projeli vlakem", tram: "projeli tramvají", bus: "projeli autobusem", metro: "projeli metrem", plane: "nalétali", moto: "najeli na motorce"};
function facts(now) {
  const out = [], add = (icon, text, go, w = 1, otd) => out.push({icon, text: text.replace(/(\d) (km|m|%)/g, "$1\u00a0$2"), go, w, otd}), y = year(now), m = monthOf(now), dd = dt(now * DAY).getUTCDate(), all = collect(-1e9, 1e9);
  const day = d => () => goDay(d), first = Math.min(...S.days.keys()), stat = v => () => { S.statYear = v; go("stats"); };
  for (let v = y - 1; v >= year(first); v--) {
    const d = dayNum(v, m, dd), s = S.days.get(d), b = s && Object.entries(s.m).filter(([k, x]) => DID[k] && x[0] >= (k === "walk" ? 1 : 3)).sort((a, c) => (c[0] === "walk") - (a[0] === "walk") || c[1][0] - a[1][0])[0];
    if (b) add(mode(b[0])[2], `<b>${Cap(ago(y - v))}</b> jste tento den ${DID[b[0]]} <b>${km(b[1][0])}</b>.`, day(d), v === y - 1 ? 9 : 3, true);
  }
  const now_ = collect(dayNum(y, 0, 1), now), last = collect(dayNum(y - 1, 0, 1), dayNum(y - 1, m, dd));
  if (now_.days > 20 && last.days > 20) { const x = now_.km - last.km; add("route", `Letos máte za sebou <b>${km(now_.km)}</b>, o ${km(Math.abs(x))} ${x < 0 ? "méně" : "víc"} než loni touhle dobou.`, () => goYear(y), 4); }
  const w = all.modes.walk?.[0] || 0;
  if (w > 50) add("walk", `Celkem jste nachodili <b>${km(w)}</b>. ${w >= 493 ? `To je jako ${w < 986 ? "" : Math.floor(w / 493) + "× "}přejít Česko od západu na východ.` : `Na přechod Česka od západu na východ zbývá ${km(493 - w)}.`}`, stat("all"), 2);
  if (all.km > 4000) add("route", all.km > 384400 ? `Ujeli a ušli jste <b>${km(all.km)}</b>, dál než na Měsíc.` : all.km > 40075 ? `Ujeli a ušli jste <b>${km(all.km)}</b>. Zemi jste obkroužili <b>${nf(all.km / 40075, 1)}×</b>.` : `Ujeli a ušli jste <b>${km(all.km)}</b>, to je ${nf(all.km / 400.75)} % cesty kolem Země.`, stat("all"), 2);
  if (all.move > 4 * DAY) add("car", `Na cestách jste strávili dohromady <b>${dur(all.move)}</b> čistého času.`, stat("all"));
  const wk = all.wdKm.map((k, i) => all.wdN[i] > 5 ? k / all.wdN[i] : 0), i = wk.indexOf(Math.max(...wk));
  if (wk[i]) add("chart", `Nejvíc cestujete <b>${["v pondělí", "v úterý", "ve středu", "ve čtvrtek", "v pátek", "v sobotu", "v neděli"][i]}</b>, průměrně ${km(wk[i])}.`, stat("all"));
  if (all.long?.[0] > 50) add("route", `Nejdelší den na cestách byl <b>${fmt(all.long[1] * DAY, D.short)}</b>: ${km(all.long[0])}.`, day(all.long[1]));
  if (all.far?.[0] > 50) add("pin", `Nejdál od domova jste byli <b>${fmt(all.far[1] * DAY, D.short)}</b>, ${km(all.far[0])} daleko${town(S.places[all.far[2]]) ? ` (${esc(town(S.places[all.far[2]]))})` : ""}.`, day(all.far[1]));
  if (all.pics?.[0] > 15) add("image", `Nejvíc fotek za jediný den, <b>${nf(all.pics[0])}</b>, vzniklo ${fmt(all.pics[1] * DAY, D.short)}.`, day(all.pics[1]));
  if (all.most?.[0] > 5) add("pin", `Za jediný den, ${fmt(all.most[1] * DAY, D.short)}, jste stihli <b>${pl(all.most[0], "místo", "místa", "míst")}</b>.`, day(all.most[1]));
  const reg = S.places.filter(p => p !== S.home && p.ty !== "WORK" && p.n > 9 && town(p)).sort((a, b) => b.n - a.n)[0];
  if (reg) add("pin", `Na místě <b>${esc(pname(reg))}</b> jste byli už <b>${reg.n}×</b>.`, () => { S.place = reg.i; go("places"); });
  add("pin", `V historii máte <b>${pl(S.places.length, "různé místo", "různá místa", "různých míst")}</b>${now_.fresh ? `, letos jich přibylo ${nf(now_.fresh)}` : ""}.`, () => { S.place = null; go("places"); });
  return out;
}
/* vážený výběr: nejzajímavější skoro vždy, zbytek se střídá */
const pickFacts = (l, R, n) => { let d = 0; return l.map(f => [Math.pow(R(), 1 / f.w), f]).sort((a, b) => b[0] - a[0]).map(x => x[1]).filter(f => !f.otd || ++d < 3).slice(0, n); };      // k dnešnímu datu nejvýš dvě

/* náčrt trasy pod fotkou nebo místo ní */
function sketch(a, b) {
  const p = []; for (let d = a; d <= b && p.length < 400; d++) for (const v of S.days.get(d)?.v || []) p.push([v.lo * Math.cos(v.la * Math.PI / 180), -v.la]);
  if (new Set(p.map(String)).size < 2) return `<svg viewBox="0 0 100 130" class="sk" aria-hidden="true"><circle cx="50" cy="52" r="5"/><circle cx="50" cy="52" r="14" class="r"/></svg>`;
  const xs = p.map(q => q[0]), ys = p.map(q => q[1]), x0 = Math.min(...xs), y0 = Math.min(...ys), w = Math.max(...xs) - x0, h = Math.max(...ys) - y0, k = Math.min(70 / (w || 1e-9), 62 / (h || 1e-9));
  const q = p.map(([x, y]) => [15 + (70 - w * k) / 2 + (x - x0) * k, 18 + (62 - h * k) / 2 + (y - y0) * k].map(n => n.toFixed(1)));
  return `<svg viewBox="0 0 100 130" class="sk" aria-hidden="true"><path d="M${q.map(c => c.join(" ")).join("L")}"/>${[...new Set(q.map(String))].map(c => { const [x, y] = c.split(","); return `<circle cx="${x}" cy="${y}" r="2.4"/>`; }).join("")}</svg>`;
}
const KIND = {trip: "route", day: "image", month: "day", place: "pin", otd: "day", near: "day"};
const memCard = (m, i) => `<button class="mem" data-mem="${i}">${sketch(m.a, m.b)}${m.ph.length ? `<img alt="" loading="lazy" src="${esc(photoUrl(m.ph[Math.floor(m.ph.length / 2)].id))}">` : ""}<span class="mt"><i>${ic(KIND[m.kind])}</i><b>${esc(m.title)}</b><small>${esc(m.sub)}</small></span></button>`;

const followHint = () => PHONE && S.state.follow && !S.state.follow.on && !S.state.demo && S.state.hint !== false ? `<div class="card ask"><b>Zapisovat polohu automaticky</b><div class="muted">Telefon bude sám zaznamenávat, kde jste byli a čím jste jeli, a ukládat to do vašeho cloudu. GPS se zapíná jen cestou.</div><div class="row wrap"><button class="btn pri" data-fon>${ic("pin")}Zapnout sledování</button><button class="chip" data-foff>Teď ne</button></div></div>` : "";
/* ---- kde jsem teď: v telefonu živě ze sledování, jinak podle posledního záznamu v historii */
const wall = () => Date.now() / 1000 - new Date().getTimezoneOffset() * 60;
const atTime = w => { const d = Math.floor(w / DAY), t = today(); return d === t ? hm(w) : d === t - 1 ? "včera " + hm(w) : fmt(d * DAY, D.short) + " " + hm(w); };
function lastSeen() {
  let r = null; for (const [, s] of S.days) if (!s.photoOnly) for (const v of s.v) if (!r || v.e >= r.w) r = {la: v.la, lo: v.lo, w: v.e, p: S.places[v.p]};
  return r;
}
const goToday = guard(async () => { if (S.state.follow?.on) await loadAll(); goDay(today(), wall()); });
function nowCard(main) {
  const box = $(".nowbox", main), seen = lastSeen(); let map = null, dot = null, dead = false, asked = "";
  async function draw() {
    if (document.hidden) return;
    const live = PHONE && S.state.follow?.on ? await api("now").catch(() => null) : null, x = live || seen;
    if (dead || !x) return;
    let p = x.p || null; if (!p) { let bd = .12; for (const q of S.places) { const k = geoDist(x.la, x.lo, q.la, q.lo); if (k < bd) { bd = k; p = q; } } }
    const w = wall(), fresh = w - x.w < 45 * 60, vis = p?.vis[p.vis.length - 1], since = !x.go && vis && x.w - vis.e < 3600 ? vis.s : null;
    const extra = S.names.get(`${x.la.toFixed(4)},${x.lo.toFixed(4)}`), name = p ? pname(p) : extra ? extra.name || extra.addr : "Místo bez názvu";
    $(".nt", box).textContent = fresh ? "Nyní se nacházíte" : "Naposledy zaznamenáno";
    $(".nn", box).textContent = x.go ? "Na cestě" : name;
    $(".ns", box).textContent = [x.go ? (p ? "poblízku: " + pname(p) : "") : p ? paddr(p) : "", since != null ? `od ${atTime(since).replace("včera", "včerejška,")}${fresh && w - since > 300 ? ` (${dur(w - since)})` : ""}` : "", fresh ? "" : atTime(x.w)].filter(Boolean).join(" · ");
    box.hidden = false;
    if (!map) { map = newMap($(".map", box), {zoomControl: false, dragging: false, scrollWheelZoom: false, doubleClickZoom: false, touchZoom: false, boxZoom: false, keyboard: false}); dot = L.marker([x.la, x.lo], {icon: divIcon('<div class="me"></div>', 20), interactive: false, keyboard: false}).addTo(map); map.setView([x.la, x.lo], 15, {animate: false}); }
    dot.setLatLng([x.la, x.lo]); map.panTo([x.la, x.lo]);
    /* nové místo bez adresy: zjistit ji jednou, ale ne za jízdy */
    const key = p ? p.key : `${x.la.toFixed(4)},${x.lo.toFixed(4)}`;
    if (!x.go && name === "Místo bez názvu" && S.state.names && !S.state.demo && asked !== key) { asked = key; api("address", {key, la: x.la, lo: x.lo}).then(r => { named(key, x.la, x.lo, r.addr); draw(); }).catch(() => {}); }
  }
  box.onclick = () => S.state.follow?.on || !seen ? goToday() : goDay(Math.floor((seen.w - 1) / DAY), seen.w - 1);
  draw(); const timer = setInterval(draw, 30000);
  stopPage = () => { dead = true; clearInterval(timer); map?.remove(); };
}
function homePage(main) {
  if (!S.days.size && !S.photos.length) return emptyPage(main, "Domů");
  const now = today(); S.seed ??= now;
  const R = rnd(S.seed * 7 + 1), otd = onThisDay(now), mem = memories(now, S.seed), all = [...otd, ...mem], y = year(now), t = collect(dayNum(y, 0, 1), now), fc = S.days.size ? pickFacts(facts(now), R, 4) : [];
  const spots = trips().filter(x => x.b < now).map(x => x.f.p).concat(S.places.filter(p => p !== S.home && p.ty !== "WORK" && away(p) > 15)), spot = S.state.wiki && !S.state.demo && spots.length ? spots[Math.floor(R() * spots.length)] : null;
  main.innerHTML = `<div class="row"><div class="grow"><h1>Domů</h1><span class="muted hdate">${Cap(fmt(now * DAY, D.long))}</span></div><button class="btn" data-mix>${ic("mix")}Zamíchat</button></div>
  <div class="scroll home">
    <button class="card nowbox" hidden><span class="map"></span><span class="grow"><span class="muted nt"></span><b class="nn"></b><span class="muted ns"></span></span></button>
    ${followHint()}${questionCards()}
    ${otd.length ? `<h2>${otd.some(m => m.kind === "otd") ? "Tento den v historii" : "Tenhle týden v historii"}</h2><div class="mrow">${otd.map(memCard).join("")}</div>` : ""}
    ${fc.length ? `<h2>Víte, že…</h2><div class="facts">${fc.map((f, i) => `<button class="card fact" data-f="${i}"><span class="dot">${ic(f.icon)}</span><span>${f.text}</span></button>`).join("")}<div class="card wiki" hidden></div></div>` : ""}
    ${mem.length ? `<h2>Vzpomínky</h2><div class="mgrid">${mem.map((m, i) => memCard(m, otd.length + i)).join("")}</div>` : ""}
    ${t.days ? `<h2>Rok ${y} zatím</h2><div class="tiles">${[["Ujeto a ujito", km(t.km)], ["Dnů se záznamem", nf(t.days)], ["Nových míst", nf(t.fresh)], ["Fotek a videí", nf(t.photos)]].map(([n, v]) => `<button class="card stat" data-yr><b>${v}</b><span>${n}</span></button>`).join("")}</div>` : ""}
    ${!otd.length && !mem.length ? `<p class="muted">Vzpomínky se tu začnou objevovat, až bude historie nebo fotky starší než měsíc a půl.</p>` : ""}</div>`;
  const box = $(".home", main); box.scrollTop = S.homeY || 0; box.onscroll = () => S.homeY = box.scrollTop;
  nowCard(main); bindQuestions(main); const fh = $("[data-fon]", main); if (fh) { fh.onclick = turnOn; $("[data-foff]", main).onclick = guard(async () => { S.state.hint = false; await api("set", {hint: false}); go("home"); }); }
  $$(".mem img", main).forEach(i => i.onerror = () => i.remove());
  $("[data-mix]", main).onclick = () => { S.seed = (S.seed * 31 + 17) % 1e9; go("home"); };
  $$("[data-mem]", main).forEach(b => b.onclick = () => story(all, +b.dataset.mem));
  $$("[data-f]", main).forEach(b => b.onclick = fc[b.dataset.f].go);
  $$("[data-yr]", main).forEach(b => b.onclick = () => goYear(y));
  askFirst([...all.map(m => m.p), ...otd.flatMap(m => stopsOf(m.a).slice(0, 2)), spot].filter(Boolean));
  S.onNames = n => { if (n && $("#modal").hidden) go("home"); };
  if (spot) api("wiki", {key: spot.key, la: spot.la, lo: spot.lo}).then(w => {
    const c = $(".wiki", main); if (!w || !c) return;
    c.hidden = false; c.innerHTML = `<div class="muted">Byli jste poblízku ${fmt(spot.last * DAY, D.short)}</div><b>${esc(w.title)}</b><p>${esc(w.text)}</p><div class="row"><button class="btn" data-w>${ic("open")}Wikipedie</button><button class="btn" data-wd>${ic("day")}Zobrazit den</button></div><small class="muted">Text: Wikipedie, CC BY-SA 4.0</small>`;
    $("[data-w]", c).onclick = guard(() => api("open", {to: "wiki", id: w.id})); $("[data-wd]", c).onclick = () => goDay(spot.last);
  }).catch(() => {});
}

/* ---- přehrání vzpomínky přes celé okno */
function story(all, i) {
  let k = 0, t0 = 0, left = 0, timer = 0, hold = false; const LEN = 4500;
  const open = m => { closeModal(); m.kind === "month" ? goYear(year(m.a), m.a) : goDay(m.a, m.ph[k]?.w); };
  const step = v => { const m = all[i]; k += v; if (k < 0) { if (!i) k = 0; else { i--; k = 0; } } else if (k >= Math.max(1, m.ph.length)) { if (i === all.length - 1) return closeModal(); i++; k = 0; } show(); };
  const run = ms => { clearTimeout(timer); left = ms; t0 = performance.now(); timer = setTimeout(() => step(1), ms); };
  const pause = on => { if (on === hold) return; hold = on; $(".story")?.classList.toggle("hold", on); if (on) { clearTimeout(timer); left -= performance.now() - t0; } else run(Math.max(300, left)); };
  function show() {
    const m = all[i], p = m.ph[k], n = Math.max(1, m.ph.length); hold = false; clearTimeout(timer);
    const el = modal(`<div class="story" style="--len:${LEN}ms"><div class="segs">${Array.from({length: n}, (_, j) => `<i class="${j < k ? "done" : j === k ? "now" : ""}"><s></s></i>`).join("")}</div>
      <div class="bg">${sketch(m.a, m.b)}</div>${p ? `<img alt="" draggable="false" src="${esc(photoUrl(p.id, !p.video))}">` : ""}
      <button class="zone l" data-p aria-label="Předchozí"></button><button class="zone r" data-x2 aria-label="Další"></button>
      <div class="cap"><b>${esc(m.title)}</b><span>${esc(m.sub)}${p ? ` · ${fmt(p.w, D.short)} ${hm(p.w)}` : ` · ${range(m.a, m.b)}`}</span><button class="btn" data-d>${ic(m.kind === "month" ? "years" : "day")}${m.kind === "month" ? "Přehrát v roce" : "Zobrazit den"}</button></div>
      <button class="ib x" data-c aria-label="Zavřít">${ic("x")}</button></div>`, () => clearTimeout(timer));
    const img = $("img", el), start = () => { if (el.contains(img || el.firstChild)) { $(".story", el)?.classList.add("go"); run(LEN); } };
    if (img) { img.onload = start; img.onerror = () => { img.remove(); $(".story", el)?.classList.add("go"); run(1500); }; } else start();
    $("[data-c]", el).onclick = closeModal; $("[data-d]", el).onclick = () => open(m);
    let down = 0;
    $$(".zone", el).forEach(z => { z.onpointerdown = () => { down = performance.now(); pause(true); }; z.onpointerup = z.onpointercancel = () => pause(false); z.onclick = e => { if (e.detail && performance.now() - down > 350) return; step(z.classList.contains("l") ? -1 : 1); }; });
    const nx = m.ph[k + 1]; if (nx) new Image().src = photoUrl(nx.id, !nx.video);
  }
  show();
}

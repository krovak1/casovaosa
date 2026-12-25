"use strict";
/* Rok po roku: totéž co den, jen se přehrává celý rok. Den za dnem se kreslí trasy, výlety zpomalí a mapa za nimi popojede. */
function goYear(y, d) { S.yr = y; S.yd = d ?? null; go("year"); }
function yearPage(main) {
  const ys = [...new Set([...S.days.keys(), ...S.byDay.keys()].map(year))].sort((a, b) => a - b);
  if (!ys.length) return emptyPage(main, "Rok po roku");
  if (!ys.includes(S.yr)) { S.yr = ys[ys.length - 1]; S.yd = null; }
  const mob = small(), SPEEDS = [[2, "2 dny/s"], [7, "týden/s"], [14, "2 týdny/s"], [30, "měsíc/s"]]; S.yspeed ??= 7;
  const bar = `<div class="scrub yscrub"><div class="strip"></div><input type="range" min="0" step="1" aria-label="Den v roce"><div class="ticks"></div></div>`;
  const cal = `<div class="card cal ycal"></div>`, dd = ddHtml("yspeed", SPEEDS, S.yspeed, "Rychlost přehrávání");
  if (mob) main.innerHTML = `<div class="mday"><div class="drow"><button class="ib" data-prev aria-label="Předchozí rok">${ic("left")}</button><button class="daytitle"></button><button class="ib" data-next aria-label="Další rok">${ic("right")}</button></div>
    <div class="mleft"><div class="mapbox"><div class="map"></div><div class="mapmsg" hidden></div><button class="yph" hidden aria-label="Fotky z tohoto dne"></button><div class="mbtn"><button data-full aria-label="Mapa přes celou obrazovku">${ic("all")}</button><button data-fit aria-label="Celý rok na mapě">${ic("route")}</button></div></div>
    <section class="deck"><div class="lcd"><div class="clock"></div><div class="grow"><div class="where"></div><div class="sub"></div></div><button class="play"></button></div>${bar}</section></div>
    <div class="mscroll">${cal}<div class="row"><div class="tags grow"></div>${dd}<button class="ib" data-day aria-label="Zobrazit den">${ic("day")}</button></div><div class="pastbox"></div><div class="card list"></div></div></div>`;
  else main.innerHTML = `<section class="deck"><div class="lcd"><div class="clock"></div><div class="grow"><div class="where"></div><div class="sub"></div></div><div class="tags"></div></div>${bar}
    <div class="ctl"><button class="ib" data-prev aria-label="Předchozí rok" data-tip="Předchozí rok">${ic("left")}</button><button class="play"></button><button class="ib" data-next aria-label="Další rok" data-tip="Další rok">${ic("right")}</button><button class="daytitle"></button><span class="grow"></span>
    <button class="btn" data-day>${ic("day")}Zobrazit den</button><button class="ib" data-fit aria-label="Celý rok na mapě" data-tip="Celý rok na mapě">${ic("all")}</button>${dd}</div></section>
    <div class="cols"><div class="col">${cal}<div class="pastbox"></div><div class="card list"></div></div><div class="mapbox"><div class="map"></div><div class="mapmsg" hidden></div><button class="yph" hidden aria-label="Fotky z tohoto dne"></button></div></div>`;
  const map = newMap($(".map", main), {zoomSnap: .25}), base = L.layerGroup().addTo(map), done = L.layerGroup().addTo(map), hot = L.layerGroup().addTo(map);
  const me = L.marker([0, 0], {icon: divIcon('<div class="me"></div>', 20), zIndexOffset: 1000, interactive: false, keyboard: false});
  const inp = $(".scrub input", main), playB = $(".play", main), clock = $(".clock", main), msg = $(".mapmsg", main), phB = $(".yph", main);
  let seq = 0, a = 0, n = 365, X = 0, cur = -1, playing = false, raf = 0, last = 0, info = [], lines = [], drawn = 0, sum = [], cam = true, scene = null, whole = null, homeB = null, curM = -1, phT = 0, phAt = 0, act = [];

  const go2 = b => { if (b?.isValid()) map.flyToBounds(b.pad(.15), {maxZoom: 13, duration: .8}); };
  function lines4(i) {                              // čáry jednoho dne, vytvoří se až když jsou potřeba
    const o = lines[i]; if (!o) return [];
    return o.l ||= o.t.map(([m, ...p]) => L.polyline(p.map(q => [q[1], q[2]]), {color: mode(m)[1], weight: 3, opacity: .75, interactive: false}));
  }
  function pos(x) {                                 // plynule mezi nejvzdálenějšími místy dvou dnů
    const i = Math.min(n - 1, Math.floor(x)), p = info[i].at, q = info[Math.min(n - 1, i + 1)].at; if (!p) return q;
    if (!q) return p; let f = Math.min(1, Math.max(0, (x - i - .3) / .7)); f = f * f * (3 - 2 * f);
    return [p[0] + (q[0] - p[0]) * f, p[1] + (q[1] - p[1]) * f];
  }
  function photo(i) {
    clearTimeout(phT); const l = S.byDay.get(a + i) || [];
    const show = () => { phAt = performance.now(); const p = spread(l, 1)[0]; phB.hidden = false; phB.innerHTML = `<img alt="" src="${esc(photoUrl(p.id))}">${l.length > 1 ? `<b>${nf(l.length)}</b>` : ""}`; $("img", phB).onerror = () => phB.hidden = true; phB.onclick = () => { play(false); lightbox(l, l.indexOf(p)); }; };
    if (!l.length) { if (!playing || performance.now() - phAt > 2500) phB.hidden = true; return; }
    if (playing && performance.now() - phAt < 1300) return;          // při přehrávání nejvýš jedna fotka za chvíli
    playing ? show() : phT = setTimeout(show, 200);
  }
  function seek(x, user) {
    X = Math.max(0, Math.min(n - .001, x)); const i = Math.floor(X); inp.value = i;
    const p = pos(X); if (p) { me.setLatLng(p); if (!map.hasLayer(me)) me.addTo(map); } else me.remove();
    if (i === cur) return;
    cur = i; S.yd = a + i;
    while (drawn <= i) lines4(drawn++).forEach(l => l.addTo(done));
    while (drawn > i + 1) lines4(--drawn).forEach(l => l.remove());
    hot.clearLayers(); for (const [m, ...q] of lines[i]?.t || []) { const l = q.map(z => [z[1], z[2]]); L.polyline(l, {color: "#fff", weight: 8, opacity: .8, interactive: false}).addTo(hot); L.polyline(l, {color: mode(m)[1], weight: 5, interactive: false}).addTo(hot); }
    const d = a + i, o = info[i], s = S.days.get(d), ph = (S.byDay.get(d) || []).length;
    clock.textContent = `${dt(d * DAY).getUTCDate()}. ${monthOf(d) + 1}.`;
    $(".where", main).textContent = o.trip ? label(o.trip.f.p) : o.f ? (o.f.p === S.home ? "Den doma" : pname(o.f.p) === "Místo bez názvu" ? label(o.f.p) : pname(o.f.p)) : ph ? "Jen fotky" : "Bez záznamu";
    $(".sub", main).textContent = [Cap(fmt(d * DAY, {k: "wd", o: {weekday: "long"}})), s?.km ? km(s.km) : "", ph && !mob ? pl(ph, "fotka", "fotky", "fotek") : "", "od ledna " + km(sum[i])].filter(Boolean).join(" · ");
    photo(i);
    $(".ycal .on", main)?.classList.remove("on"); $(`.ycal [data-i="${i}"]`, main)?.classList.add("on");
    const mo = monthOf(d); if (mo !== curM) { curM = mo; $$(".ev", main).forEach(e => { const on = +e.dataset.m === mo; e.classList.toggle("on", on); if (on && playing) e.scrollIntoView({block: "nearest"}); }); }
    if (playing && cam) {
      const sc = o.big ? o.trip : null; if (sc !== scene) { scene = sc; go2(sc ? o.big : homeB); }
    } else if (user && p && !map.getBounds().contains(p)) map.panTo(p, {animate: true, duration: .4});
  }
  function frame(t) {
    if (!playing) return;
    const dtm = Math.min(.1, (t - last) / 1000); last = t; const o = info[Math.floor(X)];
    const v = o.big ? Math.min(2, S.yspeed * .3) : o.trip ? S.yspeed * .45 : o.empty ? S.yspeed * 4 : S.yspeed;     // výlety pomaleji, dny bez záznamu rychle pryč
    if (X + dtm * v >= n - .01 || a + Math.floor(X) >= lastDay) { play(false); seek(Math.min(n - 1, lastDay - a)); go2(whole); return; }
    seek(X + dtm * v); raf = requestAnimationFrame(frame);
  }
  let lastDay = 0, firstDay = 0;
  function play(on) {
    if (on === playing && playB.innerHTML) return;
    playing = on; playB.innerHTML = ic(on ? "pause" : "play"); playB.setAttribute("aria-label", on ? "Pozastavit" : "Přehrát rok"); cancelAnimationFrame(raf);
    if (on) { if (a + X >= lastDay - .5) { cur = -1; seek(Math.max(0, firstDay - a)); } cam = true; scene = undefined; cur = -1; const x = X; X = -1; seek(x); last = performance.now(); raf = requestAnimationFrame(frame); }
    else if (cur >= 0) photo(cur);
  }
  function heatCal() {
    const v = info.map(o => o.km).filter(Boolean).sort((p, q) => p - q), lv = x => 25 + 25 * [.25, .5, .75].filter(q => x > v[Math.floor(q * (v.length - 1))]).length;
    let h = ""; for (let m = 0; m < 12; m++) { const s = dayNum(S.yr, m, 1), k = dayNum(S.yr, m + 1, 1) - s; h += `<em>${fmt(s * DAY, D.mon).slice(0, 3)}</em>`; for (let i = 0; i < 31; i++) { const d = s + i - a; h += i < k ? `<button data-i="${d}" tabindex="-1" class="${S.days.has(a + d) ? "has" : ""} ${S.byDay.has(a + d) ? "ph" : ""}" style="--p:${info[d].km ? lv(info[d].km) : 12}%" data-tip="${fmt((a + d) * DAY, D.mid)}${info[d].km ? ": " + km(info[d].km) : ""}"></button>` : "<span></span>"; } }
    const c = $(".ycal", main); c.innerHTML = `<div class="ygrid">${h}</div>`;
    c.onclick = e => { const b = e.target.closest("[data-i]"); if (b) { play(false); seek(+b.dataset.i, true); $(".mday", main)?.classList.remove("pick"); } }; c.ondblclick = e => { const b = e.target.closest("[data-i]"); if (b) goDay(a + +b.dataset.i); };
  }
  function months() {
    let h = "";
    for (let m = 0; m < 12; m++) {
      const s = dayNum(S.yr, m, 1), e = dayNum(S.yr, m + 1, 1) - 1; let k = 0, c = 0; for (let d = s; d <= e; d++) { k += S.days.get(d)?.km || 0; c += S.days.has(d); }
      const ph = photosOf(s, e); if (!c && !ph.length) continue;
      const tr = trips().filter(t => t.a >= s && t.a <= e).sort((p, q) => q.f.km - p.f.km), ns = [...new Set(tr.map(t => label(t.f.p)))], th = spread(ph, mob ? 5 : 4);
      h += `<button class="ev" data-m="${m}" data-to="${s - a}"><time>${m + 1}.</time><span class="dot" style="background:var(--accent)">${ic(tr.length ? "route" : "day")}</span><span><b>${Cap(fmt(s * DAY, D.month).replace(/ \d+$/, ""))}</b><span class="muted">${[km(k), ph.length && pl(ph.length, "fotka", "fotky", "fotek")].filter(Boolean).join(" · ")}${ns.length ? `<br>${pl(tr.length, "výlet", "výlety", "výletů")}: ${esc(ns.slice(0, 3).join(", "))}${ns.length > 3 ? "…" : ""}` : ""}</span></span></button>`;
      if (th.length) h += `<div class="thumbs">${th.map(p => `<button class="th ${p.video ? "v" : ""}" data-pm="${m}" data-id="${esc(p.id)}" data-tip="${fmt(p.w, D.short)}"><img loading="lazy" alt="" src="${esc(photoUrl(p.id))}"></button>`).join("")}</div>`;
    }
    const box = $(".list", main); box.innerHTML = h || `<p class="muted" style="padding:8px">Žádný záznam.</p>`; curM = -1;
    $$(".ev", box).forEach(b => b.onclick = () => { play(false); seek(Math.max(+b.dataset.to, firstDay - a), true); });
    $$("[data-pm]", box).forEach(b => b.onclick = () => { play(false); const m = +b.dataset.pm, l = photosOf(dayNum(S.yr, m, 1), dayNum(S.yr, m + 1, 1) - 1); lightbox(l, l.findIndex(p => p.id === b.dataset.id)); });
  }
  function setup(tr) {                              // tr = zředěné trasy z databáze; než přijdou, spojí se jen zastávky
    lines.forEach(o => o?.l?.forEach(l => l.remove())); done.clearLayers(); base.clearLayers(); lines = []; drawn = 0; cur = -1;
    if (tr) for (const [d, t] of tr) lines[d - a] = {t};
    else info.forEach((o, i) => { const v = S.days.get(a + i)?.v || []; if (v.length > 1) lines[i] = {t: [["other", ...v.map(x => [x.s, x.la, x.lo])]]}; });
    const alls = []; lines.forEach(o => o?.t.forEach(([, ...p]) => alls.push(p.map(q => [q[1], q[2]]))));
    if (alls.length) L.polyline(alls, {color: "#94a3b8", weight: 2, opacity: .3, interactive: false}).addTo(base);
    const hb = L.latLngBounds([]), wb = L.latLngBounds([]);
    info.forEach((o, i) => { const l = [...(lines[i]?.t || []).flatMap(([, ...p]) => p.map(q => [q[1], q[2]])), ...(S.days.get(a + i)?.v || []).map(v => [v.la, v.lo]), ...(S.byDay.get(a + i) || []).filter(p => p.la != null).map(p => [p.la, p.lo])]; l.forEach(q => { wb.extend(q); if (!o.trip) hb.extend(q); }); o.pts = l; });
    whole = wb; homeB = hb.isValid() ? hb : wb;
    for (const t of trips()) if (t.b >= a && t.a < a + n && (t.b - t.a > 1 || t.f.km > 150)) { const b = L.latLngBounds([]); for (let i = Math.max(0, t.a - a); i <= Math.min(n - 1, t.b - a); i++) { info[i].pts.forEach(q => b.extend(q)); } for (let i = Math.max(0, t.a - a); i <= Math.min(n - 1, t.b - a); i++) info[i].big = b; }
    act = info.map(o => o.pts.length);
  }
  async function open(y) {
    const my = ++seq; play(false); if (y !== S.yr) S.yd = null; S.yr = y; a = dayNum(y, 0, 1); n = dayNum(y + 1, 0, 1) - a; inp.max = n - 1; phB.hidden = true;
    $(".daytitle", main).textContent = "Rok " + y; $("[data-prev]", main).disabled = y === ys[0]; $("[data-next]", main).disabled = y === ys[ys.length - 1];
    let at = null, s = 0; const byT = new Map(); for (const t of trips()) for (let d = t.a; d <= t.b; d++) byT.set(d, t);
    info = Array.from({length: n}, (_, i) => { const d = a + i, f = dayFar(d), ph = (S.byDay.get(d) || []).find(p => p.la != null), k = S.days.get(d)?.km || 0; if (f) at = [f.la, f.lo]; else if (ph) at = [ph.la, ph.lo]; s += k; sum[i] = s; return {f, at, km: k, trip: byT.get(d), empty: !S.days.has(d) && !S.byDay.has(d)}; });
    const first = info.find(o => o.at)?.at; for (const o of info) { if (o.at) break; o.at = first; }
    const has = info.map((o, i) => o.empty ? -1 : a + i).filter(d => d >= 0); firstDay = has[0] ?? a; lastDay = has[has.length - 1] ?? a;
    const o = collect(a, a + n - 1), mx = Math.sqrt(Math.max(...info.map(x => x.km), 1));
    $(".strip", main).innerHTML = info.map((x, i) => x.km ? `<i style="left:${i / n * 100}%;width:${100 / n + .05}%;height:${12 + 88 * Math.sqrt(x.km) / mx}%;top:auto;bottom:0;background:${x.trip ? "#f59e0b" : "var(--accent)"}"></i>` : "").join("");
    $(".ticks", main).innerHTML = Array.from({length: 12}, (_, m) => `<span style="left:${(dayNum(y, m, 15) - a) / n * 100}%">${mob ? m + 1 : fmt(dayNum(y, m, 1) * DAY, D.mon)}</span>`).join("");
    $(".tags", main).innerHTML = [[km(o.km), "route"], ...Object.entries(o.modes).filter(([, x]) => x[0] > 1).sort((p, q) => q[1][0] - p[1][0]).slice(0, 3).map(([m, x]) => [km(x[0]), mode(m)[2]]), o.photos ? [nf(o.photos), "image"] : null].filter(Boolean).map(([t, i]) => `<span class="tag">${ic(i)}${t}</span>`).join("");
    const tot = new Map(ys.map(v => [v, 0])); for (const [d, x] of S.days) tot.set(year(d), tot.get(year(d)) + x.km);
    $(".pastbox", main).innerHTML = ys.length > 1 ? `<div class="muted" style="margin:0 0 5px 2px">Všechny roky</div><div class="past">${[...ys].reverse().map(v => `<button data-y="${v}" class="${v === y ? "on" : ""}"><b>${v}</b><span class="muted">${km(tot.get(v))}</span></button>`).join("")}</div>` : "";
    $$(".past button", main).forEach(b => b.onclick = () => open(+b.dataset.y));
    $(".past .on", main)?.scrollIntoView({block: "nearest", inline: "center"});
    heatCal(); months(); setup(null); map.invalidateSize(); if (whole.isValid()) map.fitBounds(whole.pad(.08), {maxZoom: 13, animate: false});
    const start = S.yd != null && year(S.yd) === y ? S.yd - a : lastDay - a;
    seek(start); askFirst(trips().filter(t => t.b >= a && t.a < a + n).map(t => t.f.p));
    msg.hidden = whole.isValid(); msg.textContent = "Pro tento rok tu není žádný záznam s polohou.";
    const want = S.yplay; S.yplay = false;
    try {
      let tr = S.ytr.get(y); if (!tr) { const st = S.ytr; if (whole.isValid()) { msg.hidden = false; msg.textContent = "Načítám trasy…"; } tr = await api("year", {from: a, to: a + n - 1}); st.set(y, tr); }
      if (my !== seq) return; const was = playing, x = X; setup(tr); X = -1; seek(x); if (was) { scene = undefined; }
    } finally { if (my === seq && whole.isValid()) msg.hidden = true; }
    if (want && my === seq) play(true);
  }
  const step = k => { const i = ys.indexOf(S.yr) + k; if (ys[i]) guard(open)(ys[i]); };
  playB.onclick = () => play(!playing); inp.oninput = () => { play(false); seek(+inp.value, true); };
  $("[data-prev]", main).onclick = () => step(-1); $("[data-next]", main).onclick = () => step(1);
  $("[data-fit]", main).onclick = () => { cam = true; go2(whole); }; $("[data-day]", main).onclick = () => goDay(a + Math.max(0, cur));
  bindDd(main, "yspeed", SPEEDS, v => S.yspeed = v);
  const hands = () => cam = false; map.on("dragstart", hands); $(".map", main).addEventListener("wheel", hands, {passive: true});      // kdo si mapu posune, tomu už neuhne
  if (mob) {
    const box = $(".mday", main); let x0 = null, y0 = 0;
    $("[data-full]", main).onclick = () => box.classList.toggle("full");
    const el = $(".drow", main); el.addEventListener("touchstart", e => { x0 = e.touches[0].clientX; y0 = e.touches[0].clientY; }, {passive: true});
    el.addEventListener("touchend", e => { if (x0 == null) return; const t = e.changedTouches[0], dx = t.clientX - x0; if (Math.abs(dx) > 80 && Math.abs(t.clientY - y0) < 50) step(dx > 0 ? -1 : 1); });
    $(".daytitle", main).onclick = () => { box.classList.toggle("pick"); $(".mscroll", main).scrollTop = 0; };
  } else $(".daytitle", main).onclick = () => { S.statYear = S.yr; go("stats"); };
  const keys = e => { if (!$("#modal").hidden || /INPUT|TEXTAREA/.test(e.target.tagName) && e.target !== inp) return; if (e.key === " " && e.target.tagName !== "BUTTON") { e.preventDefault(); play(!playing); } if (e.key === "PageUp") step(-1); if (e.key === "PageDown") step(1); };
  document.addEventListener("keydown", keys);
  S.onNames = k => { if (k && !playing) { months(); const x = X; cur = -1; X = -1; seek(x); } };
  stopPage = () => { seq++; clearTimeout(phT); play(false); clearTimeout(phT); document.removeEventListener("keydown", keys); map.remove(); };
  play(false);
  guard(open)(S.yr);
}

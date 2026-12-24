"use strict";
/* Statistiky: vše se počítá z přehledů dnů, které už okno má v paměti. */
function collect(from, to) {
  const o = {km: 0, move: 0, modes: {}, days: 0, wdKm: Array(7).fill(0), wdN: Array(7).fill(0), out: Array(24).fill(0), outN: 0, share: {home: 0, work: 0, move: 0, other: 0},
    places: new Map(), photos: 0, streak: [0, 0], fresh: 0, far: null, long: null, most: null, pics: null, trip: null};
  let run = 0, last = null;
  for (const [d, s] of S.days) {
    if (d < from || d > to) continue;
    const real = s.v.length || s.km;
    if (!real) continue;
    o.days++; o.km += s.km; o.wdKm[wd(d)] += s.km; o.wdN[wd(d)]++;
    run = last === d - 1 ? run + 1 : 1; last = d;
    if (run > o.streak[0]) o.streak = [run, d];
    if (!o.long || s.km > o.long[0]) o.long = [s.km, d];
    for (const [m, [k, t]] of Object.entries(s.m)) { const x = o.modes[m] ||= [0, 0, 0]; x[0] += k; x[1] += t; x[2]++; o.move += t; }
    o.share.move += Object.values(s.m).reduce((a, x) => a + x[1], 0);
    const seen = new Set(), away = Array(24).fill(1); let cover = 0;
    for (const v of s.v) {
      const p = S.places[v.p], t = v.e - v.s, h = p === S.home;
      cover += t; seen.add(v.p);
      if (!s.photoOnly) o.share[h ? "home" : p.ty === "WORK" ? "work" : "other"] += t;
      const x = o.places.get(v.p) || [0, 0]; x[0] += t; if (!v.cont) x[1]++; o.places.set(v.p, x);
      if (h) for (let i = Math.floor((v.s - d * DAY) / 3600); i <= Math.floor((v.e - 1 - d * DAY) / 3600); i++) away[i] -= (Math.min(v.e, d * DAY + (i + 1) * 3600) - Math.max(v.s, d * DAY + i * 3600)) / 3600;
      if (S.home) { const f = geoDist(S.home.la, S.home.lo, v.la, v.lo); if (!o.far || f > o.far[0]) o.far = [f, d, v.p]; }
    }
    if (cover > 14 * 3600) { o.outN++; away.forEach((v, i) => o.out[i] += Math.max(0, v)); }
    if (!o.most || seen.size > o.most[0]) o.most = [seen.size, d];
    const n = (S.byDay.get(d) || []).length;
    if (n && (!o.pics || n > o.pics[0])) o.pics = [n, d];
  }
  for (const p of S.photos) { const d = Math.floor(p.w / DAY); if (d >= from && d <= to) o.photos++; }
  for (const i of o.places.keys()) if (S.places[i].first >= from) o.fresh++;
  return o;
}

function bars(items, tip) {
  const max = Math.max(...items.map(i => i.v), 1e-9), every = Math.ceil(items.length / 16);
  const top = items.length > 1 ? items.reduce((a, x, i) => x.v > items[a].v ? i : a, 0) : 0;
  return `<div class="bars">${items.map((x, i) => `<button data-tip="${esc(tip(x))}" aria-label="${esc(tip(x))}" ${x.go != null ? `data-go="${x.go}"` : ""}>${i === top && x.v ? `<small>${esc(x.t)}</small>` : ""}<i style="height:${x.v ? Math.max(1.5, x.v / max * 86) : 0}%"></i></button>`).join("")}</div>
  <div class="bl">${items.map((x, i) => `<span>${i % every ? "" : esc(x.l)}</span>`).join("")}</div>`;
}

const SHARE = [["home", "Doma", "#2f7de1"], ["work", "V práci", "#d97706"], ["other", "Jinde", "#9333ea"], ["move", "Na cestě", "#16a34a"]];

function statsPage(main) {
  const ys = [...new Set([...S.days.keys()].map(year))].sort((a, b) => b - a), y = S.statYear ?? "all";
  if (!ys.length) return emptyPage(main, "Statistiky");
  const from = y === "all" ? -1e9 : dayNum(y, 0, 1), to = y === "all" ? 1e9 : dayNum(y, 11, 31), o = collect(from, to), per = v => o.days ? v / o.days : 0;
  const tiles = [["Celkem ujeto a ujito", km(o.km)], ["Průměr na den", km(per(o.km))], ["Čas na cestě", hours(o.move)], ["Zaznamenaných dnů", nf(o.days)], ["Různých míst", nf(o.places.size)],
    [y === "all" ? "Kolem Země" : "Nových míst", y === "all" ? nf(o.km / 40075, 2) + "×" : nf(o.fresh)], ["Fotek a videí", nf(o.photos)]];
  let ch;
  if (y === "all" && ys.length > 1) ch = ys.slice().reverse().map(v => { let k = 0; for (const [d, s] of S.days) if (year(d) === v) k += s.km; return {l: v, v: k, t: km(k), n: String(v), go: "y" + v}; });
  else { const Y = y === "all" ? ys[0] : y; ch = Array.from({length: 12}, (_, m) => { let k = 0; const a = dayNum(Y, m, 1), b = dayNum(Y, m + 1, 1); for (let d = a; d < b; d++) k += S.days.get(d)?.km || 0; return {l: fmt(a * DAY, D.mon), v: k, t: km(k), n: fmt(a * DAY, D.month), go: "d" + a}; }); }
  const modes = Object.entries(o.modes).filter(([, x]) => x[0] > .05).sort((a, b) => b[1][0] - a[1][0]), mx = modes[0]?.[1][0] || 1;
  const wds = ["Po", "Út", "St", "Čt", "Pá", "So", "Ne"], full = ["pondělí", "úterý", "středa", "čtvrtek", "pátek", "sobota", "neděle"];
  const sh = SHARE.map(([k, n, c]) => [n, c, o.share[k]]), st = sh.reduce((a, x) => a + x[2], 0) || 1;
  const top = [...o.places].filter(([i]) => !(S.places[i] === S.home)).sort((a, b) => b[1][0] - a[1][0]).slice(0, 10), tm = top[0]?.[1][0] || 1;
  const hy = y === "all" ? ys[0] : y;
  const rec = [o.long?.[0] > 0 && [km(o.long[0]), "nejdelší den", o.long[1]], o.far?.[0] > .5 && [km(o.far[0]), "nejdál od domova: " + pname(S.places[o.far[2]]), o.far[1]], o.most && [pl(o.most[0], "místo", "místa", "míst"), "nejvíc míst za den", o.most[1]],
    o.pics && [pl(o.pics[0], "fotka", "fotky", "fotek"), "nejvíc fotek za den", o.pics[1]], o.streak[0] > 1 && [pl(o.streak[0], "den", "dny", "dnů"), "nejdelší řada dnů se záznamem do", o.streak[1]]].filter(Boolean);
  const table = ys.map(v => { const x = collect(dayNum(v, 0, 1), dayNum(v, 11, 31)); return [v, x]; });
  const cols = Object.keys(table.reduce((a, [, x]) => (Object.entries(x.modes).forEach(([k, v]) => a[k] = (a[k] || 0) + v[0]), a), {})).filter(k => table.some(([, x]) => x.modes[k]?.[0] > .5));

  main.innerHTML = `<div class="row"><h1 class="grow">Statistiky</h1><button class="chip ${y === "all" ? "on" : ""}" data-y="all">Vše</button>${ys.map(v => `<button class="chip ${v === y ? "on" : ""}" data-y="${v}">${v}</button>`).join("")}</div>
  <div class="scroll"><div class="tiles">${tiles.map(([n, v]) => `<div class="card stat"><b>${v}</b><span>${n}</span></div>`).join("")}</div>
  <div class="cards">
    <section class="card"><h2>${y === "all" && ys.length > 1 ? "Kilometry po letech" : "Kilometry po měsících " + hy}</h2>${bars(ch, x => `${x.n}: ${x.t}`)}</section>
    <section class="card"><h2>Čím se pohybuju</h2>${modes.map(([m, x]) => `<div class="hb" data-tip="${esc(`${mode(m)[0]}: ${km(x[0])}, ${hours(x[1])}, průměrně ${nf(x[0] / (x[1] / 3600))} km/h, ${pl(x[2], "den", "dny", "dnů")}`)}"><span class="dot" style="background:${mode(m)[1]}">${ic(mode(m)[2])}</span><span class="n">${mode(m)[0]}</span><div class="bar" style="width:${x[0] / mx * 100}%;background:${mode(m)[1]}"></div><span class="r">${km(x[0])} · <span class="muted">${hours(x[1])}</span></span></div>`).join("") || '<span class="muted">Žádné cesty.</span>'}</section>
    <section class="card"><h2>Kde trávím čas</h2><div class="share">${sh.map(([n, c, v]) => v ? `<i style="flex:${v / st};background:${c}" data-tip="${n}: ${nf(v / st * 100)} %"></i>` : "").join("")}</div><div class="leg">${sh.map(([n, c, v]) => `<i style="background:${c}"></i><span>${n}</span><span class="r">${nf(v / st * 100)} %</span><span class="r muted">${hours(v / st * DAY)} denně</span>`).join("")}</div></section>
    <section class="card"><h2>Průměr podle dne v týdnu</h2>${bars(wds.map((l, i) => { const v = o.wdN[i] ? o.wdKm[i] / o.wdN[i] : 0; return {l, v, t: km(v), n: full[i]}; }), x => `${x.n}: průměrně ${x.t}`)}</section>
    ${S.home && o.outN ? `<section class="card"><h2>Kdy bývám mimo domov</h2>${bars(o.out.map((v, i) => ({l: i, v: v / o.outN, t: nf(v / o.outN * 100) + " %"})), x => `${x.l}:00–${x.l + 1}:00 mimo domov ${x.t} času`)}</section>` : ""}
    <section class="card"><h2>Kde jsem nejvíc kromě domova</h2>${top.map(([i, x]) => `<button class="hb p" data-p="${i}" data-tip="${esc(pname(S.places[i]))}"><span class="n">${esc(pname(S.places[i]))}</span><div class="bar" style="width:${x[0] / tm * 100}%"></div><span class="r">${hours(x[0])} · <span class="muted">${x[1]}×</span></span></button>`).join("") || '<span class="muted">Zatím nic.</span>'}</section>
    <section class="card wide"><h2>Rok ${hy} den po dni</h2>${heat(hy)}</section>
    <section class="card wide"><h2>Rekordy</h2><div class="rec">${rec.map(([b, t, d]) => `<button data-go="d${d}"><b>${esc(b)}</b><span class="muted">${esc(t)}<br>${fmt(d * DAY, D.mid)}</span></button>`).join("")}</div></section>
    <section class="card wide"><h2>Roky v číslech</h2><div class="tw"><table><thead><tr><th>Rok</th><th>Dnů</th><th>Celkem</th>${cols.map(c => `<th>${mode(c)[0]}</th>`).join("")}<th>Na cestě</th><th>Míst</th><th>Nových</th><th>Fotek</th></tr></thead><tbody>${table.map(([v, x]) => `<tr><td><b>${v}</b></td><td>${nf(x.days)}</td><td>${km(x.km)}</td>${cols.map(c => `<td>${x.modes[c] ? km(x.modes[c][0]) : "–"}</td>`).join("")}<td>${hours(x.move)}</td><td>${nf(x.places.size)}</td><td>${nf(x.fresh)}</td><td>${nf(x.photos)}</td></tr>`).join("")}</tbody></table></div></section>
  </div></div>`;
  const hb = $(".heatbox", main); hb.scrollLeft = hb.scrollWidth;
  $$("[data-y]", main).forEach(b => b.onclick = () => { S.statYear = b.dataset.y === "all" ? "all" : +b.dataset.y; statsPage(main); });
  $$("[data-go]", main).forEach(b => b.onclick = () => {
    const [t, v] = [b.dataset.go[0], +b.dataset.go.slice(1)];
    if (t === "y") { S.statYear = v; statsPage(main); } else goDay(v);
  });
  $$("[data-p]", main).forEach(b => b.onclick = () => { S.place = +b.dataset.p; go("places"); });
}

function heat(y) {
  const a = dayNum(y, 0, 1), b = dayNum(y, 11, 31), v = [];
  for (let d = a; d <= b; d++) v.push(S.days.get(d)?.km || 0);
  const s = v.filter(Boolean).sort((p, q) => p - q), lv = x => 25 + 25 * [.25, .5, .75].filter(q => x > s[Math.floor(q * (s.length - 1))]).length;
  let h = "";
  for (let i = 0; i < wd(a); i++) h += "<span></span>";
  v.forEach((x, i) => { const d = a + i, has = S.days.has(d); h += `<button ${has ? `class="has" style="--p:${x ? lv(x) : 12}%"` : ""} data-go="d${d}" tabindex="-1" data-tip="${fmt(d * DAY, D.mid)}: ${has ? km(x) : "bez záznamu"}"></button>`; });
  return `<div class="heatbox"><div class="heat">${h}</div><div class="heatm">${Array.from({length: 12}, (_, m) => `<span>${fmt(dayNum(y, m, 1) * DAY, D.mon)}</span>`).join("")}</div></div>`;
}

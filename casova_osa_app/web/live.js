"use strict";
/* Sledování polohy v telefonu, otázky na to, co aplikace nepozná sama, a opravy úseků. */

/* ---- zapnutí a stav (jen telefon) */
const turnOn = guard(async () => {
  const ok = await confirmBox("Zapisovat polohu automaticky?", "Android se postupně zeptá na několik povolení. U polohy zvolte „Povolit vždy“, jinak se nic nezapíše se zavřenou aplikací. U baterie povolte běh na pozadí. V horní liště pak zůstane malé oznámení, to Android vyžaduje.", "Pokračovat", "pri");
  if (!ok) return;
  S.state.follow = await api("follow", {on: true}); await loadAll(); go(S.page);
  const f = S.state.follow; toast(!f.gps ? "Zapnuto, ale telefon má vypnuté určování polohy." : f.always ? "Sledování běží. První záznam se objeví během chvilky." : "Zapnuto jen s otevřenou aplikací. V povolení polohy zvolte „Povolit vždy“.", !f.gps || !f.always);
});
function followCard() {
  const f = S.state.follow; if (!f) return "";
  const row = (ok, t) => `<div class="kv chk ${ok ? "ok" : ""}">${ic(ok ? "check" : "x")}<span class="grow">${t}</span></div>`;
  return `<section class="card"><h2>Sledování polohy</h2><div class="row"><button class="chip ${f.on ? "on" : ""}" data-fo="1">Zapnuto</button><button class="chip ${f.on ? "" : "on"}" data-fo="">Vypnuto</button></div>
    ${f.on ? `<div style="margin-top:8px">${row(f.run, f.run ? "Běží na pozadí" : "Neběží, otevřete aplikaci znovu")}${row(f.gps, "Určování polohy v telefonu")}${row(f.always, "Povolení „Povolit vždy“")}${row(f.steps, "Rozpoznání chůze podle kroků")}${row(f.battery, "Bez omezení baterie na pozadí")}</div>${f.always && f.battery && f.steps ? "" : `<button class="btn" data-fp style="margin-top:8px">Doplnit povolení</button>`}` : ""}
    <p class="muted" style="margin-bottom:0">Na místě hlídá pohyb úsporné čidlo a GPS je vypnutá, zapíná se jen cestou. Zapsané dny se ukládají do cloudu na wi-fi po třech hodinách, bez wi-fi jednou denně.${S.state.autosync ? "" : " <b>Automatické ukládání do cloudu je teď vypnuté, zapnete ho v části Cloud.</b>"}</p></section>`;
}
function bindFollow(main) {
  $$("[data-fo]", main).forEach(b => b.onclick = guard(async () => { if (b.dataset.fo) { if (!S.state.follow.on) await turnOn(); } else { S.state.follow = await api("follow", {on: false}); go("settings"); } }));
  const p = $("[data-fp]", main); if (p) p.onclick = guard(async () => { S.state.follow = await api("follow", {on: true}); go("settings"); });
}
/* návrat do aplikace: ukázat, co se mezitím zapsalo */
document.addEventListener("visibilitychange", guard(async () => {
  if (document.hidden || !S.state.follow?.on || !$("#modal").hidden || $(".mday.full,.mday.pick") || $("#jobbar") && !$("#jobbar").hidden) return;
  await loadAll(); if (["home", "day", "settings"].includes(S.page) && $("#modal").hidden) go(S.page);
}));

/* ---- otázky */
function questions() {
  const out = [], t = today(), seen = new Set(), known = S.places.filter(p => nameOf(p).name || p.nm);
  for (const [d, s] of S.days) if (d >= t - 7) {
    /* na pojmenované místo se ptát jen tehdy, když je hned vedle další známý podnik */
    for (const v of s.v) { const p = S.places[v.p]; if (v.q && !v.cont && p !== S.home && (!(nameOf(p).name || p.nm) || known.filter(x => geoDist(x.la, x.lo, v.la, v.lo) < .1).length > 1)) out.push({...v, k: "v", d, place: p}); }
    if (d >= t - 3) for (const a of s.q || []) out.push({...a, k: "a", d});
  }
  return out.sort((a, b) => b.s - a.s).filter(q => q.k === "a" || !seen.has(q.place) && seen.add(q.place));
}
const when = q => `${q.d === today() ? "Dnes" : q.d === today() - 1 ? "Včera" : Cap(fmt(q.d * DAY, D.mid))} ${hm(q.s)}–${hm(q.e)}`;
const placeNear = (la, lo) => { let b = null, bd = .25; for (const p of S.places) { const x = geoDist(la, lo, p.la, p.lo); if (x < bd && town(p)) { bd = x; b = p; } } return b ? pname(b) : "neznámé místo"; };
const MODES_ASK = ["car", "bus", "tram", "train", "metro", "bike", "walk", "moto"];
function questionCards() {
  const l = questions(); if (!l.length) return "";
  return `<h2>Doplňte, co nepoznám sám${l.length > 3 ? ` <span class="muted">(${l.length})</span>` : ""}</h2><div class="asks">${l.slice(0, 3).map((q, i) => q.k === "a"
    ? `<div class="card ask"><div class="muted">${when(q)} · ${km(q.km)}</div><b>Čím jste jeli?</b><div class="muted">${esc(placeNear(q.la, q.lo))} → ${esc(placeNear(q.la2, q.lo2))}</div><div class="row wrap">${[...new Set([q.m, ...MODES_ASK])].slice(0, 5).map(m => `<button class="chip" data-am="${m}" data-q="${i}">${ic(mode(m)[2])}${mode(m)[0]}</button>`).join("")}<button class="chip" data-ao="${i}">Jiné…</button></div></div>`
    : `<div class="card ask"><div class="muted">${when(q)} · ${dur(q.e - q.s)}</div><b>Kde jste byli?</b><div class="muted">${esc(q.place ? pname(q.place) : "Nové místo")}</div><div class="row wrap"><button class="btn" data-ao="${i}">${ic("pin")}Vybrat místo</button><button class="chip" data-as="${i}">Přeskočit</button></div></div>`).join("")}</div>`;
}
const saveFix = async (g, f) => { await api("fix", {k: g.k, s: g.s, e: g.e, ...f}); const y = $(".home")?.scrollTop, d = S.day, t = S.t; await loadAll(); closeModal(); if (S.page === "day") { S.want = d * DAY + t; S.day = d; } go(S.page); if (y != null && $(".home")) $(".home").scrollTop = y; };
function bindQuestions(main) {
  const l = questions();
  $$("[data-am]", main).forEach(b => b.onclick = guard(() => saveFix(l[b.dataset.q], {m: b.dataset.am})));
  $$("[data-ao]", main).forEach(b => b.onclick = () => fixDialog(l[b.dataset.ao]));
  $$("[data-as]", main).forEach(b => b.onclick = guard(() => saveFix(l[b.dataset.as], {n: 1})));
}

/* ---- oprava jednoho úseku: doprava, nebo místo */
function fixDialog(g) {
  const head = `<div class="row"><div class="grow"><h2 style="margin:0">${g.k === "a" ? "Čím jste jeli?" : "Kde jste byli?"}</h2><span class="muted">${hm(g.s)}–${hm(g.e)}${g.k === "a" ? ` · ${km(g.km || 0)}` : ""}</span></div><button class="ib" data-c aria-label="Zavřít">${ic("x")}</button></div>`;
  if (g.k === "a") {
    const m = modal(`<div class="dlg" role="dialog">${head}<div class="modes">${Object.keys(MODE).filter(k => k !== "other").map(k => `<button class="chip ${k === g.m ? "on" : ""}" data-m="${k}">${ic(mode(k)[2])}${mode(k)[0]}</button>`).join("")}</div><button class="btn" data-x>${ic("trash")}Nikam jsem nejel</button></div>`);
    $("[data-c]", m).onclick = closeModal; $("[data-x]", m).onclick = guard(() => saveFix(g, {x: 1}));
    $$("[data-m]", m).forEach(b => b.onclick = guard(() => saveFix(g, {m: b.dataset.m}))); return;
  }
  const known = S.places.map(p => ({p, km: geoDist(g.la, g.lo, p.la, p.lo)})).filter(x => x.km < .3 && town(x.p)).sort((a, b) => a.km - b.km).slice(0, 12)
    .map(({p, km}) => ({nm: pname(p), pid: /^-?\d+\.\d+,-?\d+\.\d+$/.test(p.key) ? "" : p.key, la: p.la, lo: p.lo, ty: p.ty, km, sub: `byli jste tu ${p.n}×`}));
  let list = known, more = null, multi = false; const sel = [];
  const m = modal(`<div class="dlg" role="dialog">${head}<input type="search" placeholder="Hledat nebo napsat název" aria-label="Název místa"><div class="files" style="min-height:120px"></div>
    <div class="row wrap"><button class="chip" data-mu>Víc míst najednou</button><span class="grow"></span><button class="btn" data-x>${ic("trash")}Nebyl jsem tam</button><button class="btn pri" data-ok hidden>Uložit</button></div></div>`);
  const inp = $("input", m), box = $(".files", m), ok = $("[data-ok]", m);
  const fix = l => { const a = l[0]; return {nm: a.nm, pid: a.pid || "", la: a.la, lo: a.lo, sub: l.slice(1).map(x => x.nm)}; };
  const draw = () => {
    const q = inp.value.trim().toLowerCase(), l = list.filter(x => x.nm.toLowerCase().includes(q)), own = q && !l.some(x => x.nm.toLowerCase() === q);
    box.innerHTML = (own ? `<button class="fl" data-own>${ic("plus")}<span>Použít „${esc(inp.value.trim())}“</span></button>` : "") + l.map(x => `<button class="fl ${sel.includes(x) ? "on" : ""}" data-n="${list.indexOf(x)}">${ic(sel.includes(x) ? "check" : multi ? "plus" : "pin")}<span class="grow">${esc(x.nm)}<br><small class="muted">${esc([x.sub, Math.round(x.km * 1000) + " m"].filter(Boolean).join(" · "))}</small></span></button>`).join("")
      + (more === null ? `<p class="muted" style="padding:6px 9px">Hledám podniky v okolí…</p>` : more ? `<p class="muted" style="padding:6px 9px">${esc(more)}</p>` : !l.length && !own ? `<p class="muted" style="padding:6px 9px">Nic v okolí jsem nenašel, napište název.</p>` : "");
    ok.hidden = !multi; ok.disabled = !sel.length; ok.textContent = sel.length > 1 ? `Uložit ${pl(sel.length, "místo", "místa", "míst")}` : "Uložit";
    const pick = x => { if (!multi) return guard(saveFix)(g, fix([x])); const i = sel.indexOf(x); i < 0 ? sel.push(x) : sel.splice(i, 1); draw(); };
    $$("[data-n]", box).forEach(b => b.onclick = () => pick(list[b.dataset.n]));
    const o = $("[data-own]", box); if (o) o.onclick = () => { const x = {nm: inp.value.trim(), la: g.la, lo: g.lo, km: 0}; if (multi) { list = [x, ...list]; inp.value = ""; } pick(x); };
  };
  inp.oninput = draw; $("[data-c]", m).onclick = closeModal; $("[data-x]", m).onclick = guard(() => saveFix(g, {x: 1}));
  $("[data-mu]", m).onclick = e => { multi = !multi; if (!multi) sel.length = 0; e.currentTarget.classList.toggle("on", multi); draw(); };
  ok.onclick = guard(() => saveFix(g, fix(sel)));
  draw();
  if (S.state.demo) { more = ""; draw(); return; }
  api("near", {la: g.la, lo: g.lo}).then(l => { const have = new Set(list.map(x => x.nm.toLowerCase())); list = [...list, ...l.filter(x => !have.has(x.nm.toLowerCase())).map(x => ({...x, sub: KINDS[x.t] || ""}))]; more = ""; }).catch(() => more = "Podniky v okolí se teď nepodařilo zjistit.").then(() => { if (m.contains(box)) draw(); });
}
const KINDS = {supermarket: "supermarket", convenience: "potraviny", mall: "obchodní dům", bakery: "pekárna", butcher: "řeznictví", clothes: "oblečení", shoes: "obuv", electronics: "elektro", doityourself: "hobby market", hardware: "železářství", furniture: "nábytek", chemist: "drogerie", hairdresser: "kadeřnictví", restaurant: "restaurace", cafe: "kavárna", fast_food: "občerstvení", pub: "hospoda", bar: "bar", pharmacy: "lékárna", doctors: "lékař", dentist: "zubař", hospital: "nemocnice", clinic: "klinika", school: "škola", kindergarten: "školka", bank: "banka", post_office: "pošta", fuel: "čerpací stanice", cinema: "kino", theatre: "divadlo", library: "knihovna", park: "park", playground: "hřiště", sports_centre: "sportoviště", fitness_centre: "posilovna", swimming_pool: "bazén", hotel: "hotel", museum: "muzeum", attraction: "zajímavost", station: "nádraží", tram_stop: "zastávka", place_of_worship: "kostel", car_repair: "autoservis", car: "prodej aut", books: "knihy", toys: "hračky", florist: "květiny"};

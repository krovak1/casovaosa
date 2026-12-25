"use strict";
/* Pomocné funkce, ikony, formátování a okna. */
const $ = (s, r = document) => r.querySelector(s), $$ = (s, r = document) => [...r.querySelectorAll(s)];
const esc = s => String(s ?? "").replace(/[&<>"']/g, c => "&#" + c.charCodeAt(0) + ";");
const KEY = location.hash.slice(1);
const DAY = 86400;

/* V telefonu volá okno přímo aplikaci (Native), na počítači místní server. */
const PHONE = !!window.Native, waits = new Map();
window.nativeDone = id => { waits.get(id)?.(); waits.delete(id); };
async function api(name, args = {}) {
  let r;
  try {
    if (PHONE) {
      const id = String(Native.call(name, JSON.stringify(args)));
      await new Promise(ok => { waits.set(id, ok); if (Native.ready(id)) nativeDone(id); });
      r = await (await fetch("/r/" + id)).json();
    } else r = await (await fetch("/api/" + name, {method: "POST", headers: {"X-Key": KEY}, body: JSON.stringify(args)})).json(); }
  catch { throw new Error("Aplikace neodpovídá."); }
  if (r.error) throw new Error(r.error);
  return r.ok;
}
const photoUrl = (id, big) => `/photo?k=${KEY}&s=${big ? "l" : "m"}&id=${encodeURIComponent(id)}`;

const I = {
  down: '<path d="m6 9 6 6 6-6"/>', check: '<path d="m5 12 5 5L20 7"/>', server: '<rect x="3" y="4" width="18" height="7" rx="2"/><rect x="3" y="13" width="18" height="7" rx="2"/><path d="M7 7.500h.01M7 16.500h.01"/>', phone: '<rect x="6" y="2" width="12" height="20" rx="3"/><path d="M11 18h2"/>', db: '<ellipse cx="12" cy="5" rx="8" ry="3"/><path d="M4 5v14c0 1.700 3.600 3 8 3s8-1.300 8-3V5M4 12c0 1.700 3.600 3 8 3s8-1.300 8-3"/>',
  edit: '<path d="M4 20h4L19 9l-4-4L4 16zM13 7l4 4"/>',
  search: '<circle cx="11" cy="11" r="7"/><path d="m16.500 16.500 4 4"/>',
  mix: '<path d="M3 6h4l10 12h4M3 18h4l3-3.600M14 9.600 17 6h4M18 3l3 3-3 3M18 15l3 3-3 3"/>', years: '<path d="M3 12a9 9 0 1 0 3-6.700L3 8M3 3v5h5M12 7v5l3 2"/>',
  day: '<path d="M8 2v4M16 2v4M3 9h18"/><rect x="3" y="4" width="18" height="17" rx="2"/><path d="M12 13v3l2 1"/>',
  pin: '<path d="M20 10c0 6-8 12-8 12s-8-6-8-12a8 8 0 0 1 16 0Z"/><circle cx="12" cy="10" r="3"/>',
  image: '<rect x="3" y="3" width="18" height="18" rx="2"/><circle cx="9" cy="9" r="2"/><path d="m21 15-4-4L5 21"/>',
  chart: '<path d="M4 20V11M10 20V4M16 20v-7M21 20H3"/>', cloud: '<path d="M17.5 19a4.5 4.5 0 0 0 .4-9A7 7 0 0 0 4.6 12 3.8 3.8 0 0 0 6 19Z"/>',
  gear: '<circle cx="12" cy="12" r="3"/><path d="M12 2v3M12 19v3M2 12h3M19 12h3M4.9 4.9 7 7M17 17l2.1 2.1M19.1 4.9 17 7M7 17l-2.1 2.1"/>',
  left: '<path d="m15 18-6-6 6-6"/>', right: '<path d="m9 18 6-6-6-6"/>', play: '<path d="M7 4v16l13-8Z"/>', pause: '<path d="M8 5v14M16 5v14" stroke-width="4"/>',
  home: '<path d="m3 11 9-8 9 8v9a1 1 0 0 1-1 1h-5v-7H9v7H4a1 1 0 0 1-1-1Z"/>', work: '<rect x="3" y="7" width="18" height="13" rx="2"/><path d="M9 7V4h6v3M3 13h18"/>',
  walk: '<circle cx="13" cy="4" r="1.6"/><path d="m9 21 3-6-2-3V8l3-1 2 3 3 1M10 8 7 10v3M12 15l3 6"/>', run: '<circle cx="15" cy="4" r="1.6"/><path d="m5 19 5-2 2-4-3-3 4-3 3 3h3M12 13l3 3-1 5M9 7 6 9"/>',
  bike: '<circle cx="6" cy="16" r="4"/><circle cx="18" cy="16" r="4"/><path d="m6 16 4-7h5l3 7M10 9l3 7M9 6h3M15 9l1-4h2"/>',
  car: '<path d="M5 17H3v-5l2-5h14l2 5v5h-2M9 17h6M3 12h18"/><circle cx="7" cy="17" r="2"/><circle cx="17" cy="17" r="2"/>',
  bus: '<rect x="4" y="3" width="16" height="15" rx="2"/><path d="M4 11h16M8 18v3M16 18v3M8 14.500h.01M16 14.500h.01"/>',
  tram: '<rect x="5" y="6" width="14" height="12" rx="2"/><path d="M5 12h14M9 2h6M12 2v4M8 18l-2 4M16 18l2 4"/>', train: '<rect x="5" y="3" width="14" height="14" rx="3"/><path d="M5 10h14M8 17l-3 5M16 17l3 5M9 13.500h.01M15 13.500h.01"/>',
  plane: '<path d="m21 3-7 18-3-8-8-3Z"/>', boat: '<path d="M3 15h18l-3 5H6ZM12 15V3l6 8H8"/>', ski: '<circle cx="15" cy="4" r="1.600"/><path d="m3 17 17 5M8 18l4-5-3-3 4-3 3 3h3"/>',
  route: '<circle cx="6" cy="19" r="3"/><circle cx="18" cy="5" r="3"/><path d="M9 19h7a4 4 0 0 0 0-8H8a4 4 0 0 1 0-8h7"/>',
  folder: '<path d="M3 6a2 2 0 0 1 2-2h4l2 3h8a2 2 0 0 1 2 2v9a2 2 0 0 1-2 2H5a2 2 0 0 1-2-2Z"/>', plus: '<path d="M12 5v14M5 12h14"/>', x: '<path d="M6 6l12 12M18 6 6 18"/>',
  save: '<path d="M12 3v12M7 10l5 5 5-5M4 21h16"/>', up: '<path d="M12 15V3M7 8l5-5 5 5M4 21h16"/>', sync: '<path d="M20 11a8 8 0 0 0-14-5L3 9M3 4v5h5M4 13a8 8 0 0 0 14 5l3-3M21 20v-5h-5"/>',
  open: '<path d="M14 3h7v7M21 3l-9 9M19 14v6H4V5h6"/>', trash: '<path d="M4 7h16M9 7V4h6v3M6 7l1 14h10l1-14"/>', disk: '<rect x="3" y="4" width="18" height="16" rx="2"/><path d="M3 14h18M7 17h.01"/>', all: '<path d="M4 9V4h5M20 9V4h-5M4 15v5h5M20 15v5h-5"/>',
};
const ic = n => `<svg class="i" viewBox="0 0 24 24" aria-hidden="true">${I[n] || I.pin}</svg>`;
const TILE = {home: ["#f43f5e", "#f97316"], years: ["#8b5cf6", "#0ea5e9"], day: ["#14b8a6", "#0ea5e9"], pin: ["#f97316", "#f59e0b"], image: ["#ec4899", "#f59e0b"], chart: ["#22c55e", "#14b8a6"], cloud: ["#38bdf8", "#2563eb"], gear: ["#64748b", "#475569"], disk: ["#8b5cf6", "#6366f1"], phone: ["#8b5cf6", "#6366f1"], server: ["#64748b", "#334155"], db: ["#14b8a6", "#0ea5e9"]};
const tile = n => `<span class="tile" style="background:linear-gradient(135deg,${TILE[n]})">${ic(n)}</span>`;
const MODE = {
  walk: ["Pěšky", "#16a34a", "walk"], run: ["Běh", "#65a30d", "run"], bike: ["Na kole", "#d97706", "bike"], car: ["Autem", "#2f7de1", "car"], moto: ["Na motorce", "#6366f1", "bike"],
  bus: ["Autobusem", "#9333ea", "bus"], tram: ["Tramvají", "#db2777", "tram"], metro: ["Metrem", "#be123c", "train"], train: ["Vlakem", "#dc2626", "train"],
  plane: ["Letadlem", "#0891b2", "plane"], boat: ["Lodí", "#0d9488", "boat"], ski: ["Na lyžích", "#7c8ba1", "ski"], other: ["Přesun", "#64748b", "route"],
};
const mode = m => MODE[m] || MODE.other;

/* Časy jsou „místní čas“ v sekundách, proto se vždy formátují jako UTC. */
const dt = w => new Date(w * 1000);
const F = {}, fmt = (w, o) => (F[o.k] ||= new Intl.DateTimeFormat("cs-CZ", {...o.o, timeZone: "UTC"})).format(dt(w));
const D = {long: {k: "l", o: {weekday: "long", day: "numeric", month: "long", year: "numeric"}}, mid: {k: "m", o: {weekday: "short", day: "numeric", month: "numeric", year: "numeric"}},
  short: {k: "s", o: {day: "numeric", month: "numeric", year: "numeric"}}, month: {k: "o", o: {month: "long", year: "numeric"}}, mon: {k: "n", o: {month: "short"}}, time: {k: "t", o: {hour: "2-digit", minute: "2-digit"}}};
const hm = w => fmt(w, D.time), year = d => dt(d * DAY).getUTCFullYear(), monthOf = d => dt(d * DAY).getUTCMonth();
const dayNum = (y, m, d) => Math.round(Date.UTC(y, m, d) / 864e5);
const today = () => { const n = new Date(); return dayNum(n.getFullYear(), n.getMonth(), n.getDate()); };
const wd = d => (((d + 3) % 7) + 7) % 7;                       // 0 = pondělí
const nf = (n, k = 0) => n.toLocaleString("cs-CZ", {maximumFractionDigits: k, minimumFractionDigits: 0});
const km = v => v >= 100 ? nf(v) + " km" : v >= 1 ? nf(v, 1) + " km" : nf(Math.round(v * 100) * 10) + " m";
const dur = s => { const m = Math.round(s / 60), h = Math.floor(m / 60), d = Math.round(h / 2.4) / 10; return h >= 48 ? (d % 1 ? nf(d, 1) + " dne" : pl(d, "den", "dny", "dní")) : h ? `${h} h${m % 60 ? ` ${m % 60} min` : ""}` : `${m} min`; };
const hours = s => s >= 36e3 ? nf(s / 3600) + " h" : nf(s / 3600, 1) + " h";
const pl = (n, a, b, c) => `${nf(n)} ${n === 1 ? a : n > 1 && n < 5 ? b : c}`;
const geoDist = (a, b, c, d) => { const r = Math.PI / 180, x = Math.sin((c - a) * r / 2) ** 2 + Math.cos(a * r) * Math.cos(c * r) * Math.sin((d - b) * r / 2) ** 2; return 12742 * Math.asin(Math.min(1, Math.sqrt(x))); };

/* bublina s popisem: prvky s data-tip */
document.addEventListener("mousemove", e => {
  const t = e.target.closest?.(document.body.classList.contains("m") ? ":is(.bars,.hb,.share,.heat,.cal) [data-tip], .hb[data-tip]" : "[data-tip]"), b = $("#tip");
  if (!t) { b.hidden = true; return; }
  b.textContent = t.dataset.tip; b.hidden = false;
  b.style.left = Math.min(e.clientX + 14, innerWidth - b.offsetWidth - 8) + "px";
  b.style.top = (e.clientY + 18 + b.offsetHeight > innerHeight ? e.clientY - b.offsetHeight - 10 : e.clientY + 18) + "px";
});
document.addEventListener("mousedown", () => $("#tip").hidden = true);
let toastT;
function toast(msg, err) { const t = $("#toast"); t.textContent = msg; t.className = err ? "err" : ""; t.hidden = false; clearTimeout(toastT); toastT = setTimeout(() => t.hidden = true, err ? 8000 : 4500); }
const guard = fn => async (...a) => { try { return await fn(...a); } catch (e) { toast(e.message, true); } };

/* Vlastní rozbalovací nabídka. Systémovou okno Qt na některých displejích kreslí špatně. */
const ddHtml = (id, items, value, label) => `<button class="dd" type="button" data-dd="${id}" data-v="${esc(value)}" aria-haspopup="listbox" aria-expanded="false" aria-label="${esc(label)}"><span>${esc((items.find(i => String(i[0]) === String(value)) || items[0])[1])}</span>${ic("down")}</button>`;
let closeMenu = null;
function bindDd(root, id, items, change) {
  const b = $(`[data-dd="${id}"]`, root);
  b.onclick = () => {
    if (closeMenu) { const same = b.getAttribute("aria-expanded") === "true"; closeMenu(); if (same) return; }
    const m = document.createElement("div"); m.id = "menu"; m.setAttribute("role", "listbox");
    m.innerHTML = items.map(([v, n]) => `<button type="button" role="option" data-v="${esc(v)}" aria-selected="${String(v) === b.dataset.v}"><span>${esc(n)}</span>${ic("check")}</button>`).join("");
    document.body.append(m); b.setAttribute("aria-expanded", "true");
    const r = b.getBoundingClientRect(); m.style.minWidth = r.width + "px";
    const h = m.offsetHeight, up = r.bottom + 6 + h > innerHeight && r.top - 6 - h > 0;
    m.style.top = (up ? r.top - 6 - h : Math.min(r.bottom + 6, innerHeight - h - 8)) + "px"; m.style.left = Math.max(8, Math.min(r.left, innerWidth - m.offsetWidth - 8)) + "px";
    const os = $$("button", m), out = e => { if (!m.contains(e.target) && !b.contains(e.target)) closeMenu(); };
    closeMenu = () => { m.remove(); b.setAttribute("aria-expanded", "false"); document.removeEventListener("pointerdown", out, true); closeMenu = null; };
    document.addEventListener("pointerdown", out, true);
    (os.find(o => o.getAttribute("aria-selected") === "true") || os[0]).focus();
    os.forEach((o, i) => { o.onclick = () => { closeMenu(); b.dataset.v = o.dataset.v; $("span", b).textContent = items[i][1]; b.focus(); change(items[i][0]); }; });
    m.onkeydown = e => {
      const i = os.indexOf(document.activeElement);
      if (e.key === "ArrowDown") os[(i + 1) % os.length].focus(); else if (e.key === "ArrowUp") os[(i - 1 + os.length) % os.length].focus();
      else if (e.key === "Escape" || e.key === "Tab") { closeMenu(); b.focus(); } else return;
      e.preventDefault(); e.stopPropagation();
    };
  };
}

let onClose;
function modal(html, closed) { const m = $("#modal"); m.innerHTML = html; m.hidden = false; onClose = closed; return m; }
function closeModal() { const m = $("#modal"); if (m.hidden) return; m.hidden = true; m.innerHTML = ""; const f = onClose; onClose = null; f?.(); }
$("#modal").addEventListener("click", e => { if (e.target.id === "modal") closeModal(); });
function confirmBox(title, text, yes, cls = "bad") {
  return new Promise(res => {
    const m = modal(`<div class="dlg" role="dialog"><h2 style="margin:0">${esc(title)}</h2><div>${esc(text)}</div><div class="row" style="justify-content:flex-end"><button class="btn" data-n>Zrušit</button><button class="btn ${cls}" data-y>${esc(yes)}</button></div></div>`, () => res(false));
    $("[data-n]", m).onclick = closeModal; $("[data-n]", m).focus();
    $("[data-y]", m).onclick = () => { onClose = null; closeModal(); res(true); };
  });
}

/* mapa OpenStreetMap */
function newMap(el, opt = {}) {
  const m = L.map(el, {zoomControl: false, preferCanvas: true, worldCopyJump: true, ...opt}).setView([49.8, 15.5], 7);
  L.control.zoom({position: "topright", zoomInTitle: "Přiblížit", zoomOutTitle: "Oddálit"}).addTo(m);
  L.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", {maxZoom: 19, attribution: '© přispěvatelé <a href="#" data-osm>OpenStreetMap</a>'}).addTo(m);
  m.attributionControl.setPrefix(false);
  el.addEventListener("click", e => { if (e.target.dataset?.osm !== undefined) { e.preventDefault(); api("open", {to: "osm"}); } });
  const ro = new ResizeObserver(() => m.invalidateSize({animate: false})), rm = m.remove; ro.observe(el);
  m.remove = () => { ro.disconnect(); m.stop(); return rm.call(m); };
  return m;
}
const divIcon = (html, s) => L.divIcon({html, className: "", iconSize: [s, s], iconAnchor: [s / 2, s / 2]});

/* fotky na mapě: blízké se spojí do jedné hromádky podle přiblížení */
class PhotoLayer {
  constructor(map) { this.map = map; this.g = L.layerGroup().addTo(map); this.ps = []; map.on("zoomend moveend", () => this.draw()); }
  set(ps) { this.ps = ps.filter(p => p.la != null); this.key = null; this.draw(); }
  draw() {
    const z = this.map.getZoom(), b = this.map.getBounds().pad(.2), cell = new Map(), all = [], R = 56;
    for (const p of this.ps) {
      if (!b.contains([p.la, p.lo])) continue;
      const q = this.map.project([p.la, p.lo], z), x = Math.floor(q.x / R), y = Math.floor(q.y / R);
      let c = null;
      for (let i = -1; i < 2 && !c; i++) for (let j = -1; j < 2 && !c; j++) c = (cell.get(x + i + "_" + (y + j)) || []).find(k => Math.hypot(k.x - q.x, k.y - q.y) < R);
      if (c) { c.ps.push(p); continue; }
      c = {x: q.x, y: q.y, ps: [p]}; all.push(c);
      const k = x + "_" + y; cell.has(k) ? cell.get(k).push(c) : cell.set(k, [c]);
    }
    const key = z + all.map(c => c.ps[0].id + c.ps.length).join();
    if (key === this.key) return; this.key = key;
    this.g.clearLayers();
    for (const {ps: c} of all) {
      const p = c[0];
      L.marker([p.la, p.lo], {icon: divIcon(`<div class="pic" style="background-image:url('${esc(photoUrl(p.id))}')">${c.length > 1 ? `<b>${c.length}</b>` : ""}</div>`, 48), zIndexOffset: 400, title: c.length > 1 ? pl(c.length, "fotka", "fotky", "fotek") : p.name, keyboard: false})
        .on("click", () => lightbox(c, 0)).addTo(this.g);
    }
  }
}

function lightbox(ps, i) {
  const show = () => {
    const p = ps[i];
    const m = modal(`<div class="lb"><button class="ib" data-p aria-label="Předchozí" ${i ? "" : "disabled"}>${ic("left")}</button><img alt="${esc(p.name)}" src="${esc(photoUrl(p.id, !p.video))}"><button class="ib" data-x2 aria-label="Další" ${i < ps.length - 1 ? "" : "disabled"}>${ic("right")}</button>
      <div class="cap"><b>${esc(fmt(p.w, D.long))} v ${hm(p.w)}</b><span>${esc(p.name)} · ${i + 1} z ${ps.length}</span><button class="btn" data-d>${ic("day")}Zobrazit den</button>${p.src === "demo" ? "" : `<button class="btn" data-o>${ic("open")}${p.src === "local" ? "Otevřít soubor" : p.src === "phone" ? "Otevřít v telefonu" : p.src === "od" ? "Otevřít v OneDrivu" : "Otevřít pCloud"}</button>`}</div><button class="ib x" data-c aria-label="Zavřít">${ic("x")}</button></div>`);
    $("img", m).onerror = e => { e.target.onerror = null; const d = Object.assign(document.createElement("div"), {className: "noimg", textContent: "Zjišťuji, proč se fotka nenačetla…"}); e.target.replaceWith(d); api("photoerror", {id: p.id, big: !p.video}).then(t => d.textContent = t || "Náhled není k dispozici.", x => d.textContent = x.message); };
    $("[data-p]", m).onclick = () => { i--; show(); }; $("[data-x2]", m).onclick = () => { i++; show(); };
    $("[data-c]", m).onclick = closeModal; $("[data-d]", m).onclick = () => { closeModal(); goDay(Math.floor(p.w / DAY), p.w); };
    let x0 = null; const lb = $(".lb", m);
    lb.ontouchstart = e => x0 = e.touches.length === 1 ? e.touches[0].clientX : null;
    lb.ontouchend = e => { const dx = x0 == null ? 0 : e.changedTouches[0].clientX - x0; if (Math.abs(dx) > 60) $(dx > 0 ? "[data-p]:not(:disabled)" : "[data-x2]:not(:disabled)", m)?.click(); };
    const o = $("[data-o]", m); if (o) o.onclick = guard(() => api("open", {photo: p.id}));
  };
  show();
}
document.addEventListener("keydown", e => {
  if ($("#modal").hidden) return;
  if (e.key === "Escape") closeModal();
  if (e.key === "ArrowLeft") $("[data-p]:not(:disabled)", $("#modal"))?.click();
  if (e.key === "ArrowRight") $("[data-x2]:not(:disabled)", $("#modal"))?.click();
});

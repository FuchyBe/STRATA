/* STRATA interface. Talks only to the local server (same origin). */
"use strict";
var L_ = window.L;
var lang = "en";
var info = null;
function t(k, v) {
  var s = (I18N[lang] && I18N[lang][k]) || I18N.en[k] || k;
  if (v) Object.keys(v).forEach(function (x) { s = s.split("{" + x + "}").join(v[x]); });
  return s;
}
function $(id) { return document.getElementById(id); }
function el(tag, attrs, kids) {
  var e = document.createElement(tag);
  Object.keys(attrs || {}).forEach(function (k) {
    if (k === "text") e.textContent = attrs[k];
    else if (k.slice(0, 2) === "on") e.addEventListener(k.slice(2), attrs[k]);
    else e.setAttribute(k, attrs[k]);
  });
  (kids || []).forEach(function (c) { if (c) e.appendChild(c); });
  return e;
}
function api(path, body) {
  var o = body === undefined ? {} : { method: "POST", headers: { "Content-Type": "application/json" }, body: JSON.stringify(body) };
  return fetch(path, o).then(function (r) {
    return r.json().then(function (j) { if (!r.ok || j.error) throw new Error(j.error || r.status); return j; });
  });
}
function applyTexts() {
  document.documentElement.lang = lang;
  document.querySelectorAll("[data-t]").forEach(function (e) { e.textContent = t(e.getAttribute("data-t")); });
  setTool(tool);
  renderItems();
  updateCount();
  if (info) showHub();
}
function status(msg, cls) { var s = $("status"); s.textContent = msg || ""; s.className = "status " + (cls || ""); }

// ── tabs, links, language ────────────────────────────────────────────────────────────────────────
document.querySelectorAll(".tab").forEach(function (b) {
  b.addEventListener("click", function () {
    document.querySelectorAll(".tab").forEach(function (x) { x.classList.toggle("on", x === b); });
    document.querySelectorAll(".page").forEach(function (p) { p.classList.toggle("on", p.id === b.dataset.tab); });
    if (b.dataset.tab === "editor") setTimeout(function () { map.invalidateSize(); loadVec(); }, 50);
    if (b.dataset.tab === "mine") loadMine();
  });
});
document.querySelectorAll("[data-link]").forEach(function (b) {
  b.addEventListener("click", function () { api("/api/open", { kind: "link", link: b.dataset.link }); });
});
$("lang").addEventListener("change", function () {
  lang = this.value; applyTexts(); api("/api/settings", { lang: lang });
});

// ── presets ──────────────────────────────────────────────────────────────────────────────────────
var presetSel = {};
function updateCount() {
  var n = Object.keys(presetSel).filter(function (k) { return presetSel[k]; }).length;
  $("presetCount").textContent = t("selected", { n: n });
  $("presetExport").disabled = n === 0;
}
function loadPresets() {
  api("/api/presets").then(function (list) {
    var g = $("presetGrid"); g.innerHTML = "";
    var sel = $("fromPreset");
    list.forEach(function (p) {
      var chips = el("div");
      [4, 6, 8, 10].forEach(function (h) {
        var ok = p.hours.indexOf(h) >= 0, id = p.key + ":" + h;
        var c = el("span", { "class": "chip" + (ok ? "" : " off"), text: h + " h" });
        if (ok) c.addEventListener("click", function () { presetSel[id] = !presetSel[id]; c.classList.toggle("on", presetSel[id]); updateCount(); });
        chips.appendChild(c);
      });
      g.appendChild(el("div", { "class": "card" }, [
        el("h3", { text: p.name }),
        el("div", { "class": "meta", text: p.region + " · " + t("base") + " " + p.base + " (" + p.icao + ") · " + p.sensor + " · " + p.targets + " " + t("targets") }),
        chips]));
      sel.appendChild(el("option", { value: p.key, text: p.name }));
    });
    updateCount();
  });
}
$("presetExport").addEventListener("click", function () {
  var items = Object.keys(presetSel).filter(function (k) { return presetSel[k]; }).map(function (k) { var a = k.split(":"); return [a[0], +a[1]]; });
  var r = $("presetResult"); r.className = "result"; r.textContent = t("exporting");
  this.disabled = true; var btn = this;
  api("/api/presets/export", { items: items }).then(function (j) {
    r.className = "result ok";
    r.textContent = t("exported_to", { n: j.missions.length, f: j.folder }) + (j.hub_found ? "" : "\n" + t("hub_missing"));
  }).catch(function (e) { r.className = "result err"; r.textContent = t("err", { e: e.message }); })
    .then(function () { btn.disabled = false; });
});
$("presetFolder").addEventListener("click", function () { api("/api/open", { kind: "folder", pack: "preset" }); });

// ── editor: document ─────────────────────────────────────────────────────────────────────────────
function blankDoc() {
  return { format: "strata-scenario", version: 1, name: "", region: "", base: { icao: "" }, hostile: [], hostile_label: "",
           sensor: "ASARS", hours: 8, side: "auto", alt_offset_nm: 15, date: [2026, 12, 15], start_hour: "",
           outbound: [], inbound: [], track: [], targets: [], threats: [], emitters: [], fighters: [], notams: [], brief: {} };
}
var doc = blankDoc();
var selItem = null;   // "targets:0" …
for (var h = 3; h <= 12; h++) $("f_hours").appendChild(el("option", { value: h, text: h }));

function formToDoc() {
  doc.name = $("f_name").value.trim();
  doc.region = $("f_region").value.trim();
  doc.hours = +$("f_hours").value;
  doc.sensor = $("f_sensor").value;
  var d = $("f_date").value.split("-");
  doc.date = d.length === 3 ? [+d[0], +d[1], +d[2]] : [2026, 12, 15];
  doc.start_hour = $("f_hour").value === "" ? "" : +$("f_hour").value;
  doc.base = { icao: $("f_base").value.split(" ")[0].toUpperCase(), runway: $("f_runway").value || undefined };
  doc.hostile_label = $("f_label").value.trim();
  doc.alt_offset_nm = +$("f_offset").value || 15;
  doc.side = $("f_side").value;
  doc.brief = doc.brief || {};
  doc.brief.callsign = $("f_callsign").value.trim().toUpperCase();
  doc.brief.situation = $("f_situation").value.trim();
}
function docToForm() {
  $("f_name").value = doc.name || "";
  $("f_region").value = doc.region || "";
  $("f_hours").value = doc.hours || 8;
  $("f_sensor").value = doc.sensor || "ASARS";
  var d = doc.date || [2026, 12, 15];
  $("f_date").value = d[0] + "-" + String(d[1]).padStart(2, "0") + "-" + String(d[2]).padStart(2, "0");
  $("f_hour").value = doc.start_hour === undefined ? "" : doc.start_hour;
  $("f_base").value = (doc.base && doc.base.icao) || "";
  $("f_label").value = doc.hostile_label || "";
  $("f_offset").value = doc.alt_offset_nm || 15;
  $("f_side").value = doc.side || "auto";
  $("f_callsign").value = (doc.brief && doc.brief.callsign) || "";
  $("f_situation").value = (doc.brief && doc.brief.situation) || "";
  renderChips(); loadRunways((doc.base && doc.base.runway) || ""); renderItems(); drawDoc(); clearCheck();
}
["f_name", "f_region", "f_hours", "f_sensor", "f_date", "f_hour", "f_label", "f_offset", "f_side", "f_callsign", "f_situation", "f_runway"]
  .forEach(function (id) { $(id).addEventListener("change", function () { formToDoc(); clearCheck(); }); });

// base airport search
var baseTimer = null;
$("f_base").addEventListener("input", function () {
  var q = this.value; clearTimeout(baseTimer);
  baseTimer = setTimeout(function () {
    api("/api/airports?q=" + encodeURIComponent(q)).then(function (list) {
      var dl = $("baseList"); dl.innerHTML = "";
      list.forEach(function (a) { dl.appendChild(el("option", { value: a.icao + " " + a.name + " (" + a.longest_ft + " ft)" })); });
    });
  }, 250);
});
$("f_base").addEventListener("change", function () { formToDoc(); loadRunways(""); });
function loadRunways(keep) {
  var icao = doc.base && doc.base.icao;
  var sel = $("f_runway"); sel.innerHTML = ""; $("baseNote").textContent = "";
  if (!icao) return;
  api("/api/airport?icao=" + encodeURIComponent(icao)).then(function (j) {
    j.runways.forEach(function (r) { sel.appendChild(el("option", { value: r, text: r })); });
    sel.value = keep || j.base.runway; formToDoc();
    $("baseNote").textContent = j.note || (j.base.name + " · " + j.iso);
    baseMarker(j.base.pos, j.base.icao);
  }).catch(function (e) { $("baseNote").textContent = e.message; });
}

// opposing countries
var countries = [];
api("/api/countries").then(function (c) {
  countries = c; var dl = $("countryList");
  c.forEach(function (n) { dl.appendChild(el("option", { value: n })); });
});
$("f_hostileAdd").addEventListener("change", function () {
  var v = this.value.trim();
  if (countries.indexOf(v) >= 0 && doc.hostile.indexOf(v) < 0) { doc.hostile.push(v); renderChips(); clearCheck(); }
  this.value = "";
});
function renderChips() {
  var c = $("hostileChips"); c.innerHTML = "";
  doc.hostile.forEach(function (n, i) {
    c.appendChild(el("span", { "class": "chip on" }, [document.createTextNode(n),
      el("b", { text: "×", onclick: function () { doc.hostile.splice(i, 1); renderChips(); clearCheck(); } })]));
  });
}

// ── editor: items list ───────────────────────────────────────────────────────────────────────────
var KINDS = {
  targets: { label: "l_target", fields: [["name", "text"], ["int", ["IMINT", "SIGINT", "IMINT+SIGINT"]], ["eei", "area"]] },
  threats: { label: "l_threat", fields: [["name", "text"], ["range_nm", "num"]] },
  fighters: { label: "l_fighter", fields: [["type", "text"], ["unit", "text"], ["base", "text"], ["qra", "num"], ["kt", "num"]] },
  notams: { label: "l_notam", fields: [["kind", ["DANGER", "RESTRICTED", "GNSS", "INFO"]], ["fir", "text"], ["radius_nm", "num"], ["lower", "num"], ["upper", "num"], ["text", "area"]] }
};
var FIELD_LABEL = { name: "name", int: "int", eei: "eei", range_nm: "range", type: "type", unit: "unit", base: "name", qra: "qra", kt: "kt",
  kind: "kind", fir: "fir", radius_nm: "radius", lower: "lower", upper: "upper", text: "text" };
function itemName(kind, x) {
  if (kind === "notams") return x.kind + " " + (x.radius_nm || "") + " NM";
  if (kind === "fighters") return x.base + " – " + x.type;
  return x.name;
}
function renderItems() {
  var box = $("items"); if (!box) return; box.innerHTML = "";
  var any = false;
  Object.keys(KINDS).forEach(function (kind) {
    (doc[kind] || []).forEach(function (x, i) {
      any = true;
      var id = kind + ":" + i;
      var body = el("div", { "class": "body" });
      KINDS[kind].fields.forEach(function (f) {
        var key = f[0], typ = f[1], input;
        if (Array.isArray(typ)) {
          input = el("select"); typ.forEach(function (o) { input.appendChild(el("option", { value: o, text: o })); });
        } else if (typ === "area") input = el("textarea", { rows: 2 });
        else input = el("input", typ === "num" ? { type: "number" } : {});
        input.value = x[key] === undefined || x[key] === null ? "" : x[key];
        input.addEventListener("change", function () {
          x[key] = typ === "num" ? +input.value : input.value; head.querySelector(".n").textContent = itemName(kind, x); drawDoc(); clearCheck();
        });
        body.appendChild(el("label", {}, [el("span", { text: t(FIELD_LABEL[key]) }), input]));
      });
      body.appendChild(el("button", { text: t("remove"), onclick: function () { doc[kind].splice(i, 1); selItem = null; renderItems(); drawDoc(); clearCheck(); } }));
      var head = el("div", { "class": "head", onclick: function () { selItem = selItem === id ? null : id; renderItems(); focusItem(kind, i); } },
        [el("span", { "class": "k", text: t(KINDS[kind].label) }), el("span", { "class": "n", text: itemName(kind, x) })]);
      box.appendChild(el("div", { "class": "item" + (selItem === id ? " open sel" : "") }, [head, body]));
    });
  });
  if (!any) box.appendChild(el("div", { "class": "small", text: t("none") }));
}
function focusItem(kind, i) {
  var x = doc[kind][i]; var p = x.pos || x.center;
  if (p) map.panTo(p);
}

// ── editor: map ──────────────────────────────────────────────────────────────────────────────────
var map = L_.map("map", { worldCopyJump: true, maxZoom: 12 }).setView([50, 20], 4);
// offline vector base map (Natural Earth, served by STRATA) and optional OpenStreetMap tiles
var vecLayer = L_.geoJSON(null, { interactive: false, style: function (f) {
  return f.properties.k === "land" ? { stroke: true, color: "#5a636e", weight: 1, fillColor: "#3a4048", fillOpacity: 1 }
                                   : { color: "#8a929c", weight: 1, dashArray: "4 3", fill: false };
} });
var osm = L_.tileLayer("https://tile.openstreetmap.org/{z}/{x}/{y}.png", { maxZoom: 12, attribution: "© OpenStreetMap contributors" });
vecLayer.addTo(map);
L_.control.layers({ "Natural Earth": vecLayer, "OpenStreetMap": osm }, null, { position: "topright" }).addTo(map);
var vecTimer = null, vecSeq = 0;
function loadVec() {
  if (!map.hasLayer(vecLayer)) return;
  clearTimeout(vecTimer);
  vecTimer = setTimeout(function () {
    var b = map.getBounds().pad(0.2), seq = ++vecSeq;
    api("/api/land?w=" + b.getWest() + "&s=" + b.getSouth() + "&e=" + b.getEast() + "&n=" + b.getNorth() + "&z=" + map.getZoom())
      .then(function (g) { if (seq === vecSeq) { vecLayer.clearLayers(); vecLayer.addData(g); vecLayer.bringToBack(); } });
  }, 200);
}
map.on("moveend", loadVec);
map.on("baselayerchange", loadVec);
function fitTo(pts) {
  map.invalidateSize();
  if (pts.length) map.fitBounds(pts, { padding: [40, 40], maxZoom: 9 });
  loadVec();
}
var docLayer = L_.layerGroup().addTo(map);
var checkLayer = L_.layerGroup().addTo(map);
var baseLayer = L_.layerGroup().addTo(map);
var tool = "move";
function setTool(name) {
  tool = name;
  document.querySelectorAll(".tool").forEach(function (b) { b.classList.toggle("on", b.dataset.tool === tool); });
  $("hint").textContent = t("h_" + tool);
}
document.querySelectorAll(".tool").forEach(function (b) {
  b.addEventListener("click", function () {
    var name = b.dataset.tool;
    if (name === "track") doc.track = [];
    if ((name === "outbound" || name === "inbound") && tool !== name) doc[name] = [];
    setTool(tool === name && name !== "move" ? "move" : name);
    drawDoc(); clearCheck();
  });
});
function rnd(v) { return Math.round(v * 10000) / 10000; }
map.on("click", function (e) {
  var p = [rnd(e.latlng.lat), rnd(((e.latlng.lng + 540) % 360) - 180)];
  var n;
  switch (tool) {
    case "track": doc.track.push(p); if (doc.track.length >= 2) setTool("move"); break;
    case "outbound": case "inbound": doc[tool].push(p); break;
    case "target": n = doc.targets.length + 1; doc.targets.push({ name: "Target " + n, pos: p, int: "IMINT", eei: "" }); selItem = "targets:" + (n - 1); break;
    case "threat": n = doc.threats.length + 1; doc.threats.push({ name: "SAM site " + n, pos: p, range_nm: 40 }); selItem = "threats:" + (n - 1); break;
    case "fighter": n = doc.fighters.length + 1; doc.fighters.push({ type: "Su-27", unit: "", base: "Air base " + n, pos: p, qra: 15, kt: 480 }); selItem = "fighters:" + (n - 1); break;
    case "notam": n = doc.notams.length + 1; doc.notams.push({ kind: "DANGER", fir: "", center: p, radius_nm: 15, lower: 0, upper: 999, text: "MISSILE FIRING. AREA DANGEROUS." }); selItem = "notams:" + (n - 1); break;
    default: return;
  }
  renderItems(); drawDoc(); clearCheck();
});
function dragMarker(pos, color, label, onMove) {
  var m = L_.circleMarker(pos, { radius: 6, color: color, weight: 2, fillOpacity: .9 });
  var mk = L_.marker(pos, { draggable: true, opacity: 0, keyboard: false });
  mk.on("drag", function (e) { m.setLatLng(e.latlng); });
  mk.on("dragend", function (e) { var ll = e.target.getLatLng(); onMove([rnd(ll.lat), rnd(ll.lng)]); drawDoc(); clearCheck(); });
  if (label) m.bindTooltip(label, { permanent: true, direction: "right", className: "lbl", offset: [6, 0] });
  docLayer.addLayer(m); docLayer.addLayer(mk);
}
function drawDoc() {
  docLayer.clearLayers();
  ["outbound", "inbound"].forEach(function (k) {
    if (doc[k].length) docLayer.addLayer(L_.polyline(doc[k], { color: "#9aa0a6", weight: 2, dashArray: "4 4" }));
    doc[k].forEach(function (p, i) { dragMarker(p, "#9aa0a6", (k === "outbound" ? "OUT" : "IN") + (i + 1), function (q) { doc[k][i] = q; }); });
  });
  if (doc.track.length === 2) docLayer.addLayer(L_.polyline(doc.track, { color: "#6fb1ff", weight: 4 }));
  doc.track.forEach(function (p, i) { dragMarker(p, "#6fb1ff", i ? "B" : "A", function (q) { doc.track[i] = q; }); });
  doc.threats.forEach(function (x, i) {
    docLayer.addLayer(L_.circle(x.pos, { radius: (x.range_nm || 1) * 1852, color: "#f1a93a", weight: 1, dashArray: "5 5", fill: false }));
    dragMarker(x.pos, "#f1a93a", x.name, function (q) { x.pos = q; });
  });
  doc.notams.forEach(function (x, i) {
    if (!x.center) return;
    docLayer.addLayer(L_.circle(x.center, { radius: (x.radius_nm || 1) * 1852, color: x.kind === "GNSS" ? "#b8a05a" : "#ff8c1a", weight: 2, fill: false }));
    dragMarker(x.center, "#ff8c1a", x.kind, function (q) { x.center = q; });
  });
  doc.fighters.forEach(function (x) { dragMarker(x.pos, "#ff4d6d", "✈ " + x.base, function (q) { x.pos = q; }); });
  doc.targets.forEach(function (x, i) { dragMarker(x.pos, x.int === "SIGINT" ? "#5fd3e0" : "#ffffff", (i + 1) + " " + x.name, function (q) { x.pos = q; }); });
}
function baseMarker(pos, icao) {
  baseLayer.clearLayers();
  baseLayer.addLayer(L_.circleMarker(pos, { radius: 7, color: "#7ccf6a", weight: 3 }).bindTooltip(icao, { permanent: true, className: "lbl", direction: "right" }));
}
function clearCheck() { checkLayer.clearLayers(); }

// ── editor: actions ──────────────────────────────────────────────────────────────────────────────
$("check").addEventListener("click", function () {
  formToDoc(); status(t("checking"));
  api("/api/scenario/check", { doc: doc }).then(function (r) {
    clearCheck();
    if (!r.ok) { status(r.error + (r.warnings.length ? "\n" + r.warnings.join("\n") : ""), "err"); return; }
    var g = r.geometry;
    g.line12.forEach(function (l) { checkLayer.addLayer(L_.polyline(l, { color: "#e5322d", weight: 1.5, dashArray: "3 4" })); });
    checkLayer.addLayer(L_.polygon([g.A, g.B, g.B2, g.A2], { color: "#6fb1ff", weight: 2, fillOpacity: .08 }));
    checkLayer.addLayer(L_.polygon([g.AA, g.BA, g.BA2, g.AA2], { color: "#c9a8ff", weight: 2, fillOpacity: .05 }));
    checkLayer.addLayer(L_.polyline(g.out, { color: "#9aa0a6", weight: 1 }));
    checkLayer.addLayer(L_.polyline(g.in, { color: "#9aa0a6", weight: 1 }));
    var s = r.summary;
    status(t("check_ok", { legs: s.legs, w: s.window_min, m: s.min_margin_nm }) + (r.warnings.length ? "\n" + r.warnings.join("\n") : ""), "ok");
  }).catch(function (e) { status(t("err", { e: e.message }), "err"); });
});
$("exportDoc").addEventListener("click", function () {
  formToDoc(); status(t("building")); var b = this; b.disabled = true;
  api("/api/scenario/export", { doc: doc }).then(function (r) {
    status(t("built", { f: r.mission.title, n: r.pack_size }) + (r.hub_found ? "" : "\n" + t("hub_missing")), "ok");
    api("/api/scenario/save", { doc: doc });
  }).catch(function (e) { status(t("err", { e: e.message }), "err"); }).then(function () { b.disabled = false; });
});
$("saveDoc").addEventListener("click", function () {
  formToDoc();
  if (!doc.name) { status(t("err", { e: t("f_name") }), "err"); $("f_name").focus(); return; }
  api("/api/scenario/save", { doc: doc }).then(function (r) { status(t("saved", { f: r.file }), "ok"); })
    .catch(function (e) { status(t("err", { e: e.message }), "err"); });
});
$("newDoc").addEventListener("click", function () {
  if (!confirm(t("confirm_new"))) return;
  doc = blankDoc(); selItem = null; baseLayer.clearLayers(); docToForm(); status("");
});
$("fromPreset").addEventListener("change", function () {
  var k = this.value; this.value = "";
  if (!k) return;
  api("/api/preset?key=" + k).then(function (d) {
    doc = d; selItem = null; docToForm();
    fitTo(doc.track.concat(doc.targets.map(function (x) { return x.pos; })));
  });
});

// ── my missions ──────────────────────────────────────────────────────────────────────────────────
function loadMine() {
  api("/api/scenarios").then(function (list) {
    var box = $("scenList"); box.innerHTML = "";
    if (!list.length) box.appendChild(el("div", { "class": "small", text: t("none") }));
    list.forEach(function (s) {
      box.appendChild(el("div", { "class": "row" }, [el("span", { text: s.name + (s.hours ? " · " + s.hours + " h" : "") }),
        el("button", { text: t("open"), onclick: function () {
          api("/api/scenario?file=" + encodeURIComponent(s.file)).then(function (d) {
            doc = Object.assign(blankDoc(), d); selItem = null; docToForm();
            document.querySelector('[data-tab="editor"]').click();
            setTimeout(function () { fitTo(doc.track.concat(doc.targets.map(function (x) { return x.pos; }))); }, 80);
          });
        } }),
        el("button", { text: t("remove"), onclick: function () {
          if (confirm(t("confirm_del", { f: s.name }))) api("/api/scenario/delete", { file: s.file }).then(loadMine);
        } })]));
    });
  });
  api("/api/custom").then(function (list) {
    var box = $("customList"); box.innerHTML = "";
    if (!list.length) box.appendChild(el("div", { "class": "small", text: t("none") }));
    list.forEach(function (m) {
      box.appendChild(el("div", { "class": "row" }, [el("span", { text: m.title }),
        el("button", { text: t("pdf"), onclick: function () { api("/api/open", { kind: "pdf", path: m.pdf }); } }),
        el("button", { text: t("remove"), onclick: function () {
          if (confirm(t("confirm_del", { f: m.title }))) api("/api/custom/delete", { file: m.file }).then(loadMine);
        } })]));
    });
  });
}
$("customFolder").addEventListener("click", function () { api("/api/open", { kind: "folder", pack: "custom" }); });

// ── settings ─────────────────────────────────────────────────────────────────────────────────────
function showHub() {
  $("hubState").textContent = info.hub_found ? t("hub_found", { f: info.hub_dir }) : t("hub_notfound", { f: info.hub_dir });
  $("hubState").style.color = info.hub_found ? "var(--ok)" : "var(--amber)";
}
$("saveSettings").addEventListener("click", function () {
  api("/api/settings", { hub_work_dir: $("s_hub").value, author: $("s_author").value }).then(function () {
    return api("/api/info");
  }).then(function (j) { info = j; showHub(); });
});

// ── updates ──────────────────────────────────────────────────────────────────────────────────────
var upTimer = null;
function showBanner(u) {
  var b = $("updBanner");
  var on = u.status === "available" && u.available;
  b.hidden = !on;
  if (on) $("updText").textContent = t("u_banner", { v: u.available.label });
}
$("updGo").addEventListener("click", function () {
  $("updGo").disabled = true;
  document.querySelector('[data-tab="settings"]').click();
  api("/api/update/install", {}).then(function () { api("/api/update").then(showUpdate); });
});
function showUpdate(u) {
  showBanner(u);
  var m = $("u_msg"), inst = $("u_install");
  inst.style.display = u.status === "available" ? "" : "none";
  m.style.color = u.status === "error" ? "#ff8080" : (u.status === "uptodate" ? "var(--ok)" : "var(--amber)");
  var txt = { idle: "", checking: t("u_checking"), uptodate: t("u_uptodate", { v: u.msg }),
    available: t("u_available", { v: u.available ? u.available.label : "" }) + (u.available && u.available.notes ? "\n" + u.available.notes : ""),
    downloading: t("u_downloading", { p: u.progress || 0 }), installing: t("u_installing"), restarting: t("u_restarting"),
    error: t("u_err_" + u.msg) }[u.status];
  m.textContent = txt || "";
  m.style.whiteSpace = "pre-wrap";
  clearTimeout(upTimer);
  if (["checking", "downloading", "installing"].indexOf(u.status) >= 0)
    upTimer = setTimeout(function () { api("/api/update").then(showUpdate); }, 700);
}
$("u_chan").addEventListener("change", function () { api("/api/settings", { update_channel: this.value }); $("u_install").style.display = "none"; $("u_msg").textContent = ""; });
$("u_start").addEventListener("change", function () { api("/api/settings", { update_check_on_start: this.checked }); });
$("u_check").addEventListener("click", function () { showUpdate({ status: "checking" }); api("/api/update/check", {}).then(showUpdate).catch(function (e) { showUpdate({ status: "error", msg: "bad" }); }); });
$("u_install").addEventListener("click", function () { this.style.display = "none"; api("/api/update/install", {}).then(function () { api("/api/update").then(showUpdate); }); });

// ── start ────────────────────────────────────────────────────────────────────────────────────────
api("/api/info").then(function (j) {
  info = j; lang = j.settings.lang || "en";
  $("lang").value = lang; $("ver").textContent = "v" + j.version;
  $("s_hub").value = j.settings.hub_work_dir; $("s_author").value = j.settings.author;
  $("u_ver").textContent = j.version; $("u_chan").value = j.settings.update_channel; $("u_start").checked = !!j.settings.update_check_on_start;
  applyTexts(); showHub(); docToForm();
  // automatic check started by STRATA at launch: follow it until it ends
  (function follow(n) {
    api("/api/update").then(function (u) {
      if (u.status !== "idle") showUpdate(u);
      if ((u.status === "checking" || (u.status === "idle" && j.settings.update_check_on_start)) && n < 40) setTimeout(function () { follow(n + 1); }, 750);
    });
  })(0);
});
loadPresets();

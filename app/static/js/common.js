/* Shared helpers. Data is only ever inserted with textContent / createElement, never as HTML. */
"use strict";

const L = (window.Lakshya = {});

L.el = function (tag, attrs, children) {
  const node = document.createElement(tag);
  if (attrs) {
    for (const [k, v] of Object.entries(attrs)) {
      if (v === undefined || v === null || v === false) continue;
      if (k === "text") node.textContent = v;
      else if (k === "class") node.className = v;
      else node.setAttribute(k, v === true ? "" : String(v));
    }
  }
  for (const c of [].concat(children || [])) {
    if (c === null || c === undefined) continue;
    node.appendChild(typeof c === "string" ? document.createTextNode(c) : c);
  }
  return node;
};

L.clear = function (node) { while (node.firstChild) node.removeChild(node.firstChild); };

/* Only http(s) links from data are turned into anchors. */
L.safeUrl = function (u) {
  try { const x = new URL(u, location.href); return (x.protocol === "https:" || x.protocol === "http:") ? x.href : null; }
  catch (e) { return null; }
};
L.link = function (href, text) {
  const u = L.safeUrl(href);
  return u ? L.el("a", { href: u, rel: "noopener noreferrer nofollow", target: "_blank", text: text }) : L.el("span", { text: text });
};

const inr = new Intl.NumberFormat("en-IN", { style: "currency", currency: "INR", maximumFractionDigits: 0 });
L.inr = (v) => inr.format(Math.round(v));
/* ₹ in lakh / crore words */
L.inrWords = function (v) {
  const a = Math.abs(v);
  if (a >= 1e7) return "₹" + (v / 1e7).toLocaleString("en-IN", { maximumFractionDigits: 2 }) + " crore";
  if (a >= 1e5) return "₹" + (v / 1e5).toLocaleString("en-IN", { maximumFractionDigits: 1 }) + " lakh";
  return L.inr(v);
};
L.pct = (v, d) => (v * 100).toFixed(d === undefined ? 0 : d) + "%";

L.getJSON = async function (url) {
  const r = await fetch(url, { headers: { Accept: "application/json" } });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) { const e = new Error(body.detail || ("HTTP " + r.status)); e.status = r.status; e.body = body; throw e; }
  return body;
};
L.postJSON = async function (url, data) {
  const r = await fetch(url, { method: "POST", headers: { "Content-Type": "application/json", Accept: "application/json" }, body: JSON.stringify(data) });
  const body = await r.json().catch(() => ({}));
  if (!r.ok) {
    let msg = body.detail;
    if (Array.isArray(msg)) msg = msg.map((d) => (d.loc ? d.loc[d.loc.length - 1] + ": " : "") + d.msg).join("; ");
    const e = new Error(msg || ("HTTP " + r.status)); e.status = r.status; throw e;
  }
  return body;
};

L.show = function (node, text) { node.textContent = text; node.hidden = false; };

L.fmtTime = function (iso) {
  if (!iso) return "never";
  const d = new Date(iso);
  return isNaN(d) ? iso : d.toLocaleString("en-IN", { dateStyle: "medium", timeStyle: "short", timeZone: "Asia/Kolkata" }) + " IST";
};

L.num = (v, d) => Number(v).toLocaleString("en-IN", { minimumFractionDigits: d === undefined ? 2 : d, maximumFractionDigits: d === undefined ? 2 : d });
/* Signed change with an arrow, so colour is never the only cue. */
L.changeText = (chg, pct) => (chg >= 0 ? "▲ +" : "▼ −") + L.num(Math.abs(chg)) + " (" + (pct >= 0 ? "+" : "−") + Math.abs(pct).toFixed(2) + "%)";
L.changeClass = (chg) => (chg >= 0 ? "chg up" : "chg down");

/* Index data is shared by the top ticker and the overview page: fetch it once per page. */
let indicesPromise = null;
L.indices = () => (indicesPromise = indicesPromise || L.getJSON("/api/indices"));

/* Dark theme for Chart.js charts. */
if (window.Chart) {
  Chart.defaults.color = "#8f93ad";
  Chart.defaults.borderColor = "rgba(255,255,255,0.07)";
  Chart.defaults.font.family = getComputedStyle(document.documentElement).getPropertyValue("--font") || "system-ui";
}

document.addEventListener("DOMContentLoaded", async function () {
  const toggle = document.querySelector(".menu-toggle");
  if (toggle) {
    toggle.addEventListener("click", () => {
      const open = document.getElementById("sidebar").classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }
  const ticker = document.getElementById("ticker");
  const meta = document.getElementById("last-updated");
  try {
    const d = await L.indices();
    for (const ix of d.indices) {
      const s = ix.summary;
      ticker.appendChild(L.el("li", null, [
        L.el("span", { class: "t-name", text: ix.name }),
        L.el("span", { class: "t-val", text: L.num(s.close) }),
        s.change !== undefined ? L.el("span", { class: L.changeClass(s.change), text: L.changeText(s.change, s.change_pct) }) : null,
      ]));
    }
    if (meta) meta.textContent = "End of day " + d.indices[0].summary.date + (d.stale ? " · latest refresh failed" : "");
  } catch (e) {
    if (meta) meta.textContent = "Index data not available yet";
  }
});

/* Charts get taller on narrow screens so the legend doesn't crush the plot. */
L.aspect = () => (window.innerWidth < 600 ? 0.8 : 1.8);

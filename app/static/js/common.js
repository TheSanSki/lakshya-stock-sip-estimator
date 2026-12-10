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

document.addEventListener("DOMContentLoaded", async function () {
  const slot = document.getElementById("last-updated");
  if (!slot) return;
  try {
    const s = await L.getJSON("/api/status");
    const p = (s.sources || {}).prices;
    if (p && p.last_success) slot.textContent = "Prices last updated: " + L.fmtTime(p.last_success) + ".";
  } catch (e) { /* status is optional */ }
});

/* Charts get taller on narrow screens so the legend doesn't crush the plot. */
L.aspect = () => (window.innerWidth < 600 ? 0.8 : 1.8);

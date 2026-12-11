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

/* Index feed shared by the top ticker and the market overview page. It fires DOM events instead of being fetched by
   each user, and keeps itself up to date without a page reload:
   - "lakshya:eod" with /api/indices (end-of-day bars), re-checked every 5 minutes;
   - "lakshya:live" with /api/indices/live (local mode only), polled every 30 s while the market is open.
   Polling pauses while the tab is hidden and resumes at once when it is shown again. */
L.feed = { eod: null, live: null };
const emit = (name, detail) => document.dispatchEvent(new CustomEvent(name, { detail: detail }));
function loop(step) {
  let timer = null, busy = false;
  async function run() {
    clearTimeout(timer);
    if (document.hidden || busy) return;
    busy = true;
    let wait = null;
    try { wait = await step(); } finally { busy = false; }
    if (wait) timer = setTimeout(run, wait * 1000);
  }
  document.addEventListener("visibilitychange", () => { if (!document.hidden) run(); });
  run();
}
let liveStarted = false;
function startLive() {
  if (liveStarted) return;
  liveStarted = true;
  loop(async () => {
    try {
      const d = await L.getJSON("/api/indices/live");
      L.feed.live = d;
      emit("lakshya:live", d);
      return d.poll_seconds || 60;
    } catch (e) {
      emit("lakshya:live-error", e);
      return e.status === 404 ? null : 60; // 404: public mode, no live data
    }
  });
}
function startFeed() {
  loop(async () => {
    try {
      const d = await L.getJSON("/api/indices");
      const changed = !L.feed.eod || d.last_updated !== L.feed.eod.last_updated;
      L.feed.eod = d;
      if (changed) emit("lakshya:eod", d);
      if (d.live) startLive();
    } catch (e) {
      if (!L.feed.eod) { emit("lakshya:eod-error", e); startLive(); }
    }
    return 300;
  });
}

function renderTicker() {
  const ticker = document.getElementById("ticker");
  const meta = document.getElementById("last-updated");
  if (!ticker) return;
  const live = L.feed.live, eod = L.feed.eod;
  const rows = [];
  if (live) {
    for (const ix of live.indices) rows.push({ name: ix.name, value: ix.quote.last, change: ix.quote.change, pct: ix.quote.change_pct });
  } else if (eod) {
    for (const ix of eod.indices) rows.push({ name: ix.name, value: ix.summary.close, change: ix.summary.change, pct: ix.summary.change_pct });
  }
  L.clear(ticker);
  for (const r of rows) {
    ticker.appendChild(L.el("li", null, [
      L.el("span", { class: "t-name", text: r.name }),
      L.el("span", { class: "t-val", text: L.num(r.value) }),
      r.change !== undefined ? L.el("span", { class: L.changeClass(r.change), text: L.changeText(r.change, r.pct) }) : null,
    ]));
  }
  if (!meta) return;
  if (live) {
    const q = live.indices[0].quote;
    meta.textContent = live.market_open ? "Live (may be delayed) · last bar " + q.time + " IST" : "Market closed · session " + q.session;
    meta.className = "topbar-meta" + (live.market_open ? " is-live" : "");
  } else if (eod) {
    meta.textContent = "End of day " + eod.indices[0].summary.date + (eod.stale ? " · latest refresh failed" : "");
  } else {
    meta.textContent = "Index data not available yet";
  }
}
document.addEventListener("lakshya:eod", renderTicker);
document.addEventListener("lakshya:live", renderTicker);
document.addEventListener("lakshya:eod-error", renderTicker);

document.addEventListener("DOMContentLoaded", function () {
  const toggle = document.querySelector(".menu-toggle");
  if (toggle) {
    toggle.addEventListener("click", () => {
      const open = document.getElementById("sidebar").classList.toggle("open");
      toggle.setAttribute("aria-expanded", String(open));
    });
  }
  startFeed();
});

/* Charts get taller on narrow screens so the legend doesn't crush the plot. */
L.aspect = () => (window.innerWidth < 600 ? 0.8 : 1.8);

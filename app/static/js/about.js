"use strict";
(function () {
  const L = window.Lakshya;
  document.addEventListener("DOMContentLoaded", async () => {
    const box = document.getElementById("data-dates");
    L.clear(box);
    const items = [];
    try {
      const s = await L.getJSON("/api/status");
      const names = { prices: "Stock prices (Yahoo Finance via yfinance)", funds: "Fund NAVs (AMFI via mfapi.in)", announcements: "NSE announcements (RSS)", news: "Headlines (publisher RSS)", lab: "Insights lab", digest: "Digest" };
      for (const [k, label] of Object.entries(names)) {
        const v = (s.sources || {})[k];
        if (!v) continue;
        items.push(L.el("li", null, [L.el("strong", { text: label + ": " }), "last updated " + L.fmtTime(v.last_success) + (v.ok ? "" : " (latest attempt failed; data may be stale)")]));
      }
    } catch (e) { /* ignore */ }
    try {
      const c = await L.getJSON("/api/calibration");
      items.unshift(L.el("li", null, [L.el("strong", { text: "Planner history: " }),
        "monthly data, see the calibration page for its range (" + c.n_windows + " real 10-year SIP windows from " + c.first_start + ")."]));
    } catch (e) {
      items.unshift(L.el("li", null, [L.el("strong", { text: "Planner history: " }), "not built yet."]));
    }
    try {
      const d = await L.getJSON("/api/plan/meta");
      items.unshift(L.el("li", null, [L.el("strong", { text: "Planner data: " }), d.first_month + " to " + d.last_month + " (" + d.rows + " months), built " + d.build_date +
        ". Equity data source: " + d.funds.equity.name + "; debt data source: " + d.funds.debt.name + "; inflation: " + d.cpi_series.join(" + ") + "."]));
    } catch (e) { /* ignore */ }
    box.appendChild(items.length ? L.el("ul", null, items) : L.el("p", { class: "empty", text: "No data has been collected yet." }));
  });
})();

"use strict";
(function () {
  const L = window.Lakshya;
  const $ = (id) => document.getElementById(id);

  function stat(label, value, cls) {
    return L.el("div", null, [L.el("dt", { text: label }), L.el("dd", { class: cls, text: value })]);
  }

  function longDate(iso) {
    return new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  }

  function renderSummary(ix) {
    const s = ix.summary;
    $("idx-name").textContent = ix.name;
    $("idx-last").textContent = L.num(s.close);
    const chg = $("idx-change");
    chg.className = s.change !== undefined ? L.changeClass(s.change) : "chg";
    chg.textContent = s.change !== undefined ? L.changeText(s.change, s.change_pct) : "";
    const dl = $("idx-stats"); L.clear(dl);
    [
      ["Close on", longDate(s.date)],
      ["Open", L.num(s.open)],
      ["Day high / low", L.num(s.high) + " / " + L.num(s.low)],
      ["Previous close", s.prev_close != null ? L.num(s.prev_close) : "—"],
      ["52-week high", L.num(s.high_52w)],
      ["52-week low", L.num(s.low_52w)],
    ].forEach(([k, v]) => dl.appendChild(stat(k, v)));
  }

  function renderTable(ix) {
    const t = $("idx-table"); L.clear(t);
    t.appendChild(L.el("thead", null, L.el("tr", null, ["Date", "Open", "High", "Low", "Close", "Change"].map((h) => L.el("th", { scope: "col", text: h })))));
    const tb = L.el("tbody");
    const bars = ix.bars.slice(-16);
    for (let i = bars.length - 1; i >= 1; i--) {
      const b = bars[i], p = bars[i - 1];
      const ch = b.close - p.close;
      tb.appendChild(L.el("tr", null, [
        L.el("th", { scope: "row", text: b.date }),
        L.el("td", { text: L.num(b.open) }), L.el("td", { text: L.num(b.high) }), L.el("td", { text: L.num(b.low) }), L.el("td", { text: L.num(b.close) }),
        L.el("td", { class: L.changeClass(ch), text: L.changeText(ch, (b.close / p.close - 1) * 100) }),
      ]));
    }
    t.appendChild(tb);
  }

  function ohlcLine(bar, prev) {
    const box = $("ohlc"); L.clear(box);
    const parts = [["", bar.date], ["O", L.num(bar.open)], ["H", L.num(bar.high)], ["L", L.num(bar.low)], ["C", L.num(bar.close)]];
    parts.forEach(([k, v]) => { if (k) box.appendChild(L.el("b", { text: k })); box.appendChild(document.createTextNode(v + "   ")); });
    if (prev) {
      const ch = bar.close - prev.close;
      box.appendChild(L.el("span", { class: L.changeClass(ch), text: L.changeText(ch, (bar.close / prev.close - 1) * 100) }));
    }
  }

  document.addEventListener("DOMContentLoaded", async () => {
    let data;
    try { data = await L.indices(); }
    catch (e) { L.show($("idx-missing"), e.message); return; }

    const chart = new L.CandleChart($("idx-chart"), { onFocus: ohlcLine, volume: false }); // indices have no traded volume
    const tabs = $("idx-tabs");
    let current = 0;

    function select(i) {
      current = i;
      const ix = data.indices[i];
      tabs.querySelectorAll("button").forEach((b, j) => b.setAttribute("aria-selected", String(j === i)));
      renderSummary(ix);
      renderTable(ix);
      chart.setData(ix.bars);
      $("idx-chart").setAttribute("aria-label", "Daily candlestick chart of " + ix.name + ", " + ix.bars[0].date + " to " + ix.summary.date +
        ". Last close " + L.num(ix.summary.close) + ".");
    }

    data.indices.forEach((ix, i) => {
      const b = L.el("button", { type: "button", role: "tab", "aria-selected": "false", text: ix.name });
      b.addEventListener("click", () => select(i));
      tabs.appendChild(b);
    });

    document.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("[data-kind]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      chart.setKind(b.dataset.kind);
    }));
    document.querySelectorAll("[data-range]").forEach((b) => b.addEventListener("click", () => {
      document.querySelectorAll("[data-range]").forEach((x) => x.setAttribute("aria-pressed", String(x === b)));
      chart.setRange(Number(b.dataset.range));
    }));

    $("idx-updated").textContent = "Last refreshed " + L.fmtTime(data.last_updated) + "." + (data.stale ? " The latest refresh failed; data may be out of date." : "");
    select(current);
  });
})();

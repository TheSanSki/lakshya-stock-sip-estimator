"use strict";
/* Market overview. Data arrives from the shared feed in common.js ("lakshya:eod" end-of-day bars, and in local mode
   "lakshya:live" intraday bars every 30 s while the market is open), so the page updates itself without a reload. */
(function () {
  const L = window.Lakshya;
  const $ = (id) => document.getElementById(id);
  const SESSION_START = 9 * 60 + 15, SESSION_MINUTES = 375; // 09:15-15:30 IST

  const state = { eod: null, live: null, symbol: null, range: "132", interval: 5, userPickedRange: false, chart: null };

  const pad = (n) => String(n).padStart(2, "0");

  /* 1-minute bars -> k-minute candles aligned to 09:15. */
  function aggregate(bars, k) {
    if (k <= 1) return bars;
    const out = [];
    for (const b of bars) {
      const m = Number(b.t.slice(11, 13)) * 60 + Number(b.t.slice(14, 16)) - SESSION_START;
      if (m < 0) continue;
      const start = SESSION_START + Math.floor(m / k) * k;
      const key = b.t.slice(0, 11) + pad(Math.floor(start / 60)) + ":" + pad(start % 60);
      const last = out[out.length - 1];
      if (last && last.t === key) {
        last.high = Math.max(last.high, b.high); last.low = Math.min(last.low, b.low); last.close = b.close;
      } else out.push({ t: key, open: b.open, high: b.high, low: b.low, close: b.close });
    }
    return out;
  }

  function longDate(iso) {
    return new Date(iso + "T00:00:00").toLocaleDateString("en-IN", { day: "numeric", month: "short", year: "numeric" });
  }

  function names() {
    const list = (state.eod && state.eod.indices) || (state.live && state.live.indices) || [];
    return list.map((ix) => ({ symbol: ix.symbol, name: ix.name }));
  }
  const eodOf = (sym) => state.eod && state.eod.indices.find((ix) => ix.symbol === sym);
  const liveOf = (sym) => state.live && state.live.indices.find((ix) => ix.symbol === sym);

  /* Daily bars with today's session folded in from the live quote, so daily charts move during the day too. */
  function dailyBars(sym) {
    const e = eodOf(sym), l = liveOf(sym);
    const bars = e ? e.bars.slice() : [];
    if (l) {
      const q = l.quote;
      const today = { date: q.session, open: q.open, high: q.high, low: q.low, close: q.last };
      if (bars.length && bars[bars.length - 1].date === q.session) bars[bars.length - 1] = today;
      else if (!bars.length || bars[bars.length - 1].date < q.session) bars.push(today);
    }
    return bars;
  }

  function stat(label, value) {
    return L.el("div", null, [L.el("dt", { text: label }), L.el("dd", { text: value })]);
  }

  function renderSummary() {
    const sym = state.symbol, e = eodOf(sym), l = liveOf(sym);
    $("idx-name").textContent = (l || e).name;
    const year = dailyBars(sym).slice(-252);
    let last, change, pct, rows;
    if (l) {
      const q = l.quote;
      last = q.last; change = q.change; pct = q.change_pct;
      rows = [
        [state.live.market_open ? "As of" : "Session", longDate(q.session) + ", " + q.time + " IST"],
        ["Open", L.num(q.open)],
        ["Day high / low", L.num(q.high) + " / " + L.num(q.low)],
        ["Previous close", q.prev_close != null ? L.num(q.prev_close) : "—"],
      ];
    } else {
      const s = e.summary;
      last = s.close; change = s.change; pct = s.change_pct;
      rows = [
        ["Close on", longDate(s.date)],
        ["Open", L.num(s.open)],
        ["Day high / low", L.num(s.high) + " / " + L.num(s.low)],
        ["Previous close", s.prev_close != null ? L.num(s.prev_close) : "—"],
      ];
    }
    if (year.length) {
      rows.push(["52-week high", L.num(Math.max(...year.map((b) => b.high)))], ["52-week low", L.num(Math.min(...year.map((b) => b.low)))]);
    }
    $("idx-last").textContent = L.num(last);
    const chg = $("idx-change");
    chg.className = change !== undefined ? L.changeClass(change) : "chg";
    chg.textContent = change !== undefined ? L.changeText(change, pct) : "";
    const dl = $("idx-stats"); L.clear(dl);
    rows.forEach(([k, v]) => dl.appendChild(stat(k, v)));
  }

  function renderTable() {
    const t = $("idx-table"); L.clear(t);
    t.appendChild(L.el("thead", null, L.el("tr", null, ["Date", "Open", "High", "Low", "Close", "Change"].map((h) => L.el("th", { scope: "col", text: h })))));
    const tb = L.el("tbody");
    const bars = dailyBars(state.symbol).slice(-16);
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
    const when = bar.t ? bar.t.slice(11) + " IST" : bar.date;
    const parts = [["", when], ["O", L.num(bar.open)], ["H", L.num(bar.high)], ["L", L.num(bar.low)], ["C", L.num(bar.close)]];
    parts.forEach(([k, v]) => { if (k) box.appendChild(L.el("b", { text: k })); box.appendChild(document.createTextNode(v + "   ")); });
    if (prev) {
      const ch = bar.close - prev.close;
      box.appendChild(L.el("span", { class: L.changeClass(ch), text: L.changeText(ch, (bar.close / prev.close - 1) * 100) }));
    }
  }

  function renderLiveStatus() {
    const box = $("live-status"); L.clear(box);
    const l = liveOf(state.symbol);
    if (!l) { box.hidden = true; return; }
    box.hidden = false;
    const open = state.live.market_open;
    box.className = "live-status" + (open ? " is-live" : "");
    box.appendChild(L.el("span", { class: "dot", "aria-hidden": "true" }));
    box.appendChild(L.el("strong", { text: open ? "Live" : "Market closed" }));
    box.appendChild(document.createTextNode(
      open ? " · last bar " + l.quote.time + " IST · checked every 30 s · may be delayed by a few minutes"
           : " · showing the session of " + longDate(l.quote.session) + " (exchange holidays are not detected)"));
  }

  function setHint(text) { $("idx-hint").firstChild.textContent = text; }

  function renderChart(keep) {
    const sym = state.symbol, l = liveOf(sym);
    const intraday = state.range === "day" && l;
    $("intervals").hidden = !intraday;
    const name = (l || eodOf(sym)).name;
    if (intraday) {
      const bars = aggregate(l.bars, state.interval);
      state.chart.setData(bars, { intraday: true, slots: Math.ceil(SESSION_MINUTES / state.interval), keep: keep });
      $("idx-chart").setAttribute("aria-label", state.interval + "-minute chart of " + name + " for " + l.quote.session +
        ", 09:15 to " + l.quote.time + " IST. Last " + L.num(l.quote.last) + ".");
      setHint(state.interval + "-minute candles from Yahoo Finance, which may be delayed by a few minutes. The chart updates " +
        "itself; no refresh needed. Use the arrow keys on the chart to step through bars. ");
    } else {
      const bars = dailyBars(sym);
      state.chart.setRange(Number(state.range === "day" ? 132 : state.range));
      state.chart.setData(bars, { keep: keep });
      $("idx-chart").setAttribute("aria-label", "Daily chart of " + name + ", " + bars[0].date + " to " + bars[bars.length - 1].date +
        ". Last " + L.num(bars[bars.length - 1].close) + ".");
      setHint((l ? "Daily bars; today's bar updates live. " : "Daily (end-of-day) bars, refreshed after the market closes on weekdays. ") +
        "Use the arrow keys on the chart to step through bars. ");
    }
  }

  function renderTabs() {
    const tabs = $("idx-tabs");
    const list = names();
    if (tabs.childElementCount !== list.length) {
      L.clear(tabs);
      list.forEach((ix) => {
        const b = L.el("button", { type: "button", role: "tab", "data-symbol": ix.symbol, text: ix.name });
        b.addEventListener("click", () => { state.symbol = ix.symbol; renderAll(false); });
        tabs.appendChild(b);
      });
    }
    tabs.querySelectorAll("button").forEach((b) => b.setAttribute("aria-selected", String(b.dataset.symbol === state.symbol)));
  }

  function setPressed(attr, value) {
    document.querySelectorAll("[" + attr + "]").forEach((x) => x.setAttribute("aria-pressed", String(x.getAttribute(attr) === String(value))));
  }

  function renderAll(keep) {
    if (!state.chart || (!state.eod && !state.live)) return;
    if (!state.symbol || !names().some((n) => n.symbol === state.symbol)) state.symbol = names()[0].symbol;
    document.querySelector('[data-range="day"]').hidden = !state.live;
    if (state.live && !state.userPickedRange) state.range = "day";
    if (!state.live && state.range === "day") state.range = "132";
    setPressed("data-range", state.range);
    renderTabs();
    renderSummary();
    renderLiveStatus();
    renderChart(keep);
    if (state.eod) renderTable();
    $("idx-missing").hidden = true;
  }

  document.addEventListener("lakshya:eod", (e) => {
    state.eod = e.detail;
    $("idx-updated").textContent = "End-of-day data last refreshed " + L.fmtTime(e.detail.last_updated) + "." +
      (e.detail.stale ? " The latest refresh failed; data may be out of date." : "");
    renderAll(true);
  });
  document.addEventListener("lakshya:eod-error", (e) => {
    if (!state.live) L.show($("idx-missing"), e.detail.message);
  });
  document.addEventListener("lakshya:live", (e) => { state.live = e.detail; renderAll(true); });
  document.addEventListener("lakshya:live-error", (e) => {
    if (e.detail.status === 404) return;
    const box = $("live-status");
    box.hidden = false; box.className = "live-status";
    box.textContent = "Live data unavailable right now (" + e.detail.message + "). Retrying in a minute.";
  });

  document.addEventListener("DOMContentLoaded", () => {
    state.chart = new L.CandleChart($("idx-chart"), { onFocus: ohlcLine, volume: false }); // indices have no traded volume
    const canvas = $("idx-chart"), ohlc = $("ohlc");
    // Announce the readout while someone steps through the chart with the keyboard, not on every live update.
    canvas.addEventListener("focus", () => ohlc.setAttribute("aria-live", "polite"));
    canvas.addEventListener("blur", () => ohlc.removeAttribute("aria-live"));

    document.querySelectorAll("[data-kind]").forEach((b) => b.addEventListener("click", () => {
      setPressed("data-kind", b.dataset.kind);
      state.chart.setKind(b.dataset.kind);
    }));
    document.querySelectorAll("[data-range]").forEach((b) => b.addEventListener("click", () => {
      state.range = b.dataset.range; state.userPickedRange = true; setPressed("data-range", state.range); renderChart(false);
    }));
    document.querySelectorAll("[data-interval]").forEach((b) => b.addEventListener("click", () => {
      state.interval = Number(b.dataset.interval); setPressed("data-interval", state.interval); renderChart(false);
    }));
    state.eod = L.feed.eod; state.live = L.feed.live;
    renderAll(false);
  });
})();

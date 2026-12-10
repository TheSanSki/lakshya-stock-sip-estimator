"use strict";
(function () {
  const L = window.Lakshya;
  const $ = (id) => document.getElementById(id);
  let chart = null;

  function readForm() {
    const num = (id) => Number($(id).value);
    return {
      goal_today: num("goal"), years: num("years"), sip_month1: num("sip"), step_up: num("stepup") / 100,
      current_corpus: num("corpus"), w_equity: num("equity") / 100, slab_rate: num("slab") / 100,
      cautious: $("cautious").checked, seed: num("seed"),
    };
  }

  function validate(form) {
    for (const input of form.querySelectorAll("input[type=number]")) {
      if (!input.checkValidity() || input.value === "") {
        const label = form.querySelector('label[for="' + input.id + '"]');
        return (label ? label.textContent : input.name) + ": please enter a value between " + input.min + " and " + (input.max || "any") + ".";
      }
    }
    return null;
  }

  function cssVar(name) { return getComputedStyle(document.documentElement).getPropertyValue(name).trim(); }

  function drawFan(res, goal) {
    const labels = res.years.map((y) => "Year " + y);
    const p = res.percentiles;
    const accent = cssVar("--accent") || "#1f5fa8";
    const ds = [
      { label: "10th percentile", data: p.p10, borderColor: "rgba(31,95,168,.35)", borderWidth: 1, pointRadius: 0, fill: false },
      { label: "Middle 80% of futures (10th–90th percentile)", data: p.p90, borderColor: "rgba(31,95,168,.35)", borderWidth: 1, pointRadius: 0, backgroundColor: "rgba(31,95,168,.13)", fill: 0 },
      { label: "25th percentile", data: p.p25, borderColor: "rgba(31,95,168,.5)", borderWidth: 1, pointRadius: 0, fill: false },
      { label: "Middle 50% of futures (25th–75th percentile)", data: p.p75, borderColor: "rgba(31,95,168,.5)", borderWidth: 1, pointRadius: 0, backgroundColor: "rgba(31,95,168,.25)", fill: 2 },
      { label: "Median future", data: p.p50, borderColor: accent, borderWidth: 3, pointRadius: 2, fill: false },
      { label: res.fixed_rate.label + " (dashed)", data: res.fixed_rate.values, borderColor: "#b4570b", borderDash: [8, 5], borderWidth: 2, pointRadius: 0, fill: false },
      { label: "Your goal (dotted)", data: res.years.map(() => goal), borderColor: "#333", borderDash: [2, 4], borderWidth: 2, pointRadius: 0, fill: false },
    ];
    if (chart) chart.destroy();
    chart = new Chart($("fan"), {
      type: "line",
      data: { labels, datasets: ds },
      options: {
        responsive: true, maintainAspectRatio: true, aspectRatio: 1.8, animation: false,
        interaction: { mode: "index", intersect: false },
        scales: { y: { title: { display: true, text: "Today's rupees" }, ticks: { callback: (v) => L.inrWords(v) } } },
        plugins: {
          legend: { position: "bottom", labels: { filter: (item) => !/^(10th|25th) percentile$/.test(item.text) } },
          tooltip: { callbacks: { label: (c) => c.dataset.label + ": " + L.inrWords(c.parsed.y) } },
        },
      },
    });
  }

  function fillTable(res) {
    const t = $("fan-table"); L.clear(t);
    const head = ["Year", "10th pct", "25th pct", "Median", "75th pct", "90th pct", "Fixed 12%"];
    t.appendChild(L.el("thead", null, L.el("tr", null, head.map((h) => L.el("th", { scope: "col", text: h })))));
    const tb = L.el("tbody");
    res.years.forEach((y, i) => {
      const p = res.percentiles;
      const row = [String(y), p.p10[i], p.p25[i], p.p50[i], p.p75[i], p.p90[i], res.fixed_rate.values[i]];
      tb.appendChild(L.el("tr", null, row.map((v, j) => L.el(j === 0 ? "th" : "td", j === 0 ? { scope: "row", text: v } : { text: L.inrWords(v) }))));
    });
    t.appendChild(tb);
  }

  async function run(ev) {
    if (ev) ev.preventDefault();
    const form = $("plan-form");
    const err = $("form-error");
    err.hidden = true;
    const msg = validate(form);
    if (msg) { L.show(err, msg); return; }
    const body = readForm();
    $("run").disabled = true;
    $("busy").textContent = "Simulating…";
    $("needed").textContent = "…";
    try {
      const solveP = L.postJSON("/api/plan/solve", Object.assign({}, body, { target_prob: 0.8 }));
      const res = await L.postJSON("/api/plan", body);
      const n = Math.round(res.probability * 100);
      $("headline").textContent = n + " out of 100 simulated futures reach your goal";
      const f = res.final_percentiles;
      $("range").textContent = "In today's money, after illustrative tax, the middle 80% of futures end between " +
        L.inrWords(f.p10) + " and " + L.inrWords(f.p90) + " (median " + L.inrWords(f.p50) + "), against a goal of " + L.inrWords(body.goal_today) + ".";
      const w = res.stress.window;
      $("stress").textContent = Math.round(res.stress.probability * 100) + " out of 100" +
        (w.start_month ? " (window " + w.start_month + " to " + w.end_month + ", equity " + L.pct(w.equity_cumulative_return) + ")" : "");
      $("invested").textContent = L.inrWords(res.invested_total) + " (not adjusted for inflation)";
      $("tax-note").textContent = "Tax: " + res.tax_rules;
      const d = res.data;
      $("data-note").textContent = "Data: " + d.first_month + " to " + d.last_month + " (" + d.rows + " months), average block " +
        d.block_length + " months. Equity data source: " + ((d.funds || {}).equity || {}).name + ". Debt data source: " +
        ((d.funds || {}).debt || {}).name + ". " + res.label;
      $("results").hidden = false;
      drawFan(res, body.goal_today);
      fillTable(res);
      solveP.then((s) => {
        $("needed").textContent = s.reachable
          ? L.inr(s.sip_month1) + " a month to start (" + Math.round(s.probability * 100) + "% of futures)"
          : "Not reachable within ₹" + body.goal_today.toLocaleString("en-IN") + " a month";
      }).catch((e) => { $("needed").textContent = "Could not compute (" + e.message + ")"; });
    } catch (e) {
      if (e.status === 503) L.show($("data-missing"), e.message);
      else L.show(err, e.message);
    } finally {
      $("run").disabled = false;
      $("busy").textContent = "";
    }
  }

  function goalWords() { const v = Number($("goal").value); $("goal-words").textContent = v ? "= " + L.inrWords(v) + " in today's money" : ""; }

  document.addEventListener("DOMContentLoaded", () => {
    $("plan-form").addEventListener("submit", run);
    $("goal").addEventListener("input", goalWords);
    goalWords();
  });
})();

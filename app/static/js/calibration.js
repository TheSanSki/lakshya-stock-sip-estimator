"use strict";
(function () {
  const L = window.Lakshya;
  const $ = (id) => document.getElementById(id);

  document.addEventListener("DOMContentLoaded", async () => {
    let cal;
    try { cal = await L.getJSON("/api/calibration"); }
    catch (e) { L.show($("cal-missing"), e.message); return; }
    if (!cal.available) { L.show($("cal-missing"), "Calibration unavailable: " + cal.reason); return; }

    const s = cal.simulated;
    const edges = cal.histogram.edges;
    const nb = edges.length - 1;
    const inside = new Array(nb).fill(0), outside = new Array(nb).fill(0);
    for (const o of cal.real_outcomes) {
      let b = edges.findIndex((e, i) => i < nb && o.value >= e && o.value <= edges[i + 1]);
      if (b < 0) b = o.value < edges[0] ? 0 : nb - 1;
      if (o.value >= s.p10 && o.value <= s.p90) inside[b]++; else outside[b]++;
    }
    const labels = edges.slice(0, -1).map((e, i) => e.toFixed(2) + "–" + edges[i + 1].toFixed(2));
    const pctInside = Math.round(cal.share_inside_band * 100);
    $("cal-headline").textContent = pctInside + "% of " + cal.n_windows + " real 10-year SIPs ended inside the simulated 10–90% range";
    $("cal-band").textContent = "Measure: " + cal.measure + ". Simulated range for " + cal.plan + ": " + s.p10.toFixed(2) + " to " +
      s.p90.toFixed(2) + " (median " + s.p50.toFixed(2) + "). Real SIPs started " + cal.first_start + " to " + cal.last_start + ".";
    $("cal-note").textContent = cal.note + " " + cal.label;
    $("cal").hidden = false;

    new Chart($("cal-chart"), {
      data: {
        labels,
        datasets: [
          { type: "bar", label: "Real outcomes inside the simulated range", data: inside, backgroundColor: "rgba(22,199,132,.8)", stack: "r", yAxisID: "y" },
          { type: "bar", label: "Real outcomes outside the simulated range", data: outside, backgroundColor: "rgba(246,70,93,.45)", borderColor: "#f6465d", borderWidth: 2, stack: "r", yAxisID: "y" },
          { type: "line", label: "Simulated futures (share, right axis)", data: cal.histogram.simulated_share, borderColor: "#8ea6ff", pointRadius: 0, borderWidth: 2, yAxisID: "y2" },
        ],
      },
      options: {
        animation: false, aspectRatio: L.aspect(),
        scales: {
          x: { stacked: true, title: { display: true, text: "Real final value per rupee invested" } },
          y: { stacked: true, title: { display: true, text: "Number of real SIPs" }, ticks: { precision: 0 } },
          y2: { position: "right", grid: { drawOnChartArea: false }, ticks: { callback: (v) => L.pct(v) } },
        },
        plugins: { legend: { position: "bottom" } },
      },
    });

    const t = $("cal-table");
    t.appendChild(L.el("thead", null, L.el("tr", null, ["SIP started", "Real value per ₹ invested", "Inside range?"].map((h) => L.el("th", { scope: "col", text: h })))));
    const tb = L.el("tbody");
    for (const o of cal.real_outcomes) {
      tb.appendChild(L.el("tr", null, [L.el("th", { scope: "row", text: o.start }), L.el("td", { text: o.value.toFixed(3) }),
        L.el("td", { text: o.value >= s.p10 && o.value <= s.p90 ? "Yes" : "No" })]));
    }
    t.appendChild(tb);
  });
})();

"use strict";
(function () {
  const L = window.Lakshya;
  const $ = (id) => document.getElementById(id);
  const pct = (v) => (v * 100).toFixed(2) + "%";
  const pv = (p) => (p == null ? "n/a" : p < 0.001 ? "< 0.001" : p.toFixed(3));

  document.addEventListener("DOMContentLoaded", async () => {
    let d;
    try { d = await L.getJSON("/api/lab"); }
    catch (e) { L.show($("lab-missing"), e.message); return; }
    const box = $("groups");
    box.appendChild(L.el("p", { class: "meta", text: "Data collected from " + d.data_from + " to " + d.data_to + ". " +
      d.n_events + " usable events so far (each needs about a year of prior prices and 5 trading days after it)." }));
    if (!d.groups.length) {
      box.appendChild(L.el("p", { class: "empty", text: "Collecting data: 0 of 50 events. Events appear as strongly toned headlines and NSE announcements about watched stocks accumulate." }));
      return;
    }
    const ready = [];
    for (const g of d.groups) {
      const parts = [L.el("h3", { text: g.group }), L.el("p", { text: g.sentence })];
      if (g.enough) {
        ready.push(g);
        parts.push(L.el("p", { class: "meta", text: "n = " + g.n + " · average CAR [0, +1] " + pct(g.car_0_1) + " · [−1, +5] " + pct(g.car_m1_5) +
          " · t-test p " + pv(g.p_t_0_1) + " · permutation p " + pv(g.permutation_p) + " · placebo [−10, −2] " + pct(g.placebo_car) +
          " (p " + pv(g.placebo_p) + "; should be near zero)" }));
      }
      box.appendChild(L.el("article", { class: "item" }, parts));
    }
    if (!ready.length) return;
    const palette = ["#1f5fa8", "#a3271d", "#0f7b6c", "#b4570b", "#5b3a9e"];
    const dashes = [[], [8, 4], [2, 3], [12, 3, 2, 3], [4, 4]];
    const ds = [];
    ready.forEach((g, i) => {
      const c = palette[i % palette.length];
      ds.push({ label: g.group + " (95% band, low)", data: g.curve.lo, borderColor: "transparent", pointRadius: 0, fill: false });
      ds.push({ label: g.group + " (95% band)", data: g.curve.hi, borderColor: "transparent", backgroundColor: c + "22", pointRadius: 0, fill: "-1" });
      ds.push({ label: g.group + " (n = " + g.n + ")", data: g.curve.mean, borderColor: c, borderDash: dashes[i % dashes.length], borderWidth: 2, pointRadius: 3, fill: false });
    });
    $("lab-figure").hidden = false;
    new Chart($("lab-chart"), {
      type: "line",
      data: { labels: ready[0].curve.days.map((x) => "Day " + (x > 0 ? "+" : "") + x), datasets: ds },
      options: {
        animation: false, aspectRatio: L.aspect(),
        scales: { y: { title: { display: true, text: "Average cumulative abnormal return" }, ticks: { callback: (v) => (v * 100).toFixed(1) + "%" } } },
        plugins: { legend: { position: "bottom", labels: { filter: (it) => !/band/.test(it.text) } } },
      },
    });
  });
})();

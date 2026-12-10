"use strict";
(function () {
  const L = window.Lakshya;
  const $ = (id) => document.getElementById(id);
  const signedPct = (v) => (v >= 0 ? "+" : "−") + Math.abs(v * 100).toFixed(2) + "%";

  function moveWords(a) {
    const times = Math.abs(a.z).toFixed(1);
    const dir = a.AR >= 0 ? "up" : "down";
    return "Moved " + signedPct(a.r) + " (NIFTY 50 " + signedPct(a.r_market) + "). After removing the market's move it was " +
      dir + " " + Math.abs(a.AR * 100).toFixed(2) + "%, " + times + "× its usual move.";
  }

  function toneTag(label) {
    if (!label) return null;
    const cls = label === "positive" ? "pos" : label === "negative" ? "neg" : "neu";
    return L.el("span", { class: "tag " + cls, text: "tone: " + label });
  }

  function explanationList(items) {
    if (!items || !items.length) return L.el("p", { class: "empty", text: "No matching announcement or headline in the 24 hours before the close." });
    return L.el("ul", null, items.map((e) =>
      L.el("li", null, [
        L.el("span", { class: "tag neu", text: e.type === "announcement" ? "NSE announcement" : (e.source || "news") }),
        e.label ? toneTag(e.label) : null,
        L.link(e.link, e.title),
        L.el("span", { class: "meta", text: " · " + L.fmtTime(e.published_at) }),
      ])));
  }

  function renderAlerts(d) {
    const box = $("alerts"); L.clear(box);
    if (!d.alerts.length) {
      box.appendChild(L.el("p", { class: "empty", text: "Nothing statistically unusual today across " + d.tested + " watched stocks." }));
    }
    for (const a of d.alerts) {
      box.appendChild(L.el("article", { class: "item" }, [
        L.el("h3", { text: a.symbol }),
        L.el("p", { text: moveWords(a) }),
        a.volume_flag ? L.el("p", { text: "Trading volume was also unusually high (modified z-score " + a.volume_M.toFixed(1) + ")." }) : null,
        L.el("p", { class: "meta", text: "β " + a.beta.toFixed(2) + " · p = " + a.p.toExponential(1) + " · passed the false-discovery check across the watchlist" }),
        explanationList(a.explanations),
      ]));
    }
    if (d.volume_flags && d.volume_flags.length) {
      box.appendChild(L.el("h3", { text: "Unusual volume only" }));
      box.appendChild(L.el("ul", null, d.volume_flags.map((v) => L.el("li", null, [
        L.el("strong", { text: v.symbol }),
        " — volume far above its 60-day median (modified z-score " + v.volume_M.toFixed(1) + "); price move " + signedPct(v.r) + ".",
      ]))));
    }
  }

  function renderFunds(d) {
    const box = $("funds"); L.clear(box);
    if (!d.funds || !d.funds.length) { box.appendChild(L.el("p", { class: "empty", text: "No fund data today." })); return; }
    box.appendChild(L.el("ul", null, d.funds.map((f) => {
      const txt = f.note ? " — " + f.note : " — NAV " + f.nav.toFixed(4) + " on " + f.date + ", change " + signedPct(f.r) + " (" +
        Math.abs(f.z).toFixed(1) + "× its usual daily move)" + (f.flag ? ". Unusual." : ". Within its normal range.");
      return L.el("li", null, [L.el("strong", { text: f.name }), txt]);
    })));
  }

  function renderAnnouncements(d) {
    const box = $("announcements"); L.clear(box);
    if (d.stale && d.stale.announcements) box.appendChild(L.el("p", { class: "empty", text: "Announcements unavailable today." }));
    if (!d.announcements.length) { box.appendChild(L.el("p", { class: "empty", text: "No announcements for watched stocks in the last 3 days." })); return; }
    box.appendChild(L.el("ul", null, d.announcements.map((a) => L.el("li", null, [
      L.el("strong", { text: a.symbol + " " }), L.link(a.link, a.title), L.el("span", { class: "meta", text: " · " + L.fmtTime(a.published_at) }),
    ]))));
  }

  function renderNews(d) {
    const box = $("news"); L.clear(box);
    if (d.stale && d.stale.news) box.appendChild(L.el("p", { class: "empty", text: "Headlines unavailable today." }));
    if (!d.news || !d.news.length) { box.appendChild(L.el("p", { class: "empty", text: "No headlines collected yet." })); return; }
    box.appendChild(L.el("ul", null, d.news.map((n) => L.el("li", null, [
      n.symbols && n.symbols.length ? L.el("strong", { text: n.symbols.join(", ") + " " }) : null,
      toneTag(n.label),
      L.link(n.link, n.title),
      L.el("span", { class: "meta", text: " · " + (n.source || "") + " · " + L.fmtTime(n.published_at) + (n.cluster_size > 1 ? " · " + n.cluster_size + " similar headlines" : "") }),
    ]))));
  }

  function renderGoals(d) {
    if (!d.goals || !d.goals.goals) return;
    const box = $("goals"); L.clear(box);
    for (const g of d.goals.goals) {
      box.appendChild(L.el("article", { class: "item" }, [
        L.el("h3", { text: g.name }),
        L.el("p", { text: "Chance of reaching the goal with today's corpus: " + Math.round(g.probability * 100) + " out of 100" +
          (g.previous_probability != null ? " (was " + Math.round(g.previous_probability * 100) + " at " + g.previous_date + ")" : "") + "." }),
        g.restore_sip != null ? L.el("p", { text: "Monthly SIP that would restore the previous level: " + L.inr(g.restore_sip) + "." }) : null,
        L.el("p", { class: "meta", text: "Based on past data. Not a prediction or a guarantee." }),
      ]));
    }
    $("goal-link").hidden = false;
  }

  document.addEventListener("DOMContentLoaded", async () => {
    let d;
    try { d = await L.getJSON("/api/digest"); }
    catch (e) { L.show($("digest-missing"), e.message); return; }
    $("digest-date").textContent = "Trading day: " + (d.date || "unknown") + " · generated " + L.fmtTime(d.generated_at) +
      (d.prices_last_updated ? " · Prices last updated: " + L.fmtTime(d.prices_last_updated) : "");
    const stale = Object.entries(d.stale || {}).filter(([, v]) => v).map(([k]) => k);
    if (stale.length) L.show($("stale"), "Some sources could not be refreshed today and may be out of date: " + stale.join(", ") + ".");
    renderAlerts(d); renderFunds(d); renderAnnouncements(d); renderNews(d); renderGoals(d);
  });
})();

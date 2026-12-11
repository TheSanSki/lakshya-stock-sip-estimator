"""Generates the static page shells in app/static/*.html (plain HTML, committed). Edit here, then run:

python tools/build_pages.py app/static
"""

import sys
from pathlib import Path

OUT = Path(sys.argv[1])
ICONS = {
    "overview": '<path d="M3 13h4v8H3zM10 9h4v12h-4zM17 4h4v17h-4z"/>',
    "plan": '<circle cx="12" cy="12" r="8"/><circle cx="12" cy="12" r="4"/><circle cx="12" cy="12" r="0.8"/>',
    "calibration": '<path d="M4 19h16M6 16l4-6 4 3 4-7"/>',
    "digest": '<path d="M3 12h4l2-6 4 12 2-6h6"/>',
    "lab": '<path d="M9 3h6M10 3v6l-5 9a2 2 0 0 0 2 3h10a2 2 0 0 0 2-3l-5-9V3"/>',
    "about": '<circle cx="12" cy="12" r="9"/><path d="M12 11v6M12 7.5v.5"/>',
    "code": '<path d="M8 7l-5 5 5 5M16 7l5 5-5 5"/>',
}
SECTIONS = [
    (
        "Markets",
        [("/", "Market overview", "overview"), ("/digest", "Daily digest", "digest"), ("/lab", "Insights lab", "lab")],
    ),
    ("Planner", [("/plan", "Plan my goal", "plan"), ("/calibration", "Calibration", "calibration")]),
    ("About", [("/about", "About & methods", "about")]),
]
REPO = "https://github.com/TheSanSki/lakshya-stock-sip-estimator"
DISCLAIMER = (
    "Lakshya is an educational tool. It does not provide investment advice and is not registered with SEBI. "
    "Past performance does not indicate future results."
)


def icon(name):
    return (
        f'<svg class="ico" viewBox="0 0 24 24" aria-hidden="true" focusable="false" fill="none" stroke="currentColor" '
        f'stroke-width="1.8" stroke-linecap="round" stroke-linejoin="round">{ICONS[name]}</svg>'
    )


def shell(path, title, body, scripts=()):
    parts = []
    for heading, links in SECTIONS:
        items = "\n".join(
            f'          <li><a href="{href}"{' aria-current="page"' if href == path else ""}>{icon(ic)}<span>{label}</span></a></li>'
            for href, label, ic in links
        )
        parts.append(f'        <p class="nav-heading">{heading}</p>\n        <ul>\n{items}\n        </ul>')
    parts.append(
        f'        <p class="nav-heading">Open source</p>\n        <ul>\n          <li><a href="{REPO}" rel="noopener noreferrer">{icon("code")}<span>Source code</span></a></li>\n        </ul>'
    )
    nav = "\n".join(parts)
    js = "\n".join(f'  <script src="/static/{s}" defer></script>' for s in scripts)
    return f"""<!DOCTYPE html>
<html lang="en-IN">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <meta name="color-scheme" content="dark">
  <title>{title} · Lakshya</title>
  <meta name="description" content="Lakshya: open-source goal planner and watchlist monitor for Indian investors. Educational; not investment advice.">
  <link rel="stylesheet" href="/static/css/styles.css">
  <link rel="icon" href="data:,">
{js}
</head>
<body>
  <a class="skip" href="#main">Skip to content</a>
  <div class="app">
    <aside class="sidebar" id="sidebar">
      <div class="brand-row">
        <a class="brand" href="/"><svg class="logo" viewBox="0 0 32 32" aria-hidden="true" focusable="false"><path d="M16 3 29 27H3z"/><path class="logo-cut" d="M16 13l6 11H10z"/></svg>Lakshya <span lang="hi">लक्ष्य</span></a>
        <button class="menu-toggle" type="button" aria-controls="main-nav" aria-expanded="false"><span class="visually-hidden">Menu</span><svg class="ico" viewBox="0 0 24 24" aria-hidden="true" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round"><path d="M4 7h16M4 12h16M4 17h16"/></svg></button>
      </div>
      <nav id="main-nav" aria-label="Main">
{nav}
      </nav>
      <p class="sidebar-note">Educational tool. Not investment advice. Not registered with SEBI.</p>
    </aside>
    <div class="content">
      <header class="topbar">
        <ul class="ticker" id="ticker" aria-label="Index levels, end of day"></ul>
        <p class="topbar-meta" id="last-updated" aria-live="polite"></p>
      </header>
      <main id="main">
{body}
      </main>
      <footer class="site">
        <p class="disclaimer"><strong>{DISCLAIMER}</strong></p>
        <p>Data sources: <a href="https://www.amfiindia.com/">AMFI</a> NAVs via <a href="https://www.mfapi.in/">mfapi.in</a>;
          CPI from <a href="https://www.mospi.gov.in/">MoSPI</a> (and Labour Bureau CPI-IW for early history);
          corporate announcements from <a href="https://www.nseindia.com/rss-feed">NSE RSS feeds</a>;
          stock and index prices from Yahoo Finance via <a href="https://github.com/ranaroussi/yfinance">yfinance</a>
          (unofficial, for personal and educational use; not affiliated with Yahoo);
          headlines are credited to and linked to each publisher.</p>
        <p>Open source (MIT). <a href="/about">Methods, limits and data dates</a>.</p>
      </footer>
    </div>
  </div>
</body>
</html>
"""


PAGES = {}

PAGES["index.html"] = (
    "/",
    "Market overview",
    """    <h1>Market overview</h1>
    <section class="panel stats-panel" aria-labelledby="idx-name">
      <div class="idx-head">
        <div class="seg" role="tablist" aria-label="Index" id="idx-tabs"></div>
        <div class="idx-price">
          <span class="idx-last" id="idx-last">…</span>
          <span class="chg" id="idx-change"></span>
        </div>
        <h2 class="visually-hidden" id="idx-name">Index</h2>
      </div>
      <dl class="stats" id="idx-stats"></dl>
    </section>
    <section class="panel chart-panel" aria-label="Index chart">
      <div class="chart-toolbar">
        <div class="seg" role="group" aria-label="Chart type">
          <button type="button" data-kind="candles" aria-pressed="true">Candles</button>
          <button type="button" data-kind="line" aria-pressed="false">Line</button>
        </div>
        <div class="seg" role="group" aria-label="Candle interval" id="intervals" hidden>
          <button type="button" data-interval="1" aria-pressed="false">1m</button>
          <button type="button" data-interval="5" aria-pressed="true">5m</button>
          <button type="button" data-interval="15" aria-pressed="false">15m</button>
        </div>
        <div class="seg" role="group" aria-label="Range" id="ranges">
          <button type="button" data-range="day" aria-pressed="false" hidden>1D</button>
          <button type="button" data-range="22" aria-pressed="false">1M</button>
          <button type="button" data-range="66" aria-pressed="false">3M</button>
          <button type="button" data-range="132" aria-pressed="true">6M</button>
          <button type="button" data-range="252" aria-pressed="false">1Y</button>
          <button type="button" data-range="0" aria-pressed="false">ALL</button>
        </div>
      </div>
      <p class="live-status" id="live-status"></p>
      <p class="ohlc" id="ohlc"></p>
      <canvas id="idx-chart" tabindex="0" role="img" aria-label="Index chart"></canvas>
      <p class="hint" id="idx-hint">Daily (end-of-day) bars, refreshed after the market closes on weekdays. Use the arrow
        keys on the chart to step through bars. <span id="idx-updated"></span></p>
      <div id="idx-missing" class="banner warn" hidden></div>
      <details><summary>Last 15 trading days as a table</summary><div class="table-wrap"><table id="idx-table"></table></div></details>
    </section>
    <div class="cards">
      <section class="card">
        <h2>Goal &amp; SIP planner</h2>
        <p>"I invest ₹15,000 a month, stepping up 10% a year. What's my chance of reaching ₹50 lakh in today's money in
          12 years?" Lakshya replays real index-fund and inflation history thousands of times and answers with a
          probability and a range, never a single assumed return.</p>
        <p><a class="button" href="/plan">Plan my goal</a> <a href="/calibration">How well has this worked?</a></p>
      </section>
      <section class="card">
        <h2>Watchlist monitor</h2>
        <p>A daily digest of what was <em>statistically unusual</em> for a sample watchlist of large NIFTY 50 stocks and
          funds, after removing the market's move, with the matching NSE announcement or headlines alongside.</p>
        <p><a class="button" href="/digest">Today's digest</a></p>
      </section>
      <section class="card">
        <h2>Insights lab</h2>
        <p>Tests, on data Lakshya collected itself, whether headline tone was followed by unusual returns, and
          publishes the answer with its sample size, including "no effect".</p>
        <p><a class="button" href="/lab">See the lab</a></p>
      </section>
    </div>
    <section class="panel note">
      <h2>What Lakshya will never do</h2>
      <ul>
        <li>Predict prices or say what to buy, sell or hold.</li>
        <li>Name a fund or stock for you. Funds appear only as historical <em>data sources</em>.</li>
        <li>Promise a return. Every projection is based on past data and is not a prediction or a guarantee.</li>
      </ul>
    </section>""",
    ["js/common.js", "js/candles.js", "js/home.js"],
)

PAGES["plan.html"] = (
    "/plan",
    "Plan my goal",
    """    <h1>Plan my goal</h1>
    <p class="label-warn">Based on past data. Not a prediction or a guarantee.</p>
    <div id="data-missing" class="banner warn" hidden></div>
    <form id="plan-form" class="form-grid panel" novalidate>
      <div class="field"><label for="goal">Goal, in today's rupees (₹)</label>
        <input id="goal" name="goal_today" type="number" inputmode="numeric" min="10000" max="1000000000" step="1000" value="5000000" required>
        <small id="goal-words" class="hint"></small></div>
      <div class="field"><label for="years">Years until the goal</label>
        <input id="years" name="years" type="number" min="1" max="30" step="1" value="12" required></div>
      <div class="field"><label for="sip">Monthly SIP in the first year (₹)</label>
        <input id="sip" name="sip_month1" type="number" inputmode="numeric" min="0" max="1000000" step="500" value="15000" required></div>
      <div class="field"><label for="stepup">Yearly step-up of the SIP (%)</label>
        <input id="stepup" name="step_up" type="number" min="0" max="25" step="1" value="10" required></div>
      <div class="field"><label for="corpus">Already invested for this goal (₹)</label>
        <input id="corpus" name="current_corpus" type="number" inputmode="numeric" min="0" step="1000" value="0" required></div>
      <div class="field"><label for="equity">Share in equity (%)</label>
        <input id="equity" name="w_equity" type="number" min="0" max="100" step="5" value="70" required>
        <small class="hint">The rest goes to debt. Rebalanced once a year.</small></div>
      <div class="field"><label for="slab">Your income-tax slab for debt gains (%)</label>
        <input id="slab" name="slab_rate" type="number" min="0" max="50" step="1" value="30" required></div>
      <div class="field check"><input id="cautious" name="cautious" type="checkbox">
        <label for="cautious">Cautious future: equity about 2 percentage points a year lower than history</label></div>
      <details class="field wide"><summary>Advanced</summary>
        <label for="seed">Random seed (same seed, same answer)</label>
        <input id="seed" name="seed" type="number" min="0" step="1" value="42"></details>
      <div class="field wide"><button type="submit" id="run">Run 10,000 simulated futures</button>
        <span id="busy" class="hint" role="status" aria-live="polite"></span></div>
      <p id="form-error" class="error" role="alert" hidden></p>
    </form>

    <section id="results" hidden aria-live="polite">
      <h2 class="big" id="headline"></h2>
      <p id="range" class="lead"></p>
      <div class="stats">
        <div class="stat"><span class="k">SIP needed for an 80% chance</span><span class="v" id="needed">…</span></div>
        <div class="stat"><span class="k">If the worst 24 months in the data came at the end</span><span class="v" id="stress"></span></div>
        <div class="stat"><span class="k">Total you would put in</span><span class="v" id="invested"></span></div>
      </div>
      <figure class="chart">
        <canvas id="fan" role="img" aria-label="Fan chart of simulated goal value by year, in today's rupees"></canvas>
        <figcaption>Value at each year-end in today's rupees, after illustrative tax if you redeemed then.
          Shaded bands: middle 80% and middle 50% of simulated futures; solid line: median; dashed line: a typical
          fixed-rate calculator; dotted line: your goal.</figcaption>
      </figure>
      <details><summary>Show the numbers as a table</summary><div class="table-wrap"><table id="fan-table"></table></div></details>
      <p class="hint" id="tax-note"></p>
      <p class="hint" id="data-note"></p>
    </section>

    <details class="how panel">
      <summary>How this works</summary>
      <ol>
        <li>The data is a monthly table of real returns from a Nifty 50 index fund and a short-duration debt fund (both
          only as <em>data sources</em>, net of their fees) together with CPI inflation for the same months.</li>
        <li>Each simulated future strings together blocks of real consecutive months picked at random (a "stationary
          bootstrap"). Equity, debt and inflation always come from the same month, so crashes and inflation spikes stay
          together, as they happened.</li>
        <li>Your SIP goes in at the start of each month, steps up once a year, and the mix is rebalanced yearly.</li>
        <li>At the goal date the gains are taxed once (illustrative rules) and the result is converted to today's rupees.</li>
        <li>The chance is the share of 10,000 futures that end at or above your goal.</li>
      </ol>
      <p>History can only replay crashes that already happened, and Indian data here covers about two decades.
        See <a href="/calibration">calibration</a> for how the method has done on real past SIPs.</p>
    </details>""",
    ["vendor/chart.umd.min.js", "js/common.js", "js/plan.js"],
)

PAGES["calibration.html"] = (
    "/calibration",
    "Calibration",
    """    <h1>Calibration: does the planner's range hold up?</h1>
    <p class="lead">For every month where 10 years of later data exist, we ran a real ₹10,000-a-month SIP (70% equity /
      30% debt, rebalanced yearly) through what actually happened, then asked the simulator for its 10–90% range for the
      same plan. If the simulator is honest, about 8 in 10 real outcomes should land inside its range.</p>
    <p class="label-warn">Based on past data. Not a prediction or a guarantee.</p>
    <div id="cal-missing" class="banner warn" hidden></div>
    <section id="cal" hidden>
      <h2 class="big" id="cal-headline"></h2>
      <figure class="chart">
        <canvas id="cal-chart" role="img" aria-label="Histogram of real 10-year SIP outcomes compared with the simulated range"></canvas>
        <figcaption>Bars: real 10-year SIP outcomes, split into those inside (solid green) and outside (red with a bright outline)
          the simulated 10–90% range. Line: share of simulated futures in each bin.</figcaption>
      </figure>
      <p id="cal-band"></p>
      <p id="cal-note" class="hint"></p>
      <details><summary>Every real outcome</summary><div class="table-wrap"><table id="cal-table"></table></div></details>
    </section>""",
    ["vendor/chart.umd.min.js", "js/common.js", "js/calibration.js"],
)

PAGES["digest.html"] = (
    "/digest",
    "Daily digest",
    """    <h1>Daily digest</h1>
    <p class="lead">What was statistically unusual for each watched stock or fund today, after removing the market's move.
      This describes what happened; it is not a signal to act.</p>
    <p id="digest-date" class="meta"></p>
    <div id="stale" class="banner warn" hidden></div>
    <div id="digest-missing" class="banner warn" hidden></div>
    <section aria-labelledby="h-alerts"><h2 id="h-alerts">Unusual moves</h2><div id="alerts"></div></section>
    <section aria-labelledby="h-funds"><h2 id="h-funds">Funds</h2><div id="funds"></div></section>
    <section aria-labelledby="h-ann"><h2 id="h-ann">Announcements for the watchlist</h2><div id="announcements"></div></section>
    <section aria-labelledby="h-news"><h2 id="h-news">Headlines</h2>
      <p class="hint">Tags show the <strong>tone of the headline, not a forecast</strong>.</p><div id="news"></div></section>
    <section id="goal-link" hidden aria-labelledby="h-goal"><h2 id="h-goal">Your goals (local mode)</h2><div id="goals"></div></section>
    <details class="how panel"><summary>How "unusual" is decided</summary>
      <p>Each stock's daily return is compared with what its usual relationship with the NIFTY 50 would predict (a market
        model fitted on the past year). The leftover move is divided by that stock's recent typical leftover move (EWMA
        volatility). Across the whole watchlist, a false-discovery-rate control (Benjamini–Hochberg, 10%) keeps the
        number of chance alerts low, and moves under 1.5% are never called unusual. Volume is flagged when it is far
        above its 60-day median.</p></details>""",
    ["js/common.js", "js/digest.js"],
)

PAGES["lab.html"] = (
    "/lab",
    "Insights lab",
    """    <h1>Insights lab</h1>
    <p class="lead">Was headline tone (or an NSE announcement) followed by unusual returns for the watched stocks? Tested
      on data Lakshya collected itself, with the sample size shown. "No effect" is a valid answer.</p>
    <div id="lab-missing" class="banner warn" hidden></div>
    <div id="groups"></div>
    <figure class="chart" id="lab-figure" hidden>
      <canvas id="lab-chart" role="img" aria-label="Average cumulative abnormal return from day -1 to day +5 by event group"></canvas>
      <figcaption>Average cumulative abnormal return (CAR) from the day before to five days after events, with a 95%
        band, for groups with enough events.</figcaption>
    </figure>
    <details class="how panel"><summary>Method</summary>
      <p>An event is a headline cluster with a strong tone score (|score| ≥ 0.5) or an NSE announcement. Day 0 is the
        first trading day whose close comes after publication. Abnormal returns use a market model fitted on trading days
        −250 to −30. We report the average CAR over [0, +1] and [−1, +5], a cross-sectional t-test, a permutation test
        (2,000 sets of random non-event dates per stock) and a placebo over [−10, −2], which should be near zero.
        Conclusions are shown only once a group has at least 50 events.</p></details>""",
    ["vendor/chart.umd.min.js", "js/common.js", "js/lab.js"],
)

PAGES["about.html"] = (
    "/about",
    "About & methods",
    """    <h1>About Lakshya</h1>
    <p class="lead">Lakshya ("goal") is an open-source, educational investing companion for Indian investors. It
      recommends nothing, sells nothing and has no accounts.</p>
    <section><h2>Limits</h2>
      <ul>
        <li>Indian market history in the data covers only about two decades; the bootstrap can only replay crashes that happened.</li>
        <li>Index-fund regular-plan NAVs include higher fees than direct plans.</li>
        <li>Tax is a single simplified redemption.</li>
        <li>Sentiment describes a headline's tone; it isn't a forecast.</li>
        <li>The lab's sample is small at first and comes from a self-selected watchlist.</li>
        <li>Stock prices come from an unofficial source and may occasionally be missing.</li>
      </ul></section>
    <section><h2>Data and dates</h2><div id="data-dates"><p class="hint">Loading…</p></div></section>
    <section><h2>Sources and credits</h2>
      <ul>
        <li>Mutual fund NAVs: <a href="https://www.amfiindia.com/">AMFI</a>, served by <a href="https://www.mfapi.in/">mfapi.in</a>.</li>
        <li>Inflation: CPI (All-India, Combined, General) from <a href="https://www.mospi.gov.in/">MoSPI</a>, chain-linked across base years; CPI-IW from the Labour Bureau as a proxy for earlier years where used.</li>
        <li>Announcements: official <a href="https://www.nseindia.com/rss-feed">NSE RSS feeds</a>. Lakshya never scrapes NSE pages.</li>
        <li>Stock prices: Yahoo Finance via the open-source <a href="https://github.com/ranaroussi/yfinance">yfinance</a> library — unofficial, for personal and educational use, not affiliated with Yahoo.</li>
        <li>Headlines: publisher RSS feeds; only the headline and link are kept, and each is linked to its publisher.</li>
        <li>Charts: <a href="https://www.chartjs.org/">Chart.js</a> (MIT).</li>
      </ul></section>
    <section><h2>Methods</h2>
      <p>The planner uses a stationary block bootstrap (Politis &amp; Romano, 1994) of real monthly equity, debt and
        inflation rows, with block length chosen by the Politis–White (2004) method. The monitor uses a market model
        (MacKinlay, 1997), RiskMetrics EWMA volatility (λ = 0.94) and Benjamini–Hochberg (1995) false-discovery control.
        Full details, formulas and dated tax rules are in <a href="https://github.com/TheSanSki/lakshya-stock-sip-estimator/blob/main/docs/METHODS.md">docs/METHODS.md</a>.</p>
      <p>Tax is illustrative: equity long-term gains above ₹1.25 lakh at 12.5%; debt funds bought after 1 April 2023 at
        your slab rate; rules as of February 2026. Confirm with a tax professional.</p></section>
    <section><h2>Code</h2><p><a href="https://github.com/TheSanSki/lakshya-stock-sip-estimator">Source on GitHub</a> (MIT licence).</p></section>""",
    ["js/common.js", "js/about.js"],
)

for name, (path, title, body, scripts) in PAGES.items():
    (OUT / name).write_text(shell(path, title, body, scripts), encoding="utf-8")
print("wrote", len(PAGES))

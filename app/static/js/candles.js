/* Small canvas candlestick / line chart with a volume pane, crosshair and keyboard stepping. No dependencies. */
"use strict";
(function () {
  const L = window.Lakshya;
  const css = (name, fallback) => getComputedStyle(document.documentElement).getPropertyValue(name).trim() || fallback;
  const MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"];

  function niceStep(span, target) {
    const raw = span / target;
    const mag = Math.pow(10, Math.floor(Math.log10(raw)));
    const n = raw / mag;
    return (n < 1.5 ? 1 : n < 3 ? 2 : n < 7 ? 5 : 10) * mag;
  }

  class CandleChart {
    constructor(canvas, opts) {
      this.canvas = canvas;
      this.ctx = canvas.getContext("2d");
      this.opts = Object.assign({ onFocus: () => {}, volume: true }, opts || {});
      this.all = [];
      this.kind = "candles";
      this.range = 132;
      this.focus = null; // index into visible bars
      this.mouseY = null;
      this.colors = {
        up: css("--up", "#16c784"), down: css("--down", "#f6465d"), grid: "rgba(255,255,255,0.06)",
        text: css("--muted", "#8f93ad"), fg: css("--fg", "#e8eaf4"), accent: css("--accent", "#4c6fff"), panel: css("--panel-2", "#1d1f33"),
      };
      const redraw = () => this.draw();
      new ResizeObserver(redraw).observe(canvas);
      canvas.addEventListener("mousemove", (e) => this.hover(e));
      canvas.addEventListener("mouseleave", () => { this.focus = null; this.mouseY = null; this.draw(); });
      canvas.addEventListener("keydown", (e) => this.key(e));
    }

    /* meta.intraday: bars carry "t" (YYYY-MM-DDTHH:MM) and the x-axis is a whole session of meta.slots bars, so the
       chart fills from left to right during the day. meta.keep: keep the crosshair (live updates). */
    setData(bars, meta) {
      meta = meta || {};
      this.all = bars || [];
      this.intraday = !!meta.intraday;
      this.slots = meta.slots || 0;
      if (!meta.keep) this.focus = null;
      else if (this.focus !== null) this.focus = Math.min(this.focus, this.visible().length - 1);
      this.draw();
    }
    setKind(kind) { this.kind = kind; this.draw(); }
    setRange(n) { this.range = n; this.focus = null; this.draw(); }
    visible() { return this.intraday || this.range <= 0 ? this.all : this.all.slice(-this.range); }
    width(n) { return Math.max(n, this.slots || 0); }

    layout() {
      const w = this.canvas.clientWidth, h = this.canvas.clientHeight;
      const axisW = w < 500 ? 58 : 72, axisH = 22;
      const plotW = Math.max(10, w - axisW - 6);
      const volH = this.opts.volume ? Math.round((h - axisH) * 0.16) : 0;
      const priceH = h - axisH - volH - (volH ? 10 : 2);
      return { w, h, axisW, axisH, plotW, priceH, volTop: priceH + 10, volH };
    }

    xOf(i, n, lay) { return 6 + (i + 0.5) * (lay.plotW / n); }

    hover(e) {
      const bars = this.visible();
      if (!bars.length) return;
      const rect = this.canvas.getBoundingClientRect();
      const lay = this.layout();
      const i = Math.floor(((e.clientX - rect.left) - 6) / (lay.plotW / this.width(bars.length)));
      this.focus = Math.max(0, Math.min(bars.length - 1, i));
      this.mouseY = e.clientY - rect.top;
      this.draw();
    }

    key(e) {
      const bars = this.visible();
      if (!bars.length) return;
      const cur = this.focus === null ? bars.length - 1 : this.focus;
      const step = { ArrowLeft: -1, ArrowRight: 1, Home: -1e9, End: 1e9 }[e.key];
      if (step === undefined) return;
      e.preventDefault();
      this.focus = Math.max(0, Math.min(bars.length - 1, cur + step));
      this.mouseY = null;
      this.draw();
    }

    draw() {
      const c = this.canvas, ctx = this.ctx, dpr = window.devicePixelRatio || 1;
      const lay = this.layout();
      if (c.width !== Math.round(lay.w * dpr) || c.height !== Math.round(lay.h * dpr)) {
        c.width = Math.round(lay.w * dpr);
        c.height = Math.round(lay.h * dpr);
      }
      ctx.setTransform(dpr, 0, 0, dpr, 0, 0);
      ctx.clearRect(0, 0, lay.w, lay.h);
      const bars = this.visible();
      if (!bars.length) return;
      const n = this.width(bars.length);
      let lo = Infinity, hi = -Infinity, vmax = 0;
      for (const b of bars) { lo = Math.min(lo, b.low); hi = Math.max(hi, b.high); vmax = Math.max(vmax, b.volume || 0); }
      const pad = (hi - lo) * 0.06 || hi * 0.01;
      lo -= pad; hi += pad;
      const y = (v) => 8 + (hi - v) / (hi - lo) * (lay.priceH - 8);
      const C = this.colors;
      ctx.font = "11px " + (css("--font", "system-ui"));
      ctx.textBaseline = "middle";

      // price grid + right axis
      const step = niceStep(hi - lo, 5);
      ctx.strokeStyle = C.grid; ctx.fillStyle = C.text; ctx.lineWidth = 1;
      for (let v = Math.ceil(lo / step) * step; v <= hi; v += step) {
        const yy = Math.round(y(v)) + 0.5;
        ctx.beginPath(); ctx.moveTo(6, yy); ctx.lineTo(6 + lay.plotW, yy); ctx.stroke();
        ctx.fillText(L.num(v, 0), 6 + lay.plotW + 8, yy);
      }
      // month (daily) or hour (intraday) separators + labels
      ctx.textBaseline = "top";
      let prevMonth = null, lastLabelX = -1e9;
      bars.forEach((b, i) => {
        const m = this.intraday ? b.t.slice(11, 13) : b.date.slice(0, 7);
        if (prevMonth !== null && m !== prevMonth) {
          const xx = Math.round(this.xOf(i, n, lay) - (lay.plotW / n) / 2) + 0.5;
          ctx.strokeStyle = C.grid;
          ctx.beginPath(); ctx.moveTo(xx, 8); ctx.lineTo(xx, lay.volTop + lay.volH); ctx.stroke();
          if (xx - lastLabelX > 44) {
            const mi = this.intraday ? 0 : Number(b.date.slice(5, 7)) - 1;
            const label = this.intraday ? m + ":00" : mi === 0 ? MONTHS[mi] + " '" + b.date.slice(2, 4) : MONTHS[mi];
            ctx.fillStyle = C.text; ctx.fillText(label, xx + 3, lay.h - lay.axisH + 5);
            lastLabelX = xx;
          }
        }
        prevMonth = m;
      });

      const bw = Math.max(1, Math.min(14, (lay.plotW / n) * 0.68));
      // volume
      if (this.opts.volume && vmax > 0) {
        bars.forEach((b, i) => {
          const hgt = (b.volume || 0) / vmax * lay.volH;
          ctx.fillStyle = (b.close >= b.open ? C.up : C.down) + "55";
          ctx.fillRect(this.xOf(i, n, lay) - bw / 2, lay.volTop + lay.volH - hgt, bw, hgt);
        });
      }
      // price
      if (this.kind === "line") {
        const first = bars[0].close, last = bars[bars.length - 1].close;
        const col = last >= first ? C.up : C.down;
        const grad = ctx.createLinearGradient(0, 8, 0, lay.priceH);
        grad.addColorStop(0, col + "40"); grad.addColorStop(1, col + "00");
        ctx.beginPath();
        bars.forEach((b, i) => { const xx = this.xOf(i, n, lay); i ? ctx.lineTo(xx, y(b.close)) : ctx.moveTo(xx, y(b.close)); });
        ctx.strokeStyle = col; ctx.lineWidth = 2; ctx.stroke();
        ctx.lineTo(this.xOf(bars.length - 1, n, lay), lay.priceH); ctx.lineTo(this.xOf(0, n, lay), lay.priceH); ctx.closePath();
        ctx.fillStyle = grad; ctx.fill();
      } else {
        bars.forEach((b, i) => {
          const xx = Math.round(this.xOf(i, n, lay)) + 0.5;
          const col = b.close >= b.open ? C.up : C.down;
          ctx.strokeStyle = col; ctx.fillStyle = col; ctx.lineWidth = 1;
          ctx.beginPath(); ctx.moveTo(xx, y(b.high)); ctx.lineTo(xx, y(b.low)); ctx.stroke();
          const top = y(Math.max(b.open, b.close)), bot = y(Math.min(b.open, b.close));
          ctx.fillRect(xx - bw / 2, top, bw, Math.max(1, bot - top));
        });
      }
      // last close marker on the axis
      const lastBar = bars[bars.length - 1];
      this.axisTag(lay, y(lastBar.close), L.num(lastBar.close, 0), lastBar.close >= lastBar.open ? C.up : C.down);

      // crosshair
      const f = this.focus === null ? bars.length - 1 : Math.min(this.focus, bars.length - 1);
      if (this.focus !== null) {
        const xx = Math.round(this.xOf(f, n, lay)) + 0.5;
        ctx.setLineDash([4, 4]); ctx.strokeStyle = "rgba(255,255,255,0.35)";
        ctx.beginPath(); ctx.moveTo(xx, 8); ctx.lineTo(xx, lay.volTop + lay.volH); ctx.stroke();
        if (this.mouseY !== null && this.mouseY < lay.priceH) {
          ctx.beginPath(); ctx.moveTo(6, this.mouseY); ctx.lineTo(6 + lay.plotW, this.mouseY); ctx.stroke();
          const v = hi - (this.mouseY - 8) / (lay.priceH - 8) * (hi - lo);
          ctx.setLineDash([]);
          this.axisTag(lay, this.mouseY, L.num(v, 0), C.panel);
        }
        ctx.setLineDash([]);
      }
      this.opts.onFocus(bars[f], f > 0 ? bars[f - 1] : null);
    }

    axisTag(lay, yy, text, bg) {
      const ctx = this.ctx;
      ctx.textBaseline = "middle";
      const tw = ctx.measureText(text).width + 10;
      ctx.fillStyle = bg;
      ctx.fillRect(6 + lay.plotW + 2, yy - 9, Math.max(tw, lay.axisW - 4), 18);
      ctx.fillStyle = "#fff";
      ctx.fillText(text, 6 + lay.plotW + 7, yy);
    }
  }

  L.CandleChart = CandleChart;
})();

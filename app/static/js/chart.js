// Hand-written inline SVG chart: request bars plus a cumulative savings line.
import { esc, money } from "./util.js";

function bucketLabel(ts, bucketSeconds) {
  const d = new Date(ts * 1000);
  if (bucketSeconds <= 3600) return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
  if (bucketSeconds < 86400) {
    return `${d.toLocaleDateString([], { weekday: "short" })} ${String(d.getHours()).padStart(2, "0")}h`;
  }
  return d.toLocaleDateString([], { month: "short", day: "numeric" });
}

function niceMax(v) {
  if (v <= 0) return 1;
  const pow = 10 ** Math.floor(Math.log10(v));
  for (const m of [1, 2, 2.5, 5, 10]) if (m * pow >= v) return m * pow;
  return 10 * pow;
}

export function renderChart(stats) {
  const series = stats.series || [];
  const W = 680, H = 230;
  const pad = { l: 40, r: 64, t: 14, b: 28 };
  const pw = W - pad.l - pad.r, ph = H - pad.t - pad.b;
  const n = series.length || 1;

  let cum = 0;
  const cumulative = series.map((b) => (cum += b.savings));
  const maxReq = niceMax(Math.max(1, ...series.map((b) => b.requests)));
  const maxSav = niceMax(Math.max(0.000001, ...cumulative));

  const slot = pw / n;
  const barW = Math.max(2, slot * 0.62);
  const y = (v) => pad.t + ph - (v / maxReq) * ph;
  const ys = (v) => pad.t + ph - (v / maxSav) * ph;

  const parts = [];
  // dashed horizontal grid with left (requests) and right (savings) axis labels
  for (let i = 0; i <= 4; i++) {
    const gy = pad.t + (ph * i) / 4;
    const reqVal = maxReq * (1 - i / 4);
    const savVal = maxSav * (1 - i / 4);
    parts.push(`<line class="${i === 4 ? "axis" : "grid"}" x1="${pad.l}" x2="${W - pad.r}" y1="${gy}" y2="${gy}"/>`);
    parts.push(`<text x="${pad.l - 6}" y="${gy + 3}" text-anchor="end">${Number.isInteger(reqVal) ? reqVal : reqVal.toFixed(1)}</text>`);
    parts.push(`<text x="${W - pad.r + 6}" y="${gy + 3}">${esc(money(savVal))}</text>`);
  }

  series.forEach((b, i) => {
    const x = pad.l + i * slot + (slot - barW) / 2;
    const top = y(b.requests);
    const h = Math.max(0, pad.t + ph - top);
    const label = `${bucketLabel(b.start, stats.bucket_seconds)}: ${b.requests} requests, ${money(b.savings)} saved`;
    parts.push(`<rect class="req-bar" x="${x.toFixed(1)}" y="${top.toFixed(1)}" width="${barW.toFixed(1)}" height="${h.toFixed(1)}"><title>${esc(label)}</title></rect>`);
  });

  const points = cumulative.map((v, i) => `${(pad.l + i * slot + slot / 2).toFixed(1)},${ys(v).toFixed(1)}`);
  if (points.length) {
    parts.push(`<polyline class="sav-line" points="${points.join(" ")}"/>`);
    const [lx, ly] = points[points.length - 1].split(",");
    parts.push(`<circle class="sav-dot" cx="${lx}" cy="${ly}" r="3"/>`);
  }

  const ticks = 6;
  const step = Math.max(1, Math.round(n / ticks));
  for (let i = 0; i < n; i += step) {
    const x = pad.l + i * slot + slot / 2;
    parts.push(`<text x="${x.toFixed(1)}" y="${H - 8}" text-anchor="middle">${esc(bucketLabel(series[i].start, stats.bucket_seconds))}</text>`);
  }

  const total = series.reduce((a, b) => a + b.requests, 0);
  const aria = `Requests per interval and cumulative savings. ${total} requests, ${money(cum)} saved in this range.`;
  const svg = `<svg class="chart" viewBox="0 0 ${W} ${H}" role="img" aria-label="${esc(aria)}">${parts.join("")}</svg>`;

  const rows = series
    .filter((b) => b.requests > 0)
    .map((b) => `<tr><td>${esc(bucketLabel(b.start, stats.bucket_seconds))}</td><td>${b.requests}</td><td>${esc(money(b.savings))}</td></tr>`)
    .join("");
  const table = `<table class="sr-only"><caption>Requests and savings by interval</caption><thead><tr><th>Interval</th><th>Requests</th><th>Saved</th></tr></thead><tbody>${rows}</tbody></table>`;
  return svg + table;
}

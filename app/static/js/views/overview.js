// Overview: savings, volume, latency, spend, tiers, chart, eval, providers, recent events.
import { renderChart } from "../chart.js";
import {
  api, esc, money, ms, pct, int, tierChip, flagChips, loading, emptyState, errorState, timeShort, dateTime, state, toast, icon,
} from "../util.js";

let evalTimer = null;

export const title = "Overview";

export function destroy() {
  clearTimeout(evalTimer);
  evalTimer = null;
}

export async function render(root, ctx) {
  root.innerHTML = `
    <section class="panel" aria-label="Key metrics"><div class="metrics" id="ov-metrics">
      ${["Saved vs always-premium", "Requests routed", "Average latency", "Estimated spend"].map((l) => `
        <div class="metric"><div class="label">${l}</div><div class="skeleton" style="height:32px;margin:10px 0"></div><div class="skeleton"></div></div>`).join("")}
    </div></section>
    <section class="panel" aria-labelledby="ov-eval-h">
      <div class="panel-head"><h2 id="ov-eval-h">Quality eval</h2><span class="hint">Routed answers compared with the best available provider</span></div>
      <div id="ov-eval">${loading(1)}</div>
    </section>
    <div class="workspace">
      <div class="col">
        <section class="panel" aria-labelledby="ov-tiers-h">
          <div class="panel-head"><h2 id="ov-tiers-h">Tier distribution</h2><span class="hint">Where the classifier sent requests</span></div>
          <div id="ov-tiers">${loading(3)}</div>
        </section>
        <section class="panel" aria-labelledby="ov-chart-h">
          <div class="panel-head">
            <h2 id="ov-chart-h">Requests and savings</h2>
            <div class="spacer"></div>
            <div class="legend" aria-hidden="true"><span><span class="sw bar"></span>Requests</span><span><span class="sw line"></span>Cumulative savings</span></div>
          </div>
          <div class="panel-body" id="ov-chart">${loading(4)}</div>
          <div class="panel-foot" id="ov-baseline">Savings compare each request with the same tokens at a hypothetical premium price.</div>
        </section>
        <section class="panel" aria-labelledby="ov-spend-h">
          <div class="panel-head"><h2 id="ov-spend-h">Spend by model</h2><span class="hint">Estimated, USD</span></div>
          <div class="panel-body flush" id="ov-spend">${loading(3)}</div>
        </section>
      </div>
      <div class="col">
        <section class="panel" aria-labelledby="ov-prov-h">
          <div class="panel-head"><h2 id="ov-prov-h">Providers</h2><div class="spacer"></div><a class="btn btn-small" href="#/settings">Configure</a></div>
          <div class="panel-body flush" id="ov-providers">${loading(4)}</div>
        </section>
        <section class="panel" aria-labelledby="ov-events-h">
          <div class="panel-head"><h2 id="ov-events-h">Recent events</h2><div class="spacer"></div><a class="btn btn-small" href="#/logs">Open log</a></div>
          <div id="ov-events">${loading(5)}</div>
        </section>
      </div>
    </div>`;

  const [stats, providers] = await Promise.allSettled([api(`/stats?range=${state.range}`), ctx.getProviders()]);
  if (!root.contains(document.getElementById("ov-metrics"))) return; // navigated away or re-rendered
  if (stats.status === "fulfilled") fillStats(stats.value);
  else {
    const msg = `Could not load stats: ${stats.reason.message}`;
    for (const id of ["ov-tiers", "ov-chart", "ov-spend", "ov-events"]) document.getElementById(id).innerHTML = errorState(msg);
    document.getElementById("ov-metrics").innerHTML = `<div class="metric">${errorState(msg, "ov-retry")}</div>`;
    document.getElementById("ov-retry")?.addEventListener("click", () => ctx.rerender());
  }
  fillProviders(providers.status === "fulfilled" ? providers.value : null, stats.value, providers.reason);
  await loadEval();
}

function fillStats(s) {
  const top = s.spend_by_model[0];
  const metrics = [
    { label: "Saved vs always-premium", value: money(s.savings), cls: s.savings > 0 ? "good" : "", sub: `${pct(s.savings_pct, 1)} of ${money(s.baseline_spend)} baseline` },
    { label: "Requests routed", value: int(s.request_count), sub: `${int(s.escalations)} escalated · ${int(s.fallbacks)} fallbacks` },
    { label: "Average latency", value: ms(s.avg_latency_ms), sub: `p95 ${ms(s.p95_latency_ms)}` },
    { label: "Estimated spend", value: money(s.total_spend), sub: top ? `Most used: ${esc(top.model)}` : "No requests yet" },
  ];
  document.getElementById("ov-metrics").innerHTML = metrics.map((m) => `
    <div class="metric"><div class="label">${m.label}</div><div class="value ${m.cls || ""}">${esc(m.value)}</div><div class="sub">${m.sub}</div></div>`).join("");

  const tiersEl = document.getElementById("ov-tiers");
  if (!s.request_count) {
    tiersEl.innerHTML = emptyState("No requests in this range yet. Run sample traffic or try the Playground.");
  } else {
    const color = { simple: "var(--tier-simple)", medium: "var(--tier-medium)", complex: "var(--tier-complex)" };
    tiersEl.innerHTML = s.tier_distribution.map((t) => `
      <div class="tier-row">
        <span>${tierChip(t.tier)}</span>
        <div class="bar" role="img" aria-label="${esc(t.tier)} ${t.pct}%"><span data-w="${t.pct}" data-c="${color[t.tier]}"></span></div>
        <span class="num right">${int(t.count)}</span>
        <span class="num right muted">${pct(t.pct)}</span>
        <span class="num right">${t.escalated ? `<span class="chip escalated" title="Escalated">${t.escalated} esc</span>` : `<span class="muted">${money(t.spend)}</span>`}</span>
      </div>`).join("");
    tiersEl.querySelectorAll(".bar > span").forEach((el) => {
      el.style.width = `${el.dataset.w}%`;
      el.style.setProperty("--c", el.dataset.c);
    });
  }

  const chartEl = document.getElementById("ov-chart");
  chartEl.innerHTML = s.request_count ? renderChart(s) : emptyState("The chart fills in as requests are routed.");
  document.getElementById("ov-baseline").textContent = s.pricing.baseline_explained;

  const spendEl = document.getElementById("ov-spend");
  spendEl.innerHTML = s.spend_by_model.length
    ? `<div class="table-wrap"><table class="data">
        <thead><tr><th>Model</th><th>Provider</th><th class="num">Requests</th><th class="num">Spend</th><th class="num">Premium baseline</th><th class="num">Avg latency</th></tr></thead>
        <tbody>${s.spend_by_model.map((m) => `<tr>
          <td class="mono">${esc(m.model)} ${m.simulated ? '<span class="chip sim">sim</span>' : ""}</td>
          <td>${esc(m.provider)}</td>
          <td class="num">${int(m.requests)}</td>
          <td class="num">${money(m.spend)}</td>
          <td class="num muted">${money(m.baseline)}</td>
          <td class="num">${ms(m.avg_latency_ms)}</td></tr>`).join("")}</tbody></table></div>`
    : emptyState("No spend recorded in this range.");

  const evEl = document.getElementById("ov-events");
  evEl.innerHTML = s.recent.length
    ? `<ul class="events">${s.recent.map((r) => `
        <li>
          <span class="t">${esc(timeShort(r.ts))}</span>
          <button class="linkish id" type="button" data-id="${r.id}" aria-label="Open request ${r.id}">#${r.id}</button>
          <span class="m">${tierChip(r.tier)} ${esc(r.model)} <span class="muted">${esc(ms(r.latency_ms))}</span></span>
          ${flagChips(r)}
        </li>`).join("")}</ul>`
    : emptyState("No events in this range.");
  evEl.querySelectorAll("button[data-id]").forEach((b) => b.addEventListener("click", () => {
    location.hash = `#/logs?id=${b.dataset.id}`;
  }));
}

function fillProviders(p, stats, reason) {
  const el = document.getElementById("ov-providers");
  if (!p) {
    el.innerHTML = errorState(`Could not load providers: ${reason ? reason.message : "unknown error"}`);
    return;
  }
  const counts = {};
  (stats?.spend_by_model || []).forEach((m) => { counts[m.provider] = (counts[m.provider] || 0) + m.requests; });
  const rows = p.providers.filter((x) => !x.simulated || x.tier === "medium").map((x) => {
    const name = x.simulated ? "simulated" : x.name;
    const status = x.simulated
      ? '<span class="chip sim">always on</span>'
      : x.available ? '<span class="chip ok">available</span>' : '<span class="chip neutral">off</span>';
    const model = x.simulated ? "sim-small / mid / large" : x.model;
    const tier = x.simulated ? '<span class="muted">all</span>' : tierChip(x.tier);
    return `<tr><td>${esc(name)}</td><td>${tier}</td><td class="mono">${esc(model)}</td><td>${status}</td><td class="num">${int(counts[name] || 0)}</td></tr>`;
  });
  const routing = p.routing.map((r) => {
    let kind = '<span class="chip ok">preferred</span>';
    let title = "";
    if (r.fallback) { kind = '<span class="chip warn">fallback</span>'; title = r.fallback_reason || ""; }
    else if (r.route_note) { kind = '<span class="chip neutral">configured route</span>'; title = r.route_note; }
    return `<tr><td>${tierChip(r.tier)}</td><td colspan="4" class="small" title="${esc(title)}">
      preferred <span class="mono">${esc(r.preferred)}</span> &rarr; now <span class="mono">${esc(r.active_provider)} (${esc(r.active_model)})</span>
      ${kind}${r.simulated ? ' <span class="chip sim">simulated</span>' : ""}</td></tr>`;
  });
  el.innerHTML = `<div class="table-wrap"><table class="data">
    <thead><tr><th>Provider</th><th>Tier</th><th>Model</th><th>Status</th><th class="num">Requests</th></tr></thead>
    <tbody>${rows.join("")}</tbody>
    <thead><tr><th colspan="5">Current routing</th></tr></thead>
    <tbody>${routing.join("")}</tbody></table></div>`;
}

async function loadEval() {
  const el = document.getElementById("ov-eval");
  if (!el) return;
  let data;
  try {
    data = await api("/eval/latest");
  } catch (err) {
    el.innerHTML = errorState(`Could not load the eval result: ${err.message}`);
    return;
  }
  if (!document.body.contains(el)) return; // view changed while loading
  const done = data.latest_finished;
  const running = data.running || (data.latest && data.latest.status === "running");
  const failed = data.latest && data.latest.status === "error" && (!done || data.latest.id > done.id) ? data.latest : null;
  let body;
  if (done) {
    const demo = done.simulated_demo ? '<span class="chip sim">simulated demonstration</span>' : '<span class="chip ok">real providers</span>';
    const method = done.method === "llm_judge" ? "LLM judge" : "Deterministic similarity";
    const headline = `${Math.round(done.savings_pct)}% saved at ${Math.round(done.quality_retained)}% quality retained`;
    body = `
      <div class="headline">${esc(headline)}</div>${demo}
      <div class="meta">${esc(method)}: ${esc(done.judge)}. Reference: <span class="mono">${esc(done.reference_provider)} (${esc(done.reference_model)})</span>.
        ${int(done.n)} prompts, ${esc(dateTime(done.finished_ts || done.ts))}. Savings are estimates against the hypothetical premium price.</div>`;
  } else if (running) {
    body = `<div class="meta">The first eval is running in the background. This panel updates when it finishes.</div>`;
  } else {
    body = `<div class="meta">No eval has run yet.</div>`;
  }
  if (failed) body += `<div class="note error">Last eval failed: ${esc(failed.error || "unknown error")}</div>`;
  const btn = running
    ? `<button class="btn" type="button" disabled>${icon("progress_activity", "..")}Running</button>`
    : `<button class="btn" type="button" id="ov-run-eval">${icon("science", "EV")}Run eval</button>`;
  el.innerHTML = `<div class="eval-strip">${body}${btn}</div>`;
  document.getElementById("ov-run-eval")?.addEventListener("click", async (e) => {
    e.currentTarget.disabled = true;
    try {
      await api("/eval/run", { method: "POST" });
      toast("Quality eval started. It runs in the background.");
    } catch (err) {
      toast(`Could not start the eval: ${err.message}`, true);
    }
    loadEval();
  });
  clearTimeout(evalTimer);
  if (running) evalTimer = setTimeout(loadEval, 4000);
}

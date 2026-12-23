// Request log: dense filterable table plus a detail drawer with classifier features.
import {
  api, esc, money, ms, pct, int, tierChip, flagChips, loading, emptyState, errorState, dateTime, state, icon,
  attemptResult, routeNotes,
} from "../util.js";

export const title = "Request log";

const filters = { tier: "", model: "", simulated: "", escalated: "", page: 1 };
let lastFocus = null;

export function destroy() {
  closeDrawer();
}

export async function render(root, ctx) {
  root.innerHTML = `
    <section class="panel" aria-labelledby="lg-h">
      <div class="panel-head"><h2 id="lg-h">Requests</h2><span class="hint" id="lg-count"></span></div>
      <form class="filters" id="lg-filters">
        <div class="field"><label for="f-tier">Tier</label>
          <select id="f-tier" name="tier"><option value="">All tiers</option><option>simple</option><option>medium</option><option>complex</option></select></div>
        <div class="field"><label for="f-model">Model</label>
          <select id="f-model" name="model" class="mono"><option value="">All models</option></select></div>
        <div class="field"><label for="f-sim">Simulated</label>
          <select id="f-sim" name="simulated"><option value="">Any</option><option value="true">Simulated only</option><option value="false">Real only</option></select></div>
        <div class="field"><label for="f-esc">Escalated</label>
          <select id="f-esc" name="escalated"><option value="">Any</option><option value="true">Escalated</option><option value="false">Not escalated</option></select></div>
        <button class="btn btn-small btn-ghost" type="reset">Clear filters</button>
      </form>
      <div id="lg-table">${loading(6)}</div>
    </section>`;

  const form = document.getElementById("lg-filters");
  const fields = form.elements;
  fields.namedItem("tier").value = filters.tier;
  fields.namedItem("simulated").value = filters.simulated;
  fields.namedItem("escalated").value = filters.escalated;
  form.addEventListener("change", () => {
    filters.tier = fields.namedItem("tier").value;
    filters.model = fields.namedItem("model").value;
    filters.simulated = fields.namedItem("simulated").value;
    filters.escalated = fields.namedItem("escalated").value;
    filters.page = 1;
    load();
  });
  form.addEventListener("reset", () => {
    Object.assign(filters, { tier: "", model: "", simulated: "", escalated: "", page: 1 });
    setTimeout(load, 0);
  });
  await load();
  const id = new URLSearchParams(ctx.query).get("id");
  if (id) openDrawer(Number(id));
}

function queryString() {
  const q = new URLSearchParams({ page: filters.page, page_size: 25, range: state.range });
  for (const k of ["tier", "model", "simulated", "escalated"]) if (filters[k]) q.set(k, filters[k]);
  return q.toString();
}

async function load() {
  const el = document.getElementById("lg-table");
  if (!el) return;
  let data;
  try {
    data = await api(`/logs?${queryString()}`);
  } catch (err) {
    el.innerHTML = errorState(`Could not load the log: ${err.message}`, "lg-retry");
    document.getElementById("lg-retry")?.addEventListener("click", load);
    return;
  }
  if (!document.body.contains(el)) return; // view changed while loading
  const modelSel = document.getElementById("f-model");
  if (modelSel && modelSel.options.length <= 1) {
    data.models.forEach((m) => modelSel.add(new Option(m, m)));
  }
  if (modelSel) modelSel.value = filters.model;
  document.getElementById("lg-count").textContent = `${int(data.total)} requests in the last ${state.range}`;

  if (!data.items.length) {
    el.innerHTML = emptyState("No requests match these filters in this time range.");
    return;
  }
  el.innerHTML = `
    <div class="table-wrap"><table class="data">
      <caption class="sr-only">Routed requests. Select a row to open its details.</caption>
      <thead><tr><th class="num">ID</th><th>Time</th><th>Tier</th><th>Model</th><th class="num">Conf.</th><th class="num">Latency</th><th class="num">Tokens in/out</th><th class="num">Cost</th><th>Flags</th><th>Prompt</th></tr></thead>
      <tbody>${data.items.map((r) => `
        <tr class="clickable" tabindex="0" data-id="${r.id}" aria-label="Request ${r.id}, ${esc(r.tier)}, ${esc(r.model)}">
          <td class="num mono">${r.id}</td>
          <td class="mono nowrap">${esc(dateTime(r.ts))}</td>
          <td>${tierChip(r.tier)}</td>
          <td class="mono nowrap">${esc(r.model)}</td>
          <td class="num">${pct((r.confidence || 0) * 100)}</td>
          <td class="num">${ms(r.latency_ms)}</td>
          <td class="num">${int(r.tokens_in)}/${int(r.tokens_out)}</td>
          <td class="num">${money(r.est_cost)}</td>
          <td>${flagChips(r)}</td>
          <td class="prompt-cell" title="${esc(r.prompt)}">${esc(r.prompt)}</td>
        </tr>`).join("")}</tbody>
    </table></div>
    <div class="pager">
      <span>Page ${data.page} of ${data.pages}</span><span class="spacer"></span>
      <button class="btn btn-small" type="button" id="pg-prev" ${data.page <= 1 ? "disabled" : ""}>${icon("chevron_left", "<")}Previous</button>
      <button class="btn btn-small" type="button" id="pg-next" ${data.page >= data.pages ? "disabled" : ""}>Next${icon("chevron_right", ">")}</button>
    </div>`;
  el.querySelectorAll("tr.clickable").forEach((tr) => {
    tr.addEventListener("click", () => openDrawer(Number(tr.dataset.id)));
    tr.addEventListener("keydown", (e) => {
      if (e.key === "Enter" || e.key === " ") { e.preventDefault(); openDrawer(Number(tr.dataset.id)); }
    });
  });
  document.getElementById("pg-prev")?.addEventListener("click", () => { filters.page -= 1; load(); });
  document.getElementById("pg-next")?.addEventListener("click", () => { filters.page += 1; load(); });
}

function onKey(e) {
  if (e.key === "Escape") closeDrawer();
  if (e.key === "Tab") {
    const drawer = document.querySelector(".drawer");
    if (!drawer) return;
    const focusable = drawer.querySelectorAll("button, a[href], [tabindex='0']");
    if (!focusable.length) return;
    const first = focusable[0], last = focusable[focusable.length - 1];
    if (e.shiftKey && document.activeElement === first) { e.preventDefault(); last.focus(); }
    else if (!e.shiftKey && document.activeElement === last) { e.preventDefault(); first.focus(); }
  }
}

function closeDrawer() {
  const root = document.getElementById("drawer-root");
  if (!root || !root.innerHTML) return;
  root.innerHTML = "";
  document.removeEventListener("keydown", onKey);
  if (lastFocus && document.body.contains(lastFocus)) lastFocus.focus();
  if (location.hash.includes("?id=")) history.replaceState(null, "", "#/logs");
}

async function openDrawer(id) {
  lastFocus = document.activeElement;
  const root = document.getElementById("drawer-root");
  root.innerHTML = `
    <div class="drawer-backdrop" id="dr-bg"></div>
    <aside class="drawer" role="dialog" aria-modal="true" aria-labelledby="dr-title">
      <div class="drawer-head"><h2 id="dr-title">Request #${id}</h2>
        <button class="btn btn-small" type="button" id="dr-close" aria-label="Close details">${icon("close", "X")}</button></div>
      <div class="drawer-body" id="dr-body">${loading(6)}</div>
    </aside>`;
  document.getElementById("dr-close").addEventListener("click", closeDrawer);
  document.getElementById("dr-bg").addEventListener("click", closeDrawer);
  document.addEventListener("keydown", onKey);
  document.getElementById("dr-close").focus();

  let r;
  try {
    r = await api(`/logs/${id}`);
  } catch (err) {
    document.getElementById("dr-body").innerHTML = errorState(`Could not load request #${id}: ${err.message}`);
    return;
  }
  const features = r.features || {};
  const top = new Map((r.top_features || []).map((f) => [f.name, f]));
  const probs = r.probabilities || {};
  document.getElementById("dr-body").innerHTML = `
    <section><div class="meta-grid">
      <div><div class="label">Tier</div><div class="v">${tierChip(r.tier)}</div></div>
      <div><div class="label">Served tier</div><div class="v">${esc(r.served_tier)}</div></div>
      <div><div class="label">Classifier</div><div class="v">${esc(r.classifier_tier)} · ${pct((r.confidence || 0) * 100, 1)}</div></div>
      <div><div class="label">Provider</div><div class="v">${esc(r.provider)}</div></div>
      <div><div class="label">Model</div><div class="v">${esc(r.model)}</div></div>
      <div><div class="label">Latency</div><div class="v">${ms(r.latency_ms)}</div></div>
      <div><div class="label">Tokens in / out</div><div class="v">${int(r.tokens_in)} / ${int(r.tokens_out)}${r.tokens_estimated ? " est." : ""}</div></div>
      <div><div class="label">Est. cost</div><div class="v">${money(r.est_cost)}</div></div>
      <div><div class="label">Premium baseline</div><div class="v">${money(r.baseline_cost)}</div></div>
      <div><div class="label">Time</div><div class="v">${esc(dateTime(r.ts))}</div></div>
      <div><div class="label">Source</div><div class="v">${esc(r.source)}</div></div>
      <div><div class="label">Flags</div><div class="v">${flagChips(r)}</div></div>
    </div></section>
    ${r.error ? `<div class="note error" role="alert">${esc(r.error)}</div>` : ""}
    ${routeNotes(r).join("")}
    <section><h3 class="label">Prompt</h3><pre>${esc(r.prompt)}</pre></section>
    <section><h3 class="label">Answer</h3><pre>${esc(r.answer || "(no answer)")}</pre></section>
    <section><h3 class="label">Reasoning</h3><p class="small">${esc(r.reasoning)}</p></section>
    <section><h3 class="label">Classifier features</h3>
      <table class="data"><thead><tr><th>Feature</th><th class="num">Value</th><th class="num">Contribution</th></tr></thead>
      <tbody>${Object.entries(features).map(([k, v]) => {
        const t = top.get(k);
        return `<tr><td>${esc(t ? t.label : k.replace(/_/g, " "))}${t ? ' <span class="chip medium">top</span>' : ""}</td><td class="num">${esc(v)}</td><td class="num">${t ? (t.contribution >= 0 ? "+" : "") + t.contribution.toFixed(2) : '<span class="muted">&mdash;</span>'}</td></tr>`;
      }).join("")}</tbody></table>
      <p class="small muted">Contribution is the feature's push toward the predicted class (coefficient x scaled value). Shown for the top features.</p>
    </section>
    <section><h3 class="label">Class probabilities</h3>
      <table class="data"><tbody>${Object.entries(probs).map(([k, v]) => `<tr><td>${tierChip(k)}</td><td class="num">${pct(v * 100, 1)}</td></tr>`).join("")}</tbody></table>
    </section>
    <section><h3 class="label">Attempts</h3>
      <table class="data"><thead><tr><th>Provider / model</th><th>Tier</th><th>Result</th><th class="num">Latency</th><th class="num">Cost</th></tr></thead>
      <tbody>${(r.attempts || []).map((a) => `<tr><td class="mono">${esc(a.provider)} · ${esc(a.model)}</td><td>${tierChip(a.tier)}</td>
        <td>${attemptResult(a)}</td>
        <td class="num">${ms(a.latency_ms)}</td><td class="num">${money(a.cost)}</td></tr>`).join("")}</tbody></table>
    </section>`;
}

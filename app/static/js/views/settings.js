// Providers & settings: provider status with Test buttons, and the settings form.
import { api, esc, tierChip, loading, errorState, toast, icon } from "../util.js";

export const title = "Providers & settings";

const ADMIN_KEY = "switchone.adminToken";

export function destroy() {}

export async function render(root, ctx) {
  root.innerHTML = `
    <section class="panel" aria-labelledby="st-prov-h">
      <div class="panel-head"><h2 id="st-prov-h">Providers</h2><span class="hint">Each tier prefers one provider and falls back to the next available one</span></div>
      <div id="st-providers">${loading(4)}</div>
    </section>
    <div id="st-form-wrap">${loading(8)}</div>`;

  const [prov, settings] = await Promise.allSettled([ctx.getProviders(true), api("/settings")]);
  const provEl = document.getElementById("st-providers");
  if (!provEl) return; // navigated away while loading
  if (prov.status === "fulfilled") renderProviders(provEl, prov.value);
  else provEl.innerHTML = errorState(`Could not load providers: ${prov.reason.message}`);

  const wrap = document.getElementById("st-form-wrap");
  if (settings.status === "fulfilled") renderForm(wrap, settings.value, ctx);
  else wrap.innerHTML = `<section class="panel">${errorState(`Could not load settings: ${settings.reason.message}`)}</section>`;
}

function statusChip(p) {
  if (p.simulated) return '<span class="chip sim">simulated</span>';
  if (p.available) return '<span class="chip ok">available</span>';
  return p.configured
    ? '<span class="chip warn">set up, unavailable</span>'
    : '<span class="chip neutral">not set up</span>';
}

function renderProviders(el, data) {
  const list = data.providers.filter((p) => !p.simulated || p.tier === "medium");
  el.innerHTML = `<div class="provider-grid">${list.map((p) => {
    const name = p.simulated ? "simulated" : p.name;
    const title = p.simulated ? "Simulated (sim-small, sim-mid, sim-large)" : p.label;
    const tier = p.simulated ? '<span class="chip neutral">all tiers</span>' : tierChip(p.tier);
    return `<div class="provider-card">
      <div class="row"><h3>${esc(title)}</h3>${tier}${statusChip(p)}</div>
      <p class="mono small">${esc(p.simulated ? "template answers, no network" : p.model)}</p>
      <p>${esc(p.reason)}</p>
      <p class="muted">${esc(p.how_to_enable)}</p>
      <button class="btn btn-small" type="button" data-test="${esc(name)}">${icon("network_check", "OK?")}Test connection</button>
      <div class="test-result" id="test-${esc(name)}" aria-live="polite"></div>
    </div>`;
  }).join("")}</div>
  ${data.on_render ? '<div class="panel-foot">Running on Render: only the simulated provider and Gemini (with a key) can work here. Ollama needs a local Ollama server on the same machine.</div>' : ""}`;
  el.querySelectorAll("button[data-test]").forEach((b) => b.addEventListener("click", () => testProvider(b)));
}

async function testProvider(btn) {
  const name = btn.dataset.test;
  const out = document.getElementById(`test-${name}`);
  btn.disabled = true;
  out.className = "test-result";
  out.textContent = "Testing...";
  try {
    const r = await api(`/providers/test/${encodeURIComponent(name)}`, { method: "POST", timeoutMs: 45000 });
    out.className = `test-result ${r.ok ? "ok" : "err"}`;
    out.textContent = `${r.ok ? "OK" : "Failed"} (${Math.round(r.latency_ms)} ms): ${r.message}`;
  } catch (err) {
    out.className = "test-result err";
    out.textContent = `Failed: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

function keyField(id, label, s, help) {
  const isSet = s[`${id}_set`];
  return `<div class="field">
    <label for="${id}">${label}</label>
    <div class="key-input">
      <input type="password" id="${id}" name="${id}" autocomplete="off" spellcheck="false" class="mono"
        placeholder="${isSet ? `Saved (${esc(s[id])}). Type to replace.` : "Not set"}">
      <button class="btn btn-small btn-danger" type="button" data-clear="${id}" ${isSet ? "" : "disabled"}>Clear</button>
    </div>
    <span class="help">${help}</span>
  </div>`;
}

function modelField(provider, id, value, help) {
  return `<div class="field"><label for="${id}">Model name</label>
    <div class="key-input">
      <input type="text" id="${id}" name="${id}" class="mono" value="${esc(value)}" autocomplete="off" spellcheck="false" required>
      <button class="btn btn-small" type="button" data-test-model="${provider}" aria-describedby="tm-${provider}">${icon("bolt", "T")}Test model</button>
    </div>
    <span class="help">${help}</span>
    <div class="test-result" id="tm-${provider}" aria-live="polite"></div>
  </div>`;
}

async function testModel(btn, form) {
  const provider = btn.dataset.testModel;
  const out = document.getElementById(`tm-${provider}`);
  const val = (name) => (form.elements.namedItem(name) ? form.elements.namedItem(name).value.trim() : "");
  const body = { model: val(`${provider}_model`) };
  if (provider === "ollama") body.url = val("ollama_url") || null;
  if (provider === "gemini" && val("gemini_api_key")) body.api_key = val("gemini_api_key");
  if (provider === "premium") {
    body.premium_provider = val("premium_provider");
    body.url = val("premium_base_url") || null;
    if (val("premium_api_key")) body.api_key = val("premium_api_key");
  }
  btn.disabled = true;
  out.className = "test-result";
  out.textContent = `Sending one tiny request to ${body.model || "(empty)"}...`;
  try {
    const r = await api(`/providers/test-model/${provider}`, { method: "POST", body, timeoutMs: 60000 });
    out.className = `test-result ${r.ok ? "ok" : "err"}`;
    const status = r.status ? `HTTP ${r.status}` : "no HTTP response";
    // Show the provider's own error text verbatim when there is one.
    out.textContent = r.ok
      ? `OK (${Math.round(r.latency_ms)} ms): ${r.message}`
      : `Failed (${status}, ${Math.round(r.latency_ms)} ms): ${r.provider_message || r.message}`
        + (r.model_error ? " The model name looks wrong; routing will skip this provider until it is fixed." : "");
  } catch (err) {
    out.className = "test-result err";
    out.textContent = `Failed: ${err.message}`;
  } finally {
    btn.disabled = false;
  }
}

function renderForm(wrap, s, ctx) {
  wrap.innerHTML = `
    <form id="st-form" novalidate>
      <div class="form-grid">
        <section class="panel" aria-labelledby="st-ol-h">
          <div class="panel-head"><h2 id="st-ol-h">Ollama</h2>${tierChip("simple")}</div>
          <div class="panel-body">
            <div class="field"><label for="ollama_url">Ollama URL</label>
              <input type="url" id="ollama_url" name="ollama_url" class="mono" value="${esc(s.ollama_url)}">
              <span class="help">Default http://localhost:11434. Detected automatically; no key needed.</span></div>
            ${modelField("ollama", "ollama_model", s.ollama_model, `Any model you have pulled, e.g. llama3.2:1b. Install with <code>ollama pull &lt;name&gt;</code>.`)}
          </div>
        </section>
        <section class="panel" aria-labelledby="st-gm-h">
          <div class="panel-head"><h2 id="st-gm-h">Gemini</h2>${tierChip("medium")}</div>
          <div class="panel-body">
            ${keyField("gemini_api_key", "API key", s, "Free key from Google AI Studio (aistudio.google.com). Sent only in the x-goog-api-key header.")}
            ${modelField("gemini", "gemini_model", s.gemini_model, "gemini-3.8-flash has a free tier (rate-limited). Letters, digits, '-', '.' and '_' only.")}
          </div>
        </section>
        <section class="panel" aria-labelledby="st-pr-h">
          <div class="panel-head"><h2 id="st-pr-h">Premium</h2>${tierChip("complex")}<span class="chip neutral">opt-in</span></div>
          <div class="panel-body">
            <div class="field"><label for="premium_provider">API family</label>
              <select id="premium_provider" name="premium_provider">
                <option value="openai" ${s.premium_provider === "openai" ? "selected" : ""}>OpenAI-compatible</option>
                <option value="anthropic" ${s.premium_provider === "anthropic" ? "selected" : ""}>Anthropic</option>
              </select></div>
            ${modelField("premium", "premium_model", s.premium_model, "The exact model id your provider uses. Test model uses the family, base URL and key shown here, saved or not.")}
            <div class="field"><label for="premium_base_url">Base URL</label>
              <input type="url" id="premium_base_url" name="premium_base_url" class="mono" value="${esc(s.premium_base_url)}" placeholder="${esc(s.premium_effective_base_url)}">
              <span class="help">Leave empty for the family default. Any OpenAI-compatible endpoint works with the OpenAI family.</span></div>
            ${keyField("premium_api_key", "API key", s, "Premium stays disabled until a key is saved. Calls are billed by your provider.")}
          </div>
        </section>
        <section class="panel" aria-labelledby="st-rt-h">
          <div class="panel-head"><h2 id="st-rt-h">Routing</h2></div>
          <div class="panel-body">
            <div class="field"><label for="request_timeout_s">Provider timeout (seconds)</label>
              <input type="number" id="request_timeout_s" name="request_timeout_s" min="1" max="300" step="1" value="${esc(s.request_timeout_s)}">
              <span class="help">A call slower than this counts as failed and is retried once, one tier up.</span></div>
            <div class="field-row">
              <div class="field"><label for="low_confidence_threshold">Low-confidence threshold</label>
                <input type="number" id="low_confidence_threshold" name="low_confidence_threshold" min="0.34" max="0.99" step="0.01" value="${esc(s.low_confidence_threshold)}">
                <span class="help">Below this, route one tier up.</span></div>
              <div class="field"><label for="min_answer_chars">Minimum answer length</label>
                <input type="number" id="min_answer_chars" name="min_answer_chars" min="0" max="500" step="1" value="${esc(s.min_answer_chars)}">
                <span class="help">Shorter answers trigger an escalation.</span></div>
            </div>
          </div>
        </section>
        <section class="panel" aria-labelledby="st-pc-h">
          <div class="panel-head"><h2 id="st-pc-h">Premium price assumption</h2><span class="chip neutral">estimate</span></div>
          <div class="panel-body">
            <div class="field-row">
              <div class="field"><label for="premium_price_in">Input, USD per 1M tokens</label>
                <input type="number" id="premium_price_in" name="premium_price_in" min="0" step="0.01" value="${esc(s.premium_price_in)}"></div>
              <div class="field"><label for="premium_price_out">Output, USD per 1M tokens</label>
                <input type="number" id="premium_price_out" name="premium_price_out" min="0" step="0.01" value="${esc(s.premium_price_out)}"></div>
            </div>
            <p class="small muted">This hypothetical price is the savings baseline: every request's tokens are also priced as if a premium model had answered. It is also used to cost real premium calls. Other prices live in <code>app/prices.py</code> and are estimates.</p>
          </div>
        </section>
        <section class="panel" aria-labelledby="st-sc-h">
          <div class="panel-head"><h2 id="st-sc-h">Storage</h2></div>
          <div class="panel-body">
            <p class="small">${esc(s.storage_note)} Keys are never returned by the API (only the last 4 characters) and never written to logs.</p>
            ${s.admin_token_required ? `<div class="field"><label for="admin_token">Admin token</label>
              <input type="password" id="admin_token" autocomplete="off" class="mono" value="${esc(sessionStorage.getItem(ADMIN_KEY) || "")}">
              <span class="help">This deployment requires SWITCHONE_ADMIN_TOKEN to change settings. Kept in this browser tab only.</span></div>` : ""}
          </div>
        </section>
      </div>
      <section class="panel"><div class="save-bar">
        <button class="btn btn-primary" type="submit" id="st-save">${icon("save", "OK")}<span>Save settings</span></button>
        <span id="st-status" class="small" role="status" aria-live="polite"></span>
      </div></section>
    </form>`;

  const form = document.getElementById("st-form");
  const initial = { ...s };
  const pending = {};

  form.querySelectorAll("button[data-test-model]").forEach((b) => b.addEventListener("click", () => testModel(b, form)));

  form.querySelectorAll("button[data-clear]").forEach((b) => b.addEventListener("click", () => {
    const id = b.dataset.clear;
    pending[id] = "";
    const input = document.getElementById(id);
    input.value = "";
    input.placeholder = "Will be cleared when you save";
    b.disabled = true;
  }));

  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const status = document.getElementById("st-status");
    const body = { ...pending };
    for (const name of ["ollama_model", "gemini_model", "premium_model"]) {
      if (!form.elements[name].value.trim()) {
        status.className = "small test-result err";
        status.textContent = `Enter a ${name.split("_")[0]} model name (it cannot be empty).`;
        form.elements[name].focus();
        return;
      }
    }
    for (const name of ["ollama_url", "ollama_model", "gemini_model", "premium_provider", "premium_model", "premium_base_url"]) {
      const v = form.elements[name].value.trim();
      if (v !== String(initial[name] ?? "")) body[name] = v;
    }
    for (const name of ["request_timeout_s", "low_confidence_threshold", "min_answer_chars", "premium_price_in", "premium_price_out"]) {
      const raw = form.elements[name].value;
      if (raw === "" || Number.isNaN(Number(raw))) {
        status.className = "small test-result err";
        status.textContent = `Enter a number for ${name.replace(/_/g, " ")}.`;
        form.elements[name].focus();
        return;
      }
      if (Number(raw) !== Number(initial[name])) body[name] = Number(raw);
    }
    for (const name of ["gemini_api_key", "premium_api_key"]) {
      const v = form.elements[name].value.trim();
      if (v) body[name] = v;
    }
    if (!Object.keys(body).length) {
      status.className = "small muted";
      status.textContent = "Nothing changed.";
      return;
    }
    const headers = {};
    const tokenInput = document.getElementById("admin_token");
    if (tokenInput && tokenInput.value) {
      sessionStorage.setItem(ADMIN_KEY, tokenInput.value);
      headers["X-Admin-Token"] = tokenInput.value;
    }
    const btn = document.getElementById("st-save");
    btn.disabled = true;
    status.className = "small muted";
    status.textContent = "Saving...";
    try {
      const res = await api("/settings", { method: "PUT", body, headers });
      toast(res.changed.length ? `Saved: ${res.changed.join(", ").replace(/_/g, " ")}` : "Saved. No values changed.");
      await ctx.refreshShell();
      ctx.rerender();
    } catch (err) {
      status.className = "small test-result err";
      status.textContent = `Could not save: ${err.message}`;
      btn.disabled = false;
    }
  });
}

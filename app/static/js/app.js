// SwitchOne dashboard shell: hash router, top bar, sidebar status, range control, notices.
import { api, esc, ms, state, toast, applyIconFallback } from "./util.js";
import * as overview from "./views/overview.js";
import * as playground from "./views/playground.js";
import * as logs from "./views/logs.js";
import * as settings from "./views/settings.js";

const VIEWS = { overview, playground, logs, settings };
const APP = "SwitchOne";
let current = null;
let providersCache = { at: 0, data: null };

async function getProviders(force = false) {
  if (!force && providersCache.data && Date.now() - providersCache.at < 10000) return providersCache.data;
  const data = await api("/providers");
  providersCache = { at: Date.now(), data };
  state.providers = data;
  renderProviderStatus(data);
  return data;
}

function parseHash() {
  const raw = location.hash.replace(/^#\/?/, "");
  const [path, query = ""] = raw.split("?");
  return { name: VIEWS[path] ? path : "overview", query };
}

const ctx = {
  getProviders,
  rerender: () => route(true),
  refreshShell: async () => { await Promise.allSettled([getProviders(true), refreshHealth()]); },
  query: "",
};

let navToken = 0;

async function route() {
  const token = ++navToken;
  const { name, query } = parseHash();
  const view = VIEWS[name];
  if (current && current.destroy) current.destroy();
  current = view;
  ctx.query = query;
  document.getElementById("view-title").textContent = view.title;
  document.title = `${view.title} · ${APP}`;
  document.querySelectorAll(".nav-item").forEach((a) => {
    if (a.dataset.view === name) a.setAttribute("aria-current", "page");
    else a.removeAttribute("aria-current");
  });
  const root = document.getElementById("view-root");
  try {
    await view.render(root, ctx);
  } catch (err) {
    // Ignore errors from a render the user already navigated away from.
    if (token !== navToken) return;
    root.innerHTML = `<div class="panel"><div class="state error" role="alert">Something went wrong rendering this view: ${esc(err.message)}</div></div>`;
  }
}

function setRange(range) {
  state.range = range;
  localStorage.setItem("switchone.range", range);
  document.querySelectorAll("#range-control button").forEach((b) => {
    b.setAttribute("aria-checked", String(b.dataset.range === range));
    b.tabIndex = b.dataset.range === range ? 0 : -1;
  });
  document.getElementById("export-csv").href = `/logs/export?range=${range}`;
}

function initRangeControl() {
  const group = document.getElementById("range-control");
  const buttons = [...group.querySelectorAll("button")];
  buttons.forEach((b, i) => {
    b.addEventListener("click", () => {
      if (state.range === b.dataset.range) return;
      setRange(b.dataset.range);
      route();
    });
    b.addEventListener("keydown", (e) => {
      if (e.key !== "ArrowRight" && e.key !== "ArrowLeft") return;
      e.preventDefault();
      const next = buttons[(i + (e.key === "ArrowRight" ? 1 : buttons.length - 1)) % buttons.length];
      next.focus();
      next.click();
    });
  });
  setRange(["24h", "7d", "30d"].includes(state.range) ? state.range : "24h");
}

function renderProviderStatus(data) {
  const list = document.getElementById("status-providers");
  const real = data.providers.filter((p) => !p.simulated);
  list.innerHTML = real.map((p) => `
    <li><span class="dot ${p.available ? "ok" : "off"}" aria-hidden="true"></span>
      <span class="name">${esc(p.name)}</span><span class="state">${p.available ? "on" : "off"}</span></li>`).join("")
    + `<li><span class="dot warn" aria-hidden="true"></span><span class="name">simulated</span><span class="state">on</span></li>`;
  document.getElementById("status-p95").textContent = data.p95_latency_ms_24h ? ms(data.p95_latency_ms_24h) : "\u2014";

  const chip = document.getElementById("mode-chip");
  if (data.only_simulated) {
    chip.className = "chip sim";
    chip.textContent = "Simulated mode";
    chip.title = "No real provider is configured. Answers are labelled templates.";
  } else {
    chip.className = "chip ok";
    chip.textContent = `${real.filter((p) => p.available).length} real provider${real.filter((p) => p.available).length === 1 ? "" : "s"}`;
    chip.title = "";
  }
  renderNotices();
}

function renderNotices() {
  const el = document.getElementById("notices");
  const items = [];
  const h = state.health;
  if (h && h.seeding) items.push({ level: "warn", text: "Seeding sample traffic (labelled seed, backdated over 30 days)" });
  if (h && h.eval_running) items.push({ level: "warn", text: "Quality eval running in the background" });
  (state.providers?.notices || []).forEach((n) => {
    let text = n.text;
    if (n.provider === "ollama" && /not detected/i.test(text)) text = "Ollama not detected";
    else if (/was rejected by the provider/i.test(text)) text = `${n.provider} model rejected, see Providers & settings`;
    items.push({ level: n.level, text, full: n.text });
  });
  if (!items.length) items.push({ level: "ok", text: "All providers configured" });
  // The strip is one line: long notices are shortened, with the full text in the tooltip.
  el.innerHTML = items.map((n) => {
    const shown = n.text.length > 110 ? `${n.text.slice(0, 107)}...` : n.text;
    return `<span class="n ${esc(n.level)}" title="${esc(n.full || n.text)}">${esc(shown)}</span>`;
  }).join("");
}

async function refreshHealth() {
  const el = document.getElementById("health");
  const text = el.querySelector(".health-text");
  try {
    const h = await api("/health", { timeoutMs: 8000 });
    state.health = h;
    el.className = `health ${h.status === "ok" ? "ok" : "warn"}`;
    text.textContent = h.status === "ok" ? "Healthy" : "Degraded";
    el.title = `Database ${h.database}. ${h.requests_logged} requests logged. Classifier CV accuracy ${h.classifier.cv_accuracy ?? "n/a"}.`;
    document.getElementById("version-tag").textContent = `v${h.version}`;
  } catch {
    state.health = null;
    el.className = "health err";
    text.textContent = "Offline";
    el.title = "The SwitchOne server is not responding.";
  }
  renderNotices();
}

function initTrafficButton() {
  const btn = document.getElementById("run-traffic");
  btn.addEventListener("click", async () => {
    btn.disabled = true;
    const label = btn.querySelector(".btn-label");
    label.textContent = "Running";
    try {
      const r = await api("/simulate-traffic", { method: "POST", body: { count: 20 }, timeoutMs: 300000 });
      const tiers = Object.entries(r.by_tier).map(([t, n]) => `${n} ${t}`).join(", ");
      toast(`Routed ${r.count} sample prompts (${tiers}). ${r.escalations} escalated, ${r.fallbacks} fallbacks.`);
      route();
    } catch (err) {
      toast(`Sample traffic failed: ${err.message}`, true);
    } finally {
      btn.disabled = false;
      label.textContent = "Run sample traffic";
    }
  });
}

function detectIconFont() {
  if (!document.fonts || !document.fonts.load) { applyIconFallback(); return; }
  const timeout = new Promise((resolve) => setTimeout(() => resolve(null), 2500));
  Promise.race([document.fonts.load('18px "Material Symbols Outlined"', "home"), timeout])
    .then((faces) => { if (!faces || !faces.length) applyIconFallback(); })
    .catch(applyIconFallback);
}

function start() {
  detectIconFont();
  initRangeControl();
  initTrafficButton();
  window.addEventListener("hashchange", route);
  if (!location.hash) history.replaceState(null, "", "#/overview");
  refreshHealth();
  getProviders(true).catch(() => {
    document.getElementById("status-providers").innerHTML = '<li class="small muted">Unavailable</li>';
  });
  route();
  setInterval(refreshHealth, 15000);
  setInterval(() => getProviders(true).catch(() => {}), 30000);
}

if (document.readyState === "loading") document.addEventListener("DOMContentLoaded", start);
else start();

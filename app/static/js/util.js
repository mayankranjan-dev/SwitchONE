// Shared helpers for the SwitchOne dashboard: API calls, escaping, formatting, icons.

export const state = {
  range: localStorage.getItem("switchone.range") || "24h",
  noIcons: false,
  providers: null,
  health: null,
};

export class ApiError extends Error {
  constructor(message, status) {
    super(message);
    this.status = status;
  }
}

/** fetch JSON with a timeout; throws ApiError with the server's detail message. */
export async function api(path, { method = "GET", body, headers = {}, timeoutMs = 60000 } = {}) {
  const ctrl = new AbortController();
  const timer = setTimeout(() => ctrl.abort(), timeoutMs);
  try {
    const res = await fetch(path, {
      method,
      headers: { Accept: "application/json", ...(body !== undefined ? { "Content-Type": "application/json" } : {}), ...headers },
      body: body !== undefined ? JSON.stringify(body) : undefined,
      signal: ctrl.signal,
    });
    const text = await res.text();
    let data = null;
    try { data = text ? JSON.parse(text) : null; } catch { data = null; }
    if (!res.ok) {
      let msg = `HTTP ${res.status}`;
      if (data && data.detail) {
        msg = Array.isArray(data.detail)
          ? data.detail.map((d) => `${(d.loc || []).slice(1).join(".") || "request"}: ${d.msg}`).join("; ")
          : String(data.detail);
      }
      throw new ApiError(msg, res.status);
    }
    return data;
  } catch (err) {
    if (err.name === "AbortError") throw new ApiError("The request timed out.", 0);
    if (err instanceof ApiError) throw err;
    throw new ApiError("Could not reach the SwitchOne server.", 0);
  } finally {
    clearTimeout(timer);
  }
}

const ESC = { "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" };
/** Escape any value for safe insertion into HTML. Used for all dynamic text. */
export function esc(value) {
  return String(value ?? "").replace(/[&<>"']/g, (c) => ESC[c]);
}

export function icon(name, fallback) {
  const text = state.noIcons ? fallback : name;
  return `<span class="ms" data-fb="${esc(fallback)}" aria-hidden="true">${esc(text)}</span>`;
}

export function money(v) {
  const n = Number(v) || 0;
  if (n === 0) return "$0.00";
  const abs = Math.abs(n);
  const digits = abs < 0.01 ? 4 : abs < 1 ? 3 : 2;
  return (n < 0 ? "-$" : "$") + abs.toFixed(digits);
}

export function ms(v) {
  const n = Number(v) || 0;
  return n >= 1000 ? `${(n / 1000).toFixed(2)} s` : `${Math.round(n)} ms`;
}

export function pct(v, digits = 0) {
  return `${(Number(v) || 0).toFixed(digits)}%`;
}

export function int(v) {
  return (Number(v) || 0).toLocaleString("en-US");
}

export function timeShort(ts) {
  const d = new Date(ts * 1000);
  return d.toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", hour12: false });
}

export function dateTime(ts) {
  const d = new Date(ts * 1000);
  return d.toLocaleString([], { month: "short", day: "numeric", hour: "2-digit", minute: "2-digit", hour12: false });
}

export function ago(ts) {
  const s = Math.max(0, Date.now() / 1000 - ts);
  if (s < 60) return `${Math.round(s)}s ago`;
  if (s < 3600) return `${Math.round(s / 60)}m ago`;
  if (s < 86400) return `${Math.round(s / 3600)}h ago`;
  return `${Math.round(s / 86400)}d ago`;
}

export const TIER_LABEL = { simple: "Simple", medium: "Medium", complex: "Complex" };

export function tierChip(tier) {
  return `<span class="chip ${esc(tier)}">${esc(tier)}</span>`;
}

export function flagChips(r) {
  const out = [];
  if (r.escalated) out.push('<span class="chip escalated">escalated</span>');
  if (r.fallback_used) out.push('<span class="chip warn">fallback</span>');
  if (r.simulated) out.push('<span class="chip sim">simulated</span>');
  if (r.error) out.push('<span class="chip err">error</span>');
  if (r.source === "seed") out.push('<span class="chip neutral">seed</span>');
  return out.length ? `<span class="flags">${out.join("")}</span>` : '<span class="muted">&mdash;</span>';
}

/** Result cell for one provider attempt: ok, failed (with error), or model rejected (degraded). */
export function attemptResult(a) {
  if (a.ok) return '<span class="chip ok">ok</span>';
  const detail = a.provider_message || a.error || "";
  const chip = a.degraded
    ? '<span class="chip warn">model rejected</span>'
    : '<span class="chip err">failed</span>';
  return `${chip} <span class="small muted">${esc(detail)}</span>`;
}

/** Info/fallback/escalation notes shared by the Playground and the log drawer. */
export function routeNotes(r) {
  const notes = [];
  if (r.route_note) notes.push(`<div class="note info"><strong>Route.</strong> ${esc(r.route_note)}</div>`);
  if (r.fallback_used) notes.push(`<div class="note fallback"><strong>Fallback.</strong> ${esc(r.fallback_reason)}</div>`);
  if (r.escalated) notes.push(`<div class="note escalated"><strong>Escalation.</strong> ${esc(r.escalation_reason)}</div>`);
  return notes;
}

export function loading(lines = 3) {
  return `<div class="panel-body" aria-busy="true"><span class="sr-only">Loading</span>${'<div class="skeleton"></div>'.repeat(lines)}</div>`;
}

export function emptyState(text) {
  return `<div class="state">${esc(text)}</div>`;
}

export function errorState(text, retryId) {
  const retry = retryId ? ` <button class="btn btn-small" type="button" id="${esc(retryId)}">Retry</button>` : "";
  return `<div class="state error" role="alert">${esc(text)}${retry}</div>`;
}

let toastTimer = null;
export function toast(message, isError = false) {
  const el = document.getElementById("toast");
  el.textContent = message;
  el.className = isError ? "toast err" : "toast";
  el.hidden = false;
  clearTimeout(toastTimer);
  toastTimer = setTimeout(() => { el.hidden = true; }, 6000);
}

/** Replace Material Symbols ligatures with short text when the icon font is not available. */
export function applyIconFallback() {
  state.noIcons = true;
  document.documentElement.classList.add("no-icon-font");
  document.querySelectorAll(".ms[data-fb]").forEach((el) => { el.textContent = el.dataset.fb; });
}

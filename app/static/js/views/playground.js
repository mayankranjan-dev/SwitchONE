// Playground: send one prompt and see the routing decision, answer, cost and latency.
import { api, esc, money, ms, pct, int, tierChip, icon, emptyState, attemptResult, routeNotes } from "../util.js";

export const title = "Playground";

const EXAMPLES = [
  { label: "Simple", text: "What is the capital of Australia?" },
  { label: "Medium", text: "Write a Python function that checks whether a string is a palindrome." },
  { label: "Complex", text: "Design a rate-limited public API for a payments service, covering authentication, idempotency keys, retries, and the trade-offs between consistency and latency." },
];

let lastPrompt = "";

export function destroy() {}

export async function render(root) {
  root.innerHTML = `
    <div class="workspace">
      <div class="col">
        <section class="panel" aria-labelledby="pg-prompt-h">
          <div class="panel-head"><h2 id="pg-prompt-h">Prompt</h2><span class="hint">Routing is decided locally by the classifier, before any provider is called</span></div>
          <form class="panel-body" id="pg-form">
            <div class="field">
              <label for="pg-input">Your prompt</label>
              <textarea id="pg-input" maxlength="20000" required placeholder="Ask anything. Short factual questions go to the free tier; multi-part design or analysis goes up.">${esc(lastPrompt)}</textarea>
              <span class="help">Press <kbd>Ctrl</kbd> + <kbd>Enter</kbd> to send. Up to 20,000 characters.</span>
            </div>
            <div class="examples" role="group" aria-label="Example prompts">
              ${EXAMPLES.map((e, i) => `<button class="btn btn-small" type="button" data-ex="${i}">${esc(e.label)} example</button>`).join("")}
              <div class="spacer"></div>
              <button class="btn btn-primary" type="submit" id="pg-submit">${icon("send", ">")}<span>Route prompt</span></button>
            </div>
          </form>
        </section>
        <section class="panel" aria-labelledby="pg-answer-h">
          <div class="panel-head"><h2 id="pg-answer-h">Answer</h2><div class="spacer"></div><span id="pg-answer-meta"></span></div>
          <div id="pg-answer" aria-live="polite">${emptyState("The answer appears here.")}</div>
        </section>
      </div>
      <div class="col">
        <section class="panel" aria-labelledby="pg-dec-h">
          <div class="panel-head"><h2 id="pg-dec-h">Routing decision</h2></div>
          <div id="pg-decision">${emptyState("Send a prompt to see the tier, confidence and the features that drove it.")}</div>
        </section>
        <section class="panel" aria-labelledby="pg-cost-h">
          <div class="panel-head"><h2 id="pg-cost-h">Cost and latency</h2><span class="hint">Estimates</span></div>
          <div id="pg-cost">${emptyState("No request yet.")}</div>
        </section>
        <section class="panel" aria-labelledby="pg-notes-h">
          <div class="panel-head"><h2 id="pg-notes-h">Escalation and fallback</h2></div>
          <div id="pg-notes">${emptyState("Notes about retries and fallbacks show here.")}</div>
        </section>
      </div>
    </div>`;

  const form = document.getElementById("pg-form");
  const input = document.getElementById("pg-input");
  root.querySelectorAll("button[data-ex]").forEach((b) => b.addEventListener("click", () => {
    input.value = EXAMPLES[Number(b.dataset.ex)].text;
    input.focus();
  }));
  input.addEventListener("keydown", (e) => {
    if (e.key === "Enter" && (e.ctrlKey || e.metaKey)) {
      e.preventDefault();
      form.requestSubmit();
    }
  });
  form.addEventListener("submit", async (e) => {
    e.preventDefault();
    const prompt = input.value.trim();
    if (!prompt) {
      document.getElementById("pg-answer").innerHTML = '<div class="state error" role="alert">Enter a prompt first.</div>';
      input.focus();
      return;
    }
    lastPrompt = prompt;
    await send(prompt);
  });
}

async function send(prompt) {
  const btn = document.getElementById("pg-submit");
  btn.disabled = true;
  btn.lastElementChild.textContent = "Routing";
  document.getElementById("pg-answer").innerHTML = '<div class="panel-body" aria-busy="true"><div class="skeleton"></div><div class="skeleton"></div><div class="skeleton"></div><span class="sr-only">Waiting for the answer</span></div>';
  document.getElementById("pg-answer-meta").innerHTML = "";
  try {
    const r = await api("/route", { method: "POST", body: { prompt, source: "playground" }, timeoutMs: 180000 });
    show(r);
  } catch (err) {
    const el = document.getElementById("pg-answer");
    if (el) el.innerHTML = `<div class="state error" role="alert">Request failed: ${esc(err.message)}</div>`;
  } finally {
    btn.disabled = false;
    btn.lastElementChild.textContent = "Route prompt";
  }
}

function show(r) {
  const answerEl = document.getElementById("pg-answer");
  if (!answerEl) return; // navigated away while waiting
  if (r.error) {
    answerEl.innerHTML = `<div class="panel-body"><div class="note error" role="alert">${esc(r.error)}</div></div>`;
  } else {
    answerEl.innerHTML = `<pre class="answer">${esc(r.answer)}</pre>`;
  }
  document.getElementById("pg-answer-meta").innerHTML = `
    ${r.simulated ? '<span class="chip sim">simulated</span>' : ""}
    <span class="mono small">${esc(r.provider)} · ${esc(r.model_used)}</span>
    ${r.id ? `<a class="small" href="#/logs?id=${r.id}">#${r.id}</a>` : ""}`;

  const probs = ["simple", "medium", "complex"].map((t) => {
    const v = (r.probabilities[t] || 0) * 100;
    return `<div class="prob-row"><span>${esc(t)}</span><div class="bar thin"><span data-w="${v.toFixed(1)}" data-c="var(--tier-${t})"></span></div><span class="num right">${pct(v)}</span></div>`;
  }).join("");
  const maxC = Math.max(0.01, ...r.top_features.map((f) => Math.abs(f.contribution)));
  const feats = r.top_features.map((f) => `
    <div class="feature-row"><span>${esc(f.label)} <span class="muted mono">= ${esc(f.value)}</span></span>
      <span class="num right">${f.contribution >= 0 ? "+" : ""}${f.contribution.toFixed(2)}</span>
      <div class="bar thin"><span data-w="${((Math.abs(f.contribution) / maxC) * 100).toFixed(0)}" data-c="var(--primary)"></span></div></div>`).join("");
  document.getElementById("pg-decision").innerHTML = `
    <div class="panel-body">
      <div class="row" style="display:flex;gap:10px;align-items:center;flex-wrap:wrap;margin-bottom:12px">
        <span class="label">Tier</span>${tierChip(r.tier)}
        ${r.low_confidence_bump ? '<span class="chip warn">bumped up: low confidence</span>' : ""}
        ${r.served_tier !== r.tier ? `<span class="chip escalated">served at ${esc(r.served_tier)}</span>` : ""}
      </div>
      <dl class="kv">
        <dt>Classifier prediction</dt><dd>${esc(r.classifier_tier)}</dd>
        <dt>Confidence</dt><dd>${pct(r.confidence * 100, 1)}</dd>
        <dt>Complexity score (0 to 1)</dt><dd>${r.score.toFixed(3)}</dd>
      </dl>
      <div class="label" style="margin:14px 0 6px">Class probabilities</div>${probs}
      <div class="label" style="margin:14px 0 6px">Top contributing features</div>${feats || '<span class="muted">None</span>'}
      <p class="small muted" style="margin:12px 0 0">${esc(r.reasoning)}</p>
    </div>`;

  document.getElementById("pg-cost").innerHTML = `
    <div class="panel-body"><dl class="kv">
      <dt>Estimated cost</dt><dd>${money(r.est_cost)}</dd>
      <dt>Always-premium baseline</dt><dd>${money(r.baseline_cost)}</dd>
      <dt>Saved</dt><dd>${money(r.savings)}</dd>
      <dt>Latency</dt><dd>${ms(r.latency_ms)}</dd>
      <dt>Tokens in / out</dt><dd>${int(r.tokens_in)} / ${int(r.tokens_out)}${r.tokens_estimated ? " (est.)" : ""}</dd>
    </dl>
    ${r.tokens_estimated ? '<p class="small muted" style="margin:10px 0 0">Token counts marked est. use about 4 characters per token because the provider did not report them.</p>' : ""}
    ${r.simulated ? '<p class="small muted" style="margin:6px 0 0">Simulated latency and cost mirror the real tier this model stands in for.</p>' : ""}
    </div>`;

  const notes = routeNotes(r);
  if (!r.fallback_used && !r.escalated) {
    notes.push(`<div class="note info">No fallback or escalation: ${r.route_note ? "the configured route" : "the preferred provider"} answered on the first try.</div>`);
  }
  const attempts = r.attempts.map((a, i) => `<tr><td class="num">${i + 1}</td><td class="mono">${esc(a.provider)} · ${esc(a.model)}</td><td>${tierChip(a.tier)}</td>
    <td>${attemptResult(a)}</td><td class="num">${ms(a.latency_ms)}</td></tr>`).join("");
  document.getElementById("pg-notes").innerHTML = `<div class="panel-body">${notes.join("")}</div>
    <div class="table-wrap"><table class="data"><thead><tr><th class="num">#</th><th>Attempt</th><th>Tier</th><th>Result</th><th class="num">Latency</th></tr></thead><tbody>${attempts}</tbody></table></div>`;

  document.querySelectorAll("#pg-decision .bar > span").forEach((el) => {
    el.style.width = `${el.dataset.w}%`;
    el.style.setProperty("--c", el.dataset.c);
  });
}

/**
 * ActionForge OS Interactive Studio Controller
 */

const state = {
  layers: [],
  selectedLayerId: "recorder",
  models: [],
  contracts: [],
  runs: [],
  triggers: [],
  recording: false,
  capturedSteps: [],
  activeContractId: null,
  pendingApprovalRun: null,
  motionPaused: false,
};

const announcer = document.getElementById("announcer");
const toastBanner = document.getElementById("toast-banner");
let toastTimer = null;

function announce(msg, showVisualToast = true) {
  announcer.textContent = "";
  requestAnimationFrame(() => {
    announcer.textContent = msg;
  });
  if (showVisualToast && toastBanner) {
    toastBanner.textContent = msg;
    toastBanner.hidden = false;
    clearTimeout(toastTimer);
    toastTimer = setTimeout(() => {
      toastBanner.hidden = true;
    }, 3400);
  }
}

async function api(path, options = {}) {
  const res = await fetch(path, {
    headers: { "Content-Type": "application/json" },
    ...options,
  });
  if (!res.ok) {
    const err = await res.json().catch(() => ({ detail: res.statusText }));
    throw new Error(err.detail || "Request failed");
  }
  return res.json();
}

// --- Top-Layer Dialog Helpers with Safari/Firefox Exit & closedby Fallback ---
let supportsDisplayTransition;
function canTransitionDisplay() {
  if (supportsDisplayTransition !== undefined) return supportsDisplayTransition;
  if (!window.CSS?.supports?.("transition-behavior", "allow-discrete") || !document.body) {
    return false;
  }
  const probe = document.createElement("div");
  probe.style.cssText = "transition: display 1s allow-discrete !important; display: block;";
  document.body.appendChild(probe);
  getComputedStyle(probe).display;
  probe.style.display = "none";
  supportsDisplayTransition = getComputedStyle(probe).display === "block";
  probe.remove();
  return supportsDisplayTransition;
}

function supportsTopLayerExit() {
  return Boolean(window.CSS?.supports?.("overlay", "auto") && canTransitionDisplay());
}

async function closeTopLayer(dialog) {
  if (!dialog.open) return;
  if (!supportsTopLayerExit()) {
    dialog.setAttribute("data-closing", "");
    const animations = dialog.getAnimations({ subtree: true });
    if (animations.length > 0) {
      await Promise.race([
        Promise.allSettled(animations.map((a) => a.finished)),
        new Promise((r) => setTimeout(r, 1500)),
      ]);
    }
    if (!dialog.hasAttribute("data-closing")) return;
    dialog.removeAttribute("data-closing");
  }
  dialog.close();
}

function wireDialog(dialog) {
  dialog.addEventListener("cancel", (e) => {
    e.preventDefault();
    closeTopLayer(dialog);
  });
  dialog.addEventListener("close", () => {
    dialog.removeAttribute("data-closing");
    dialog.returnValue = "";
  });
  if (!("closedBy" in HTMLDialogElement.prototype)) {
    let pressedOutside = false;
    const isOutside = (e) => {
      const r = dialog.getBoundingClientRect();
      return e.clientX < r.left || e.clientX > r.right || e.clientY < r.top || e.clientY > r.bottom;
    };
    dialog.addEventListener("pointerdown", (e) => {
      pressedOutside = isOutside(e);
    });
    dialog.addEventListener("pointerup", (e) => {
      if (pressedOutside && isOutside(e)) closeTopLayer(dialog);
    });
  }
}

// --- Theme Management (System / Light / Dark) ---
const metaScheme = document.querySelector('meta[name="color-scheme"]');
const systemDarkQuery = window.matchMedia("(prefers-color-scheme: dark)");

function updateSystemThemeLabel() {
  const lbl = document.getElementById("theme-system-label");
  if (lbl) {
    lbl.textContent = `System (Currently ${systemDarkQuery.matches ? "dark" : "light"})`;
  }
}

function syncThemeRadios() {
  let current = "light dark";
  try {
    current = localStorage.getItem("actionforge-color-scheme") || "light dark";
  } catch (_) {}
  metaScheme.content = current;
  document.querySelectorAll('input[name="theme-choice"]').forEach((radio) => {
    radio.checked = radio.value === current;
  });
  updateSystemThemeLabel();
}

document.querySelectorAll('input[name="theme-choice"]').forEach((radio) => {
  radio.addEventListener("change", (e) => {
    const val = e.target.value;
    try {
      if (val === "light dark") {
        localStorage.removeItem("actionforge-color-scheme");
      } else {
        localStorage.setItem("actionforge-color-scheme", val);
      }
    } catch (_) {}
    metaScheme.content = val;
    announce(`Theme updated to ${val === "light dark" ? "system default" : val}`);
  });
});

systemDarkQuery.addEventListener("change", updateSystemThemeLabel);
window.addEventListener("storage", (e) => {
  if (e.key === "actionforge-color-scheme") syncThemeRadios();
});

// --- Accessible Tabs + View Transitions ---
const tabButtons = Array.from(document.querySelectorAll('#main-tablist [role="tab"]'));
const tabPanels = Array.from(document.querySelectorAll('[role="tabpanel"]'));

function activateTab(tab, focusHeading = false) {
  if (toastBanner) toastBanner.hidden = true;
  const targetPanelId = tab.dataset.panel;
  const applySwitch = () => {
    for (const btn of tabButtons) {
      const selected = btn === tab;
      btn.ariaSelected = String(selected);
      btn.toggleAttribute("focusgroupstart", selected);
    }
    for (const panel of tabPanels) {
      const isMatch = panel.id === targetPanelId;
      if (isMatch) {
        panel.removeAttribute("hidden");
        panel.setAttribute("tabindex", "0");
      } else {
        panel.setAttribute("hidden", "until-found");
        panel.removeAttribute("tabindex");
      }
    }
  };

  if (!document.startViewTransition) {
    applySwitch();
    if (focusHeading) {
      document.querySelector(`#${targetPanelId} h2`)?.focus();
    }
  } else {
    const transition = document.startViewTransition(applySwitch);
    if (focusHeading) {
      transition.finished.finally(() => {
        document.querySelector(`#${targetPanelId} h2`)?.focus();
      });
    }
  }
  tab.scrollIntoView({ block: "nearest", inline: "nearest" });
}

tabButtons.forEach((tab, idx) => {
  tab.addEventListener("click", () => activateTab(tab, false));
  tab.addEventListener("keydown", (e) => {
    let nextIdx = null;
    if (e.key === "ArrowRight") nextIdx = (idx + 1) % tabButtons.length;
    else if (e.key === "ArrowLeft") nextIdx = (idx - 1 + tabButtons.length) % tabButtons.length;
    else if (e.key === "Home") nextIdx = 0;
    else if (e.key === "End") nextIdx = tabButtons.length - 1;
    if (nextIdx !== null) {
      e.preventDefault();
      tabButtons[nextIdx].focus();
      activateTab(tabButtons[nextIdx], false);
    }
  });
});

tabPanels.forEach((panel) => {
  panel.addEventListener("beforematch", () => {
    const matchingTab = tabButtons.find((t) => t.dataset.panel === panel.id);
    if (matchingTab) activateTab(matchingTab, false);
  });
});

// --- Motion Pause/Play Control (WCAG 2.2.2) ---
const motionBtn = document.getElementById("motion-toggle-btn");
const motionLabel = document.getElementById("motion-toggle-label");
motionBtn.addEventListener("click", () => {
  state.motionPaused = !state.motionPaused;
  document.body.classList.toggle("motion-paused", state.motionPaused);
  motionBtn.querySelector(".btn-icon").textContent = state.motionPaused ? "▶" : "⏸";
  motionLabel.textContent = state.motionPaused ? "Play motion" : "Pause motion";
  announce(state.motionPaused ? "Pipeline animations paused" : "Pipeline animations resumed");
});

// --- Renderers ---
function riskBadgeClass(risk) {
  if (risk === "read") return "badge-api";
  if (risk === "draft") return "badge-safe";
  if (risk === "edit") return "badge-warn";
  return "badge-danger";
}

function statusBadgeInfo(status) {
  switch (status) {
    case "approved":
    case "approved_executed":
    case "passed":
      return { cls: "badge-safe", icon: "✓", text: status };
    case "tested":
    case "compiled":
      return { cls: "badge-api", icon: "◆", text: status };
    case "awaiting_approval":
      return { cls: "badge-warn", icon: "▲", text: "awaiting approval" };
    default:
      return { cls: "badge-danger", icon: "✕", text: status.replace("_", " ") };
  }
}

function renderArchitecture() {
  const grid = document.getElementById("arch-grid");
  if (grid.children.length !== state.layers.length) {
    grid.innerHTML = "";
    for (const layer of state.layers) {
      const li = document.createElement("li");
      const btn = document.createElement("button");
      btn.type = "button";
      btn.className = "arch-node";
      btn.dataset.layerId = layer.id;
      btn.innerHTML = `
        <span class="node-step">LAYER ${escapeHtml(layer.step)}</span>
        <span class="node-name">${escapeHtml(layer.name)}</span>
        <span class="node-tag">${escapeHtml(layer.tagline)}</span>
      `;
      btn.addEventListener("click", () => {
        state.selectedLayerId = layer.id;
        renderArchitecture();
      });
      li.appendChild(btn);
      grid.appendChild(li);
    }
  }
  for (const li of grid.children) {
    const btn = li.firstElementChild;
    if (!btn) continue;
    if (btn.dataset.layerId === state.selectedLayerId) {
      btn.setAttribute("aria-current", "true");
    } else {
      btn.removeAttribute("aria-current");
    }
  }

  const active = state.layers.find((l) => l.id === state.selectedLayerId) || state.layers[0];
  if (!active) return;
  document.getElementById("insp-step").textContent = `LAYER ${active.step}`;
  document.getElementById("insp-title").textContent = active.name;
  document.getElementById("insp-tagline").textContent = active.tagline;
  document.getElementById("insp-summary").textContent = active.summary;
  document.getElementById("insp-guardrail").textContent = active.guardrail;

  const inUl = document.getElementById("insp-inputs");
  const outUl = document.getElementById("insp-outputs");
  inUl.innerHTML = active.inputs.map((i) => `<li>${escapeHtml(i)}</li>`).join("");
  outUl.innerHTML = active.outputs.map((o) => `<li>${escapeHtml(o)}</li>`).join("");
}

function renderCapturedSteps() {
  const list = document.getElementById("captured-steps-list");
  document.getElementById("captured-count").textContent = String(state.capturedSteps.length);
  if (state.capturedSteps.length === 0) {
    list.innerHTML = `<li class="muted">No steps recorded yet. Toggle Recording ON or load the 60s Claim Demo.</li>`;
    return;
  }
  list.innerHTML = state.capturedSteps
    .map(
      (s) => `
      <li>
        <strong>#${s.step_index} [${escapeHtml(s.action_type)}]</strong>
        ${escapeHtml(s.target_label)} <code>${escapeHtml(s.selector)}</code>
        ${s.is_sensitive ? '<span class="badge badge-warn">🔒 Sensitive (Vault)</span>' : s.sample_value ? `→ <code>${escapeHtml(s.sample_value)}</code>` : ""}
      </li>`
    )
    .join("");
}

function renderCompiledContract(contract, testRun = null) {
  const empty = document.getElementById("compiled-empty");
  const details = document.getElementById("compiled-details");
  const testBtn = document.getElementById("run-sandbox-test-btn");
  const mcpBtn = document.getElementById("view-mcp-btn");

  if (!contract) {
    empty.hidden = false;
    details.hidden = true;
    testBtn.disabled = true;
    mcpBtn.disabled = true;
    return;
  }

  state.activeContractId = contract.id;
  empty.hidden = true;
  details.hidden = false;
  testBtn.disabled = false;
  mcpBtn.disabled = false;

  document.getElementById("cc-tool-name").textContent = `${contract.tool_name}()`;
  const st = statusBadgeInfo(contract.status);
  const stBadge = document.getElementById("cc-status-badge");
  stBadge.className = `badge ${st.cls}`;
  stBadge.textContent = `${st.icon} ${st.text}`;

  const rkBadge = document.getElementById("cc-risk-badge");
  rkBadge.className = `badge ${riskBadgeClass(contract.risk_level)}`;
  rkBadge.textContent = `risk: ${contract.risk_level}`;

  document.getElementById("cc-engine").textContent = `Engine: ${contract.compiler_engine}`;

  document.getElementById("cc-params").innerHTML =
    contract.parameters.length > 0
      ? contract.parameters
          .map(
            (p) =>
              `<li><code>${escapeHtml(p.name)}: ${escapeHtml(p.param_type)}</code>${p.required ? " *" : ""} — ${escapeHtml(p.description)}</li>`
          )
          .join("")
      : `<li class="muted">Zero input parameters</li>`;

  document.getElementById("cc-preconditions").innerHTML = contract.preconditions
    .map((p) => `<li>${escapeHtml(p)}</li>`)
    .join("");
  document.getElementById("cc-idempotency").textContent = `Idempotency: ${contract.idempotency_rule}`;

  const ambBox = document.getElementById("cc-ambiguities-box");
  if (contract.ambiguities.length > 0) {
    ambBox.hidden = false;
    document.getElementById("cc-ambiguities").innerHTML = contract.ambiguities
      .map((a) => `<li>${escapeHtml(a)}</li>`)
      .join("");
  } else {
    ambBox.hidden = true;
  }

  const traceList = document.getElementById("harness-trace-list");
  const diffPre = document.getElementById("harness-diff-pre");
  const confBadge = document.getElementById("harness-conf-id");
  if (testRun) {
    traceList.innerHTML = testRun.trace
      .map(
        (t) =>
          `<li><span aria-hidden="true">${t.ok ? "✓" : "✕"}</span> <strong>${escapeHtml(t.phase)}</strong>: ${escapeHtml(t.detail)}</li>`
      )
      .join("");
    diffPre.hidden = false;
    diffPre.querySelector("code").textContent = JSON.stringify(testRun.record_diff, null, 2);
    if (testRun.confirmation_id) {
      confBadge.hidden = false;
      confBadge.textContent = `✓ Verified ${testRun.confirmation_id}`;
    } else {
      confBadge.hidden = true;
    }
  } else {
    traceList.innerHTML = `<li class="muted">Click "Run Sandbox Test" to verify contract against an isolated draft tenant.</li>`;
    diffPre.hidden = true;
    confBadge.hidden = true;
  }
}

function renderContractsDeck() {
  const deck = document.getElementById("contracts-deck");
  deck.innerHTML = "";
  for (const c of state.contracts) {
    const st = statusBadgeInfo(c.status);
    const card = document.createElement("article");
    card.className = "card contract-card";
    card.innerHTML = `
      <div class="card-head-row">
        <div>
          <code class="tool-code">${escapeHtml(c.tool_name)}</code>
          <span class="muted small">v${c.version} · ${escapeHtml(c.app_name)}</span>
        </div>
        <div class="btn-row">
          <span class="badge ${st.cls}"><span aria-hidden="true">${st.icon}</span> ${escapeHtml(st.text)}</span>
          <span class="badge ${riskBadgeClass(c.risk_level)}">${escapeHtml(c.risk_level)}</span>
        </div>
      </div>
      <p class="small">${escapeHtml(c.goal)}</p>
      <p class="muted small">Surface: <strong>${escapeHtml(c.surface_mode)}</strong> · Signal: ${escapeHtml(c.verification_signal)}</p>
      ${
        c.status === "quarantined"
          ? `<div class="drift-banner">
              <strong>▲ Quarantined by Drift Monitor:</strong> ${escapeHtml(c.drift_reason || "Selector drift detected")}
            </div>`
          : ""
      }
      <div class="btn-row">
        <button type="button" class="btn btn-secondary btn-test-c" data-id="${c.id}">▶ Test Sandbox</button>
        <button type="button" class="btn btn-primary btn-live-c" data-id="${c.id}">⚡ Run Live</button>
        ${
          c.status === "quarantined"
            ? `<button type="button" class="btn btn-emerald btn-repair-c" data-id="${c.id}">🔧 Approve Drift Repair</button>`
            : `<button type="button" class="btn btn-warn btn-drift-c" data-id="${c.id}">Simulate UI Drift</button>`
        }
        <button type="button" class="btn btn-ghost btn-mcp-c" data-id="${c.id}">MCP</button>
      </div>
    `;
    deck.appendChild(card);
  }

  deck.querySelectorAll(".btn-test-c").forEach((b) =>
    b.addEventListener("click", () => handleRunTest(b.dataset.id))
  );
  deck.querySelectorAll(".btn-live-c").forEach((b) =>
    b.addEventListener("click", () => handleExecuteLive(b.dataset.id))
  );
  deck.querySelectorAll(".btn-drift-c").forEach((b) =>
    b.addEventListener("click", () => handleSimulateDrift(b.dataset.id))
  );
  deck.querySelectorAll(".btn-repair-c").forEach((b) =>
    b.addEventListener("click", () => handleRepairDrift(b.dataset.id))
  );
  deck.querySelectorAll(".btn-mcp-c").forEach((b) =>
    b.addEventListener("click", () => openMcpDialog(b.dataset.id))
  );
}

function renderAuditTable() {
  const tbody = document.getElementById("audit-tbody");
  tbody.innerHTML = state.runs
    .map((r) => {
      const st = statusBadgeInfo(r.status);
      const timeLabel = new Date(r.created_at).toLocaleTimeString([], { hour: "2-digit", minute: "2-digit", second: "2-digit" });
      return `
        <tr>
          <th scope="row"><code>${escapeHtml(r.tool_name)}</code></th>
          <td>${escapeHtml(r.mode)}</td>
          <td><span class="badge ${st.cls}"><span aria-hidden="true">${st.icon}</span> ${escapeHtml(st.text)}</span></td>
          <td>${r.confirmation_id ? `<code>${escapeHtml(r.confirmation_id)}</code>` : "—"}</td>
          <td class="small">${escapeHtml(r.human_reasoning || (r.verification_passed ? "Verified via state diff" : "Blocked / pending gate"))}</td>
          <td class="muted small">${escapeHtml(timeLabel)}</td>
        </tr>
      `;
    })
    .join("");
}

function renderTriggersAndSparring() {
  const contractOptions = state.contracts
    .map((c) => `<option value="${c.id}">${escapeHtml(c.tool_name)} (${escapeHtml(c.risk_level)})</option>`)
    .join("");

  const trgSelect = document.getElementById("trg-contract");
  const sparSelect = document.getElementById("spar-contract-select");
  const prevSpar = sparSelect.value;
  trgSelect.innerHTML = contractOptions;
  sparSelect.innerHTML = contractOptions;
  if (prevSpar && state.contracts.some((c) => c.id === prevSpar)) {
    sparSelect.value = prevSpar;
  }

  const trgList = document.getElementById("triggers-list");
  trgList.innerHTML = state.triggers
    .map(
      (t) => `
      <li class="trigger-item">
        <div>
          <strong>${escapeHtml(t.name)}</strong>
          <div class="muted small">
            [${escapeHtml(t.trigger_type)}] <code>${escapeHtml(t.schedule_or_source)}</code> → <code>${escapeHtml(t.tool_name)}</code>
          </div>
          <div class="small">Mode: <strong>${escapeHtml(t.auto_run_mode)}</strong> · Runs: ${t.run_count}</div>
        </div>
        <button type="button" class="btn btn-secondary btn-fire-trigger" data-id="${t.id}">▶ Fire Now (No Prompt)</button>
      </li>
    `
    )
    .join("");

  trgList.querySelectorAll(".btn-fire-trigger").forEach((btn) =>
    btn.addEventListener("click", async () => {
      const res = await api(`/api/triggers/${btn.dataset.id}/fire`, { method: "POST" });
      await refreshAll();
      announce(`Promptless trigger ran with status ${res.run.status}`);
      if (res.run.status === "awaiting_approval") {
        openApprovalDialog(res.contract, res.run);
      }
    })
  );

  // Pending approvals
  const pendingBox = document.getElementById("pending-approvals-box");
  const pendingRuns = state.runs.filter((r) => r.status === "awaiting_approval");
  if (pendingRuns.length === 0) {
    pendingBox.innerHTML = `<p class="muted small">No high-risk live runs awaiting approval right now.</p>`;
  } else {
    pendingBox.innerHTML = pendingRuns
      .map(
        (r) => `
        <div class="warning-callout">
          <strong>▲ Approval Needed:</strong> <code>${escapeHtml(r.tool_name)}</code> paused before live side effect.
          <div class="btn-row" style="margin-block-start: 0.5rem;">
            <button type="button" class="btn btn-primary btn-review-pending" data-run-id="${r.id}" data-contract-id="${r.contract_id}">Review Diff &amp; Answer Sparring</button>
          </div>
        </div>
      `
      )
      .join("");
    pendingBox.querySelectorAll(".btn-review-pending").forEach((b) =>
      b.addEventListener("click", () => {
        const contract = state.contracts.find((c) => c.id === b.dataset.contractId);
        const run = state.runs.find((r) => r.id === b.dataset.runId);
        if (contract && run) openApprovalDialog(contract, run);
      })
    );
  }

  renderSparringQuestions();
}

function renderSparringQuestions() {
  const cId = document.getElementById("spar-contract-select").value;
  const contract = state.contracts.find((c) => c.id === cId);
  const qList = document.getElementById("spar-questions-list");
  if (!contract) {
    qList.innerHTML = "";
    return;
  }
  qList.innerHTML = contract.sparring_questions.map((q) => `<li>${escapeHtml(q)}</li>`).join("");
}

function renderModelsDialog() {
  const list = document.getElementById("models-list");
  list.innerHTML = state.models
    .map(
      (m) => `
      <div class="model-item">
        <div>
          <strong>${escapeHtml(m.name)}</strong>
          <div class="muted small"><code>${escapeHtml(m.model_name)}</code> · ${escapeHtml(m.base_url)}</div>
          <div class="small">${escapeHtml(m.notes)}</div>
        </div>
        <div class="btn-row">
          <span class="badge ${m.is_local_free ? "badge-safe" : "badge-api"}">
            ${m.is_local_free ? "Free / Local" : m.api_key_set ? "🔒 Key Stored" : "No Key"}
          </span>
          <button type="button" class="btn btn-secondary btn-probe-model" data-id="${m.id}">Test Connection</button>
        </div>
      </div>
    `
    )
    .join("");

  list.querySelectorAll(".btn-probe-model").forEach((btn) =>
    btn.addEventListener("click", async () => {
      btn.textContent = "Probing...";
      try {
        const res = await api(`/api/models/${btn.dataset.id}/probe`, { method: "POST" });
        btn.textContent = res.reachable ? "✓ Reachable" : "Fallback Ready";
        announce(res.detail);
      } catch (err) {
        btn.textContent = "Probe Failed";
      }
    })
  );
}

// --- Workflow Studio Interactions ---
const toggleRecBtn = document.getElementById("toggle-record-btn");
const recBtnText = document.getElementById("record-btn-text");
const recPill = document.getElementById("recording-indicator");

function setRecording(enabled) {
  state.recording = enabled;
  toggleRecBtn.setAttribute("aria-pressed", String(enabled));
  recBtnText.textContent = "Record Workflow";
  recPill.hidden = !enabled;
  announce(enabled ? "Workflow recorder active" : "Workflow recorder stopped");
}

toggleRecBtn.addEventListener("click", () => setRecording(!state.recording));

document.getElementById("wf-app").addEventListener("change", (e) => {
  const urlMap = {
    "Claims Portal": "https://portal.internal/claims/new",
    "Expense Hub": "https://expenses.internal/api/v1/ledger",
    "Support Queue": "https://support.internal/escalations",
  };
  document.getElementById("sandbox-app-url").textContent = urlMap[e.target.value] || "https://app.internal";
});

function captureInteractiveStep(el, actionType) {
  if (!state.recording) return;
  const selector = el.dataset.selector;
  const label = el.dataset.label;
  if (!selector) return;
  const isSensitive = el.dataset.sensitive === "true";
  const value = actionType === "click" ? "" : el.value || "";
  const existingIdx = state.capturedSteps.findIndex((s) => s.selector === selector);
  const stepObj = {
    step_index: existingIdx >= 0 ? state.capturedSteps[existingIdx].step_index : state.capturedSteps.length + 1,
    action_type: actionType,
    target_label: label,
    selector,
    surface_kind: document.getElementById("wf-official-api").checked ? "official_api" : "dom_accessibility",
    sample_value: isSensitive ? "" : value,
    is_sensitive: isSensitive,
    pre_state: { ready: true },
    post_state: { updated: true },
  };
  if (existingIdx >= 0) {
    state.capturedSteps[existingIdx] = stepObj;
  } else {
    state.capturedSteps.push(stepObj);
  }
  renderCapturedSteps();
}

["sim-claimant", "sim-amount", "sim-attachment", "sim-secret"].forEach((id) => {
  document.getElementById(id).addEventListener("change", (e) => captureInteractiveStep(e.target, id === "sim-attachment" ? "upload" : "input"));
});

document.getElementById("sim-save-btn").addEventListener("click", (e) => {
  if (!state.recording) setRecording(true);
  ["sim-claimant", "sim-amount", "sim-attachment"].forEach((id) => {
    const el = document.getElementById(id);
    if (!state.capturedSteps.some((s) => s.selector === el.dataset.selector)) {
      captureInteractiveStep(el, id === "sim-attachment" ? "upload" : "input");
    }
  });
  captureInteractiveStep(e.currentTarget, "click");
  announce("Captured draft save sequence");
});

document.getElementById("load-demo-recording-btn").addEventListener("click", () => {
  setRecording(true);
  document.getElementById("wf-title").value = "Create Claim Draft";
  document.getElementById("wf-app").value = "Claims Portal";
  document.getElementById("wf-goal").value = "Upload claimant invoice and save a verified draft claim";
  document.getElementById("wf-risk").value = "draft";
  state.capturedSteps = [
    {
      step_index: 1,
      action_type: "navigate",
      target_label: "Claims Portal",
      selector: "/claims/new",
      surface_kind: "dom_accessibility",
      sample_value: "",
      is_sensitive: false,
    },
    {
      step_index: 2,
      action_type: "input",
      target_label: "Claimant ID",
      selector: "#claimant-id",
      surface_kind: "dom_accessibility",
      sample_value: document.getElementById("sim-claimant").value || "USR-508",
      is_sensitive: false,
    },
    {
      step_index: 3,
      action_type: "input",
      target_label: "Amount",
      selector: "#claim-amount",
      surface_kind: "dom_accessibility",
      sample_value: document.getElementById("sim-amount").value || "249.75",
      is_sensitive: false,
    },
    {
      step_index: 4,
      action_type: "upload",
      target_label: "Attachments",
      selector: "#claim-file-upload",
      surface_kind: "dom_accessibility",
      sample_value: document.getElementById("sim-attachment").value || "medical_bill_508.pdf",
      is_sensitive: false,
    },
    {
      step_index: 5,
      action_type: "click",
      target_label: "Save Draft Button",
      selector: "button[data-action='save-draft']",
      surface_kind: "dom_accessibility",
      sample_value: "",
      is_sensitive: false,
    },
  ];
  renderCapturedSteps();
  announce("Loaded 60-second Claims Portal demonstration steps");
});

document.getElementById("clear-recording-btn").addEventListener("click", () => {
  state.capturedSteps = [];
  setRecording(false);
  renderCapturedSteps();
});

document.getElementById("compile-btn").addEventListener("click", async () => {
  if (state.capturedSteps.length === 0) {
    document.getElementById("load-demo-recording-btn").click();
  }
  const payload = {
    title: document.getElementById("wf-title").value.trim(),
    app_name: document.getElementById("wf-app").value,
    goal: document.getElementById("wf-goal").value.trim(),
    risk_level: document.getElementById("wf-risk").value,
    has_official_api: document.getElementById("wf-official-api").checked,
    steps: state.capturedSteps,
    prefer_live_llm: false,
  };
  const res = await api("/api/compile", { method: "POST", body: JSON.stringify(payload) });
  setRecording(false);
  await refreshAll();
  renderCompiledContract(res.contract, null);
  announce(`Compiled ${res.contract.tool_name} successfully`);
});

document.getElementById("run-sandbox-test-btn").addEventListener("click", async () => {
  if (!state.activeContractId) return;
  const res = await api(`/api/contracts/${state.activeContractId}/test`, {
    method: "POST",
    body: JSON.stringify({ inputs: {} }),
  });
  await refreshAll();
  renderCompiledContract(res.contract, res.run);
  announce(`Sandbox test ${res.run.status}`);
});

document.getElementById("view-mcp-btn").addEventListener("click", () => {
  if (state.activeContractId) openMcpDialog(state.activeContractId);
});

// --- Runtime & Drift Handlers ---
async function handleRunTest(contractId) {
  const res = await api(`/api/contracts/${contractId}/test`, {
    method: "POST",
    body: JSON.stringify({ inputs: {} }),
  });
  await refreshAll();
  renderCompiledContract(res.contract, res.run);
  announce(`Test harness finished: ${res.run.status}`);
}

async function handleExecuteLive(contractId) {
  const res = await api(`/api/contracts/${contractId}/execute`, {
    method: "POST",
    body: JSON.stringify({ inputs: {}, mode: "live_run", human_approved: false }),
  });
  await refreshAll();
  if (res.run.status === "awaiting_approval") {
    openApprovalDialog(res.contract, res.run);
  } else {
    announce(`Execution finished: ${res.run.status}`);
  }
}

async function handleSimulateDrift(contractId) {
  const res = await api(`/api/contracts/${contractId}/drift/simulate`, {
    method: "POST",
    body: JSON.stringify({ reason: "Target portal updated DOM form selector in release v2.4" }),
  });
  await refreshAll();
  announce(`Drift detected on ${res.contract.tool_name}. Action quarantined safely.`);
}

async function handleRepairDrift(contractId) {
  const res = await api(`/api/contracts/${contractId}/drift/repair`, { method: "POST" });
  await refreshAll();
  announce(`Repaired ${res.contract.tool_name} to v${res.contract.version} and verified in sandbox.`);
}

// --- Dialog Controllers ---
const settingsDialog = document.getElementById("settings-dialog");
const mcpDialog = document.getElementById("mcp-dialog");
const approvalDialog = document.getElementById("approval-dialog");
[settingsDialog, mcpDialog, approvalDialog].forEach(wireDialog);

document.getElementById("open-settings-btn").addEventListener("click", () => {
  syncThemeRadios();
  renderModelsDialog();
  settingsDialog.showModal();
});

async function openMcpDialog(contractId) {
  const manifest = await api(`/api/export/mcp/${contractId}`);
  document.getElementById("mcp-json-pre").querySelector("code").textContent = JSON.stringify(manifest, null, 2);
  mcpDialog.showModal();
}

document.getElementById("copy-mcp-btn").addEventListener("click", async () => {
  const text = document.getElementById("mcp-json-pre").textContent;
  await navigator.clipboard?.writeText(text).catch(() => {});
  const btn = document.getElementById("copy-mcp-btn");
  btn.textContent = "✓ Copied";
  setTimeout(() => {
    btn.textContent = "Copy MCP JSON";
  }, 1500);
});

function openApprovalDialog(contract, run) {
  state.pendingApprovalRun = { contract, run };
  document.getElementById("approval-summary").textContent =
    `Action ${contract.tool_name} (${contract.risk_level}) paused before mutating ${contract.app_name}. Review the proposed record diff and answer a quick verification check.`;
  document.getElementById("approval-diff-pre").querySelector("code").textContent = JSON.stringify(run.record_diff, null, 2);
  document.getElementById("approval-questions").innerHTML = contract.sparring_questions
    .map((q) => `<li>${escapeHtml(q)}</li>`)
    .join("");
  document.getElementById("approval-reasoning-input").value = "";
  approvalDialog.showModal();
}

document.getElementById("approval-cancel-btn").addEventListener("click", () => closeTopLayer(approvalDialog));

document.getElementById("approval-modal-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  if (!state.pendingApprovalRun) return;
  const reasoning = document.getElementById("approval-reasoning-input").value.trim();
  const { contract, run } = state.pendingApprovalRun;
  await api("/api/sparring/evaluate", {
    method: "POST",
    body: JSON.stringify({
      run_id: run.id,
      contract_id: contract.id,
      user_reasoning: reasoning,
      approve_execution: true,
    }),
  });
  await closeTopLayer(approvalDialog);
  await refreshAll();
  announce(`Human-verified live run completed for ${contract.tool_name}`);
});

// --- Model Upsert, Trigger Creation & Sparring Practice ---
document.getElementById("byo-model-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  const tier = document.getElementById("mdl-tier").value;
  await api("/api/models", {
    method: "POST",
    body: JSON.stringify({
      id: tier === "byo_api" ? "byo-openai-compat" : undefined,
      name: document.getElementById("mdl-name").value.trim(),
      tier,
      provider: tier === "byo_api" ? "openai-compatible" : "ollama",
      base_url: document.getElementById("mdl-base").value.trim(),
      model_name: document.getElementById("mdl-model").value.trim(),
      api_key: document.getElementById("mdl-key").value || null,
      active: true,
      is_local_free: tier !== "byo_api",
    }),
  });
  document.getElementById("mdl-key").value = "";
  await refreshAll();
  renderModelsDialog();
  announce("Model endpoint saved securely in router");
});

document.getElementById("trigger-form").addEventListener("submit", async (e) => {
  e.preventDefault();
  await api("/api/triggers", {
    method: "POST",
    body: JSON.stringify({
      name: document.getElementById("trg-name").value.trim(),
      trigger_type: document.getElementById("trg-type").value,
      schedule_or_source: document.getElementById("trg-source").value.trim(),
      contract_id: document.getElementById("trg-contract").value,
      auto_run_mode: document.getElementById("trg-mode").value,
    }),
  });
  document.getElementById("trg-name").value = "";
  await refreshAll();
  announce("Promptless trigger registered");
});

document.getElementById("spar-contract-select").addEventListener("change", renderSparringQuestions);

async function submitSparring(approve) {
  const contractId = document.getElementById("spar-contract-select").value;
  const reasoning = document.getElementById("spar-reasoning").value.trim();
  if (!reasoning || reasoning.length < 5) return;
  const res = await api("/api/sparring/evaluate", {
    method: "POST",
    body: JSON.stringify({
      contract_id: contractId,
      user_reasoning: reasoning,
      approve_execution: approve,
    }),
  });
  const fbBox = document.getElementById("spar-feedback");
  const badge = document.getElementById("spar-strength-badge");
  fbBox.hidden = false;
  badge.textContent = `Reasoning Strength: ${res.strength}`;
  badge.className = `badge ${res.strength === "Strong" ? "badge-safe" : res.strength === "Moderate" ? "badge-api" : "badge-warn"}`;
  document.getElementById("spar-feedback-text").textContent = res.feedback;
  await refreshAll();
}

document.getElementById("sparring-form").addEventListener("submit", (e) => {
  e.preventDefault();
  submitSparring(true);
});
document.getElementById("spar-withhold-btn").addEventListener("click", () => submitSparring(false));
document.getElementById("refresh-runtime-btn").addEventListener("click", refreshAll);

// --- Utility & Initial Hydration ---
function escapeHtml(value) {
  return String(value ?? "")
    .replaceAll("&", "&amp;")
    .replaceAll("<", "&lt;")
    .replaceAll(">", "&gt;")
    .replaceAll('"', "&quot;");
}

async function refreshAll() {
  const [health, arch, models, contracts, runs, triggers] = await Promise.all([
    api("/api/health"),
    api("/api/architecture"),
    api("/api/models"),
    api("/api/contracts"),
    api("/api/runs"),
    api("/api/triggers"),
  ]);

  state.layers = arch.layers;
  state.models = models;
  state.contracts = contracts;
  state.runs = runs;
  state.triggers = triggers;

  document.getElementById("metric-compiled").textContent = String(health.metrics.compiled_actions);
  document.getElementById("metric-pass-rate").textContent = `${health.metrics.verified_pass_rate}%`;
  document.getElementById("metric-quarantined").textContent = String(health.metrics.quarantined_actions);
  document.getElementById("metric-triggers").textContent = String(health.metrics.active_triggers);

  renderArchitecture();
  renderContractsDeck();
  renderAuditTable();
  renderTriggersAndSparring();

  if (!state.activeContractId && contracts.length > 0) {
    const seedRun = runs.find((r) => r.contract_id === contracts[0].id) || null;
    renderCompiledContract(contracts[0], seedRun);
  }
}

syncThemeRadios();
renderCapturedSteps();
refreshAll().catch((err) => {
  console.error("Bootstrap error:", err);
});

<div align="center">

<img src="frontend/favicon.svg" alt="ActionForge OS Logo" width="72" height="72" />

# ActionForge OS

**Agent-Native App Action Compiler, Bounded Runtime & 2-Tier Local/BYO Model Router**

*Stop forcing AI agents to blindly click pixels on every run. Show a workflow once, compile it into a typed, permission-scoped MCP tool with drift quarantine, and empower humans with reasoning checkpoints.*

[![License: MIT](https://img.shields.io/badge/License-MIT-emerald.svg)](LICENSE)
[![Python 3.12+](https://img.shields.io/badge/Python-3.12+-3b82f6.svg)](pyproject.toml)
[![MCP Ready](https://img.shields.io/badge/MCP-2025--11--25-6366f1.svg)](#mcp-export--openclaw-integration)
[![CI Verified](https://img.shields.io/badge/Tests-Unit%20%2B%201000--Agent%20Swarm%20%2B%20Playwright%20E2E-10b981.svg)](.github/workflows/ci.yml)

---

### Live Interactive Walkthrough

![ActionForge OS Walkthrough](docs/media/actionforge-walkthrough.gif)

> **Video Walkthrough:** Download or play the full HD MP4 walkthrough at [`docs/media/actionforge-demo.mp4`](docs/media/actionforge-demo.mp4).

</div>

---

## Why ActionForge OS?

Computer-use benchmarks show that asking LLMs to navigate unfamiliar software solely by guessing screen pixels is slow and brittle on long-horizon workflows. Meanwhile, common SaaS connectors leave out internal portals, custom admin tools, and local workflows.

**ActionForge OS** bridges the gap between deep app inspection and persistent agent runtimes:

| Capability | Blind Screen-Clicking Agents | **ActionForge OS** |
| :--- | :--- | :--- |
| **Workflow Execution** | Re-guesses DOM/pixels every run | **Record once → compile into typed MCP contract** |
| **Small Free Models (3B / `gpt-oss-20b`)** | Struggles with multi-step UI ambiguity | **95%+ tool-calling reliability via strict schemas** |
| **Verification** | Trusts flimsy page toast banners | **Independent state checks (`record_diff` + `confirmation_id`)** |
| **When Target App UI Changes** | Clicks wrong button or corrupts records | **Auto-quarantines drift & drafts sandboxed repair patch** |
| **Secrets & Credentials** | Risk of leaking tokens in prompt context | **Isolated server vault; masked `<vault:...>` references** |
| **Human Intelligence** | Passive rubber-stamping & AI brain-rot | **Human Power-Up Sparring challenges assumptions first** |

---

## System Architecture

```mermaid
flowchart LR
    U["Authorized User Workflow (60s)"] --> R["01 Intent & Workflow Recorder"]
    R --> I["02 App Capability Inspector (Official API -> Permitted UI)"]
    I --> C["03 Workflow Compiler"]
    M["2-Tier Model Router: Local 3B / gpt-oss-20b / BYO API"] --> C
    C --> H["04 Sandbox Test Harness (Draft Mode)"]
    H --> P["05 Policy & Least-Privilege Secret Vault"]
    P --> E["06 Bounded Runtime & Independent Verifier"]
    S["Human Power-Up Sparring Gate (submit/delete)"] --> E
    E --> D["07 Drift Monitor & Quarantine"]
    D -- "UI Changed -> Sandboxed Patch" --> C
    E --> O["08 MCP Tool Registry & Promptless Triggers"]
```

<details open>
<summary><strong>UI Showcase: Dark Mode & Light Mode</strong></summary>

| Dark Mode (Default / System Adaptive) | Light Mode (High Contrast) |
| :---: | :---: |
| ![ActionForge Dark Architecture](docs/media/hero-architecture-dark.png) | ![ActionForge Light Architecture](docs/media/hero-architecture-light.png) |

</details>

---

## Step-by-Step Visual Guide

### Step 1 — Record an Authorized Workflow & Compile a Typed Contract
Open **02 Record & Compile Studio**, turn on **Record Workflow** (or click **Load 60s Claim Demo**), interact with the authorized target app surface, mark any sensitive token fields (automatically masked to `<vault:least-privilege-secret>`), and click **Compile Action Contract**.

![Step 1 Record and Compile](docs/media/step-1-record-compile.png)

### Step 2 — Verify in the Isolated Sandbox Test Harness
Click **Run Sandbox Test** to replay the compiled contract inside an isolated draft tenant. ActionForge checks preconditions, executes deterministic adapter steps, and validates an **independent Record Diff & Confirmation ID** (`CNF-...`) without touching live records.

![Step 2 Sandbox Verification](docs/media/step-2-sandbox-verify.png)

### Step 3 — Detect UI Drift, Auto-Quarantine & Approve Repair
Open **03 Runtime & Drift Repair** and click **Simulate UI Drift** on any active contract. Instead of blindly clicking a renamed selector, ActionForge immediately switches the contract to **`quarantined`**, blocks unsafe executions, proposes a selector patch, and lets you click **Approve Drift Repair** to re-verify in draft mode and bump to `v2`.

![Step 3 Drift Quarantine and Repair](docs/media/step-3-drift-quarantine.png)

### Step 4 — Schedule Promptless Triggers & Human Sparring Checks
Open **04 Promptless & Sparring** to bind compiled actions to cron schedules, webhooks, or file watchers (`read_only` / `draft_only` execute with zero prompting). Before risky mutations (`submit` / `delete`), ActionForge challenges *your* thinking with targeted verification questions and scores your reasoning strength (`Strong` / `Moderate` / `Weak`).

![Step 4 Promptless Triggers and Human Sparring](docs/media/step-4-triggers-sparring.png)

### Step 5 — Plug Free Local Models (3B / `gpt-oss-20b`) or Any BYO API Key
Click **Models & Theme** in the top bar to switch between **System / Light / Dark** appearance, probe your local **Ollama** endpoints (`qwen2.5:3b`, `gpt-oss:20b`), or store an OpenAI-compatible API key (Groq, OpenRouter, Gemini, OpenAI) safely inside the server-side vault.

![Step 5 Models and Theme Vault](docs/media/step-5-models-vault.png)

---

## Quick Start

### Option A: Run Locally (Python 3.12+)

```bash
git clone https://github.com/your-org/actionforge.git
cd actionforge

python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt

# Optional: configure custom DB path or BYO API key
cp .env.example .env

# Start ActionForge OS
python3 -m uvicorn backend.app.main:app --host 127.0.0.1 --port 8790
```

Open **`http://127.0.0.1:8790`** in your browser.

> **Zero external dependencies required:** ActionForge works completely offline out-of-the-box with its built-in deterministic compiler & verifier, and seamlessly upgrades to live Tier-1/Tier-2 inference whenever local Ollama or a BYO API key is connected.

### Option B: Run with Docker Compose

```bash
docker compose up --build
```

Then open **`http://127.0.0.1:8790`**.

---

## MCP Export & OpenClaw Integration

Every compiled contract exposes an exportable **MCP Tool Manifest** via `GET /api/export/mcp/{contract_id}` (and the **MCP JSON** button in the Studio UI):

```json
{
  "mcp_version": "2025-11-25",
  "tool": {
    "name": "create_claim_draft",
    "description": "[Claims Portal | risk=draft | v1] Upload supporting document and stage a verified claim draft",
    "inputSchema": {
      "type": "object",
      "properties": {
        "claimant_id": { "type": "string" },
        "amount": { "type": "number" },
        "attachments": { "type": "array" }
      },
      "required": ["claimant_id", "amount", "attachments"],
      "additionalProperties": false
    },
    "annotations": {
      "readOnlyHint": false,
      "destructiveHint": false,
      "idempotentHint": true,
      "requiresHumanApproval": false
    }
  }
}
```

---

## API Reference

| Method & Path | Purpose |
| :--- | :--- |
| `GET /api/health` | Service status & live telemetry metrics |
| `GET /api/architecture` | 8-layer architecture metadata & sandbox state |
| `GET /api/models` / `POST /api/models` | List or configure 2-tier model endpoints (secrets stay redacted) |
| `POST /api/models/{id}/probe` | Live connectivity test for Ollama / BYO OpenAI-compatible URLs |
| `GET /api/contracts` / `POST /api/compile` | List compiled contracts or compile a recorded workflow |
| `GET /api/export/mcp/{id}` | Export standard MCP tool manifest |
| `POST /api/contracts/{id}/test` | Replay contract inside isolated Sandbox Test Harness |
| `POST /api/contracts/{id}/execute` | Execute bounded runtime (`draft_run` or gated `live_run`) |
| `POST /api/contracts/{id}/drift/simulate` | Simulate target UI selector drift & verify quarantine |
| `POST /api/contracts/{id}/drift/repair` | Apply proposed selector patch, test in draft, bump version |
| `GET /api/triggers` / `POST /api/triggers` | Register zero-prompt cron/webhook/file triggers |
| `POST /api/triggers/{id}/fire` | Fire a promptless trigger immediately |
| `POST /api/sparring/evaluate` | Evaluate human verification reasoning & approve gated runs |

---

## Verification & Swarm Stress Testing

ActionForge OS is verified across three independent layers:

1. **Core Integration & Security Tests (`tests/test_actionforge.py`):** Secret vault non-leakage, step token masking, compile → sandbox test → MCP export, drift quarantine/repair, approval gates, and static asset serving.
2. **MiroFish-Style 1,000-Agent Swarm Simulation (`tests/test_mirofish_swarm.py`):** Spawns **1,000 distinct personas** (operations clerks, OpenClaw builders, 3B model users, red-team prompt-injection adversaries, UI-drift chaos bots, compliance skeptics) across multi-round workflow compilation, whitespace/SSRF validation, concurrent drift quarantines, and SQLite cold-restart persistence checks.
3. **Real-Browser Playwright E2E Suite (`tests/test_e2e_playwright.py`):** Drives headless Chromium across Desktop (`1440×900`) and Mobile (`390×844`) viewports in Dark & Light modes with zero console errors, zero HTTP 4xx/5xx responses, and zero layout overflow.

```bash
# Run core + 1,000-agent swarm tests
python3 -m unittest tests.test_actionforge tests.test_mirofish_swarm -v

# Run full suite including Playwright browser E2E (requires playwright + chromium)
python3 -m unittest discover -s tests -v

# Regenerate screenshots, animated GIF, and MP4 walkthrough
python3 scripts/generate_media.py
```

---

## Security & Operational Boundaries

- **Authorized Surfaces Only:** Always prefer official APIs/OpenAPI before falling back to permitted DOM/accessibility bindings. ActionForge does not bypass authentication, CAPTCHAs, MFA, or access controls.
- **Zero-Secret Model Context:** Sensitive recorded fields and BYO API keys are masked and stored in the isolated server vault.
- **Safe Failure by Default:** Any missing selector, SSRF scheme (`file://`, etc.), or schema drift immediately quarantines execution instead of allowing blind retries.

---

## License

Released under the [MIT License](LICENSE). See [CONTRIBUTING.md](CONTRIBUTING.md) to add adapters, model presets, or test scenarios.

"""Default architecture blueprint metadata and realistic starter seed data."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any

from .models import (
    ActionContract,
    ExecutionRun,
    ModelProfile,
    ParameterSchema,
    PromptlessTrigger,
    RecordedStep,
)


ARCHITECTURE_LAYERS: list[dict[str, Any]] = [
    {
        "id": "recorder",
        "step": "01",
        "name": "Intent & Workflow Recorder",
        "tagline": "Show once in 60s, never click blindly again",
        "inputs": ["User Goal", "DOM / Accessibility Tree", "Pre/Post App State"],
        "outputs": ["Sanitized Step Trace", "Opt-in Field Masking"],
        "guardrail": "Sensitive fields require explicit opt-in and never enter LLM prompts.",
        "summary": "Captures an authorized human demonstration across web or desktop surfaces instead of asking an agent to guess UI pixels every run.",
    },
    {
        "id": "inspector",
        "step": "02",
        "name": "App Capability Inspector",
        "tagline": "Official API first, permitted UI second",
        "inputs": ["OpenAPI / OAuth Specs", "Permitted DOM Surface", "Local App Hooks"],
        "outputs": ["Surface Priority Map", "Binding Candidates"],
        "guardrail": "Never bypasses auth, CAPTCHA, MFA, or third-party access controls.",
        "summary": "Checks if an official API or extension exists before falling back to deterministic DOM/accessibility bindings.",
    },
    {
        "id": "compiler",
        "step": "03",
        "name": "Workflow Compiler",
        "tagline": "Turns demonstrations into typed tool contracts",
        "inputs": ["Step Trace", "2-Tier Model Router (3B / gpt-oss / BYO)"],
        "outputs": ["Typed JSON Schema", "Preconditions & Idempotency", "Ambiguity Prompts"],
        "guardrail": "Asks clarifying questions on ambiguity instead of inventing hidden assumptions.",
        "summary": "Compiles raw user actions into a semantic Action Contract so even small local 3B models can invoke it reliably.",
    },
    {
        "id": "harness",
        "step": "04",
        "name": "Sandbox Test Harness",
        "tagline": "Draft replay before touching live records",
        "inputs": ["Action Contract", "Test Tenant / Dummy Inputs"],
        "outputs": ["Sandbox Record Diff", "Pass / Fail Evidence"],
        "guardrail": "High-risk submit/delete actions never execute live during test replay.",
        "summary": "Replays the compiled action inside an isolated draft/test environment and checks actual state outcomes.",
    },
    {
        "id": "policy",
        "step": "05",
        "name": "Policy & Vault Boundary",
        "tagline": "Least privilege + zero-secret LLM context",
        "inputs": ["Risk Tier (read/draft/edit/submit/delete)", "Server Secret Vault"],
        "outputs": ["Scoped Token Injection", "Approval Gate Rules"],
        "guardrail": "API keys and credentials stay in the local server vault, invisible to model context.",
        "summary": "Enforces explicit risk labels and keeps credentials decoupled from prompt payloads.",
    },
    {
        "id": "runtime",
        "step": "06",
        "name": "Bounded Runtime & Verifier",
        "tagline": "Deterministic adapter + independent proof",
        "inputs": ["Approved Contract", "Typed Parameters"],
        "outputs": ["Record Diff", "Confirmation ID", "Audit Trail"],
        "guardrail": "Verifies outcome via record diff or confirmation ID, never a flimsy UI toast.",
        "summary": "Executes deterministic steps with the LLM reserved strictly for planning, ambiguity, and recovery.",
    },
    {
        "id": "drift",
        "step": "07",
        "name": "Drift Monitor & Repair Loop",
        "tagline": "Quarantine on UI change, never blind-click",
        "inputs": ["Live Selector / Schema Signals", "Pre/Post Snapshots"],
        "outputs": ["Auto-Quarantine", "Sandboxed Repair Patch"],
        "guardrail": "Blocks unsafe execution immediately when the target UI changes and asks human approval for patches.",
        "summary": "Detects broken selectors or schema drift before mutations occur, tests a repair patch in draft mode, and logs rollback data.",
    },
    {
        "id": "interface",
        "step": "08",
        "name": "MCP & OpenClaw Interface",
        "tagline": "Portable tools for any agent runtime",
        "inputs": ["Verified Action Registry", "MCP Tool Schemas"],
        "outputs": ["MCP Endpoint", "Exportable Tool Manifest"],
        "guardrail": "No vendor lock-in: works with OpenClaw, Claude Code, local 3B agents, or cron triggers.",
        "summary": "Publishes verified, auditable actions as standard MCP tools and promptless background triggers.",
    },
]


def default_model_profiles() -> list[ModelProfile]:
    return [
        ModelProfile(
            id="local-ollama-3b",
            name="Ollama Local 3B (Fast Tier 1)",
            tier="fast_local",
            provider="ollama",
            base_url="http://127.0.0.1:11434/v1",
            model_name="qwen2.5:3b",
            api_key_set=False,
            active=True,
            is_local_free=True,
            notes="Free local 3B model for fast step triage, trigger checks, and low-latency routing.",
        ),
        ModelProfile(
            id="local-gpt-oss-20b",
            name="Ollama gpt-oss-20b (Deep Tier 2)",
            tier="deep_reasoning",
            provider="ollama",
            base_url="http://127.0.0.1:11434/v1",
            model_name="gpt-oss:20b",
            api_key_set=False,
            active=True,
            is_local_free=True,
            notes="Open-weight MoE reasoning model (~3.6B active params) for contract synthesis & drift repair.",
        ),
        ModelProfile(
            id="byo-openai-compat",
            name="BYO API Key (OpenRouter / Groq / OpenAI)",
            tier="byo_api",
            provider="openai-compatible",
            base_url="https://api.groq.com/openai/v1",
            model_name="llama-3.3-70b-versatile",
            api_key_set=False,
            active=False,
            is_local_free=False,
            notes="Plug any OpenAI-compatible API key into the isolated vault for cloud inference.",
        ),
        ModelProfile(
            id="deterministic-builtin",
            name="Built-in Compiler & Verifier",
            tier="deterministic_builtin",
            provider="builtin",
            base_url="local://deterministic",
            model_name="actionforge-compiler-v1",
            api_key_set=False,
            active=True,
            is_local_free=True,
            notes="Zero-cost offline engine ensuring compilation & verification always work cleanly.",
        ),
    ]


def default_contracts() -> list[ActionContract]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        ActionContract(
            id="act_claim_draft",
            tool_name="create_claim_draft",
            title="Create Claim Draft",
            app_name="Claims Portal",
            surface_mode="dom_accessibility",
            goal="Upload supporting document and stage a verified claim draft without live submission",
            risk_level="draft",
            status="approved",
            version=1,
            parameters=[
                ParameterSchema(
                    name="claimant_id",
                    param_type="string",
                    required=True,
                    description="Claimant identifier entered into #claimant-id",
                    example="USR-912",
                ),
                ParameterSchema(
                    name="amount",
                    param_type="number",
                    required=True,
                    description="Claim amount validated against invoice total (#claim-amount)",
                    example=315.5,
                ),
                ParameterSchema(
                    name="attachments",
                    param_type="array",
                    required=True,
                    description="Supporting documents uploaded via #claim-file-upload",
                    example=["invoice_912.pdf"],
                ),
            ],
            preconditions=[
                "Authorized session active on Claims Portal",
                "Draft staging mode enabled",
            ],
            idempotency_rule="Deduplicate by (create_claim_draft, claimant_id, amount) within active session",
            expected_state_change="New claim record created in 'draft' state with confirmation ID",
            verification_signal="record_diff + confirmation_id (independent state check)",
            recovery_instructions=[
                "Quarantine immediately if #claimant-id or #claim-amount selector changes.",
                "Never auto-submit if draft validation fails.",
            ],
            ambiguities=[],
            steps=[
                RecordedStep(
                    step_index=1,
                    action_type="navigate",
                    target_label="New Claim Page",
                    selector="/claims/new",
                    surface_kind="dom_accessibility",
                    sample_value="",
                ),
                RecordedStep(
                    step_index=2,
                    action_type="input",
                    target_label="Claimant ID",
                    selector="#claimant-id",
                    surface_kind="dom_accessibility",
                    sample_value="USR-912",
                ),
                RecordedStep(
                    step_index=3,
                    action_type="input",
                    target_label="Amount",
                    selector="#claim-amount",
                    surface_kind="dom_accessibility",
                    sample_value="315.5",
                ),
                RecordedStep(
                    step_index=4,
                    action_type="upload",
                    target_label="Attachments",
                    selector="#claim-file-upload",
                    surface_kind="dom_accessibility",
                    sample_value="invoice_912.pdf",
                ),
                RecordedStep(
                    step_index=5,
                    action_type="click",
                    target_label="Save Draft Button",
                    selector="button[data-action='save-draft']",
                    surface_kind="dom_accessibility",
                    sample_value="",
                ),
            ],
            compiler_engine="builtin:actionforge-compiler-v1",
            sparring_questions=[
                "Verify target state: Confirm draft record count increased by +1 and confirmation ID begins with CNF-.",
                "Amount sanity check: Does the uploaded invoice match the entered amount before anyone promotes draft to live submit?",
            ],
            created_at=now,
            updated_at=now,
        ),
        ActionContract(
            id="act_expense_sync",
            tool_name="fetch_monthly_expenses",
            title="Fetch Monthly Expenses",
            app_name="Expense Hub",
            surface_mode="official_api",
            goal="Read approved monthly expense rows using official read-only endpoint",
            risk_level="read",
            status="approved",
            version=1,
            parameters=[
                ParameterSchema(
                    name="month",
                    param_type="string",
                    required=True,
                    description="Billing month filter (YYYY-MM)",
                    example="2026-12",
                )
            ],
            preconditions=[
                "Read-only OAuth scope active on Expense Hub",
                "Official endpoint /api/v1/expenses available",
            ],
            idempotency_rule="Read-only operation; safe to retry unconditionally",
            expected_state_change="Zero mutations; returns verified expense ledger snapshot",
            verification_signal="openapi_response_id + resource_diff",
            recovery_instructions=["Retry with exponential backoff on HTTP 429."],
            ambiguities=[],
            steps=[
                RecordedStep(
                    step_index=1,
                    action_type="api_call",
                    target_label="Month",
                    selector="GET /api/v1/expenses?month={month}",
                    surface_kind="official_api",
                    sample_value="2026-12",
                )
            ],
            compiler_engine="builtin:actionforge-compiler-v1",
            sparring_questions=[
                "Currency check: Are multi-currency invoices normalized before summing monthly totals?",
            ],
            created_at=now,
            updated_at=now,
        ),
        ActionContract(
            id="act_support_submit",
            tool_name="submit_support_escalation",
            title="Submit Support Escalation",
            app_name="Support Queue",
            surface_mode="dom_accessibility",
            goal="Escalate verified P1 ticket to on-call engineering queue (requires human approval)",
            risk_level="submit",
            status="tested",
            version=1,
            parameters=[
                ParameterSchema(
                    name="ticket_id",
                    param_type="string",
                    required=True,
                    description="Target ticket identifier (#escalation-ticket-id)",
                    example="TKT-719",
                ),
                ParameterSchema(
                    name="severity",
                    param_type="string",
                    required=True,
                    description="Escalation severity tier (#escalation-severity)",
                    example="P1",
                ),
            ],
            preconditions=[
                "Authorized session active on Support Queue",
                "Human sparring check passed prior to live submit",
            ],
            idempotency_rule="Deduplicate by (submit_support_escalation, ticket_id)",
            expected_state_change="Ticket escalated in Support Queue and on-call alert dispatched",
            verification_signal="record_diff + confirmation_id (independent state check)",
            recovery_instructions=[
                "If selector #escalation-severity drifts, quarantine and never page wrong team.",
            ],
            ambiguities=[
                "High-risk 'submit' action requires explicit human review gate before live execution."
            ],
            steps=[
                RecordedStep(
                    step_index=1,
                    action_type="input",
                    target_label="Ticket ID",
                    selector="#escalation-ticket-id",
                    surface_kind="dom_accessibility",
                    sample_value="TKT-719",
                ),
                RecordedStep(
                    step_index=2,
                    action_type="select",
                    target_label="Severity",
                    selector="#escalation-severity",
                    surface_kind="dom_accessibility",
                    sample_value="P1",
                ),
                RecordedStep(
                    step_index=3,
                    action_type="click",
                    target_label="Escalate Live",
                    selector="button[data-action='escalate-submit']",
                    surface_kind="dom_accessibility",
                    sample_value="",
                ),
            ],
            compiler_engine="builtin:actionforge-compiler-v1",
            sparring_questions=[
                "Blast-radius check: Have you confirmed this isn't a duplicate alert already handled in the last 30 minutes?",
                "Evidence check: Is there reproducible trace evidence attached before waking the on-call engineer?",
            ],
            created_at=now,
            updated_at=now,
        ),
    ]


def default_runs() -> list[ExecutionRun]:
    now = datetime.now(timezone.utc).isoformat()
    return [
        ExecutionRun(
            id="run_seed_01",
            contract_id="act_claim_draft",
            tool_name="create_claim_draft",
            mode="sandbox_test",
            status="passed",
            inputs={"claimant_id": "USR-912", "amount": 315.5, "attachments": ["invoice_912.pdf"]},
            trace=[
                {"phase": "preconditions", "ok": True, "detail": "Verified 2 preconditions on Claims Portal."},
                {"phase": "step_1", "ok": True, "detail": "[dom_accessibility] navigate -> New Claim Page (/claims/new)"},
                {"phase": "step_2", "ok": True, "detail": "[dom_accessibility] input -> Claimant ID (#claimant-id)"},
                {"phase": "independent_verifier", "ok": True, "detail": "Confirmed via record_diff + confirmation_id: CNF-48A21C"},
            ],
            record_diff={
                "target_app": "Claims Portal",
                "before_record_count": 1,
                "after_record_count": 2,
                "sandbox_isolated": True,
            },
            confirmation_id="CNF-48A21C",
            verification_passed=True,
            created_at=now,
        )
    ]


def default_triggers() -> list[PromptlessTrigger]:
    return [
        PromptlessTrigger(
            id="trg_morning_expenses",
            name="Daily Morning Expense Audit",
            trigger_type="schedule",
            schedule_or_source="0 8 * * 1-5",
            contract_id="act_expense_sync",
            tool_name="fetch_monthly_expenses",
            auto_run_mode="read_only",
            enabled=True,
            run_count=3,
        ),
        PromptlessTrigger(
            id="trg_claim_pdf_drop",
            name="Invoice PDF Drop -> Stage Claim Draft",
            trigger_type="file_watch",
            schedule_or_source="/inbox/invoices/*.pdf",
            contract_id="act_claim_draft",
            tool_name="create_claim_draft",
            auto_run_mode="draft_only",
            enabled=True,
            run_count=1,
        ),
    ]

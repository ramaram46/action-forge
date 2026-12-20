"""Workflow compiler: inspects capability surface and builds typed MCP action contracts."""

from __future__ import annotations

import re
from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from .models import (
    ActionContract,
    CompileWorkflowRequest,
    ModelProfile,
    ParameterSchema,
    RecordedStep,
)
from .router import ModelRouter


def _slugify(value: str) -> str:
    cleaned = re.sub(r"[^a-zA-Z0-9]+", "_", value.strip().lower()).strip("_")
    return cleaned[:48] or "custom_app_action"


def _infer_param_name(step: RecordedStep, used: set[str]) -> str:
    base = _slugify(step.target_label)
    candidate = base
    idx = 2
    while candidate in used:
        candidate = f"{base}_{idx}"
        idx += 1
    used.add(candidate)
    return candidate


def _infer_param_type(sample: str) -> str:
    stripped = sample.strip()
    if stripped.lower() in {"true", "false"}:
        return "boolean"
    if re.fullmatch(r"-?\d+(\.\d+)?", stripped):
        return "number"
    return "string"


def _build_sparring_questions(req: CompileWorkflowRequest, params: list[ParameterSchema]) -> list[str]:
    questions = [
        f"Verify target state: Which independent signal proves '{req.title}' truly succeeded (record ID or diff), rather than trusting a UI toast banner?",
    ]
    if req.risk_level in {"submit", "delete", "edit"}:
        questions.append(
            f"Blast-radius check: Because this action has '{req.risk_level}' risk, what condition must stop it before affecting live {req.app_name} records?"
        )
    if params:
        names = ", ".join(p.name for p in params[:3])
        questions.append(
            f"Input assumption check: Could any of [{names}] vary across edge cases or require strict format validation before execution?"
        )
    return questions


async def compile_workflow(
    req: CompileWorkflowRequest,
    router: ModelRouter,
    profiles: list[ModelProfile],
) -> ActionContract:
    """Inspect workflow surfaces and compile a typed, testable ActionContract."""
    now = datetime.now(timezone.utc).isoformat()
    tool_name = _slugify(req.title)
    if not tool_name.startswith(("create_", "fetch_", "update_", "submit_", "sync_", "check_")):
        prefix = "fetch_" if req.risk_level == "read" else "run_"
        tool_name = f"{prefix}{tool_name}"[:54]

    surface_kinds = {s.surface_kind for s in req.steps}
    if req.has_official_api or surface_kinds == {"official_api"}:
        surface_mode = "official_api"
    elif "official_api" in surface_kinds:
        surface_mode = "hybrid"
    else:
        surface_mode = "dom_accessibility"

    used_names: set[str] = set()
    parameters: list[ParameterSchema] = []
    ambiguities: list[str] = []
    sanitized_steps: list[RecordedStep] = []

    for step in req.steps:
        step_copy = step.model_copy(deep=True)
        if step_copy.is_sensitive:
            step_copy.sample_value = "<vault:least-privilege-secret>"
            ambiguities.append(
                f"Step {step.step_index} ({step.target_label}) marked sensitive: mapped to vault reference, excluded from LLM context."
            )
        if step.action_type in {"input", "select", "upload"}:
            p_name = _infer_param_name(step_copy, used_names)
            raw_sample = step_copy.sample_value
            p_type = "array" if step_copy.action_type == "upload" else (
                "string" if step_copy.is_sensitive else _infer_param_type(raw_sample)
            )
            example = (
                [raw_sample or "document.pdf"]
                if p_type == "array"
                else (float(raw_sample) if p_type == "number" and "." in raw_sample else (
                    int(raw_sample) if p_type == "number" else (raw_sample or f"sample_{p_name}")
                ))
            )
            parameters.append(
                ParameterSchema(
                    name=p_name,
                    param_type=p_type,  # type: ignore[arg-type]
                    required=not step_copy.is_sensitive,
                    description=f"Captured from step {step_copy.step_index}: {step_copy.target_label} ({step_copy.selector})",
                    example=example,
                )
            )
        if not step.selector.strip():
            ambiguities.append(f"Step {step.step_index} has an empty selector and needs explicit binding.")
        sanitized_steps.append(step_copy)

    if req.risk_level in {"submit", "delete"}:
        ambiguities.append(
            f"High-risk '{req.risk_level}' action requires explicit human review gate before live execution."
        )

    preconditions = [
        f"Authorized session active on {req.app_name}",
        f"Verified surface availability ({surface_mode})",
    ]
    if req.openapi_endpoint:
        preconditions.append(f"Official endpoint reachable: {req.openapi_endpoint}")

    verification_signal = (
        "openapi_response_id + resource_diff"
        if surface_mode == "official_api"
        else "record_diff + confirmation_id (independent state check)"
    )

    hint = await router.generate_json_hint(
        profiles=profiles,
        system_prompt="You are ActionForge Compiler. Summarize precondition & idempotency concisely.",
        user_prompt=f"App: {req.app_name}, Goal: {req.goal}, Steps: {len(sanitized_steps)}",
        prefer_deep=True,
        allow_live_call=req.prefer_live_llm,
    )

    return ActionContract(
        id=f"act_{uuid4().hex[:8]}",
        tool_name=tool_name,
        title=req.title.strip(),
        app_name=req.app_name.strip(),
        surface_mode=surface_mode,  # type: ignore[arg-type]
        goal=req.goal.strip(),
        risk_level=req.risk_level,
        status="compiled",
        version=1,
        parameters=parameters,
        preconditions=preconditions,
        idempotency_rule=f"Deduplicate by ({tool_name}, primary_inputs_hash) within active draft window",
        expected_state_change=f"{req.app_name}: {req.goal.strip()}",
        verification_signal=verification_signal,
        recovery_instructions=[
            "On missing selector or schema mismatch: quarantine action immediately instead of guessing clicks.",
            "Capture pre/post DOM & record diff snapshot and trigger Drift Repair workflow.",
        ],
        ambiguities=ambiguities,
        steps=sanitized_steps,
        compiler_engine=hint["engine"],
        sparring_questions=_build_sparring_questions(req, parameters),
        created_at=now,
        updated_at=now,
    )


def export_mcp_tool(contract: ActionContract) -> dict[str, Any]:
    """Generate a standard MCP Tool specification & OpenClaw-compatible manifest."""
    properties: dict[str, Any] = {}
    required: list[str] = []
    for p in contract.parameters:
        properties[p.name] = {
            "type": p.param_type,
            "description": p.description,
            "examples": [p.example] if p.example is not None else [],
        }
        if p.required:
            required.append(p.name)

    return {
        "mcp_version": "2025-11-25",
        "tool": {
            "name": contract.tool_name,
            "description": f"[{contract.app_name} | risk={contract.risk_level} | v{contract.version}] {contract.goal}",
            "inputSchema": {
                "type": "object",
                "properties": properties,
                "required": required,
                "additionalProperties": False,
            },
            "annotations": {
                "readOnlyHint": contract.risk_level == "read",
                "destructiveHint": contract.risk_level == "delete",
                "idempotentHint": contract.risk_level in {"read", "draft"},
                "requiresHumanApproval": contract.risk_level in {"submit", "delete"},
            },
        },
        "contract_metadata": {
            "contract_id": contract.id,
            "surface_mode": contract.surface_mode,
            "preconditions": contract.preconditions,
            "idempotency_rule": contract.idempotency_rule,
            "verification_signal": contract.verification_signal,
            "status": contract.status,
        },
    }

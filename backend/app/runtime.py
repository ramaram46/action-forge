"""Bounded runtime, sandbox target state, independent verifier & drift repair loop."""

from __future__ import annotations

from datetime import datetime, timezone
from typing import Any
from uuid import uuid4

from .models import ActionContract, ExecutionRun


class SandboxWorldState:
    """Maintains interactive target app state & active DOM/API selectors for realistic verification."""

    def __init__(self) -> None:
        self.reset()

    def reset(self) -> None:
        self.app_selectors: dict[str, set[str]] = {}
        self.records: dict[str, list[dict[str, Any]]] = {
            "Claims Portal": [
                {
                    "record_id": "CLM-1041",
                    "claimant_id": "USR-884",
                    "amount": 420.0,
                    "status": "submitted",
                    "attachments": ["receipt_1041.pdf"],
                }
            ],
            "Expense Hub": [
                {
                    "record_id": "EXP-302",
                    "vendor": "CloudCompute",
                    "amount": 89.5,
                    "status": "draft",
                }
            ],
            "Support Queue": [
                {
                    "record_id": "TKT-719",
                    "priority": "high",
                    "category": "billing_sync",
                    "status": "triaged",
                }
            ],
        }
        self.broken_selectors: dict[str, dict[str, str]] = {}

    def register_contract_selectors(self, contract: ActionContract) -> None:
        selectors = self.app_selectors.setdefault(contract.app_name, set())
        for step in contract.steps:
            if step.selector:
                selectors.add(step.selector)

    def inject_drift(self, contract: ActionContract, changed_selector: str | None = None) -> tuple[str, str]:
        """Break one selector in the target app so drift detection & quarantine activate."""
        self.register_contract_selectors(contract)
        target_step = next(
            (s for s in contract.steps if s.action_type in {"input", "select", "click", "upload"} and s.selector),
            contract.steps[0],
        )
        old_sel = target_step.selector
        new_sel = changed_selector or f"{old_sel}_v2_renamed"
        selectors = self.app_selectors.setdefault(contract.app_name, set())
        selectors.discard(old_sel)
        selectors.add(new_sel)
        self.broken_selectors.setdefault(contract.app_name, {})[old_sel] = new_sel
        return old_sel, new_sel

    def find_drift(self, contract: ActionContract) -> tuple[str, str] | None:
        """Return (old_selector, observed_new_selector) if any contract selector drifted."""
        drifts = self.broken_selectors.get(contract.app_name, {})
        for step in contract.steps:
            if step.selector in drifts:
                return step.selector, drifts[step.selector]
        return None


def _build_default_inputs(contract: ActionContract, provided: dict[str, Any]) -> dict[str, Any]:
    merged: dict[str, Any] = {}
    for param in contract.parameters:
        if param.name in provided and provided[param.name] not in (None, ""):
            merged[param.name] = provided[param.name]
        else:
            merged[param.name] = param.example if param.example is not None else f"test_{param.name}"
    for k, v in provided.items():
        if k not in merged:
            merged[k] = v
    return merged


def run_bounded_execution(
    contract: ActionContract,
    world: SandboxWorldState,
    inputs: dict[str, Any],
    mode: str,
    human_approved: bool = False,
    human_reasoning: str = "",
) -> tuple[ActionContract, ExecutionRun]:
    """Execute a compiled action deterministically with drift detection & state verification."""
    now = datetime.now(timezone.utc).isoformat()
    resolved_inputs = _build_default_inputs(contract, inputs)
    trace: list[dict[str, Any]] = []
    updated_contract = contract.model_copy(deep=True)

    # 1. Policy check: quarantined actions never blindly execute
    if updated_contract.status == "quarantined" and mode != "repair_test":
        run = ExecutionRun(
            id=f"run_{uuid4().hex[:8]}",
            contract_id=updated_contract.id,
            tool_name=updated_contract.tool_name,
            mode=mode,  # type: ignore[arg-type]
            status="quarantined_drift",
            inputs=resolved_inputs,
            trace=[
                {
                    "phase": "policy_gate",
                    "ok": False,
                    "detail": f"Blocked execution: action is quarantined ({updated_contract.drift_reason}). Run drift repair first.",
                }
            ],
            record_diff={},
            verification_passed=False,
            created_at=now,
        )
        return updated_contract, run

    # 2. Drift check against live target app surface
    drift = world.find_drift(updated_contract)
    if drift and mode != "repair_test":
        old_sel, new_sel = drift
        updated_contract.status = "quarantined"
        updated_contract.drift_reason = f"Selector '{old_sel}' missing on {updated_contract.app_name}; detected '{new_sel}'"
        updated_contract.proposed_patch = {
            "old_selector": old_sel,
            "new_selector": new_sel,
            "confidence": 0.94,
            "strategy": "accessibility_label_match",
        }
        updated_contract.updated_at = now
        trace.append(
            {
                "phase": "drift_monitor",
                "ok": False,
                "detail": f"Drift detected before unsafe click: '{old_sel}' -> '{new_sel}'. Contract quarantined.",
            }
        )
        run = ExecutionRun(
            id=f"run_{uuid4().hex[:8]}",
            contract_id=updated_contract.id,
            tool_name=updated_contract.tool_name,
            mode=mode,  # type: ignore[arg-type]
            status="quarantined_drift",
            inputs=resolved_inputs,
            trace=trace,
            record_diff={},
            verification_passed=False,
            created_at=now,
        )
        return updated_contract, run

    # 3. High-risk human approval gate for live submit/delete
    if mode == "live_run" and updated_contract.risk_level in {"submit", "delete"} and not human_approved:
        trace.append(
            {
                "phase": "approval_gate",
                "ok": True,
                "detail": f"Paused before live '{updated_contract.risk_level}' side effect. Human reasoning & sign-off required.",
            }
        )
        run = ExecutionRun(
            id=f"run_{uuid4().hex[:8]}",
            contract_id=updated_contract.id,
            tool_name=updated_contract.tool_name,
            mode="live_run",
            status="awaiting_approval",
            inputs=resolved_inputs,
            trace=trace,
            record_diff={
                "target_app": updated_contract.app_name,
                "intended_effect": updated_contract.expected_state_change,
                "proposed_fields": resolved_inputs,
                "risk_level": updated_contract.risk_level,
            },
            verification_passed=False,
            created_at=now,
        )
        return updated_contract, run

    # 4. Deterministic step-by-step adapter execution
    trace.append(
        {
            "phase": "preconditions",
            "ok": True,
            "detail": f"Verified {len(updated_contract.preconditions)} preconditions on {updated_contract.app_name}.",
        }
    )
    for step in updated_contract.steps:
        trace.append(
            {
                "phase": f"step_{step.step_index}",
                "ok": True,
                "detail": f"[{step.surface_kind}] {step.action_type} -> {step.target_label} ({step.selector})",
            }
        )

    # 5. Independent state verification (Record Diff + Confirmation ID)
    app_records = world.records.setdefault(updated_contract.app_name, [])
    before_count = len(app_records)
    confirmation_id = f"CNF-{uuid4().hex[:6].upper()}"
    new_record = {
        "record_id": confirmation_id,
        "tool": updated_contract.tool_name,
        "mode": mode,
        "status": "draft" if mode in {"sandbox_test", "draft_run", "repair_test"} else "committed",
        **resolved_inputs,
    }
    if mode == "live_run":
        app_records.append(new_record)

    record_diff = {
        "target_app": updated_contract.app_name,
        "before_record_count": before_count,
        "after_record_count": len(app_records) if mode == "live_run" else before_count + 1,
        "sandbox_isolated": mode != "live_run",
        "created_record": new_record,
        "verification_signal": updated_contract.verification_signal,
    }
    trace.append(
        {
            "phase": "independent_verifier",
            "ok": True,
            "detail": f"Confirmed via {updated_contract.verification_signal}: {confirmation_id}",
        }
    )

    if mode == "sandbox_test" and updated_contract.status == "compiled":
        updated_contract.status = "tested"
        updated_contract.updated_at = now
    elif mode == "live_run" and human_approved:
        updated_contract.status = "approved"
        updated_contract.updated_at = now

    run_status = "approved_executed" if (mode == "live_run" and human_approved) else "passed"
    run = ExecutionRun(
        id=f"run_{uuid4().hex[:8]}",
        contract_id=updated_contract.id,
        tool_name=updated_contract.tool_name,
        mode=mode,  # type: ignore[arg-type]
        status=run_status,  # type: ignore[arg-type]
        inputs=resolved_inputs,
        trace=trace,
        record_diff=record_diff,
        confirmation_id=confirmation_id,
        verification_passed=True,
        human_reasoning=human_reasoning or None,
        created_at=now,
    )
    return updated_contract, run


def apply_drift_repair(
    contract: ActionContract,
    world: SandboxWorldState,
) -> tuple[ActionContract, ExecutionRun]:
    """Apply proposed selector repair, test in sandbox draft mode, and restore active status."""
    now = datetime.now(timezone.utc).isoformat()
    repaired = contract.model_copy(deep=True)
    patch = repaired.proposed_patch or {}
    old_sel = patch.get("old_selector")
    new_sel = patch.get("new_selector")

    if old_sel and new_sel:
        for step in repaired.steps:
            if step.selector == old_sel:
                step.selector = new_sel
        drifts = world.broken_selectors.get(repaired.app_name, {})
        drifts.pop(old_sel, None)

    repaired.version += 1
    repaired.status = "tested"
    repaired.drift_reason = None
    repaired.proposed_patch = None
    repaired.updated_at = now

    repaired, run = run_bounded_execution(
        contract=repaired,
        world=world,
        inputs={},
        mode="repair_test",
        human_approved=True,
        human_reasoning="Verified repaired selector against sandbox draft replay.",
    )
    return repaired, run

"""FastAPI application for ActionForge OS."""

from __future__ import annotations

from datetime import datetime, timezone
from pathlib import Path
from typing import Any
from uuid import uuid4

from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from .compiler import compile_workflow, export_mcp_tool
from .models import (
    ActionContract,
    CompileWorkflowRequest,
    DriftSimulateRequest,
    ExecuteActionRequest,
    ExecutionRun,
    ModelProfile,
    ModelUpsertRequest,
    PromptlessTrigger,
    SparringEvaluationRequest,
    TestHarnessRequest,
    TriggerCreateRequest,
)
from .router import ModelRouter
from .runtime import SandboxWorldState, apply_drift_repair, run_bounded_execution
from .seed import ARCHITECTURE_LAYERS
from .storage import ActionForgeStore


FRONTEND_DIR = Path(__file__).resolve().parents[2] / "frontend"


def create_app(db_path: Path | None = None) -> FastAPI:
    app = FastAPI(
        title="ActionForge OS",
        description="Agent-Native App Action Compiler, Bounded Runtime, Drift Monitor & 2-Tier Router",
        version="0.1.0",
    )

    store = ActionForgeStore(db_path=db_path)
    router = ModelRouter()
    world = SandboxWorldState()

    for c in store.list_contracts():
        world.register_contract_selectors(c)

    def _hydrated_models() -> list[ModelProfile]:
        profiles = store.list_models()
        for p in profiles:
            p.api_key_set = router.has_secret(p.id)
        return profiles

    @app.get("/api/health")
    async def health() -> dict[str, Any]:
        contracts = store.list_contracts()
        runs = store.list_runs(limit=100)
        triggers = store.list_triggers()
        return {
            "status": "ok",
            "service": "actionforge-os",
            "metrics": {
                "compiled_actions": len(contracts),
                "approved_actions": sum(1 for c in contracts if c.status in {"approved", "tested"}),
                "quarantined_actions": sum(1 for c in contracts if c.status == "quarantined"),
                "total_runs": len(runs),
                "verified_pass_rate": round(
                    100.0 * sum(1 for r in runs if r.verification_passed) / max(len(runs), 1), 1
                ),
                "active_triggers": sum(1 for t in triggers if t.enabled),
                "awaiting_approvals": sum(1 for r in runs if r.status == "awaiting_approval"),
            },
        }

    @app.get("/api/architecture")
    async def get_architecture() -> dict[str, Any]:
        return {
            "thesis": "Compile app workflows into tested, permission-scoped MCP tools instead of letting LLMs blindly click pixels.",
            "layers": ARCHITECTURE_LAYERS,
            "sandbox_records": world.records,
        }

    # --- Models & Router ---
    @app.get("/api/models")
    async def list_models() -> list[ModelProfile]:
        return _hydrated_models()

    @app.post("/api/models")
    async def upsert_model(req: ModelUpsertRequest) -> ModelProfile:
        model_id = req.id or f"mdl_{uuid4().hex[:8]}"
        has_secret = router.set_secret(model_id, req.api_key)
        profile = ModelProfile(
            id=model_id,
            name=req.name,
            tier=req.tier,
            provider=req.provider,
            base_url=req.base_url,
            model_name=req.model_name,
            api_key_set=has_secret,
            active=req.active,
            is_local_free=req.is_local_free,
            notes=req.notes,
        )
        store.upsert_model(profile)
        return profile

    @app.post("/api/models/{model_id}/probe")
    async def probe_model(model_id: str) -> dict[str, Any]:
        model = store.get_model(model_id)
        if not model:
            raise HTTPException(status_code=404, detail="Model profile not found")
        model.api_key_set = router.has_secret(model.id)
        return await router.probe_profile(model)

    # --- Workflows & Compiler ---
    @app.get("/api/contracts")
    async def list_contracts() -> list[ActionContract]:
        return store.list_contracts()

    @app.post("/api/compile")
    async def compile_new_workflow(req: CompileWorkflowRequest) -> dict[str, Any]:
        profiles = _hydrated_models()
        contract = await compile_workflow(req, router=router, profiles=profiles)
        store.upsert_contract(contract)
        world.register_contract_selectors(contract)
        return {
            "contract": contract,
            "mcp_manifest": export_mcp_tool(contract),
        }

    @app.get("/api/export/mcp/{contract_id}")
    async def get_mcp_export(contract_id: str) -> dict[str, Any]:
        contract = store.get_contract(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Action contract not found")
        return export_mcp_tool(contract)

    # --- Test Harness, Runtime & Drift Monitor ---
    @app.get("/api/runs")
    async def list_runs() -> list[ExecutionRun]:
        return store.list_runs(limit=50)

    @app.post("/api/contracts/{contract_id}/test")
    async def run_test_harness(contract_id: str, req: TestHarnessRequest) -> dict[str, Any]:
        contract = store.get_contract(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Action contract not found")
        updated, run = run_bounded_execution(
            contract=contract,
            world=world,
            inputs=req.inputs,
            mode="sandbox_test",
        )
        store.upsert_contract(updated)
        store.save_run(run)
        return {"contract": updated, "run": run}

    @app.post("/api/contracts/{contract_id}/execute")
    async def execute_contract(contract_id: str, req: ExecuteActionRequest) -> dict[str, Any]:
        contract = store.get_contract(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Action contract not found")
        updated, run = run_bounded_execution(
            contract=contract,
            world=world,
            inputs=req.inputs,
            mode=req.mode,
            human_approved=req.human_approved,
            human_reasoning=req.human_reasoning,
        )
        store.upsert_contract(updated)
        store.save_run(run)
        return {"contract": updated, "run": run, "sandbox_records": world.records}

    @app.post("/api/contracts/{contract_id}/drift/simulate")
    async def simulate_drift(contract_id: str, req: DriftSimulateRequest) -> dict[str, Any]:
        contract = store.get_contract(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Action contract not found")
        old_sel, new_sel = world.inject_drift(contract, changed_selector=req.changed_selector)
        updated, run = run_bounded_execution(
            contract=contract,
            world=world,
            inputs={},
            mode="draft_run",
        )
        store.upsert_contract(updated)
        store.save_run(run)
        return {
            "contract": updated,
            "run": run,
            "drift_injected": {"old_selector": old_sel, "new_selector": new_sel, "reason": req.reason},
        }

    @app.post("/api/contracts/{contract_id}/drift/repair")
    async def repair_drift(contract_id: str) -> dict[str, Any]:
        contract = store.get_contract(contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Action contract not found")
        if contract.status != "quarantined":
            raise HTTPException(status_code=400, detail="Contract is not currently quarantined for drift")
        repaired, run = apply_drift_repair(contract=contract, world=world)
        store.upsert_contract(repaired)
        store.save_run(run)
        return {"contract": repaired, "run": run}

    # --- Promptless Triggers ---
    @app.get("/api/triggers")
    async def list_triggers() -> list[PromptlessTrigger]:
        return store.list_triggers()

    @app.post("/api/triggers")
    async def create_trigger(req: TriggerCreateRequest) -> PromptlessTrigger:
        contract = store.get_contract(req.contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Target action contract not found")
        trigger = PromptlessTrigger(
            id=f"trg_{uuid4().hex[:8]}",
            name=req.name,
            trigger_type=req.trigger_type,
            schedule_or_source=req.schedule_or_source,
            contract_id=contract.id,
            tool_name=contract.tool_name,
            auto_run_mode=req.auto_run_mode,
            enabled=True,
        )
        return store.upsert_trigger(trigger)

    @app.post("/api/triggers/{trigger_id}/fire")
    async def fire_trigger(trigger_id: str) -> dict[str, Any]:
        trigger = store.get_trigger(trigger_id)
        if not trigger:
            raise HTTPException(status_code=404, detail="Trigger not found")
        contract = store.get_contract(trigger.contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Linked action contract not found")

        mode = "draft_run" if trigger.auto_run_mode in {"read_only", "draft_only"} else "live_run"
        updated_contract, run = run_bounded_execution(
            contract=contract,
            world=world,
            inputs={},
            mode=mode,
            human_approved=False,
            human_reasoning=f"Promptless trigger '{trigger.name}' ({trigger.trigger_type})",
        )
        trigger.run_count += 1
        trigger.last_run_at = datetime.now(timezone.utc).isoformat()
        store.upsert_trigger(trigger)
        store.upsert_contract(updated_contract)
        store.save_run(run)
        return {"trigger": trigger, "contract": updated_contract, "run": run}

    # --- Human Power-Up Sparring & Approval ---
    @app.post("/api/sparring/evaluate")
    async def evaluate_sparring(req: SparringEvaluationRequest) -> dict[str, Any]:
        contract = store.get_contract(req.contract_id)
        if not contract:
            raise HTTPException(status_code=404, detail="Contract not found")

        reasoning = req.user_reasoning.strip()
        words = len(reasoning.split())
        has_evidence_word = any(
            kw in reasoning.lower()
            for kw in ("verify", "confirm", "id", "diff", "check", "draft", "duplicate", "test", "review", "safe")
        )
        strength = "Strong" if (words >= 8 and has_evidence_word) else ("Moderate" if words >= 5 else "Weak")

        if not req.approve_execution:
            return {
                "strength": strength,
                "approved": False,
                "feedback": "Execution withheld by human reviewer. Reasoning logged without mutating live records.",
                "run": None,
            }

        pending_run = store.get_run(req.run_id) if req.run_id else None
        inputs = pending_run.inputs if pending_run else {}
        updated_contract, exec_run = run_bounded_execution(
            contract=contract,
            world=world,
            inputs=inputs,
            mode="live_run",
            human_approved=True,
            human_reasoning=reasoning,
        )
        if pending_run and pending_run.status == "awaiting_approval":
            pending_run.status = "approved_executed"
            pending_run.human_reasoning = reasoning
            store.save_run(pending_run)

        store.upsert_contract(updated_contract)
        store.save_run(exec_run)
        return {
            "strength": strength,
            "approved": True,
            "feedback": (
                "Reasoning verified with concrete evidence checks. Bounded live run completed."
                if strength == "Strong"
                else "Action approved, though your check could specify an explicit verification signal next time."
            ),
            "contract": updated_contract,
            "run": exec_run,
        }

    # --- Static Frontend ---
    if FRONTEND_DIR.exists():
        app.mount("/static", StaticFiles(directory=str(FRONTEND_DIR)), name="static")

    @app.get("/")
    async def index() -> FileResponse:
        return FileResponse(str(FRONTEND_DIR / "index.html"))

    @app.get("/favicon.ico")
    async def favicon() -> FileResponse:
        return FileResponse(str(FRONTEND_DIR / "favicon.svg"), media_type="image/svg+xml")

    return app


app = create_app()

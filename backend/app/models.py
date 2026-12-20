"""Pydantic domain schemas for ActionForge OS."""

from __future__ import annotations

from typing import Any, Literal
from urllib.parse import urlparse
from pydantic import BaseModel, Field, field_validator


RiskLevel = Literal["read", "draft", "edit", "submit", "delete"]
ActionStatus = Literal["compiled", "tested", "approved", "quarantined"]
ModelTier = Literal["fast_local", "deep_reasoning", "byo_api", "deterministic_builtin"]
SurfaceKind = Literal["official_api", "dom_accessibility", "local_ui"]


class ModelProfile(BaseModel):
    """Configured model endpoint with secrets stripped from responses."""

    id: str
    name: str
    tier: ModelTier
    provider: str
    base_url: str
    model_name: str
    api_key_set: bool = False
    active: bool = False
    is_local_free: bool = True
    notes: str = ""


class ModelUpsertRequest(BaseModel):
    """Create or update a model profile without returning secrets."""

    id: str | None = None
    name: str = Field(min_length=2, max_length=80)
    tier: ModelTier
    provider: str = Field(min_length=2, max_length=40)
    base_url: str = Field(min_length=4, max_length=240)
    model_name: str = Field(min_length=1, max_length=120)
    api_key: str | None = None
    active: bool = True
    is_local_free: bool = False
    notes: str = ""

    @field_validator("name", "provider", "model_name")
    @classmethod
    def _non_blank(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 1:
            raise ValueError("Field cannot be blank whitespace")
        return cleaned

    @field_validator("base_url")
    @classmethod
    def _safe_http_url(cls, v: str) -> str:
        cleaned = v.strip()
        parsed = urlparse(cleaned)
        if parsed.scheme not in {"http", "https", "local"} or not parsed.netloc:
            raise ValueError("base_url must use http://, https://, or local:// with a valid host")
        return cleaned


class RecordedStep(BaseModel):
    """Single authorized interaction captured during workflow recording."""

    step_index: int = Field(ge=1)
    action_type: Literal["navigate", "input", "select", "click", "api_call", "upload", "assert"]
    target_label: str
    selector: str
    surface_kind: SurfaceKind = "dom_accessibility"
    sample_value: str = ""
    is_sensitive: bool = False
    pre_state: dict[str, Any] = Field(default_factory=dict)
    post_state: dict[str, Any] = Field(default_factory=dict)


class ParameterSchema(BaseModel):
    """Typed parameter inferred for a compiled action contract."""

    name: str
    param_type: Literal["string", "number", "boolean", "array"] = "string"
    required: bool = True
    description: str
    example: Any = None


class ActionContract(BaseModel):
    """Typed, testable, permission-scoped MCP action compiled from a recording."""

    id: str
    tool_name: str
    title: str
    app_name: str
    surface_mode: Literal["official_api", "dom_accessibility", "hybrid"]
    goal: str
    risk_level: RiskLevel
    status: ActionStatus = "compiled"
    version: int = 1
    parameters: list[ParameterSchema] = Field(default_factory=list)
    preconditions: list[str] = Field(default_factory=list)
    idempotency_rule: str
    expected_state_change: str
    verification_signal: str
    recovery_instructions: list[str] = Field(default_factory=list)
    ambiguities: list[str] = Field(default_factory=list)
    steps: list[RecordedStep] = Field(default_factory=list)
    compiler_engine: str = "deterministic-builtin"
    drift_reason: str | None = None
    proposed_patch: dict[str, Any] | None = None
    sparring_questions: list[str] = Field(default_factory=list)
    created_at: str
    updated_at: str


class CompileWorkflowRequest(BaseModel):
    """Input payload for compiling a recorded workflow into an ActionContract."""

    title: str = Field(min_length=3, max_length=120)
    app_name: str = Field(min_length=2, max_length=80)
    goal: str = Field(min_length=5, max_length=500)
    risk_level: RiskLevel = "draft"
    has_official_api: bool = False
    openapi_endpoint: str | None = None
    steps: list[RecordedStep] = Field(min_length=1)
    prefer_live_llm: bool = False

    @field_validator("title")
    @classmethod
    def _valid_title(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 3:
            raise ValueError("title must have at least 3 non-whitespace characters")
        return cleaned

    @field_validator("app_name")
    @classmethod
    def _valid_app_name(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("app_name must have at least 2 non-whitespace characters")
        return cleaned

    @field_validator("goal")
    @classmethod
    def _valid_goal(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 5:
            raise ValueError("goal must have at least 5 non-whitespace characters")
        return cleaned


class ExecutionRun(BaseModel):
    """Auditable trace of a sandbox test, draft run, repair test, or live execution."""

    id: str
    contract_id: str
    tool_name: str
    mode: Literal["sandbox_test", "draft_run", "live_run", "repair_test"]
    status: Literal["passed", "awaiting_approval", "quarantined_drift", "failed", "approved_executed"]
    inputs: dict[str, Any] = Field(default_factory=dict)
    trace: list[dict[str, Any]] = Field(default_factory=list)
    record_diff: dict[str, Any] = Field(default_factory=dict)
    confirmation_id: str | None = None
    verification_passed: bool = False
    human_reasoning: str | None = None
    created_at: str


class TestHarnessRequest(BaseModel):
    """Inputs for running a contract in isolated draft/sandbox test mode."""

    inputs: dict[str, Any] = Field(default_factory=dict)


class ExecuteActionRequest(BaseModel):
    """Inputs for executing a compiled action with optional human sparring note."""

    inputs: dict[str, Any] = Field(default_factory=dict)
    mode: Literal["draft_run", "live_run"] = "draft_run"
    human_approved: bool = False
    human_reasoning: str = ""


class DriftSimulateRequest(BaseModel):
    """Simulate a UI selector or schema change on a target app."""

    changed_selector: str | None = None
    reason: str = "Target portal changed field selector after release update"


class PromptlessTrigger(BaseModel):
    """Event or schedule-driven trigger that runs safe actions without prompting."""

    id: str
    name: str
    trigger_type: Literal["schedule", "webhook", "file_watch"]
    schedule_or_source: str
    contract_id: str
    tool_name: str
    auto_run_mode: Literal["read_only", "draft_only", "approval_required"]
    enabled: bool = True
    last_run_at: str | None = None
    run_count: int = 0


class TriggerCreateRequest(BaseModel):
    """Request to register a promptless autonomous trigger."""

    name: str = Field(min_length=3, max_length=100)
    trigger_type: Literal["schedule", "webhook", "file_watch"]
    schedule_or_source: str = Field(min_length=2, max_length=120)
    contract_id: str
    auto_run_mode: Literal["read_only", "draft_only", "approval_required"] = "draft_only"

    @field_validator("name", "schedule_or_source")
    @classmethod
    def _valid_trigger_fields(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 2:
            raise ValueError("Trigger field cannot be blank")
        return cleaned


class SparringEvaluationRequest(BaseModel):
    """Human reasoning check submitted before approving a high-risk action or repair."""

    run_id: str | None = None
    contract_id: str
    user_reasoning: str = Field(min_length=5, max_length=1200)
    approve_execution: bool = True

    @field_validator("user_reasoning")
    @classmethod
    def _valid_reasoning(cls, v: str) -> str:
        cleaned = v.strip()
        if len(cleaned) < 5:
            raise ValueError("user_reasoning must contain at least 5 non-whitespace characters")
        return cleaned

"""SQLite persistence layer for ActionForge OS."""

from __future__ import annotations

import json
import os
import sqlite3
from pathlib import Path

from .models import ActionContract, ExecutionRun, ModelProfile, PromptlessTrigger
from .seed import (
    default_contracts,
    default_model_profiles,
    default_runs,
    default_triggers,
)


def resolve_db_path() -> Path:
    custom = os.environ.get("ACTIONFORGE_DB_PATH")
    if custom:
        path = Path(custom)
    else:
        root = Path(__file__).resolve().parents[2]
        path = root / "data" / "actionforge.db"
    path.parent.mkdir(parents=True, exist_ok=True)
    return path


class ActionForgeStore:
    """Thread-safe SQLite store preserving contracts, runs, triggers, and model configs."""

    def __init__(self, db_path: Path | None = None) -> None:
        self.db_path = db_path or resolve_db_path()
        self._init_schema()
        self._seed_if_empty()

    def _connect(self) -> sqlite3.Connection:
        conn = sqlite3.connect(self.db_path, check_same_thread=False)
        conn.row_factory = sqlite3.Row
        return conn

    def _init_schema(self) -> None:
        with self._connect() as conn:
            conn.executescript(
                """
                CREATE TABLE IF NOT EXISTS models (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS contracts (
                    id TEXT PRIMARY KEY,
                    updated_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS runs (
                    id TEXT PRIMARY KEY,
                    created_at TEXT NOT NULL,
                    payload TEXT NOT NULL
                );
                CREATE TABLE IF NOT EXISTS triggers (
                    id TEXT PRIMARY KEY,
                    payload TEXT NOT NULL
                );
                """
            )

    def _seed_if_empty(self) -> None:
        with self._connect() as conn:
            model_count = conn.execute("SELECT COUNT(*) FROM models").fetchone()[0]
            if model_count == 0:
                for m in default_model_profiles():
                    conn.execute(
                        "INSERT INTO models (id, payload) VALUES (?, ?)",
                        (m.id, m.model_dump_json()),
                    )

            contract_count = conn.execute("SELECT COUNT(*) FROM contracts").fetchone()[0]
            if contract_count == 0:
                for c in default_contracts():
                    conn.execute(
                        "INSERT INTO contracts (id, updated_at, payload) VALUES (?, ?, ?)",
                        (c.id, c.updated_at, c.model_dump_json()),
                    )
                for r in default_runs():
                    conn.execute(
                        "INSERT INTO runs (id, created_at, payload) VALUES (?, ?, ?)",
                        (r.id, r.created_at, r.model_dump_json()),
                    )
                for t in default_triggers():
                    conn.execute(
                        "INSERT INTO triggers (id, payload) VALUES (?, ?)",
                        (t.id, t.model_dump_json()),
                    )

    # --- Models ---
    def list_models(self) -> list[ModelProfile]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM models").fetchall()
        return [ModelProfile.model_validate_json(r["payload"]) for r in rows]

    def upsert_model(self, profile: ModelProfile) -> ModelProfile:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO models (id, payload) VALUES (?, ?)
                ON CONFLICT(id) DO UPDATE SET payload = excluded.payload
                """,
                (profile.id, profile.model_dump_json()),
            )
        return profile

    def get_model(self, model_id: str) -> ModelProfile | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM models WHERE id = ?", (model_id,)).fetchone()
        return ModelProfile.model_validate_json(row["payload"]) if row else None

    # --- Contracts ---
    def list_contracts(self) -> list[ActionContract]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM contracts ORDER BY updated_at DESC").fetchall()
        return [ActionContract.model_validate_json(r["payload"]) for r in rows]

    def get_contract(self, contract_id: str) -> ActionContract | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM contracts WHERE id = ?", (contract_id,)).fetchone()
        return ActionContract.model_validate_json(row["payload"]) if row else None

    def upsert_contract(self, contract: ActionContract) -> ActionContract:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO contracts (id, updated_at, payload) VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET
                    updated_at = excluded.updated_at,
                    payload = excluded.payload
                """,
                (contract.id, contract.updated_at, contract.model_dump_json()),
            )
        return contract

    # --- Execution Runs ---
    def list_runs(self, limit: int = 50) -> list[ExecutionRun]:
        with self._connect() as conn:
            rows = conn.execute(
                "SELECT payload FROM runs ORDER BY created_at DESC LIMIT ?", (limit,)
            ).fetchall()
        return [ExecutionRun.model_validate_json(r["payload"]) for r in rows]

    def get_run(self, run_id: str) -> ExecutionRun | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM runs WHERE id = ?", (run_id,)).fetchone()
        return ExecutionRun.model_validate_json(row["payload"]) if row else None

    def save_run(self, run: ExecutionRun) -> ExecutionRun:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO runs (id, created_at, payload) VALUES (?, ?, ?)
                ON CONFLICT(id) DO UPDATE SET payload = excluded.payload
                """,
                (run.id, run.created_at, run.model_dump_json()),
            )
        return run

    # --- Promptless Triggers ---
    def list_triggers(self) -> list[PromptlessTrigger]:
        with self._connect() as conn:
            rows = conn.execute("SELECT payload FROM triggers").fetchall()
        return [PromptlessTrigger.model_validate_json(r["payload"]) for r in rows]

    def get_trigger(self, trigger_id: str) -> PromptlessTrigger | None:
        with self._connect() as conn:
            row = conn.execute("SELECT payload FROM triggers WHERE id = ?", (trigger_id,)).fetchone()
        return PromptlessTrigger.model_validate_json(row["payload"]) if row else None

    def upsert_trigger(self, trigger: PromptlessTrigger) -> PromptlessTrigger:
        with self._connect() as conn:
            conn.execute(
                """
                INSERT INTO triggers (id, payload) VALUES (?, ?)
                ON CONFLICT(id) DO UPDATE SET payload = excluded.payload
                """,
                (trigger.id, trigger.model_dump_json()),
            )
        return trigger

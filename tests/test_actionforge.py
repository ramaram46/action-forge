"""Automated tests for ActionForge OS compiler, router, bounded runtime, drift repair & API."""

from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from starlette.testclient import TestClient

from backend.app.main import create_app


class ActionForgeIntegrationTests(unittest.TestCase):
    def setUp(self) -> None:
        self._tmp = tempfile.TemporaryDirectory()
        db_path = Path(self._tmp.name) / "test_actionforge.db"
        self.app = create_app(db_path=db_path)
        self.client = TestClient(self.app)

    def tearDown(self) -> None:
        self._tmp.cleanup()

    def test_health_and_architecture_seeded(self) -> None:
        health = self.client.get("/api/health")
        self.assertEqual(health.status_code, 200)
        payload = health.json()
        self.assertEqual(payload["status"], "ok")
        self.assertGreaterEqual(payload["metrics"]["compiled_actions"], 3)

        arch = self.client.get("/api/architecture")
        self.assertEqual(arch.status_code, 200)
        self.assertEqual(len(arch.json()["layers"]), 8)

    def test_secret_vault_never_leaks_api_key(self) -> None:
        secret = "sk-super-secret-test-key-999"
        res = self.client.post(
            "/api/models",
            json={
                "id": "byo-openai-compat",
                "name": "Test BYO API",
                "tier": "byo_api",
                "provider": "openai-compatible",
                "base_url": "https://api.example.invalid/v1",
                "model_name": "test-model",
                "api_key": secret,
                "active": True,
                "is_local_free": False,
            },
        )
        self.assertEqual(res.status_code, 200)
        body = res.json()
        self.assertTrue(body["api_key_set"])
        self.assertNotIn(secret, res.text)

        models_res = self.client.get("/api/models")
        self.assertEqual(models_res.status_code, 200)
        self.assertNotIn(secret, models_res.text)

    def test_compile_test_and_mcp_export_flow(self) -> None:
        compile_res = self.client.post(
            "/api/compile",
            json={
                "title": "Stage Expense Draft",
                "app_name": "Expense Hub",
                "goal": "Upload invoice receipt and create expense draft",
                "risk_level": "draft",
                "has_official_api": False,
                "steps": [
                    {
                        "step_index": 1,
                        "action_type": "input",
                        "target_label": "Vendor",
                        "selector": "#vendor-input",
                        "surface_kind": "dom_accessibility",
                        "sample_value": "CloudCompute",
                    },
                    {
                        "step_index": 2,
                        "action_type": "input",
                        "target_label": "Amount",
                        "selector": "#expense-amount",
                        "surface_kind": "dom_accessibility",
                        "sample_value": "120.5",
                    },
                    {
                        "step_index": 3,
                        "action_type": "input",
                        "target_label": "Portal Token",
                        "selector": "#portal-secret",
                        "surface_kind": "dom_accessibility",
                        "sample_value": "plain-token-should-be-masked",
                        "is_sensitive": True,
                    },
                ],
            },
        )
        self.assertEqual(compile_res.status_code, 200)
        compiled = compile_res.json()["contract"]
        self.assertEqual(compiled["status"], "compiled")
        self.assertEqual(compiled["steps"][2]["sample_value"], "<vault:least-privilege-secret>")
        self.assertNotIn("plain-token-should-be-masked", compile_res.text)

        # Test harness executes in isolated sandbox and verifies confirmation ID
        test_res = self.client.post(f"/api/contracts/{compiled['id']}/test", json={"inputs": {}})
        self.assertEqual(test_res.status_code, 200)
        run = test_res.json()["run"]
        self.assertEqual(run["status"], "passed")
        self.assertTrue(run["verification_passed"])
        self.assertTrue(run["confirmation_id"].startswith("CNF-"))
        self.assertEqual(test_res.json()["contract"]["status"], "tested")

        mcp_res = self.client.get(f"/api/export/mcp/{compiled['id']}")
        self.assertEqual(mcp_res.status_code, 200)
        self.assertEqual(mcp_res.json()["tool"]["name"], compiled["tool_name"])

    def test_drift_quarantine_and_repair_loop(self) -> None:
        drift_res = self.client.post(
            "/api/contracts/act_claim_draft/drift/simulate",
            json={"reason": "Portal v2 changed selector"},
        )
        self.assertEqual(drift_res.status_code, 200)
        self.assertEqual(drift_res.json()["contract"]["status"], "quarantined")
        self.assertEqual(drift_res.json()["run"]["status"], "quarantined_drift")

        # Quarantined action must refuse blind execution
        blocked = self.client.post(
            "/api/contracts/act_claim_draft/execute",
            json={"inputs": {}, "mode": "draft_run"},
        )
        self.assertEqual(blocked.status_code, 200)
        self.assertEqual(blocked.json()["run"]["status"], "quarantined_drift")
        self.assertFalse(blocked.json()["run"]["verification_passed"])

        # Drift repair increments version, tests in sandbox, and restores working state
        repair = self.client.post("/api/contracts/act_claim_draft/drift/repair")
        self.assertEqual(repair.status_code, 200)
        self.assertEqual(repair.json()["contract"]["status"], "tested")
        self.assertEqual(repair.json()["contract"]["version"], 2)
        self.assertTrue(repair.json()["run"]["verification_passed"])

    def test_high_risk_approval_gate_and_sparring(self) -> None:
        paused = self.client.post(
            "/api/contracts/act_support_submit/execute",
            json={"inputs": {"ticket_id": "TKT-900", "severity": "P1"}, "mode": "live_run"},
        )
        self.assertEqual(paused.status_code, 200)
        paused_run = paused.json()["run"]
        self.assertEqual(paused_run["status"], "awaiting_approval")

        approved = self.client.post(
            "/api/sparring/evaluate",
            json={
                "run_id": paused_run["id"],
                "contract_id": "act_support_submit",
                "user_reasoning": "Verified ticket ID TKT-900 and confirmed no duplicate alert exists before escalation.",
                "approve_execution": True,
            },
        )
        self.assertEqual(approved.status_code, 200)
        self.assertEqual(approved.json()["strength"], "Strong")
        self.assertTrue(approved.json()["approved"])
        self.assertEqual(approved.json()["run"]["status"], "approved_executed")

    def test_promptless_trigger_creation_and_fire(self) -> None:
        create = self.client.post(
            "/api/triggers",
            json={
                "name": "Hourly Expense Poll",
                "trigger_type": "schedule",
                "schedule_or_source": "0 * * * *",
                "contract_id": "act_expense_sync",
                "auto_run_mode": "read_only",
            },
        )
        self.assertEqual(create.status_code, 200)
        trg_id = create.json()["id"]

        fire = self.client.post(f"/api/triggers/{trg_id}/fire")
        self.assertEqual(fire.status_code, 200)
        self.assertEqual(fire.json()["trigger"]["run_count"], 1)
        self.assertTrue(fire.json()["run"]["verification_passed"])

    def test_frontend_static_assets_served(self) -> None:
        html_res = self.client.get("/")
        self.assertEqual(html_res.status_code, 200)
        self.assertIn("ActionForge", html_res.text)

        css_res = self.client.get("/static/styles.css")
        self.assertEqual(css_res.status_code, 200)
        self.assertIn("color-scheme: light dark", css_res.text)

        js_res = self.client.get("/static/app.js")
        self.assertEqual(js_res.status_code, 200)
        self.assertIn("startViewTransition", js_res.text)


if __name__ == "__main__":
    unittest.main()

"""Two-tier universal model router (Local 3B / gpt-oss / BYO OpenAI-compatible APIs)."""

from __future__ import annotations

import asyncio
import json
import os
import urllib.error
import urllib.request
from typing import Any

from .models import ModelProfile


class ModelRouter:
    """Routes fast triage to Tier-1 local 3B models and deep synthesis to Tier-2/BYO APIs.

    Secrets are held inside an isolated in-memory vault and never returned in API payloads
    or injected into model prompts.
    """

    def __init__(self) -> None:
        self._secret_vault: dict[str, str] = {}
        env_key = os.environ.get("ACTIONFORGE_API_KEY", "").strip()
        if env_key:
            self._secret_vault["byo-openai-compat"] = env_key

    def set_secret(self, profile_id: str, api_key: str | None) -> bool:
        """Store or clear an API key for a profile without exposing it."""
        if api_key is None:
            return profile_id in self._secret_vault
        cleaned = api_key.strip()
        if cleaned:
            self._secret_vault[profile_id] = cleaned
            return True
        self._secret_vault.pop(profile_id, None)
        return False

    def has_secret(self, profile_id: str) -> bool:
        return bool(self._secret_vault.get(profile_id))

    def select_profile(self, profiles: list[ModelProfile], prefer_deep: bool = True) -> ModelProfile:
        """Pick the best active profile for the requested cognitive tier."""
        active = [p for p in profiles if p.active]
        if prefer_deep:
            for tier in ("byo_api", "deep_reasoning", "fast_local", "deterministic_builtin"):
                for p in active:
                    if p.tier == tier:
                        if tier == "byo_api" and not self.has_secret(p.id):
                            continue
                        return p
        else:
            for tier in ("fast_local", "deep_reasoning", "byo_api", "deterministic_builtin"):
                for p in active:
                    if p.tier == tier:
                        if tier == "byo_api" and not self.has_secret(p.id):
                            continue
                        return p
        return ModelProfile(
            id="deterministic-builtin",
            name="ActionForge Built-in Compiler",
            tier="deterministic_builtin",
            provider="builtin",
            base_url="local://deterministic",
            model_name="actionforge-compiler-v1",
            api_key_set=False,
            active=True,
            is_local_free=True,
            notes="Zero-network deterministic compiler & state verifier fallback.",
        )

    def _sync_chat_completion(
        self,
        profile: ModelProfile,
        system_prompt: str,
        user_prompt: str,
        timeout_sec: float = 4.5,
    ) -> dict[str, Any]:
        """Call an OpenAI-compatible /chat/completions endpoint synchronously."""
        endpoint = profile.base_url.rstrip("/")
        if not endpoint.endswith("/chat/completions"):
            endpoint = f"{endpoint}/chat/completions"

        headers = {"Content-Type": "application/json"}
        secret = self._secret_vault.get(profile.id)
        if secret:
            headers["Authorization"] = f"Bearer {secret}"

        payload = json.dumps(
            {
                "model": profile.model_name,
                "messages": [
                    {"role": "system", "content": system_prompt},
                    {"role": "user", "content": user_prompt},
                ],
                "temperature": 0.1,
                "max_tokens": 500,
            }
        ).encode("utf-8")

        req = urllib.request.Request(endpoint, data=payload, headers=headers, method="POST")
        with urllib.request.urlopen(req, timeout=timeout_sec) as resp:
            body = json.loads(resp.read().decode("utf-8"))
        content = body["choices"][0]["message"]["content"]
        return {"ok": True, "engine": f"{profile.provider}:{profile.model_name}", "content": content}

    async def probe_profile(self, profile: ModelProfile) -> dict[str, Any]:
        """Verify live reachability of an OpenAI-compatible or Ollama endpoint."""
        if profile.tier == "deterministic_builtin":
            return {
                "reachable": True,
                "engine": profile.model_name,
                "detail": "Built-in deterministic compiler ready (offline, 0 ms latency).",
            }
        if profile.tier == "byo_api" and not self.has_secret(profile.id):
            return {
                "reachable": False,
                "engine": f"{profile.provider}:{profile.model_name}",
                "detail": "No API key stored in server vault yet. Add a key or switch to local Ollama.",
            }
        try:
            res = await asyncio.to_thread(
                self._sync_chat_completion,
                profile,
                "Reply with OK.",
                "Ping",
                2.5,
            )
            return {
                "reachable": True,
                "engine": res["engine"],
                "detail": "Live model endpoint responded cleanly.",
            }
        except (urllib.error.URLError, TimeoutError, KeyError, json.JSONDecodeError, ValueError) as exc:
            return {
                "reachable": False,
                "engine": f"{profile.provider}:{profile.model_name}",
                "detail": f"Endpoint unavailable ({type(exc).__name__}); ActionForge auto-routes to built-in fallback.",
            }

    async def generate_json_hint(
        self,
        profiles: list[ModelProfile],
        system_prompt: str,
        user_prompt: str,
        prefer_deep: bool = True,
        allow_live_call: bool = False,
    ) -> dict[str, Any]:
        """Attempt live Tier-1/Tier-2 inference when requested, falling back cleanly."""
        profile = self.select_profile(profiles, prefer_deep=prefer_deep)
        if not allow_live_call or profile.tier == "deterministic_builtin":
            return {
                "used_live_llm": False,
                "engine": f"builtin:actionforge-compiler-v1 (routed={profile.model_name})",
                "data": None,
            }
        try:
            res = await asyncio.to_thread(self._sync_chat_completion, profile, system_prompt, user_prompt, 4.0)
            return {
                "used_live_llm": True,
                "engine": res["engine"],
                "data": res["content"],
            }
        except Exception:
            return {
                "used_live_llm": False,
                "engine": f"fallback:deterministic-builtin (from {profile.model_name})",
                "data": None,
            }

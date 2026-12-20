# Contributing to ActionForge OS

Thank you for helping build open-source, deterministic, permission-scoped MCP tools for everyday software and local models.

## Local Development Setup

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python3 -m uvicorn backend.app.main:app --reload --port 8790
```

## Running Tests

### 1. Core API + Security + 1,000-Agent MiroFish-Style Swarm Stress Suite
```bash
python3 -m unittest tests.test_actionforge tests.test_mirofish_swarm -v
```

### 2. Full Real-Browser Playwright E2E Suite
Requires `playwright` and Chromium installed:
```bash
python3 -m unittest tests.test_e2e_playwright -v
```

## Architecture Rules

1. **Never expose secrets to model context**: Keep API keys inside `ModelRouter._secret_vault` and mask `is_sensitive` step values prior to schema compilation.
2. **Quarantine on drift**: Never auto-guess selectors when the target surface changes; quarantine, propose a patch, and verify in draft mode first.
3. **Verify independently**: Every compiled tool must confirm outcomes via record diffs or confirmation IDs rather than UI toast banners.

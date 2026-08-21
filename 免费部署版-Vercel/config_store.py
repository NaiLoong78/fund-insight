from __future__ import annotations

import json
from pathlib import Path


DEFAULT = {"deepseek_api_key": "", "deepseek_model": "deepseek-chat", "candidate_limit": 80, "risk_free_rate": 0.02}


class ConfigStore:
    def __init__(self, path: Path):
        self.path = path
        self.path.parent.mkdir(parents=True, exist_ok=True)

    def load(self) -> dict:
        if not self.path.exists():
            return DEFAULT.copy()
        try:
            return {**DEFAULT, **json.loads(self.path.read_text(encoding="utf-8"))}
        except Exception:
            return DEFAULT.copy()

    def save(self, value: dict):
        self.path.write_text(json.dumps(value, ensure_ascii=False, indent=2), encoding="utf-8")

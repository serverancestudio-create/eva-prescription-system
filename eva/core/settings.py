"""
Persistent application settings (JSON on disk).

Deep-merge on load so new keys introduced in later versions appear with
sensible defaults without wiping user customisation.
"""

from __future__ import annotations

import copy
import json
from typing import Any, Optional

from eva.core.config import DEFAULT_SETTINGS, SETTINGS_PATH
from eva.core.utils import log_error


class SettingsManager:
    def __init__(self) -> None:
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.load()

    def load(self) -> None:
        if SETTINGS_PATH.exists():
            try:
                with open(SETTINGS_PATH, encoding="utf-8") as f:
                    loaded = json.load(f)
                self._deep_merge(self.settings, loaded)
            except Exception as e:
                log_error("SettingsManager.load: failed to read settings.json", e)

    def _deep_merge(self, base: dict, override: dict) -> None:
        for k, v in override.items():
            if isinstance(v, dict) and isinstance(base.get(k), dict):
                self._deep_merge(base[k], v)
            else:
                base[k] = v

    def save(self) -> None:
        with open(SETTINGS_PATH, "w", encoding="utf-8") as f:
            json.dump(self.settings, f, indent=2, ensure_ascii=False)

    def get(self, key: str, default: Any = None) -> Any:
        return self.settings.get(key, default)

    def set(self, key: str, value: Any) -> None:
        self.settings[key] = value
        self.save()

    def reset_to_default(self) -> None:
        self.settings = copy.deepcopy(DEFAULT_SETTINGS)
        self.save()

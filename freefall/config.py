"""Runtime configuration. Everything stays on this machine by default."""

from __future__ import annotations

import json
import os
from dataclasses import asdict, dataclass, field
from pathlib import Path


DEFAULT_MODEL = "qwen3-vl:8b"
DEFAULT_OLLAMA_HOST = "http://127.0.0.1:11434"
DEFAULT_STEP_LIMIT = 25
DEFAULT_WHISPER_MODEL = "base"
DEFAULT_NUM_PREDICT = 512
STOP_HOTKEY = "<f8>"
PTT_HOTKEY = "<f9>"


def config_dir() -> Path:
    if os.name == "nt":
        root = Path(os.environ.get("APPDATA", Path.home() / "AppData" / "Roaming"))
    else:
        root = Path(os.environ.get("XDG_CONFIG_HOME", Path.home() / ".config"))
    path = root / "freefall"
    path.mkdir(parents=True, exist_ok=True)
    return path


def config_path() -> Path:
    return config_dir() / "config.json"


@dataclass
class Config:
    model: str = DEFAULT_MODEL
    ollama_host: str = DEFAULT_OLLAMA_HOST
    backend: str = "ollama"
    step_limit: int = DEFAULT_STEP_LIMIT
    whisper_model: str = DEFAULT_WHISPER_MODEL
    dry_run: bool = False
    guide_mode: bool = False
    confirm_risky: bool = True
    mouse_takeover_px: int = 12
    screenshot_max_width: int = 1280
    coord_space: str = "auto"  # auto | pixels | norm1000 | norm1
    think: bool = False
    num_predict: int = DEFAULT_NUM_PREDICT
    stop_hotkey: str = STOP_HOTKEY
    ptt_hotkey: str = PTT_HOTKEY
    extra: dict = field(default_factory=dict)

    def save(self, path: Path | None = None) -> None:
        target = path or config_path()
        target.write_text(json.dumps(asdict(self), indent=2), encoding="utf-8")

    @classmethod
    def load(cls, path: Path | None = None) -> "Config":
        target = path or config_path()
        if not target.exists():
            cfg = cls()
            cfg.save(target)
            return cfg
        data = json.loads(target.read_text(encoding="utf-8"))
        known = {k: v for k, v in data.items() if k in cls.__dataclass_fields__}
        return cls(**known)

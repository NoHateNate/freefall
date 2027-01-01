"""Ollama backend. Talks only to localhost by default. No API keys."""

from __future__ import annotations

import base64
import io
import json
import urllib.error
import urllib.request
from typing import Any

from PIL import Image

from freefall.config import DEFAULT_MODEL, DEFAULT_NUM_PREDICT, DEFAULT_OLLAMA_HOST
from freefall.models.base import SYSTEM_PROMPT, ModelError, build_user_prompt


class OllamaVisionModel:
    name = "ollama"

    def __init__(
        self,
        model: str = DEFAULT_MODEL,
        host: str = DEFAULT_OLLAMA_HOST,
        timeout_s: float = 120.0,
        coord_space: str = "auto",
        think: bool = False,
        num_predict: int = DEFAULT_NUM_PREDICT,
    ) -> None:
        self.model = model
        self.host = host.rstrip("/")
        self.timeout_s = timeout_s
        self.think = bool(think)
        self.num_predict = int(num_predict)
        self._omit_think = False
        # qwen3-vl grounds on a 0-1000 grid; other models usually emit pixels.
        if coord_space == "auto" and "qwen3-vl" in model:
            self.coord_space = "norm1000"
        else:
            self.coord_space = coord_space

    def available(self) -> tuple[bool, str]:
        try:
            data = self._get("/api/tags")
        except ModelError as exc:
            return False, str(exc)
        names = [m.get("name", "") for m in data.get("models", [])]
        if any(n == self.model or n.startswith(self.model) for n in names):
            return True, f"Ollama is running with {self.model}"
        if names:
            return False, f"Ollama is running but {self.model} is not pulled. Found: {', '.join(names[:8])}"
        return False, "Ollama is running but no models are pulled yet."

    def decide(
        self,
        task: str,
        screenshot: Image.Image,
        history: list[str],
        guide_mode: bool = False,
    ) -> str:
        buf = io.BytesIO()
        screenshot.convert("RGB").save(buf, format="JPEG", quality=80)
        image_b64 = base64.b64encode(buf.getvalue()).decode("ascii")
        prompt = build_user_prompt(task, screenshot.width, screenshot.height, history, guide_mode)
        if self.coord_space == "norm1000":
            prompt += (
                "\nIf you think in a 0-1000 grid, still emit x and y, and Freefall will convert them."
            )
        payload = self._chat_payload(prompt, image_b64)
        data = self._chat(payload)
        message = data.get("message") or {}
        # Thinking traces are not the action. Empty content stays empty for the parser.
        content = message.get("content") or data.get("response") or ""
        if not str(content).strip():
            raise ModelError("Ollama returned an empty response")
        return str(content)

    def _chat_payload(self, prompt: str, image_b64: str) -> dict[str, Any]:
        payload: dict[str, Any] = {
            "model": self.model,
            "stream": False,
            "format": "json",
            "messages": [
                {"role": "system", "content": SYSTEM_PROMPT},
                {"role": "user", "content": prompt, "images": [image_b64]},
            ],
            "options": {"temperature": 0.1, "num_predict": self.num_predict},
        }
        if not self._omit_think:
            payload["think"] = self.think
        return payload

    def _chat(self, payload: dict[str, Any]) -> dict[str, Any]:
        try:
            return self._post("/api/chat", payload)
        except ModelError as exc:
            if self._omit_think or "think" not in payload or not _think_rejected(exc):
                raise
            self._omit_think = True
            retry = dict(payload)
            retry.pop("think", None)
            return self._post("/api/chat", retry)

    def _get(self, path: str) -> dict[str, Any]:
        req = urllib.request.Request(self.host + path, method="GET")
        return self._send(req)

    def _post(self, path: str, payload: dict[str, Any]) -> dict[str, Any]:
        body = json.dumps(payload).encode("utf-8")
        req = urllib.request.Request(
            self.host + path,
            data=body,
            method="POST",
            headers={"Content-Type": "application/json"},
        )
        return self._send(req)

    def _send(self, req: urllib.request.Request) -> dict[str, Any]:
        try:
            with urllib.request.urlopen(req, timeout=self.timeout_s) as resp:
                raw = resp.read().decode("utf-8")
        except urllib.error.HTTPError as exc:
            body = _read_http_error(exc)
            err = ModelError(f"Ollama HTTP {exc.code}: {body or exc.reason}")
            err.status = exc.code  # type: ignore[attr-defined]
            err.body = body  # type: ignore[attr-defined]
            raise err from exc
        except urllib.error.URLError as exc:
            raise ModelError(
                f"Could not reach Ollama at {self.host}. Install Ollama and start it, then pull a vision model."
            ) from exc
        try:
            return json.loads(raw)
        except json.JSONDecodeError as exc:
            raise ModelError("Ollama returned non-JSON") from exc


def _read_http_error(exc: urllib.error.HTTPError) -> str:
    try:
        raw = exc.read()
    except Exception:
        return ""
    if isinstance(raw, bytes):
        return raw.decode("utf-8", errors="replace")
    return str(raw or "")


def _think_rejected(exc: ModelError) -> bool:
    status = getattr(exc, "status", None)
    body = str(getattr(exc, "body", "") or exc).lower()
    if "think" in body:
        return True
    return status in {400, 422}

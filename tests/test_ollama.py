import io
import json
import urllib.error

import pytest
from PIL import Image

from freefall.config import Config
from freefall.models.base import ModelError
from freefall.models.ollama import OllamaVisionModel


class _FakeResponse:
    def __init__(self, payload: dict) -> None:
        self._raw = json.dumps(payload).encode("utf-8")

    def read(self) -> bytes:
        return self._raw

    def __enter__(self) -> "_FakeResponse":
        return self

    def __exit__(self, *args) -> None:
        return None


def _shot() -> Image.Image:
    return Image.new("RGB", (32, 24), (20, 20, 20))


def _ok_chat() -> dict:
    return {"message": {"role": "assistant", "content": '{"action":"done","reason":"ok"}'}}


def test_default_payload_disables_thinking_and_caps_tokens(monkeypatch):
    captured: list[dict] = []

    def fake_urlopen(req, timeout=None):
        captured.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse(_ok_chat())

    monkeypatch.setattr("freefall.models.ollama.urllib.request.urlopen", fake_urlopen)
    text = OllamaVisionModel().decide("save the note", _shot(), [])
    assert "done" in text
    assert len(captured) == 1
    payload = captured[0]
    assert payload["think"] is False
    assert payload["options"]["num_predict"] == 512
    assert payload["stream"] is False
    assert payload["format"] == "json"


def test_config_think_true_is_sent(monkeypatch, tmp_path):
    path = tmp_path / "config.json"
    path.write_text(json.dumps({"think": True, "num_predict": 256}), encoding="utf-8")
    cfg = Config.load(path)
    assert cfg.think is True
    assert cfg.num_predict == 256

    captured: list[dict] = []

    def fake_urlopen(req, timeout=None):
        captured.append(json.loads(req.data.decode("utf-8")))
        return _FakeResponse(_ok_chat())

    monkeypatch.setattr("freefall.models.ollama.urllib.request.urlopen", fake_urlopen)
    OllamaVisionModel(think=cfg.think, num_predict=cfg.num_predict).decide("save", _shot(), [])
    assert captured[0]["think"] is True
    assert captured[0]["options"]["num_predict"] == 256


def test_older_ollama_falls_back_without_think(monkeypatch):
    captured: list[dict] = []

    def fake_urlopen(req, timeout=None):
        payload = json.loads(req.data.decode("utf-8"))
        captured.append(payload)
        if "think" in payload:
            raise urllib.error.HTTPError(
                req.full_url,
                400,
                "Bad Request",
                hdrs=None,
                fp=io.BytesIO(b'{"error":"invalid option provided: think"}'),
            )
        return _FakeResponse(_ok_chat())

    monkeypatch.setattr("freefall.models.ollama.urllib.request.urlopen", fake_urlopen)
    model = OllamaVisionModel()
    text = model.decide("save", _shot(), [])
    assert "done" in text
    assert len(captured) == 2
    assert captured[0]["think"] is False
    assert "think" not in captured[1]
    assert captured[1]["options"]["num_predict"] == 512

    model.decide("save again", _shot(), [])
    assert len(captured) == 3
    assert "think" not in captured[2]


def test_thinking_text_is_not_used_when_content_is_empty(monkeypatch):
    def fake_urlopen(req, timeout=None):
        return _FakeResponse(
            {
                "message": {
                    "role": "assistant",
                    "content": "",
                    "thinking": '{"action":"click","x":1,"y":1}',
                }
            }
        )

    monkeypatch.setattr("freefall.models.ollama.urllib.request.urlopen", fake_urlopen)
    with pytest.raises(ModelError, match="empty response"):
        OllamaVisionModel().decide("save", _shot(), [])

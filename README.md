# Freefall

![Freefall](assets/banner.jpg)

Freefall is a free, local computer-use agent. You speak or type a request, it looks at your screen, and it clicks, types, and moves between apps while you watch. You can take the mouse back at any time. Guide mode circles the next control and tells you what to do instead of acting for you.

It is a free, local alternative to paid computer-use agents. The idea is inspired by Skydive, a voice-driven computer-use agent that shipped in a desktop chat app in late 2026.

**$0. Everything stays on your PC.** No accounts, no telemetry, no cloud calls by default, no API keys.

![Freefall dry-run overlay highlighting a Title field](assets/dry-run-overlay.gif)

Still frame from the same dry-run:

![Dry-run overlay still](assets/dry-run-overlay.jpg)

![Freefall control panel](assets/ui.jpg)

## What it does

- Push-to-talk (`F9`) or a typed command box
- Local speech-to-text (Whisper via `faster-whisper`)
- Local vision model through [Ollama](https://ollama.com)
- Agent loop: screenshot → next action → overlay → execute → repeat
- Actions: click, double-click, right-click, type, hotkeys, scroll, wait, done
- On-screen overlay with a target circle and a status line
- **Guide mode**: highlight where to click and say what to do; Freefall does not touch mouse or keyboard
- **Dry-run mode**: plan and draw actions without moving the mouse or typing

## Install on Windows

One documented path:

1. Install [Python 3.10+](https://www.python.org/downloads/). Check **Add python.exe to PATH**.
2. Install [Ollama](https://ollama.com/download) and leave it running.
3. Download or clone this repo.
4. Double-click `install.bat`  
   (or run `powershell -ExecutionPolicy Bypass -File .\install.ps1`)
5. Double-click `start.bat`

`install.bat` creates a `.venv`, installs packages, and pulls the default model `qwen3-vl:8b` if Ollama is on PATH.

Linux / macOS (same app, less polished overlay):

```bash
python3 -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
ollama pull qwen3-vl:8b
python -m freefall
```

Check the machine with:

```bash
python -m freefall doctor
```

Dry-run against a screenshot (no mouse/keyboard):

```bash
python -m freefall dry-run --task "Save the note" --screenshot shot.png --out overlay.png --model mock
```

## Default model and hardware

**Default: `qwen3-vl:8b` via Ollama.**

Why this model: it is a current Ollama vision model trained for GUI / computer-use grounding, it returns structured coordinates, and the 8B size is the practical default for a single consumer GPU.

| Piece | Rough need |
| --- | --- |
| `qwen3-vl:8b` | ~6 GB download. About 8–10 GB VRAM, or 16 GB system RAM if you run on CPU (slow). |
| Lighter fallback | `qwen3-vl:4b` (~3.3 GB) or `qwen3-vl:2b` (~1.9 GB) on weaker PCs. Accuracy drops. |
| Stronger option | `qwen3-vl:32b` if you have ~24 GB VRAM. |
| Whisper `base` | CPU is fine. First run downloads the speech model once. |
| Disk | Plan on ~10 GB free for Ollama + Whisper + Python packages. |

Change the model in the Freefall window or in `%APPDATA%\freefall\config.json` (`~/.config/freefall/config.json` on Linux/macOS).

Ollama thinking is off by default (`"think": false`) so each step returns the action JSON without a long reasoning trace. Set `"think": true` in that file to turn it back on. `"num_predict"` caps generated tokens per step (default 512).

The model layer is a small interface (`freefall.models.base.VisionModel`). Ollama is the default backend. Other local backends can be added without changing the agent loop.

## How to use

1. Start Freefall.
2. Type a request and click **Run**, or hold **F9**, speak, and release.
3. Watch the overlay. It circles the next target and shows a status line.
4. Move the physical mouse to pause instantly and take over.
5. Press **F8** to stop.

**Guide mode** highlights the control and waits for **Next guide step**.  
**Dry-run** draws the plan and never sends input.

## Safety

- **F8** global stop
- Moving the physical mouse pauses the agent and hands control back
- Confirmation before risky steps: deleting, sending messages/email, purchases/payments, entering passwords, system settings
- Step cap (default 25)
- Dry-run and guide mode never inject input

Freefall can still click the wrong control. Watch it. Keep F8 in reach.

## Privacy

- Vision: Ollama on `127.0.0.1`
- Speech: Whisper on this machine
- Screenshots stay in memory for the current step
- No accounts, no analytics, no crash reporting, no paid APIs
- First-time Ollama / Whisper model downloads are the only network use, and only to fetch those local models

## Limitations

Local vision models miss small icons, misread text, and pick the wrong pixel. Expect:

- Better results on large, high-contrast controls than on dense toolbars
- Occasional invalid JSON (Freefall retries, then stops)
- Weak multi-step planning compared with large cloud agents
- Windows as the primary target; Linux/macOS work for development, with a simpler overlay
- Speech needs a working microphone and the optional audio packages from `requirements.txt`

This is a smallest shippable slice: one screen, one local model, one action at a time.

## Tests

```bash
pip install -r requirements-dev.txt
pytest -q
```

Tests cover the action parser/executor, safety gating (risky confirmation, mouse takeover, stop hotkey), and the agent loop with a mocked model and mocked input.

Regenerate the overlay demo and brand images:

```bash
python scripts/demo_dry_run.py --outdir assets
python scripts/build_brand_assets.py
```

## License

MIT. See [LICENSE](LICENSE).

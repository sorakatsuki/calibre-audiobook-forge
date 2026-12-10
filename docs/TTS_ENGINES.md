# TTS Engines Configuration Guide

Because Calibre ships with an isolated Python runtime, external Python TTS packages (`edge-tts`, `kokoro-onnx`, `piper-tts`) should be installed in a standard virtual environment outside Calibre and referenced via **External Python** in plugin preferences.

## 1. Edge TTS (`edge_tts`)
- **Pros:** Free, fast, natural neural voices, works on any CPU with no GPU or model downloads.
- **Cons:** Requires an active internet connection.
- **Setup:**
  ```bash
  python scripts/setup_backends.py --engine edge
  ```
- Supports any Microsoft Edge voice ID (you can type custom voice names like `ja-JP-NanamiNeural` or `fr-FR-DeniseNeural` into the editable Voice box).

## 2. Kokoro-82M (`kokoro`)
- **Pros:** Completely offline, natural cadence, runs on CPU or NVIDIA CUDA GPU.
- **Setup (`kokoro-onnx` — recommended):**
  ```bash
  python scripts/setup_backends.py --engine kokoro
  ```
  Download `kokoro-v1.0.onnx` and `voices-v1.0.bin` into `~/.audiobook-forge-models/kokoro/` (or select their paths in **Preferences → TTS Engines → Kokoro-82M**).
- **Alternative (PyTorch `kokoro`):**
  If `kokoro` and `soundfile` are installed in your configured External Python environment, `worker_kokoro.py` automatically falls back to `KPipeline` (supporting `--cuda`).

## 3. Piper TTS (`piper`)
- **Pros:** Extremely fast offline CPU synthesis.
- **Setup:**
  1. Download the `piper` release binary (or install `piper-tts` into your venv).
  2. Download a voice `.onnx` + `.onnx.json` pair from the Piper voices repository.
  3. Set **Piper Executable** (if not on `PATH`) and **Voice Model (.onnx)** in plugin settings.

## 4. OpenAI-Compatible API (`openai_compatible`)
- **Pros:** Zero local Python dependencies inside Calibre; works with **Kokoro-FastAPI** (`http://localhost:8880/v1`), **OpenedAI-Speech**, **Speaches**, or **OpenAI** (`https://api.openai.com/v1`).
- **Setup:** Enter the server's Base URL, model name (e.g. `kokoro` or `tts-1`), voice, and optional API key.

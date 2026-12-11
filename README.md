# Audiobook Forge

[![CI](https://github.com/sorakatsuki/calibre-audiobook-forge/actions/workflows/ci.yml/badge.svg)](https://github.com/sorakatsuki/calibre-audiobook-forge/actions/workflows/ci.yml)
[![License: MIT](https://img.shields.io/badge/License-MIT-teal.svg)](LICENSE)
[![Calibre 6.0+](https://img.shields.io/badge/Calibre-6.0%2B-blue.svg)](https://calibre-ebook.com/)
[![Python 3.10+](https://img.shields.io/badge/Python-3.10%2B-yellow.svg)](https://www.python.org/)

**Audiobook Forge** is an open-source **Calibre** plugin that turns DRM-free **EPUB**, **AZW3**, **MOBI**, **KFX**, **FB2**, **DOCX**, and **TXT** e-books in your Calibre library into listenable audiobooks using **pluggable Text-to-Speech (TTS) engines** and **e-reader-ready output formats**.

---

## Features

- **Choose your TTS engine** per book or as a default:
  - **Edge TTS** — free, fast Microsoft neural voices (online, zero GPU needed).
  - **Kokoro-82M** — natural local offline neural voices (`kokoro-onnx` or PyTorch `kokoro`, CPU or CUDA).
  - **Piper TTS** — ultra-fast offline CPU neural voices via `piper`.
  - **OpenAI-Compatible API** — connects to local servers (e.g., Kokoro-FastAPI, OpenedAI-Speech, Speaches) or OpenAI `/v1/audio/speech`.
- **Choose your output format** (or generate both in a single TTS pass):
  - **Kobo Audiobook (`.mp3z`)** — numbered chapter `.mp3` files packaged as `ZIP_STORED` `.mp3z` with automatic multi-part splitting (default 180 MiB) for Kobo stability.
  - **Standard Audiobook (`.m4b`)** — single AAC file with embedded cover art, metadata, and millisecond chapter markers.
  - **Numbered MP3 Folder** — `001 - Chapter.mp3` files plus `playlist.m3u`.
- **Smart Chapter Selector** — automatically parses EPUB2 (`.ncx`) and EPUB3 (`nav`) tables of contents and pre-unchecks boilerplate (Cover, Copyright, TOC, Dedication) while keeping them toggleable.
- **Auto-converts AZW3 / MOBI / KFX** via Calibre's `ebook-convert` before narration.
- **Automatic Kobo USB Detection** — detects mounted Kobo devices (`.kobo/version` or `.kobo/KoboReader.sqlite`) and copies `.mp3z` files directly to the Kobo root directory.

---

## e-Reader Compatibility

| Device / App | Recommended Format | Works on Stock Firmware? | Notes |
|---|---|---|---|
| **Kobo** (Bluetooth models: Clara BW/Colour, Libra 2/Colour, Sage, Elipsa) | **`.mp3z`** | **Yes** | Copy `.mp3z` to the **root** directory of the Kobo. Pair Bluetooth headphones in Kobo Settings *before* opening the file. |
| **Kindle** (2026 Basic, Paperwhite, Oasis, Scribe) | *(None on stock)* | **No** | Stock Kindles only play Audible downloads. On a **jailbroken Kindle** with a homebrew player (e.g., *Aloud*), use **`.m4b`** or **MP3 Folder**. |
| **PocketBook** | **`.m4b`** or **MP3 Folder** | **Yes** | Copy via USB to your PocketBook audiobooks folder. |
| **Boox / Meebook** (Android e-readers) | **`.m4b`** or **MP3 Folder** | **Yes** | Play with any Android audiobook app (Voice, Smart AudioBook Player, etc.). |
| **Phones / Audiobookshelf** | **`.m4b`** | **Yes** | Full chapter markers, cover art, and metadata in BookPlayer (iOS), Voice (Android), or Audiobookshelf. |

See [docs/EREADER_COMPATIBILITY.md](docs/EREADER_COMPATIBILITY.md) for detailed device setup notes.

---

## TTS Engine Comparison

| Engine | Offline? | Speed | Voice Quality | Setup |
|---|---|---|---|---|
| **Edge TTS** | No (online) | Fast | Very good | `pip install edge-tts` |
| **Kokoro-82M** | **Yes** | Medium (CPU) / Fast (CUDA) | Excellent | `pip install kokoro-onnx soundfile` + ONNX weights |
| **Piper TTS** | **Yes** | Very fast (CPU) | Good | `piper` binary + `.onnx` voice model |
| **OpenAI-Compatible** | Depends on server | Fast | Depends on server | Base URL (e.g., `http://localhost:8880/v1`) |

See [docs/TTS_ENGINES.md](docs/TTS_ENGINES.md) for full configuration instructions.

---

## Installation

### 1. Prerequisites
- **Calibre 6.0+** (tested on Calibre 9.20).
- **FFmpeg** (`ffmpeg` and `ffprobe` on your `PATH`, or configured in plugin settings).
  - Windows: `winget install Gyan.FFmpeg` or `choco install ffmpeg`
  - macOS: `brew install ffmpeg`
  - Linux: `sudo apt install ffmpeg`

### 2. Install the Calibre Plugin
1. Download `AudiobookForge.zip` from the [Latest Release](https://github.com/sorakatsuki/calibre-audiobook-forge/releases/latest) (or build it locally with `python scripts/build_plugin.py`).
2. Open Calibre → **Preferences** → **Plugins** → **Load plugin from file**.
3. Select `dist/AudiobookForge.zip` and restart Calibre.

### 3. Install at Least One TTS Backend
Run the included setup helper to create a dedicated virtual environment outside Calibre's bundled Python:

```bash
python scripts/setup_backends.py --engine edge
# or for Kokoro / Piper / all:
python scripts/setup_backends.py --engine all
```

Copy the printed Python path into Calibre:
**Preferences → Plugins → User interface action → Audiobook Forge → Customize plugin → General & Output → External Python**.

---

## Usage

1. Select a DRM-free book (EPUB, AZW3, MOBI, etc.) in Calibre.
2. Click **Audiobook Forge** on the toolbar.
3. Pick your **TTS Engine**, **Voice**, **Speed**, **Output Format** (`Kobo .mp3z`, `.m4b`, `MP3 Folder`, or `Both .mp3z & .m4b`), and uncheck/check chapters.
4. Click **Generate Audiobook**.
5. If a Kobo is connected over USB, check **Copy .mp3z to connected Kobo** to transfer automatically.

---

## Development & Testing

```bash
# Generate the plugin icon (optional, committed in plugin/images/icon.png)
python scripts/generate_icon.py

# Build dist/AudiobookForge.zip
python scripts/build_plugin.py

# Run all unit & FFmpeg integration tests
python -m unittest discover -s tests -v
```

### Architecture
- `plugin/epub_parser.py` — Pure-Python EPUB2/EPUB3 parser and sentence-aware chunker.
- `plugin/tts_engines.py` — Unified `TTSEngine` interface for Edge TTS, Kokoro, Piper, and OpenAI-compatible APIs.
- `plugin/worker_kokoro.py` — External Python CLI worker for `kokoro-onnx` / PyTorch `kokoro`.
- `plugin/packager.py` — FFmpeg chunk stitching, Kobo `.mp3z` packager (with auto-splitting), `.m4b` chapter muxer, and MP3 folder exporter.
- `plugin/device_transfer.py` — Cross-platform Kobo USB detection and transfer helper.
- `plugin/pipeline.py` — Single-pass conversion orchestrator.
- `plugin/config.py`, `plugin/dialogs.py`, `plugin/ui.py`, `plugin/__init__.py` — Calibre 6+/9+ Qt6 GUI integration.

---

## Contributing & License

Contributions are welcome! Please read [CONTRIBUTING.md](CONTRIBUTING.md) and [CODE_OF_CONDUCT.md](CODE_OF_CONDUCT.md) before opening a PR.

Released under the [MIT License](LICENSE).

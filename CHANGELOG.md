# Changelog

All notable changes to this project will be documented in this file.

The format is based on [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/spec/v2.0.0.html).

## [1.0.0] - 2026-12-10

### Added
- Calibre Interface Action plugin (`Audiobook Forge`) compatible with Calibre 6.0+ and Calibre 9.20 (Qt6).
- Pluggable TTS engine registry supporting:
  - **Edge TTS** (`edge-tts` online neural voices)
  - **Kokoro-82M** (`kokoro-onnx` / PyTorch `kokoro` offline neural voices via `worker_kokoro.py`)
  - **Piper TTS** (fast offline CPU ONNX synthesis)
  - **OpenAI-Compatible API** (`/v1/audio/speech` client for Kokoro-FastAPI, OpenedAI-Speech, or OpenAI)
- Multi-format packaging in a single TTS synthesis pass:
  - **Kobo `.mp3z`** (`ZIP_STORED` chapter MP3 archives with configurable size splitting)
  - **Standard `.m4b`** (AAC audiobook with `FFMETADATA1` chapter markers, tags, and cover art)
  - **MP3 Folder** (numbered chapter `.mp3` files + `playlist.m3u`)
- Automatic AZW3/MOBI/KFX conversion to temporary EPUB via Calibre's `ebook-convert`.
- EPUB2 (`.ncx`) and EPUB3 (`nav`) chapter parsing with boilerplate pre-filtering and interactive selection.
- Cross-platform Kobo USB detection and one-click `.mp3z` transfer to the Kobo root directory.
- Backend setup helper (`scripts/setup_backends.py`), plugin packager (`scripts/build_plugin.py`), icon generator (`scripts/generate_icon.py`), `unittest` test suite, and GitHub Actions CI.

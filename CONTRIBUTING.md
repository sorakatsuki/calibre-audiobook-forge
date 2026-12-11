# Contributing to Audiobook Forge

Thank you for contributing to **Audiobook Forge**!

## Ways to Contribute

- **Bug reports & device testing:** Report issues on specific Kobo, PocketBook, Boox, or jailbroken Kindle firmware builds.
- **New TTS engine backends:** Add a subclass of `TTSEngine` in `plugin/tts_engines.py` and register it in `ENGINE_REGISTRY`.
- **EPUB parsing & audio packaging improvements:** Improve chapter detection, text normalization, or metadata embedding.
- **Documentation & translations:** Clarify setup steps or expand e-reader compatibility guides.

## Development Rules

1. **Keep core modules Calibre-independent:** `epub_parser.py`, `tts_engines.py`, `packager.py`, `device_transfer.py`, `pipeline.py`, and `worker_kokoro.py` must not import `calibre` or `qt` at module import time so they remain directly unit-testable with standard Python.
2. **Use relative imports inside `plugin/`:** All intra-plugin imports must use `from .module import ...` so the code works both inside Calibre (`calibre_plugins.audiobook_forge.*`) and in unit tests (`plugin.*`).
3. **Avoid Windows console flashes:** Pass `creationflags=getattr(subprocess, 'CREATE_NO_WINDOW', 0)` on subprocess invocations.
4. **Add tests for your changes:** Every new feature or bug fix should include a `unittest` test under `tests/`.

## Running Tests & Building

```bash
python -m unittest discover -s tests -v
python scripts/build_plugin.py
```

### Pull Request Checklist

- [ ] All tests pass (`python -m unittest discover -s tests -v`).
- [ ] Plugin zip builds cleanly (`python scripts/build_plugin.py`).
- [ ] Documentation (`README.md`, `docs/`) updated if options or formats changed.
- [ ] Commits follow Conventional Commits (`feat:`, `fix:`, `docs:`, `chore:`).

## Releasing

GitHub Actions (`.github/workflows/release.yml`) automatically runs the test suite, validates that the release tag matches `plugin/__init__.py`, builds `AudiobookForge.zip`, `AudiobookForge-vX.Y.Z.zip`, and `SHA256SUMS.txt`, and attaches them to the GitHub Release.

To cut a release:

1. Bump `version` in `plugin/__init__.py`, `version` in `pyproject.toml`, and add an entry in `CHANGELOG.md`.
2. Commit the changes to `main`.
3. Tag and push (or publish a Release in the GitHub UI):
   ```bash
   git tag vX.Y.Z
   git push origin vX.Y.Z
   ```

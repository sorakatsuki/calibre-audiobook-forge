# e-Reader Compatibility Guide

## Kobo e-Readers (`.mp3z`)

Bluetooth-capable Kobo models (such as **Clara BW / Clara Colour**, **Libra 2 / Libra Colour**, **Sage**, and **Elipsa**) include a built-in hidden player for `.mp3z` archives.

### How `.mp3z` works
- A `.mp3z` file is a standard ZIP archive containing sequentially numbered `.mp3` files (`001 - Chapter 1.mp3`, `002 - Chapter 2.mp3`, ...) renamed from `.zip` to `.mp3z`.
- Audiobook Forge uses uncompressed ZIP (`ZIP_STORED`) so Kobo does not waste battery decompressing already-compressed MP3 audio.
- Very large single archives (typically above ~200 MiB) can cause Kobo's reader/indexer to stall or crash. Audiobook Forge automatically splits `.mp3z` files into `Part 1 of N` when a book exceeds the configurable **Kobo .mp3z Split Limit** (default `180 MiB`).

### Loading onto Kobo
1. Connect your Kobo over USB and tap **Connect**.
2. Copy the `.mp3z` file(s) directly to the **root folder** of the Kobo drive (next to `.kobo/`, *not* inside a subfolder) — or let Audiobook Forge do this automatically.
3. Safely eject the Kobo.
4. Pair your Bluetooth headphones/speaker in **Kobo Settings → Bluetooth connection** *before* opening the `.mp3z` entry from **My Books**.

### Known Kobo `.mp3z` quirks
- Kobo's `.mp3z` player uses a minimal built-in audio UI: cover thumbnails and rich metadata are not displayed, and tracks appear in filename order.
- Listening position is not synced to Kobo's cloud.

---

## Amazon Kindle (Stock vs. Jailbroken)

- **Stock Kindle firmware (including Kindle Basic 2026, Paperwhite, Oasis, Scribe):**
  Amazon restricts native audiobook playback exclusively to DRM-protected Audible downloads (`.aax`/`.aaxc`). Loose `.mp3`, `.m4a`, `.m4b`, or `.mp3z` files copied over USB will **not** appear or play on stock firmware.
- **Jailbroken Kindles:**
  If your Kindle firmware supports a jailbreak and you run a homebrew player such as **Aloud**, choose **`.m4b`** or **Numbered MP3 Folder** in Audiobook Forge and copy the output into your homebrew player's audio folder.

---

## PocketBook, Boox, Meebook & Mobile Apps

- **PocketBook:** Supports both **`.m4b`** and **MP3 Folder** over USB.
- **Boox / Meebook (Android):** Use **`.m4b`** with any Android audiobook player (e.g., *Voice Audiobook Player*, *Smart AudioBook Player*).
- **iOS / Android / Self-Hosted:** **`.m4b`** includes full chapter markers (`FFMETADATA1`), embedded cover art, and book tags for **BookPlayer**, **Audiobookshelf**, and **Plex**.

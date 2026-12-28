# Downloads Organizer (macOS)

An AI-powered, self-learning organizer for `~/Downloads`. It reads the **contents** of new files, learns from the files you have already sorted, files them into your own folder structure, cleans up messy filenames, logs every decision, and sends a macOS notification.

Powered by **OpenCode CLI** (headless, read-only agent) with an offline **learned profile** fallback for when the free API quota is in cooldown.

---

## Features

- **Learns from your existing files** — builds a cached index of everything already sorted in `~/Downloads`, extracts real content snippets, and computes distinctive topic terms (TF-IDF) per folder. Both the AI prompt and the offline fallback use these examples.
- **Content-based classification** — PDF (`pdftotext`), DOCX/RTF/HTML (`textutil`), XLSX/PPTX/ZIP (`unzip`), images and video frames (macOS Vision OCR via `ffmpeg`), audio/media (`mdls`).
- **Read-only AI agent** — OpenCode runs a dedicated `downloads-classifier` agent with deny-all tool permissions and `steps: 1`, so it can only return JSON decisions and can never move or edit files itself. The Python engine performs all moves.
- **Graceful offline fallback** — when OpenCode is unavailable or hits the 429 free-quota limit, a learned TF-IDF scorer classifies new files with margin-based confidence. Ambiguous files go to `Needs Review`.
- **Automatic clean filenames** — cryptic/hashed/numbered filenames are renamed descriptively, both on new downloads and on already-sorted files via `rename_existing.py`.
- **Your own categories** — folders are discovered automatically from `~/Downloads`; there are no hardcoded categories. New folders can be created by you or proposed by the AI.
- **Safety first** — dry-run mode, no overwrites (` (2)` suffix), `flock` against overlapping runs, skips in-progress downloads (`.crdownload`, `.part`), complete CSV audit log, macOS notifications.
- **15-minute background daemon + manual trigger + Finder Quick Action.**

---

## Requirements

- macOS (tested on Apple Silicon, macOS 14+)
- Python 3.9+ (system `/usr/bin/python3` is fine; stdlib only)
- [OpenCode CLI](https://opencode.ai/) v2 (`~/.opencode/bin/opencode`), authenticated with a free or paid model
- `swiftc` (Xcode Command Line Tools) — to compile the Vision OCR helper and native app launcher
- `pdftotext` (`brew install poppler`) and `ffmpeg` (`brew install ffmpeg`) — optional but recommended

---

## Install / Setup

### 1. Install the engine

```bash
mkdir -p ~/.downloads-organizer ~/.local/bin
cp organize.py learning.py rename_existing.py ocr.swift launcher.swift config.json ~/.downloads-organizer/

# Compile the Vision OCR helper
swiftc -O ~/.downloads-organizer/ocr.swift -o ~/.downloads-organizer/ocr
```

### 2. Configure the read-only OpenCode agent

```bash
mkdir -p ~/.config/opencode/agents
cp agent/downloads-classifier.md ~/.config/opencode/agents/downloads-classifier.md
```

This agent has `permissions: [{ action: "*", resource: "*", effect: deny }]` and `steps: 1` — it cannot touch your files.

### 3. Install the manual trigger

```bash
cp sort-downloads-script.py ~/.local/bin/sort-downloads
chmod +x ~/.local/bin/sort-downloads

# Add to ~/.zshrc if not already present
export PATH="$HOME/.local/bin:$PATH"
```

### 4. Build the native app wrapper (for Full Disk Access)

A native Mach-O executable is required so macOS attributes the Downloads permission to `DownloadsOrganizer.app` rather than to `/usr/bin/python3`.

```bash
mkdir -p ~/Applications/DownloadsOrganizer.app/Contents/MacOS
cp app/Info.plist ~/Applications/DownloadsOrganizer.app/Contents/
swiftc -O launcher.swift -o ~/Applications/DownloadsOrganizer.app/Contents/MacOS/DownloadsOrganizer
codesign --force --deep --sign - ~/Applications/DownloadsOrganizer.app
/System/Library/Frameworks/CoreServices.framework/Frameworks/LaunchServices.framework/Support/lsregister \
  -f ~/Applications/DownloadsOrganizer.app
```

Then open **System Settings → Privacy & Security → Full Disk Access** and turn **ON** `Downloads Organizer` (use `+` and select `~/Applications/DownloadsOrganizer.app` if it isn't listed).

### 5. Install the 15-minute background agent

Replace `YOUR_USERNAME` in the plist template with your macOS short username, then:

```bash
sed "s/YOUR_USERNAME/$(whoami)/g" com.example.downloads-organizer.plist \
  > ~/Library/LaunchAgents/com.example.downloads-organizer.plist
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.downloads-organizer.plist
launchctl kickstart -k gui/$(id -u)/com.example.downloads-organizer
launchctl list | grep downloads-organizer
```

### 6. Optional: Finder Quick Action

Create/import an Automator **Quick Action** workflow (`~/Library/Services/Sort Downloads.workflow`) with a **Run Shell Script** action calling `~/.local/bin/sort-downloads`, then enable it under **System Settings → Extensions → Finder**. Right-click any file in Finder → **Quick Actions → Sort Downloads**.

---

## Usage

### Build / refresh the learning index

```bash
python3 ~/.downloads-organizer/learning.py            # show learned categories & topic terms
python3 ~/.downloads-organizer/learning.py --relearn   # force full rebuild
```

The index is cached at `~/.downloads-organizer/learning-index.json` and refreshes automatically when the sorted file count changes. Use `--relearn` after manually reorganizing folders.

### Sort new downloads

```bash
sort-downloads --dry-run    # preview without moving anything
sort-downloads              # sort now, ignore the 25s file-age gate
sort-downloads --force      # same as above
```

Background scans run automatically every **15 minutes** and respect `min_file_age_seconds` so in-progress downloads are never half-processed.

### Rename messy filenames

```bash
python3 ~/.downloads-organizer/rename_existing.py            # preview (dry run)
python3 ~/.downloads-organizer/rename_existing.py --apply    # apply clean names
python3 ~/.downloads-organizer/rename_existing.py --apply --ai  # let OpenCode propose names
python3 ~/.downloads-organizer/rename_existing.py --apply --all # consider every sorted file
```

Detects numeric prefixes, hashes, `(123)-` junk, URL slugs, underscore-heavy names, and generic names (`Untitled`, `Screenshot`, `Photo`, etc.). Keeps the original extension, never overwrites, and logs every rename.

### Manage the background agent

```bash
launchctl kickstart -k gui/$(id -u)/com.example.downloads-organizer   # run now
launchctl bootout gui/$(id -u)/com.example.downloads-organizer        # stop
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.example.downloads-organizer.plist
```

### Inspect logs

```bash
cat ~/.downloads-organizer/decisions.csv   # timestamp, action, from, to, confidence, reason, engine
tail ~/.downloads-organizer/errors.log     # deduped errors
```

---

## How Learning Works

1. **Index build**: every file in the sorted category folders is read with the same extraction pipeline as new downloads. Results are cached by path + mtime + size, so repeat runs are fast.
2. **Topic profiles**: for each folder (and its ancestors), tokens are weighted with TF-IDF across categories and filename tokens are double-weighted. Stopwords and OCR/metadata noise (`pixelWidth`, `kMDItem...`, `OCR`) are removed.
3. **Few-shot AI prompt**: representative real files per folder plus the top distinctive terms per folder are sent to OpenCode alongside the new files' extracted content. The AI sees *what actually went where*, not just folder names.
4. **Offline fallback**: when OpenCode returns a 429/timeout, each new file's tokens are scored against the learned profiles. Confidence uses both the best score and the margin over the runner-up; weak or ambiguous matches go to `Needs Review` rather than being guessed. Installer/audio extensions are hard-guarded.
5. **Self-improving**: every new file moved into a category becomes another example for the next index refresh.

---

## Configuration

`~/.downloads-organizer/config.json`:

```json
{
  "model": "opencode/hy4-flash-free",
  "confidence_threshold": 0.75,
  "max_files_per_run": 20,
  "min_file_age_seconds": 25,
  "dry_run": false,
  "notify": true,
  "ocr": true,
  "inbox_folders": []
}
```

| Key | Meaning |
|---|---|
| `model` | Any OpenCode model ID; free models share an hourly quota |
| `confidence_threshold` | Below this, files go to `Needs Review` |
| `max_files_per_run` | Cap per scan |
| `min_file_age_seconds` | Skip files modified more recently (avoids partial downloads) |
| `dry_run` | Global no-move switch |
| `notify` | macOS notification banners |
| `ocr` | Enable Vision OCR for images and video frames |
| `inbox_folders` | Extra top-level folders whose loose files should also be processed (glob patterns) |

---

## Folder Structure

Categories are **not hardcoded**. Create whatever folders you want under `~/Downloads` and the organizer learns from them:

```
~/Downloads/
├── <Your Category A>/       # any folders and subfolders you already use
├── <Your Category B>/
├── ...
├── Needs Review/            # low-confidence or personal files (created on demand)
└── Installers/              # .dmg, .pkg, .iso, .exe, .app (created on demand)
```

`Needs Review` and `Installers` are reserved. Any other top-level folder is treated as a category and its contents become training examples.

---

## Troubleshooting

| Symptom | Fix |
|---|---|
| `[Errno 1] Operation not permitted` in background runs | Grant Full Disk Access to `~/Applications/DownloadsOrganizer.app` in System Settings, then `launchctl kickstart -k ...`. A shell-script app wrapper will NOT work — use the compiled native launcher. |
| Free model `429 / free usage limit` | Normal: the learned fallback handles files during cooldown (~1 hour). Set `model` to a paid model for continuous AI classification. |
| `sort-downloads: command not found` | Add `export PATH="$HOME/.local/bin:$PATH"` to `~/.zshrc` and open a new shell. |
| Quick Action missing in Finder | Enable it in System Settings → Extensions → Finder. |
| Files landing in `Needs Review` | Check the reason in `decisions.csv`; add a folder + a few example files and run `learning.py --relearn`. |
| Wrong category right after reorganizing | Run `python3 ~/.downloads-organizer/learning.py --relearn`. |

---

## Architecture

| File | Role |
|---|---|
| `organize.py` | Main engine: extraction, OpenCode call, fallback, safe moves, notifications |
| `learning.py` | Learning index, topic profiles, few-shot prompt context, local scorer, rename heuristics |
| `rename_existing.py` | Batch rename messy names among already-sorted files |
| `agent/downloads-classifier.md` | Read-only OpenCode agent definition |
| `ocr.swift` / `launcher.swift` | Vision OCR helper and native app wrapper launcher |
| `sort-downloads-script.py` | Manual trigger (`--force`) |
| `com.example.downloads-organizer.plist` | 15-minute launchd agent template |
| `config.json` | Runtime settings |

---

## License

MIT — see [LICENSE](LICENSE).

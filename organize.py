#!/usr/bin/env python3
"""AI-powered Downloads organizer powered by OpenCode.

Scans new files in ~/Downloads, extracts their content (PDF/DOCX/OCR/metadata),
asks OpenCode to classify them against the existing folder taxonomy, moves them
safely, logs every decision, and sends a macOS notification.
"""

import csv
import fcntl
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

HOME = Path.home()
DL = HOME / "Downloads"
APP = HOME / ".downloads-organizer"
CONFIG_PATH = APP / "config.json"
DECISIONS_LOG = APP / "decisions.csv"
LOCK_PATH = APP / ".lock"
ERROR_LOG = APP / "errors.log"
OCR_BIN = APP / "ocr"
OPENCODE_BIN = HOME / ".opencode/bin/opencode"
PDFTOTEXT = shutil.which("pdftotext") or "/opt/homebrew/bin/pdftotext"
TEXTUTIL = "/usr/bin/textutil"
MDLS = "/usr/bin/mdls"
SIPS = "/usr/bin/sips"
FFMPEG = shutil.which("ffmpeg") or "/opt/homebrew/bin/ffmpeg"
OSASCRIPT = "/usr/bin/osascript"

DEFAULTS = {
    "model": "opencode/hy4-flash-free",
    "confidence_threshold": 0.75,
    "max_files_per_run": 20,
    "min_file_age_seconds": 25,
    "dry_run": False,
    "notify": True,
    "ocr": True,
}

RESERVED_DIRS = {"Needs Review", "Installers"}
TEMP_EXTS = {".crdownload", ".part", ".download", ".download.inprogress", ".tmp"}
INBOX_RE = re.compile(
    r"^(Safari|Google Chrome|Canva|WhatsApp|WhatsApp 2|Notion|AirDrop|drive-download-|Untitled)",
    re.IGNORECASE,
)
IMAGE_EXTS = {".png", ".jpg", ".jpeg", ".webp", ".gif", ".heic", ".tiff", ".bmp"}
VIDEO_EXTS = {".mov", ".mp4", ".m4v", ".webm", ".avi"}
AUDIO_EXTS = {".mp3", ".m4a", ".wav", ".flac", ".aac"}
INSTALLER_EXTS = {".dmg", ".pkg", ".iso", ".exe", ".msi", ".app"}

SUBPROCESS_ENV = {
    **os.environ,
    "PATH": "/usr/bin:/bin:/usr/sbin:/sbin:/opt/homebrew/bin:" + str(HOME / ".opencode/bin"),
}


def load_config():
    cfg = dict(DEFAULTS)
    if CONFIG_PATH.exists():
        try:
            cfg.update(json.loads(CONFIG_PATH.read_text()))
        except Exception as e:
            log_error(f"config read failed: {e}")
    if "--dry-run" in sys.argv:
        cfg["dry_run"] = True
    if "--force" in sys.argv:
        cfg["min_file_age_seconds"] = 0
    return cfg


def log_error(msg):
    # Dedupe repeated errors within 30 minutes to avoid noisy logs on quota cooldowns
    if ERROR_LOG.exists():
        lines = ERROR_LOG.read_text().splitlines()
        for line in reversed(lines[-40:]):
            stamp, _, prev = line.partition(" ")
            if prev == msg:
                try:
                    if time.time() - time.mktime(time.strptime(stamp, "%Y-%m-%d %H:%M:%S")) < 1800:
                        return
                except ValueError:
                    pass
                break
    with ERROR_LOG.open("a") as f:
        f.write(f"{time.strftime('%Y-%m-%d %H:%M:%S')} {msg}\n")


def acquire_lock():
    LOCK_PATH.parent.mkdir(parents=True, exist_ok=True)
    fp = LOCK_PATH.open("a+")
    try:
        fcntl.flock(fp, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        fp.close()
        sys.exit(0)
    return fp


def run_cmd(args, timeout=20):
    try:
        return subprocess.run(
            args, capture_output=True, text=True, timeout=timeout, env=SUBPROCESS_ENV
        ).stdout.strip()
    except Exception:
        return ""


def category_tree():
    """Read the live category structure from ~/Downloads."""
    cats = []
    try:
        entries = sorted(DL.iterdir(), key=lambda p: p.name.lower())
    except Exception:
        return sorted(RESERVED_DIRS)
    for p in entries:
        if not p.is_dir() or p.name.startswith("."):
            continue
        if p.name in RESERVED_DIRS or INBOX_RE.match(p.name):
            continue
        cats.append(p.name)
        try:
            for sub in sorted(p.iterdir(), key=lambda x: x.name.lower()):
                if sub.is_dir() and not sub.name.startswith("."):
                    cats.append(f"{p.name}/{sub.name}")
        except Exception:
            pass
    return cats + sorted(RESERVED_DIRS)


def collect_candidates(cfg):
    now = time.time()
    min_age = cfg["min_file_age_seconds"]
    out = []

    def consider(p):
        if not p.is_file() or p.name.startswith(".") or p.name == ".DS_Store":
            return
        if p.suffix.lower() in TEMP_EXTS:
            return
        try:
            st = p.stat()
        except OSError:
            return
        if now - st.st_mtime < min_age:
            return
        out.append(p)

    try:
        top = sorted(DL.iterdir(), key=lambda p: p.name.lower())
    except Exception as e:
        log_error(f"cannot list Downloads: {e}")
        return []

    inbox_dirs = []
    for p in top:
        if p.is_file():
            consider(p)
        elif p.is_dir() and not p.name.startswith(".") and INBOX_RE.match(p.name):
            inbox_dirs.append(p)

    for d in inbox_dirs:
        try:
            for p in sorted(d.iterdir(), key=lambda x: x.name.lower()):
                consider(p)
        except Exception:
            pass

    return out[: cfg["max_files_per_run"]]


def strip_tags(s):
    return " ".join(re.sub(r"<[^>]+>", " ", s).split())


def extract_content(path, cfg):
    ext = path.suffix.lower()
    text = ""
    note = ""
    try:
        if ext == ".pdf" and Path(PDFTOTEXT).exists():
            text = run_cmd([PDFTOTEXT, "-f", "1", "-l", "2", "-layout", str(path), "-"], 20)
            if not text:
                note = "PDF with no extractable text (likely scanned)"
        elif ext == ".docx" or ext in {".rtf", ".html", ".htm"}:
            text = run_cmd([TEXTUTIL, "-convert", "txt", "-stdout", str(path)], 20)
        elif ext in {".txt", ".md", ".csv", ".json", ".log", ".py", ".yaml", ".yml"}:
            text = path.read_text(errors="replace")[:3000]
        elif ext == ".xlsx":
            xml = run_cmd(["/usr/bin/unzip", "-p", str(path), "xl/sharedStrings.xml"], 15)
            text = strip_tags(xml)
        elif ext == ".pptx":
            xml = run_cmd(["/usr/bin/unzip", "-p", str(path), "ppt/slides/slide1.xml"], 15)
            text = strip_tags(xml)
        elif ext == ".zip":
            text = run_cmd(["/usr/bin/unzip", "-l", str(path)], 15)[:1500]
            note = "ZIP archive listing"
        elif ext in INSTALLER_EXTS:
            note = "Software installer / application"
        elif ext in IMAGE_EXTS:
            dims = run_cmd([SIPS, "-g", "pixelWidth", "-g", "pixelHeight", str(path)], 10)
            dims = " ".join(line.strip() for line in dims.splitlines()[1:])
            note = f"Image ({dims})"
            if cfg["ocr"] and OCR_BIN.exists():
                ocr = run_cmd([str(OCR_BIN), str(path)], 25)
                if ocr:
                    text = "OCR: " + ocr
        elif ext in VIDEO_EXTS:
            meta = run_cmd([MDLS, "-name", "kMDItemDurationSeconds", "-name", "kMDItemTitle", str(path)], 10)
            note = "Video. " + " ".join(meta.splitlines())
            if cfg["ocr"] and OCR_BIN.exists() and Path(FFMPEG).exists():
                with tempfile.TemporaryDirectory() as td:
                    frame = Path(td) / "frame.jpg"
                    r = subprocess.run(
                        [FFMPEG, "-y", "-ss", "5", "-i", str(path), "-frames:v", "1", str(frame)],
                        capture_output=True, timeout=25, env=SUBPROCESS_ENV,
                    )
                    if r.returncode == 0 and frame.exists():
                        ocr = run_cmd([str(OCR_BIN), str(frame)], 25)
                        if ocr:
                            text = "Frame OCR: " + ocr
        elif ext in AUDIO_EXTS:
            meta = run_cmd([MDLS, "-name", "kMDItemTitle", "-name", "kMDItemAuthors", "-name", "kMDItemDurationSeconds", str(path)], 10)
            note = "Audio. " + " ".join(meta.splitlines())
        else:
            meta = run_cmd([MDLS, "-name", "kMDItemContentType", "-name", "kMDItemTitle", str(path)], 10)
            note = " ".join(meta.splitlines())
    except Exception as e:
        note = f"extraction error: {e}"

    text = " ".join(text.split())[:2500]
    return (note + "\n" + text).strip()


def ask_opencode(items, categories, cfg):
    entries = []
    for i, (path, content) in enumerate(items):
        entries.append(
            f'{{"id": {i}, "filename": {json.dumps(path.name)}, '
            f'"content": {json.dumps(content[:2200])}}}'
        )
    prompt = (
        "You classify downloaded files into folders for a student. "
        "Return ONLY a JSON array, no prose, no markdown fences.\n\n"
        "Allowed destinations (exact strings):\n"
        + "\n".join(f"- {c}" for c in categories)
        + "\n\nRules:\n"
        "- Choose the most specific allowed destination that fits the file's actual content.\n"
        "- For .dmg/.pkg/.app installers, use 'Installers' with confidence 0.99.\n"
        "- If content is unclear, personal/private, or doesn't fit any category confidently, "
        "use 'Needs Review' with confidence below 0.75.\n"
        "- Clean up cryptically hashed or numbered filenames into a short descriptive name "
        "keeping the original extension; leave already-clear filenames unchanged.\n"
        "- confidence is a float 0.0-1.0.\n"
        "- One object per input id, with keys: id, destination, name, confidence, reason.\n\n"
        "Files:\n" + "\n".join(entries)
    )
    cmd = [
        OPENCODE_BIN, "run", "--agent", "downloads-classifier",
        "--model", cfg["model"], "--format", "json", "--archived", prompt,
    ]
    try:
        proc = subprocess.run(
            cmd, capture_output=True, text=True, timeout=180,
            cwd=str(HOME), env=SUBPROCESS_ENV,
        )
    except Exception as e:
        log_error(f"opencode call failed: {e}")
        return {}

    raw = ""
    for line in proc.stdout.splitlines():
        line = line.strip()
        if not line.startswith("{"):
            continue
        try:
            obj = json.loads(line)
        except json.JSONDecodeError:
            continue
        if obj.get("type") == "text":
            part = obj.get("part", {})
            if isinstance(part, dict):
                raw += part.get("text", "")
        elif obj.get("type") == "error":
            log_error(f"opencode error: {obj.get('error')}")

    if not raw:
        log_error(f"opencode returned no text (rc={proc.returncode}): {proc.stderr[:500]}")
        return {}

    # Strip markdown fences if present
    raw = re.sub(r"^```(?:json)?\s*|\s*```$", "", raw.strip(), flags=re.I)
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        data = json.loads(m.group(0) if m else raw)
    except json.JSONDecodeError as e:
        log_error(f"could not parse JSON from OpenCode: {e}: {raw[:600]}")
        return {}

    if isinstance(data, dict):
        data = [data]
    return {d.get("id"): d for d in data if isinstance(d, dict) and isinstance(d.get("id"), int)}


def local_classify(items, categories, cfg):
    """Offline keyword/extension fallback used when the AI quota is unavailable."""
    rules = [
        (0.95, ["dmg", "pkg", "iso", "installer"], "Installers"),
        (0.95, ["data literacy", "ai_Student_handbook", "ai_teacher_handbook", "artificial intelligence"], "Academics/AI Class XI"),
        (0.90, ["jee ", "jee main", "jee advanced", "quizrr", "admit card", "gravitation", "hydrocarbon",
                "organic chemistry", "practical file", "physics advance", "chapter", "workbook",
                "index page", "vernier"], "Academics/JEE & Exam Prep"),
        (0.90, ["council", "workshop", "case studies", "worksheet", "digital balance", "tech fest",
                "rc1", "rc race", "mission digital balance"], "Council & Events"),
        (0.90, ["hoodie", "mockup", "lanyard", "id card", "emblem", "logo", "app icon", "pixel character"],
                "Designs & Media/Merch & Mockups"),
        (0.95, ["mp3", "soundtrack", "mp3.pm"], "Music"),
    ]
    decisions = {}
    for i, (path, content) in enumerate(items):
        ext = path.suffix.lower()
        blob = (path.name + " " + content).lower()
        dest, conf, reason = "Needs Review", 0.40, "No confident local keyword match"
        for threshold, kws, target in rules:
            if target not in categories and target != "Installers":
                continue
            if any(k in blob for k in kws) or (target == "Installers" and ext in INSTALLER_EXTS):
                dest, conf = target, threshold
                reason = "Local keyword rule"
                break
        else:
            if ext in IMAGE_EXTS and "Designs & Media/Logos & Icons" in categories:
                dest, conf, reason = "Designs & Media/Logos & Icons", 0.70, "Image (unclear subject)"
            elif ext in VIDEO_EXTS and "Designs & Media/Video" in categories:
                dest, conf, reason = "Designs & Media/Video", 0.90, "Video file"
            elif ext in AUDIO_EXTS and "Music" in categories:
                dest, conf, reason = "Music", 0.90, "Audio file"
            elif ext in INSTALLER_EXTS:
                dest, conf, reason = "Installers", 0.95, "Installer file"
        decisions[i] = {
            "id": i, "destination": dest, "name": path.name,
            "confidence": conf, "reason": reason,
        }
    return decisions


def sanitize_name(name, fallback):
    name = str(name or "").strip().strip('"').strip("'")
    name = re.sub(r"[/\\\x00-\x1f]", "_", name)
    name = re.sub(r"\s+", " ", name).strip(" .")
    fallback_ext = Path(fallback).suffix
    if not name:
        return fallback
    if not Path(name).suffix and fallback_ext:
        name += fallback_ext
    return name[:180]


def unique_dest(folder, name):
    folder.mkdir(parents=True, exist_ok=True)
    target = folder / name
    if not target.exists():
        return target
    stem, ext = Path(name).stem, Path(name).suffix
    n = 2
    while True:
        cand = folder / f"{stem} ({n}){ext}"
        if not cand.exists():
            return cand
        n += 1


def apply_decision(path, decision, categories, cfg, engine=None):
    dest_str = str(decision.get("destination", "Needs Review")).strip()
    name = sanitize_name(decision.get("name"), path.name)
    try:
        conf = float(decision.get("confidence", 0))
    except (TypeError, ValueError):
        conf = 0.0
    reason = str(decision.get("reason", ""))[:300]

    if dest_str not in categories:
        dest_str = "Needs Review"
        conf = min(conf, 0.5)
        reason = f"Invalid destination; {reason}"
    if conf < cfg["confidence_threshold"] and dest_str != "Needs Review":
        dest_str = "Needs Review"

    folder = (DL / dest_str).resolve()
    if DL.resolve() not in folder.parents and folder != DL.resolve():
        folder = DL / "Needs Review"

    target = unique_dest(folder, name)
    if cfg["dry_run"]:
        action = "DRY-RUN"
    else:
        shutil.move(str(path), str(target))
        action = "MOVED"

    with DECISIONS_LOG.open("a", newline="") as f:
        csv.writer(f).writerow([
            time.strftime("%Y-%m-%d %H:%M:%S"), action, path.name,
            str(path.parent.relative_to(DL)), str(target.relative_to(DL)),
            f"{conf:.2f}", reason, engine or cfg["model"],
        ])

    # Clean up vacated inbox folder
    try:
        if path.parent != DL and path.parent.is_dir() and not any(path.parent.iterdir()):
            if INBOX_RE.match(path.parent.name):
                path.parent.rmdir()
    except OSError:
        pass

    return dest_str, conf, target.name


def applescript_quote(s):
    return '"' + str(s).replace("\\", "\\\\").replace('"', '\\"') + '"'


def notify(title, body, cfg):
    if not cfg["notify"]:
        return
    script = f'display notification {applescript_quote(body)} with title {applescript_quote(title)}'
    try:
        subprocess.run([OSASCRIPT, "-e", script], timeout=10, env=SUBPROCESS_ENV)
    except Exception as e:
        log_error(f"notification failed: {e}")


def main():
    cfg = load_config()
    lock = acquire_lock()
    try:
        candidates = collect_candidates(cfg)
        if not candidates:
            return
        items = [(p, extract_content(p, cfg)) for p in candidates]
        categories = category_tree()
        decisions = ask_opencode(items, categories, cfg)
        engine = cfg["model"] if decisions else "local-fallback"
        if not decisions:
            decisions = local_classify(items, categories, cfg)

        summary = {}
        review = []
        for i, (path, _) in enumerate(items):
            d = decisions.get(i)
            if not d:
                review.append(path.name)
                continue
            dest, conf, new_name = apply_decision(path, d, categories, cfg, engine)
            summary[dest] = summary.get(dest, 0) + 1
            if dest == "Needs Review":
                review.append(new_name)

        total = sum(summary.values())
        parts = [f"{v} → {k}" for k, v in sorted(summary.items())]
        body = ", ".join(parts) if parts else "Nothing moved"
        if review:
            body += f" | {len(review)} in Needs Review"
        if cfg["dry_run"]:
            body = "DRY RUN: " + body
        notify("Downloads Organizer", body, cfg)
        print(body)
    finally:
        lock.close()


if __name__ == "__main__":
    main()

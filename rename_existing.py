#!/usr/bin/env python3
"""Rename messy filenames among already-sorted files in ~/Downloads.

Usage:
    python3 ~/.downloads-organizer/rename_existing.py           # dry run (default)
    python3 ~/.downloads-organizer/rename_existing.py --apply   # actually rename
    python3 ~/.downloads-organizer/rename_existing.py --apply --ai  # use OpenCode for names
"""

import csv
import json
import re
import subprocess
import sys
import time
from pathlib import Path

sys.path.insert(0, str(Path.home() / ".downloads-organizer"))
import organize
import learning


def ai_names(items, cfg, context):
    """Ask OpenCode for clean names; returns {id: name} or {} on failure."""
    entries = [
        f'{{"id": {i}, "path": {json.dumps(str(path.relative_to(organize.DL)))}, '
        f'"content": {json.dumps(content[:1200])}}}'
        for i, (path, content) in enumerate(items)
    ]
    prompt = (
        "Return ONLY a JSON array, no prose, no markdown fences.\n"
        "Suggest clean, descriptive filenames for these already-sorted files. "
        "Keep the original extension, use Title Case with proper acronyms (JEE, AI, DAV, CBSE), "
        "use ' - ' to separate a topic from a qualifier, max 90 chars, never invent facts.\n\n"
        + (context[:2500] + "\n\n" if context else "")
        + "Files:\n" + "\n".join(entries)
        + '\n\nOutput: [{"id": 0, "name": "Clean Name.pdf"}]'
    )
    cmd = [
        str(organize.OPENCODE_BIN), "run", "--agent", "downloads-classifier",
        "--model", cfg["model"], "--format", "json", "--archived", prompt,
    ]
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=180,
                              cwd=str(organize.HOME), env=organize.SUBPROCESS_ENV)
    except Exception as e:
        organize.log_error(f"rename AI call failed: {e}")
        return {}
    raw = ""
    for line in proc.stdout.splitlines():
        if line.strip().startswith("{"):
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if obj.get("type") == "text" and isinstance(obj.get("part"), dict):
                raw += obj["part"].get("text", "")
    m = re.search(r"\[.*\]", raw, re.S)
    try:
        data = json.loads(m.group(0) if m else raw)
    except Exception:
        return {}
    if isinstance(data, dict):
        data = [data]
    return {d["id"]: d["name"] for d in data if isinstance(d, dict) and "id" in d and "name" in d}


def main():
    cfg = organize.load_config()
    apply = "--apply" in sys.argv
    use_ai = "--ai" in sys.argv
    all_files = "--all" in sys.argv
    lock = organize.acquire_lock()
    try:
        idx = learning.load_index(cfg, force="--relearn" in sys.argv)
        cats = organize.category_tree()
        context = learning.prompt_context(idx, cats)

        candidates = []
        for cat, path in learning.collect_sorted_files():
            if not all_files and not learning.is_messy_name(path.name):
                continue
            content = idx.get("files", {}).get(str(path.relative_to(organize.DL)), {}).get("content", "")
            if not content:
                content = organize.extract_content(path, cfg)
            candidates.append((cat, path, content))

        if not candidates:
            print("No messy filenames found.")
            return

        ai = ai_names([(p, c) for _, p, c in candidates], cfg, context) if use_ai else {}

        renamed = 0
        for i, (cat, path, content) in enumerate(candidates):
            suggested = ai.get(i) or learning.suggest_name(path, content, cat)
            name = organize.sanitize_name(suggested, path.name)
            if name == path.name:
                continue
            target = organize.unique_dest(path.parent, name)
            action = "RENAMED" if apply else "DRY-RUN-RENAME"
            if apply:
                path.rename(target)
            with organize.DECISIONS_LOG.open("a", newline="") as f:
                csv.writer(f).writerow([
                    time.strftime("%Y-%m-%d %H:%M:%S"), action, path.name,
                    cat, str(target.relative_to(organize.DL)), "1.00",
                    "Cleaner descriptive filename", "ai-rename" if ai.get(i) else "learned-rename",
                ])
            print(f"{path.name}  ->  {target.name}")
            renamed += 1

        if apply and renamed:
            learning.build_index(cfg, verbose=False)
        print(f"\n{'Renamed' if apply else 'Would rename'} {renamed} file(s)."
              + ("" if apply else " Run with --apply to commit."))
    finally:
        lock.close()


if __name__ == "__main__":
    main()

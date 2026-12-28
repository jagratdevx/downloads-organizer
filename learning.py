#!/usr/bin/env python3
"""Learning layer for the Downloads Organizer.

Builds a cached index of the files already sorted in ~/Downloads:
  - extracts a short content snippet per file (reusing organize.extract_content)
  - groups examples by category folder
  - computes distinctive topic terms per category via TF-IDF across categories

The index powers both the OpenCode few-shot prompt and the offline classifier,
so new files are matched against what actually went into each folder.
"""

import json
import math
import re
import sys
import time
from collections import Counter, defaultdict
from pathlib import Path

sys.path.insert(0, str(Path.home() / ".downloads-organizer"))
import organize

APP = Path.home() / ".downloads-organizer"
INDEX_PATH = APP / "learning-index.json"
INDEX_VERSION = 2

STOPWORDS = {
    "the", "and", "for", "with", "that", "this", "from", "your", "are", "was", "were",
    "have", "has", "had", "not", "but", "you", "all", "can", "will", "into", "their",
    "about", "which", "when", "what", "where", "who", "how", "why", "out", "our", "its",
    "they", "them", "then", "than", "also", "been", "being", "each", "more", "most",
    "some", "such", "only", "own", "same", "very", "just", "over", "under", "after",
    "before", "between", "through", "during", "page", "pages", "file", "files", "pdf",
    "docx", "doc", "png", "jpg", "jpeg", "pptx", "zip", "mp3", "class", "classes",
    "school", "public", "sector", "student", "students", "name", "date", "chapter",
    "unit", "workbook", "answer", "answers", "sheet", "practice", "notes", "report",
    "monthly", "activity", "overview", "purpose", "source", "subject", "draft",
    "refined", "preview", "copy", "final", "untitled", "image", "photo", "screen",
    "print", "show", "document", "content", "using", "used", "use", "one", "two",
    "make", "made", "new", "first", "part", "given", "following", "there", "here",
    "https", "http", "www", "com", "org", "html", "nbsp", "amp", "gt", "lt",
    "pixelwidth", "pixelheight", "kmditemdurationseconds", "kmditemtitle",
    "kmditemauthors", "kmditemcontenttype", "null", "ocr", "sips", "mdls",
}


def tokenize(text, min_len=3):
    words = re.findall(r"[a-zA-Z][a-zA-Z0-9_+-]{%d,}" % (min_len - 1), text.lower())
    return [w for w in words if w not in STOPWORDS and not w.isdigit()]


def category_label(rel_dir):
    return str(rel_dir).replace("/", " / ")


def collect_sorted_files():
    """Return (relative_category, path) for every already-sorted file."""
    out = []
    try:
        entries = sorted(organize.DL.iterdir(), key=lambda p: p.name.lower())
    except OSError:
        return out
    for top in entries:
        if not top.is_dir() or top.name.startswith("."):
            continue
        if top.name in organize.RESERVED_DIRS or organize.INBOX_RE.match(top.name):
            continue
        for root, dirs, fs in __import__("os").walk(top):
            dirs[:] = [d for d in dirs if not d.startswith(".")]
            rel = Path(root).relative_to(organize.DL)
            for f in fs:
                if f.startswith(".") or f == ".DS_Store":
                    continue
                p = Path(root) / f
                if p.suffix.lower() in organize.TEMP_EXTS:
                    continue
                out.append((str(rel), p))
    return out


def build_index(cfg=None, max_per_leaf=8, snippet_chars=500, verbose=False):
    cfg = cfg or organize.load_config()
    old = {}
    if INDEX_PATH.exists():
        try:
            old = json.loads(INDEX_PATH.read_text())
        except Exception:
            old = {}

    cache = old.get("files", {})
    new_cache = {}
    grouped = defaultdict(list)
    total_files = 0
    extracted = 0

    for cat, path in collect_sorted_files():
        total_files += 1
        try:
            st = path.stat()
        except OSError:
            continue
        key = str(path.relative_to(organize.DL))
        sig = [str(int(st.st_mtime)), st.st_size]
        if key in cache and cache[key].get("sig") == sig and cache[key].get("cat") == cat:
            rec = cache[key]
        else:
            content = organize.extract_content(path, cfg)
            content = " ".join(content.split())[:snippet_chars]
            rec = {"sig": sig, "cat": cat, "name": path.name, "content": content}
            extracted += 1
        new_cache[key] = rec
        grouped[cat].append(rec)

    # Compute per-category term counts (including ancestor rollups)
    cat_terms = defaultdict(Counter)
    for cat, recs in grouped.items():
        parts = cat.split("/")
        ancestors = ["/".join(parts[:i]) for i in range(1, len(parts) + 1)]
        blob = " ".join(r["name"] + " " + r["content"] for r in recs)
        toks = tokenize(blob)
        # filename tokens weighted higher
        name_toks = []
        for r in recs:
            name_toks.extend(tokenize(r["name"]))
        counts = Counter(toks)
        for t in name_toks:
            counts[t] += 2
        for anc in ancestors:
            cat_terms[anc].update(counts)

    # TF-IDF weighting across categories
    n_cats = max(1, len(cat_terms))
    df = Counter()
    for counts in cat_terms.values():
        for t in counts:
            df[t] += 1
    profiles = {}
    for cat, counts in cat_terms.items():
        total = sum(counts.values()) or 1
        weights = {}
        for t, c in counts.items():
            idf = math.log((n_cats + 1) / (df[t] + 1)) + 0.3
            weights[t] = round((c / total) * idf * 1000, 4)
        top = sorted(weights.items(), key=lambda kv: kv[1], reverse=True)[:40]
        profiles[cat] = {
            "count": len(grouped.get(cat, [])),
            "terms": [t for t, _ in top],
            "weights": dict(top),
        }

    index = {
        "version": INDEX_VERSION,
        "built_at": time.strftime("%Y-%m-%d %H:%M:%S"),
        "total_files": total_files,
        "extracted_now": extracted,
        "files": new_cache,
        "profiles": profiles,
    }
    tmp = INDEX_PATH.with_suffix(".json.tmp")
    tmp.write_text(json.dumps(index, indent=1))
    tmp.replace(INDEX_PATH)
    if verbose:
        print(f"Learned from {total_files} sorted files ({extracted} newly extracted)")
    return index


def load_index(cfg=None, force=False):
    if force or not INDEX_PATH.exists():
        return build_index(cfg, verbose=force)
    try:
        idx = json.loads(INDEX_PATH.read_text())
        if idx.get("version") != INDEX_VERSION:
            return build_index(cfg)
        # Refresh if any new files appeared or a cached file vanished
        current = collect_sorted_files()
        if len(current) != idx.get("total_files"):
            return build_index(cfg)
        return idx
    except Exception:
        return build_index(cfg)


def prompt_context(index, categories, examples_per_cat=3, max_chars=7000):
    """Few-shot learned examples + topic signatures for the OpenCode prompt."""
    cache = index.get("files", {})
    by_cat = defaultdict(list)
    for key, rec in cache.items():
        by_cat[rec.get("cat", "")].append(rec)

    lines = ["LEARNED FROM ALREADY-SORTED FILES (use these as concrete examples):"]
    shown = 0
    for cat in sorted(categories):
        if cat in organize.RESERVED_DIRS:
            continue
        recs = sorted(by_cat.get(cat, []), key=lambda r: r["name"].lower())[:examples_per_cat]
        if not recs:
            continue
        shown += 1
        ex = "; ".join(
            f'"{r["name"]}" → "{r.get("content", "")[:150]}"' for r in recs
        )
        line = f"- {cat}: {ex}"
        if len("\n".join(lines + [line])) > max_chars:
            break
        lines.append(line)

    profiles = index.get("profiles", {})
    sig_lines = ["TOPIC SIGNATURES (distinctive terms observed in each folder):"]
    for cat in sorted(categories):
        p = profiles.get(cat)
        if not p or not p.get("terms"):
            continue
        line = f"- {cat}: {', '.join(p['terms'][:14])}"
        if len("\n".join(lines + sig_lines + [line])) > max_chars:
            break
        sig_lines.append(line)

    if shown == 0:
        return ""
    return "\n".join(lines + sig_lines)


MESSY_PATTERNS = [
    re.compile(r"^\(\d+\)\s*[-_]?\s*"),          # (968)-...
    re.compile(r"^\d{5,}[_-]?\d*"),              # WhatsApp numeric prefixes
    re.compile(r"\b[0-9a-f]{12,}\b", re.I),      # hash tokens
    re.compile(r"\b\d{6,}\b"),                   # long opaque numbers
    re.compile(r"\.pdf\s+\d+$", re.I),           # "file.pdf 2"
]
GENERIC_STEMS = {
    "untitled", "document", "image", "photo", "screenshot", "pasted",
    "sample", "new", "copy", "download", "file", "img", "dsc", "whatsapp image",
}
ACRONYMS = {w: w.upper() for w in ["jee", "ai", "dav", "cbse", "rc1", "ppt", "pdf", "mp3", "id", "xi", "xii"]}


def is_messy_name(name):
    """Detect filenames that would benefit from a cleaner, descriptive name."""
    stem = Path(name).stem.strip()
    low = stem.lower()
    if low in GENERIC_STEMS or any(p.search(stem) for p in MESSY_PATTERNS):
        return True
    if "_" in stem and len(stem.split("_")) >= 4:
        return True
    if re.fullmatch(r"[\d\s._-]+", stem):
        return True
    if re.search(r"^[a-z0-9]+(?:-[a-z0-9]+){3,}$", low):
        return True  # URL-style slug
    return False


def suggest_name(path, content, category=None):
    """Propose a clean, descriptive filename keeping the original extension."""
    ext = path.suffix
    stem = path.stem.strip()
    cleaned = re.sub(r"^\(\d+\)\s*[-_]?\s*", "", stem)
    cleaned = re.sub(r"^\d{5,}[_-]?\d*[_-]?\s*", "", cleaned)
    cleaned = re.sub(r"\b[0-9a-f]{12,}\b", " ", cleaned, flags=re.I)
    cleaned = re.sub(r"\b\d{6,}\b", " ", cleaned)
    cleaned = re.sub(r"[_-]+", " ", cleaned)
    cleaned = re.sub(r"\s+", " ", cleaned).strip(" -_.")

    words = [w for w in cleaned.split() if re.search(r"[a-zA-Z]", w)]
    if len(words) >= 2 and cleaned.lower() not in GENERIC_STEMS:
        pretty = [ACRONYMS.get(w.lower(), w.capitalize() if w.islower() else w) for w in words]
        title = " ".join(pretty)
    else:
        # Derive from first substantive content line
        lines = []
        for line in content.splitlines():
            s = line.strip()
            s = re.sub(r"^(Image|Video|Audio|OCR:|Frame OCR:)[^\n]*", "", s).strip()
            if len(s) >= 12 and not re.match(r"^(pixelWidth|kMDItem|INDEX S\.No)", s):
                lines.append(s)
            if len(lines) >= 2:
                break
        candidate = lines[0] if lines else cleaned
        candidate = re.sub(r"\s+", " ", candidate).strip(" :.-_|")
        title = candidate[:70].strip()

    generic = {"video", "audio", "image", "document", "untitled", "designs", "media", "academics"}
    if not title or all(w.lower() in generic for w in title.split()):
        if path.suffix.lower() in {".mov", ".mp4", ".m4v"} and stem.isdigit():
            return f"Video {stem}{ext}"
        if path.suffix.lower() in {".png", ".jpg", ".jpeg", ".webp"} and stem.isdigit():
            return f"Image {stem}{ext}"
        return path.name
    return (title[:100].strip(" .") + ext)


def score_file(path, content, index, categories):
    """Score a new file against learned category profiles."""
    name = path.name
    ext = path.suffix.lower()
    if ext in organize.INSTALLER_EXTS:
        return "Installers", 0.99, "Installer extension"
    if ext in organize.AUDIO_EXTS and "Music" in categories:
        return "Music", 0.95, "Audio extension"

    name_toks = Counter(tokenize(name))
    body_toks = Counter(tokenize(content[:1800]))
    blob_toks = Counter(name_toks)
    blob_toks.update(body_toks)
    if not blob_toks:
        return "Needs Review", 0.35, "No readable tokens"

    profiles = index.get("profiles", {})
    scores = {}
    total_weight = {}
    for cat in categories:
        if cat in organize.RESERVED_DIRS:
            continue
        prof = profiles.get(cat, {})
        weights = prof.get("weights", {})
        if not weights:
            continue
        # Name tokens count double; body tokens count once
        s_name = sum(w * min(2, name_toks[t]) for t, w in weights.items() if t in name_toks)
        s_body = sum(w * min(3, body_toks[t]) for t, w in weights.items() if t in body_toks)
        denom = (sum(weights.values()) or 1)
        s = (s_name * 1.8 + s_body) / denom * 100
        # Folder-name token overlap bonus
        folder_toks = set(tokenize(cat.replace("/", " ")))
        overlap = len(folder_toks & set(blob_toks))
        s += overlap * 1.5
        scores[cat] = s
        total_weight[cat] = sum(weights.values())

    if not scores:
        return "Needs Review", 0.35, "No learned profiles available"

    ranked = sorted(scores.items(), key=lambda kv: kv[1], reverse=True)
    best, best_s = ranked[0]
    second_s = ranked[1][1] if len(ranked) > 1 else 0.0
    margin = best_s - second_s

    # Empirical scale: score ~3-8 for a strong topical match
    if best_s < 2.0 or (best_s < 4.0 and margin < 1.0):
        return "Needs Review", 0.45, f"Weak learned match ({best}: {best_s:.1f})"
    if margin < 0.6 and best_s < 6.0:
        return "Needs Review", 0.60, f"Ambiguous between {best} and {ranked[1][0]}"

    conf = min(0.96, 0.72 + min(0.20, best_s / 60) + min(0.06, margin / 25))
    return best, round(conf, 2), f"Learned profile match ({best_s:.1f}, margin {margin:.1f})"


if __name__ == "__main__":
    cfg = organize.load_config()
    force = "--relearn" in sys.argv
    idx = load_index(cfg, force=force)
    cats = organize.category_tree()
    print(f"Index: {idx['total_files']} files, {len(idx['profiles'])} category profiles, built {idx['built_at']}")
    for cat in sorted(idx["profiles"]):
        p = idx["profiles"][cat]
        print(f"  {cat} ({p['count']}): {', '.join(p['terms'][:10])}")

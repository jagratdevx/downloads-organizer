# Downloads Organizer V1.0

**AI-powered automatic file organization for macOS Downloads folder**

> **⚠️ macOS Only**: This project is designed specifically for macOS and uses macOS-specific tools, frameworks, and APIs. It will not work on Windows or Linux without significant modifications.

## Table of Contents

- [Overview](#overview)
- [How It Works](#how-it-works)
- [Architecture](#architecture)
- [Installation](#installation)
- [Configuration](#configuration)
- [Usage](#usage)
- [File Organization](#file-organization)
- [Troubleshooting](#troubleshooting)
- [API Reference](#api-reference)
- [Contributing](#contributing)

## Overview

Downloads Organizer is an intelligent file management system that automatically organizes files in your macOS Downloads folder. It uses AI-powered classification to analyze file content and organize them into appropriate folders based on your predefined taxonomy.

### Key Features

- **Intelligent Classification**: Uses OpenCode AI to analyze file content and determine appropriate categories
- **Multi-format Support**: Handles PDFs, documents, images, videos, audio files, and archives
- **OCR Integration**: Extracts text from images and video frames using macOS Vision framework
- **Safety First**: Dry-run mode, collision handling, and comprehensive logging
- **Manual Trigger**: Immediate processing with `sort-downloads` command
- **Background Automation**: Launch agent runs every 15 minutes
- **Finder Integration**: Quick Action for right-click access

## How It Works

### 1. File Discovery
The system scans your Downloads folder and known inbox directories (Safari, Chrome, WhatsApp, etc.) for eligible files. It applies filtering rules:
- Skips hidden files and system files (.DS_Store)
- Ignores temporary files (.crdownload, .part, .download)
- Respects minimum file age (default 25 seconds)
- Limits processing to 20 files per run

### 2. Content Extraction
For each eligible file, the system extracts content using appropriate tools:

| File Type | Extraction Method |
|-----------|------------------|
| PDF | `pdftotext` (first 2 pages) |
| DOCX/RTF/HTML | `textutil` |
| XLSX/PPTX/ZIP | `unzip` (shared strings/slide content) |
| Images | macOS Vision OCR + `sips` for dimensions |
| Videos | `ffmpeg` frame extraction + OCR |
| Audio | `mdls` metadata extraction |
| Installers | Detection based on file extension |

### 3. AI Classification
Extracted content is sent to OpenCode AI with your folder taxonomy. The AI returns:
- Target destination folder
- Confidence score (0.0-1.0)
- Suggested filename
- Reasoning

### 4. Safety Processing
- **Confidence Threshold**: Files with confidence < 0.75 go to "Needs Review"
- **Collision Handling**: Existing filenames get " (2)", " (3)" suffixes
- **Lock Mechanism**: Prevents overlapping runs
- **Logging**: All decisions logged to CSV

### 5. File Movement
Files are moved to their destination folders. Empty inbox directories are automatically cleaned up.

## Architecture

```
Downloads Organizer
├── Engine (organize.py)
│   ├── Content Extraction
│   │   ├── PDF: pdftotext
│   │   ├── Documents: textutil
│   │   ├── Archives: unzip
│   │   ├── Images: Vision OCR
│   │   ├── Videos: ffmpeg + OCR
│   │   └── Audio: mdls
│   ├── Classification
│   │   ├── AI: OpenCode
│   │   └── Fallback: Local rules
│   ├── Safety
│   │   ├── Lock mechanism
│   │   ├── Collision handling
│   │   └── Dry-run mode
│   └── Logging
│       ├── decisions.csv
│       └── errors.log
├── Automation
│   ├── Launch Agent (15-min intervals)
│   ├── Manual trigger (sort-downloads)
│   └── Finder Quick Action
└── Configuration
    ├── config.json
    └── Folder taxonomy
```

## Installation

### Prerequisites

- **macOS** (Darwin 24.0+ recommended)
- **OpenCode CLI** installed and configured
- **Homebrew** packages: `poppler` (for pdftotext), `ffmpeg`
- **Full Disk Access** permission for background automation

### Step 1: Install Dependencies

```bash
# Install required tools
brew install poppler ffmpeg

# Install OpenCode (if not already installed)
# Follow instructions at https://opencode.ai
```

### Step 2: Download and Setup

```bash
# Clone the repository
git clone https://github.com/jagratdevx/downloads-organizer.git
cd downloads-organizer

# Run setup script
./setup.sh
```

### Step 3: Grant Full Disk Access

1. Open **System Settings** → **Privacy & Security** → **Full Disk Access**
2. Click the lock icon and authenticate
3. Click the **+** button
4. Navigate to `~/Applications/DownloadsOrganizer.app`
5. Click **Open** and ensure it's enabled

### Step 4: Configure PATH

```bash
# Add to your shell profile (~/.zshrc)
export PATH="$HOME/.local/bin:$PATH"

# Reload shell
source ~/.zshrc
```

### Step 5: Verify Installation

```bash
# Test manual trigger
sort-downloads --dry-run

# Check launch agent
launchctl list | grep downloads-organizer
```

## Configuration

### Main Configuration

Edit `~/.downloads-organizer/config.json`:

```json
{
  "model": "opencode/hy4-flash-free",
  "confidence_threshold": 0.75,
  "max_files_per_run": 20,
  "min_file_age_seconds": 25,
  "notify": true,
  "ocr": true
}
```

### Configuration Options

| Option | Type | Description |
|--------|------|-------------|
| `model` | string | OpenCode model to use |
| `confidence_threshold` | float | Minimum confidence for file moves (0.75 = 75%) |
| `max_files_per_run` | integer | Maximum files to process per run |
| `min_file_age_seconds` | integer | Minimum file age before processing |
| `notify` | boolean | Send macOS notifications |
| `ocr` | boolean | Enable OCR for images/videos |

### Folder Taxonomy

The system uses your existing folder structure in Downloads. Default categories:

```
Downloads/
├── Academics/
│   ├── AI Class XI/
│   ├── JEE & Exam Prep/
│   └── School Forms & IDs/
├── Council & Events/
│   ├── Digital Balance Workshop/
│   ├── Events & Logistics/
│   └── Monthly Reports/
├── Designs & Media/
│   ├── Logos & Icons/
│   ├── Merch & Mockups/
│   └── Video/
├── Music/
├── Needs Review/
└── Installers/
```

## Usage

### Manual Trigger

```bash
# Process all eligible files immediately
sort-downloads

# Preview changes without moving files
sort-downloads --dry-run

# Force process files regardless of age
sort-downloads --force

# Combine options
sort-downloads --dry-run --force
```

### Finder Quick Action

1. Right-click any file or folder in Finder
2. Select **Quick Actions** → **Sort Downloads**
3. The system will process all eligible files in Downloads

### Background Automation

Once configured, the system runs automatically:
- **Interval**: Every 15 minutes (configurable in plist)
- **Process**: Launch agent triggers the organizer
- **Notification**: macOS notification when files are moved

### Command Line Options

```bash
# Show help
sort-downloads --help

# Dry run with force
sort-downloads --dry-run --force

# Process with custom confidence threshold
sort-downloads --confidence 0.9
```

## File Organization

### Automatic Categorization

The AI analyzes file content and suggests appropriate categories:

- **Academics**: Study materials, textbooks, exam prep
- **Council & Events**: Workshop materials, reports, logistics
- **Designs & Media**: Logos, mockups, videos, images
- **Music**: Audio files, soundtracks
- **Needs Review**: Unclear or low-confidence items
- **Installers**: DMG, PKG, app installers

### Custom Categories

You can customize the folder structure in Downloads. The system will:
1. Read your existing folder structure
2. Use it as the taxonomy for AI classification
3. Only move files to existing folders

### Filename Sanitization

The AI can clean up cryptic filenames:
- `abc123xyz.pdf` → `AI-Class-Handbook.pdf`
- `IMG_4567.jpg` → `Workshop-Poster.jpg`

## Troubleshooting

### Common Issues

#### "Operation not permitted" errors
**Cause**: Full Disk Access not granted
**Solution**: Grant FDA permission as described in Installation

#### Files not being processed
**Check**:
```bash
# Verify launch agent is running
launchctl list | grep downloads-organizer

# Check logs
tail -f ~/.downloads-organizer/organizer.log

# Test manually
sort-downloads --dry-run
```

#### OpenCode quota exceeded
**Solution**: System automatically falls back to local classification
**Upgrade**: Consider OpenCode Go subscription for higher limits

#### OCR not working
**Check**:
```bash
# Verify Vision framework tools
ls ~/.downloads-organizer/ocr

# Test OCR manually
~/.downloads-organizer/ocr ~/Downloads/some-image.png
```

### Log Files

- **Decisions**: `~/.downloads-organizer/decisions.csv`
- **Errors**: `~/.downloads-organizer/errors.log`
- **Runtime**: `~/.downloads-organizer/organizer.log`

### Debug Mode

```bash
# Run with verbose output
python3 ~/.downloads-organizer/organize.py --dry-run

# Check specific file processing
sort-downloads --dry-run
```

## API Reference

### Python Engine

The core engine is `~/.downloads-organizer/organize.py`. Key functions:

- `extract_content(path, cfg)`: Extract text from files
- `ask_opencode(items, categories, cfg)`: AI classification
- `local_classify(items, categories, cfg)`: Fallback classification
- `apply_decision(path, decision, categories, cfg)`: Apply file moves

### Manual Trigger Script

`~/.local/bin/sort-downloads` wraps the engine with `--force` flag.

### Launch Agent

`~/Library/LaunchAgents/com.jagratagrawal.downloads-organizer.plist` controls background execution.

## Contributing

1. Fork the repository
2. Create a feature branch
3. Make your changes
4. Add tests for new functionality
5. Submit a pull request

### Development Setup

```bash
# Clone repository
git clone https://github.com/jagratdevx/downloads-organizer.git
cd downloads-organizer

# Install development dependencies
# (Add any dev dependencies here)

# Run tests
# (Add test commands here)
```

## License

This project is licensed under the MIT License - see the [LICENSE](LICENSE) file for details.

## Support

- **Documentation**: This README and inline code comments
- **Issues**: GitHub Issues tab
- **Discussions**: GitHub Discussions

## Version History

- **V1.0** (Current): Stable release with comprehensive testing
- **Previous**: Prerelease versions (development and testing)

---

**Platform**: macOS only  
**Version**: V1.0  
**Status**: Production Ready  
**License**: MIT

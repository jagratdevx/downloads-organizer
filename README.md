# Downloads Organizer

AI-powered automatic file organization for macOS Downloads folder.

## Features

- **Intelligent Classification**: Uses OpenCode AI to classify files based on content
- **Multi-format Support**: PDF, DOCX, XLSX, PPTX, images, videos, audio, archives
- **OCR Integration**: Vision framework for image and video frame text extraction
- **Automatic Organization**: Categorizes files into predefined folder structures
- **Safety First**: Dry-run mode, collision handling, and comprehensive logging
- **Manual Trigger**: Immediate processing with `sort-downloads` command
- **Background Automation**: Launch agent runs every 15 minutes (optional)

## Installation

1. **Grant Full Disk Access**:
   - Open System Settings → Privacy & Security → Full Disk Access
   - Add Terminal.app or your terminal application
   - This allows the organizer to access Downloads folder

2. **Setup Manual Trigger**:
   ```bash
   # Add to your shell profile
   export PATH="$HOME/.local/bin:$PATH"
   
   # Now you can use:
   sort-downloads --dry-run    # Preview changes
   sort-downloads              # Process files
   ```

3. **Optional: Background Automation**:
   - Copy `com.jagratagrawal.downloads-organizer.plist` to `~/Library/LaunchAgents/`
   - Run: `launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.jagratagrawal.downloads-organizer.plist`

## Configuration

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

## Usage

### Manual Trigger
```bash
# Process all eligible files immediately
sort-downloads

# Preview changes without moving files
sort-downloads --dry-run

# Force process all eligible files (ignores age limits)
sort-downloads --force
```

### Direct Engine Usage
```bash
# Run the organizer directly
python3 ~/.downloads-organizer/organize.py --dry-run
python3 ~/.downloads-organizer/organize.py --force
```

### Background Automation (Optional)
```bash
# Load the launch agent
launchctl bootstrap gui/$(id -u) ~/Library/LaunchAgents/com.jagratagrawal.downloads-organizer.plist

# Check status
launchctl list | grep downloads-organizer

# Unload if needed
launchctl bootout gui/$(id -u)/com.jagratagrawal.downloads-organizer
```

## File Organization

Files are categorized into:
- `Academics/` (AI Class XI, JEE & Exam Prep, School Forms)
- `Council & Events/` (Workshops, Reports, Logistics)
- `Designs & Media/` (Logos, Mockups, Videos)
- `Music/`
- `Needs Review/` (Unclear or low-confidence items)
- `Installers/` (DMG, PKG, etc.)

## Troubleshooting

### "Operation not permitted" errors
- Grant Full Disk Access to your terminal application

### Files not being processed
- Check `~/.downloads-organizer/errors.log`
- Test manually: `sort-downloads --dry-run`

### OpenCode quota exceeded
- System automatically falls back to local classification
- Consider OpenCode Go subscription for higher limits

## Architecture

- **Engine**: `~/.downloads-organizer/organize.py`
- **Manual Trigger**: `~/.local/bin/sort-downloads`
- **Logs**: `~/.downloads-organizer/decisions.csv` and `errors.log`
- **Config**: `~/.downloads-organizer/config.json`

## License

MIT License - see LICENSE file for details.

## Version

V1.0 - Stable release with comprehensive testing and safety features.

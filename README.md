# Downloads Organizer V1.0

AI-powered automatic file organization for macOS Downloads folder.

## Features

- **Intelligent Classification**: Uses OpenCode AI to classify files based on content
- **Multi-format Support**: PDF, DOCX, XLSX, PPTX, images, videos, audio, archives
- **OCR Integration**: Vision framework for image and video frame text extraction
- **Automatic Organization**: Categorizes files into predefined folder structures
- **Safety First**: Dry-run mode, collision handling, and comprehensive logging
- **Manual Trigger**: Immediate processing with `sort-downloads` command
- **Background Automation**: Launch agent runs every 15 minutes

## Installation

1. **Grant Full Disk Access**:
   - Open System Settings → Privacy & Security → Full Disk Access
   - Add `~/Applications/DownloadsOrganizer.app`
   - This allows background automation to access Downloads

2. **Setup Manual Trigger**:
   ```bash
   # Add to your shell profile
   export PATH="$HOME/.local/bin:$PATH"
   
   # Now you can use:
   sort-downloads --dry-run    # Preview changes
   sort-downloads              # Process files
   ```

3. **Finder Integration**:
   - Right-click any file → Quick Actions → Sort Downloads
   - Or enable in System Settings → Extensions → Finder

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

### Automatic Background Processing
- Runs every 15 minutes via launch agent
- Processes eligible files automatically
- Sends macOS notifications for moves

### Manual Trigger
```bash
# Immediate processing (ignores file age)
sort-downloads

# Preview changes without moving
sort-downloads --dry-run

# Force process all eligible files
sort-downloads --force
```

### Finder Quick Action
- Right-click → Quick Actions → Sort Downloads
- Processes all eligible files in Downloads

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
- Grant Full Disk Access to the app (see Installation)

### Files not being processed
- Check `~/.downloads-organizer/errors.log`
- Verify launch agent: `launchctl list | grep downloads-organizer`
- Test manually: `sort-downloads --dry-run`

### OpenCode quota exceeded
- System automatically falls back to local classification
- Upgrade to OpenCode Go for higher limits

## Architecture

- **Engine**: `~/.downloads-organizer/organize.py`
- **Launch Agent**: `~/Library/LaunchAgents/com.jagratagrawal.downloads-organizer.plist`
- **Manual Trigger**: `~/.local/bin/sort-downloads`
- **Logs**: `~/.downloads-organizer/decisions.csv` and `errors.log`

## Version

V1.0 - Stable release with comprehensive testing and safety features.

---

**Project Handoff**: This is the production-ready V1.0 release. Previous versions were prerelease. All functionality tested and verified.

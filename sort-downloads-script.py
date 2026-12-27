#!/usr/bin/env python3
"""Manual trigger for the Downloads Organizer, ignoring file age."""
import subprocess
import sys
import os
from pathlib import Path

ORGANIZE_PY = Path.home() / ".downloads-organizer" / "organize.py"

def main():
    # Pass through all arguments except --force which is already handled here
    args = [sys.executable, str(ORGANIZE_PY), "--force"] + [arg for arg in sys.argv[1:] if arg != "--force"]
    try:
        subprocess.run(args)
    except KeyboardInterrupt:
        print("\nInterrupted.")

if __name__ == "__main__":
    main()

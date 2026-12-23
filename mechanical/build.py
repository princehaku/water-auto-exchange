"""Build the mechanical outputs from a checkout with the pinned dependencies."""

import argparse
import os
from pathlib import Path
import subprocess
import sys

HERE = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--paper", action="store_true", help="Also generate 1:1 paper templates")
    args = parser.parse_args()
    if not __debug__:
        parser.error("Run without -O so that dimensional checks are enabled")
    scripts = ["enclosure.py", "plates.py", "viewer.py"]
    if args.paper:
        if not os.getenv("FIT_FONT_DIR"):
            scripts.append("fonts.py")
        scripts.append("fit_template.py")
    for script in scripts:
        subprocess.run([sys.executable, str(HERE / script)], check=True)
    print("Output:", HERE.parent / "build/water-case-v3.3")


if __name__ == "__main__":
    main()

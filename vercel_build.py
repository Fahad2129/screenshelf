"""Publish frontend assets and initialize the hosted production catalog."""

import os
from pathlib import Path
import shutil
import subprocess
import sys


def main():
    root = Path(__file__).resolve().parent
    shutil.copytree(root / "static", root / "public" / "static", dirs_exist_ok=True)

    if os.getenv("VERCEL_ENV") == "production":
        if not os.getenv("DATABASE_URL"):
            raise SystemExit("Set DATABASE_URL in Vercel's Production environment.")
        subprocess.run(
            [sys.executable, "-m", "pip", "install", "-r", "requirements.txt"],
            cwd=root,
            check=True,
        )
        subprocess.run([sys.executable, "manage.py", "upgrade"], cwd=root, check=True)


if __name__ == "__main__":
    main()

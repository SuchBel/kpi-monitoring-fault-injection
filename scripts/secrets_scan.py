"""Search the files git would publish, and the git history, for secrets and personal paths."""
from __future__ import annotations

import re
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
PATTERNS = {
    "GitHub token": r"gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}",
    "AWS access key": r"AKIA[0-9A-Z]{16}",
    "private key": r"-----BEGIN [A-Z ]*PRIVATE KEY-----",
    "Slack token": r"xox[abprs]-[A-Za-z0-9-]{10,}",
    "Kaggle key": r"\"key\"\s*:\s*\"[0-9a-f]{32}\"",
    "assigned secret": r"(?i)\b(password|passwd|secret|api[_-]?key|token)\b\s*[:=]\s*['\"][^'\"\s]{8,}['\"]",
    "Windows user path": r"[A-Za-z]:[\\/]+Users[\\/]+[^\\/\s\"'<>]+",
    "Unix user path": r"(?<![\w.])/(home|Users|sessions)/[A-Za-z0-9._-]+/",
    "local project path": r"[A-Za-z]:[\\/]+DataScience",
}


def git(*args: str) -> str:
    return subprocess.run(["git", "-C", str(ROOT), *args], capture_output=True, text=True,
                          encoding="utf-8", errors="replace", check=False).stdout


def scan_text(text: str, where: str) -> list[str]:
    hits = []
    for number, line in enumerate(text.splitlines(), 1):
        for name, pattern in PATTERNS.items():
            found = re.search(pattern, line)
            if found:
                hits.append(f"{where}:{number}: {name}: {found.group(0)[:60]}")
    return hits


def main() -> int:
    if Path(git("rev-parse", "--show-toplevel").strip() or ".").resolve() != ROOT:
        print("This folder is not its own git repository; nothing scanned.")
        return 1
    files = git("ls-files", "--cached", "--others", "--exclude-standard").splitlines()
    hits = []
    for name in files:
        path = ROOT / name
        if Path(name).name == ".env":
            hits.append(f"{name}: a .env file would be published")
        if name.startswith("data/raw/"):
            hits.append(f"{name}: raw competition data would be published")
        if path.is_file() and path.suffix not in (".png",):
            hits += scan_text(path.read_text(encoding="utf-8", errors="replace"), name)
    history = git("log", "--all", "-p", "--no-color")
    hits += scan_text(history, "git history")
    commits = git("log", "--all", "--format=%an <%ae>").splitlines()
    print(f"Scanned {len(files)} files and {len(commits)} commits.")
    print("Commit authors (these become public on push): " + (", ".join(sorted(set(commits)))
                                                             or "none yet"))
    print(f"{len(hits)} finding(s).")
    for hit in hits[:100]:
        print("  " + hit)
    return 1 if hits else 0


if __name__ == "__main__":
    sys.exit(main())

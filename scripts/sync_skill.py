#!/usr/bin/env python3
"""Copy the canonical skill (.agents/skills/paper-review) to .claude/skills/paper-review.

Claude Code reads .claude/skills/; Codex, Gemini CLI, Cursor and Copilot read
.agents/skills/. A real copy is used instead of a symlink because git symlinks
often break on Windows. Run this after editing the skill; `--check` exits 1 if
the copies differ (useful in CI).
"""
import filecmp
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
SRC = ROOT / ".agents" / "skills" / "paper-review"
DST = ROOT / ".claude" / "skills" / "paper-review"
IGNORE = shutil.ignore_patterns("__pycache__", "*.pyc")


def differs(a, b):
    cmp = filecmp.dircmp(a, b, ignore=["__pycache__"])
    if cmp.left_only or cmp.right_only or cmp.diff_files or cmp.funny_files:
        return True
    return any(differs(Path(a) / d, Path(b) / d) for d in cmp.common_dirs)


def main():
    if not SRC.exists():
        sys.exit(f"missing {SRC}")
    if "--check" in sys.argv:
        bad = not DST.exists() or differs(SRC, DST)
        print("out of sync" if bad else "in sync")
        sys.exit(1 if bad else 0)
    if DST.exists():
        shutil.rmtree(DST)
    shutil.copytree(SRC, DST, ignore=IGNORE)
    print(f"copied {SRC.relative_to(ROOT)} -> {DST.relative_to(ROOT)}")


if __name__ == "__main__":
    main()

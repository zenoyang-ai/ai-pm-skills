#!/usr/bin/env python3
"""Print a deterministic SHA-256 for one safe project-relative regular file."""

from __future__ import annotations

import argparse
import hashlib
import os
import stat
import sys
from pathlib import Path

from fs_safety import SafePathError, safe_child, validate_project_root


def _hash_regular_file(path: Path) -> str:
    flags = os.O_RDONLY | getattr(os, "O_NOFOLLOW", 0)
    descriptor = None
    try:
        descriptor = os.open(path, flags)
        metadata = os.fstat(descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise SafePathError(f"file is not a regular file: {path}")
        if metadata.st_nlink > 1:
            raise SafePathError(f"file is hard-linked: {path}")
        digest = hashlib.sha256()
        while True:
            chunk = os.read(descriptor, 1024 * 1024)
            if not chunk:
                break
            digest.update(chunk)
        return "sha256:" + digest.hexdigest()
    except OSError as exc:
        raise SafePathError(f"cannot read file: {path}: {exc}") from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir", help="authorized project directory")
    parser.add_argument("project_relative_file", help="file path relative to project_dir")
    args = parser.parse_args(argv)
    try:
        root = validate_project_root(args.project_dir)
        path = safe_child(
            root,
            args.project_relative_file,
            "project_relative_file",
            require_regular=True,
        )
        print(_hash_regular_file(path))
        return 0
    except (SafePathError, ValueError) as exc:
        print(str(exc), file=sys.stderr)
        return 2


if __name__ == "__main__":
    raise SystemExit(main())

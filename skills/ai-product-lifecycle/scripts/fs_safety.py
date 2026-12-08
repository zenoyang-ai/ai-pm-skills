"""Small shared filesystem guards for the lifecycle command-line scripts.

The lifecycle state is evidence, so direct-path reads and writes must not
silently follow a symlink or accept a hard-linked file.  The helpers are
offline and deliberately conservative; callers translate ``SafePathError``
into their own JSON/CLI error type.
"""

from __future__ import annotations

import json
import os
import stat
from pathlib import Path
from typing import Any, Callable, Optional


class SafePathError(ValueError):
    """A path cannot be safely read or written inside a project."""


def _reject_duplicate_pairs(pairs: list) -> dict:
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError(f"duplicate JSON key: {key}")
        result[key] = value
    return result


def _reject_nonfinite_constant(value: str) -> None:
    """Reject NaN/Infinity JSON extensions so state hashes stay standards-based."""
    raise ValueError(f"non-finite JSON number is not allowed: {value}")


def validate_project_root(project_dir: str, *, allow_missing: bool = False) -> Path:
    raw = Path(project_dir).expanduser()
    try:
        root_stat = os.lstat(raw)
    except FileNotFoundError:
        if not allow_missing:
            raise SafePathError(f"project directory does not exist: {raw}")
        resolved = raw.resolve(strict=False)
        if resolved.parent == resolved:
            raise SafePathError("project directory must not be the filesystem root")
        return resolved
    except OSError as exc:
        raise SafePathError(f"cannot inspect project directory: {raw}: {exc}") from exc

    if stat.S_ISLNK(root_stat.st_mode):
        raise SafePathError(f"project directory must not be a symbolic link: {raw}")
    if not stat.S_ISDIR(root_stat.st_mode):
        raise SafePathError(f"project path is not a directory: {raw}")
    resolved = raw.resolve(strict=True)
    if resolved.parent == resolved:
        raise SafePathError("project directory must not be the filesystem root")
    if not resolved.is_dir():
        raise SafePathError(f"project path is not a directory: {resolved}")
    return resolved


def safe_child(
    root: Path,
    relative_path: str | Path,
    label: str,
    *,
    allow_missing: bool = False,
    require_regular: bool = False,
) -> Path:
    """Resolve a project-relative path while rejecting symlink components."""
    try:
        relative = Path(relative_path)
    except (TypeError, ValueError) as exc:
        raise SafePathError(f"{label} has an invalid path: {relative_path!r}") from exc
    if relative.is_absolute() or ".." in relative.parts:
        raise SafePathError(f"{label} must stay inside project root: {relative}")
    parts = [part for part in relative.parts if part not in ("", ".")]
    current = Path(root)
    for index, part in enumerate(parts):
        current = current / part
        is_final = index == len(parts) - 1
        try:
            metadata = os.lstat(current)
        except FileNotFoundError:
            if is_final and allow_missing:
                return current
            raise SafePathError(f"missing {label}: {current}")
        except OSError as exc:
            raise SafePathError(f"cannot inspect {label}: {current}: {exc}") from exc

        if stat.S_ISLNK(metadata.st_mode):
            raise SafePathError(f"refusing to follow symbolic link in {label}: {current}")
        if not is_final:
            if not stat.S_ISDIR(metadata.st_mode):
                raise SafePathError(f"parent of {label} is not a directory: {current}")
            continue
        if require_regular and not stat.S_ISREG(metadata.st_mode):
            raise SafePathError(f"{label} must be a regular file: {current}")
        if require_regular and metadata.st_nlink > 1:
            raise SafePathError(f"refusing to use hard-linked {label}: {current}")
    return current


def ensure_directory(root: Path, relative_path: str | Path, label: str) -> Path:
    """Create a project-relative directory one component at a time."""
    try:
        relative = Path(relative_path)
    except (TypeError, ValueError) as exc:
        raise SafePathError(f"{label} has an invalid path: {relative_path!r}") from exc
    if relative.is_absolute() or ".." in relative.parts:
        raise SafePathError(f"{label} must stay inside project root: {relative}")
    current = Path(root)
    for part in (item for item in relative.parts if item not in ("", ".")):
        current = current / part
        try:
            metadata = os.lstat(current)
        except FileNotFoundError:
            try:
                os.mkdir(current)
            except FileExistsError:
                metadata = os.lstat(current)
            else:
                continue
        except OSError as exc:
            raise SafePathError(f"cannot inspect {label}: {current}: {exc}") from exc
        if stat.S_ISLNK(metadata.st_mode):
            raise SafePathError(f"refusing to follow symbolic link in {label}: {current}")
        if not stat.S_ISDIR(metadata.st_mode):
            raise SafePathError(f"{label} is not a directory: {current}")
    return current


def _open_regular(path: Path, label: str, flags: int, mode: int = 0o600) -> int:
    file_descriptor = None
    try:
        nofollow = getattr(os, "O_NOFOLLOW", 0)
        if not nofollow and path.is_symlink():
            raise SafePathError(f"refusing to follow symbolic link for {label}: {path}")
        flags |= nofollow
        file_descriptor = os.open(path, flags, mode)
        metadata = os.fstat(file_descriptor)
        if not stat.S_ISREG(metadata.st_mode):
            raise SafePathError(f"{label} must be a regular file: {path}")
        if metadata.st_nlink > 1:
            raise SafePathError(f"refusing to use hard-linked {label}: {path}")
        return file_descriptor
    except SafePathError:
        if file_descriptor is not None:
            os.close(file_descriptor)
        raise
    except OSError as exc:
        if file_descriptor is not None:
            os.close(file_descriptor)
        raise SafePathError(f"cannot open {label}: {path}: {exc}") from exc


def read_text(path: Path, label: str) -> str:
    descriptor = _open_regular(path, label, os.O_RDONLY)
    try:
        with os.fdopen(descriptor, "r", encoding="utf-8") as handle:
            descriptor = None
            return handle.read()
    except (OSError, UnicodeError) as exc:
        raise SafePathError(f"cannot read {label}: {path}: {exc}") from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)


def read_json(
    path: Path,
    label: str,
    *,
    object_pairs_hook: Optional[Callable[[list], dict]] = None,
) -> Any:
    text = read_text(path, label)
    try:
        kwargs = {
            "object_pairs_hook": object_pairs_hook or _reject_duplicate_pairs,
            "parse_constant": _reject_nonfinite_constant,
        }
        return json.loads(text, **kwargs)
    except (UnicodeError, json.JSONDecodeError, ValueError) as exc:
        raise SafePathError(f"{label} is not valid JSON: {path}") from exc


def write_text(path: Path, content: str, label: str) -> None:
    descriptor = _open_regular(path, label, os.O_WRONLY | os.O_CREAT | os.O_TRUNC)
    try:
        with os.fdopen(descriptor, "w", encoding="utf-8") as handle:
            descriptor = None
            handle.write(content)
    except (OSError, UnicodeError) as exc:
        raise SafePathError(f"cannot write {label}: {path}: {exc}") from exc
    finally:
        if descriptor is not None:
            os.close(descriptor)

#!/usr/bin/env python3
"""Register and normalize project materials without inventing source content.

Local text-like files are copied into ``sources/normalized`` with a provenance
header. Office formats are extracted from their XML package when possible;
PDFs use ``pdftotext`` when available. External URLs, Feishu/Codex links and
images are registered as unverified/visual-pending sources and are never
fetched or OCR'd by this offline script.
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import html.parser
import io
import json
import mimetypes
import re
import shutil
import stat
import subprocess
import sys
import zipfile
from datetime import datetime, timezone
from pathlib import Path
from urllib.parse import urlparse
import xml.etree.ElementTree as ET

from fs_safety import (
    SafePathError,
    ensure_directory as safe_ensure_directory,
    read_json as safe_read_json,
    safe_child,
    validate_project_root as safe_validate_project_root,
    write_text as safe_write_text,
)


MANIFEST_SCHEMA = "ai-product-lifecycle-source-manifest.v1"
TEXT_SUFFIXES = {".md", ".markdown", ".txt", ".json", ".yaml", ".yml", ".csv", ".html", ".htm"}
OFFICE_SUFFIXES = {".docx", ".pptx", ".xlsx"}
IMAGE_SUFFIXES = {".png", ".jpg", ".jpeg", ".gif", ".webp", ".bmp", ".tif", ".tiff", ".svg"}
PDF_SUFFIXES = {".pdf"}
URI_SCHEMES = {"http", "https", "feishu", "codex", "lark"}


class NormalizationError(ValueError):
    """A source cannot be safely registered or normalized."""


def _utc_now() -> str:
    return datetime.now(timezone.utc).replace(microsecond=0).isoformat().replace("+00:00", "Z")


def _sha256_bytes(data: bytes) -> str:
    return "sha256:" + hashlib.sha256(data).hexdigest()


def _sha256_file(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1024 * 1024), b""):
            digest.update(chunk)
    return "sha256:" + digest.hexdigest()


def _is_uri(value: str) -> bool:
    parsed = urlparse(value)
    return bool(parsed.scheme and parsed.scheme.lower() in URI_SCHEMES)


def _safe_local_source(value: str, project_root: Path | None = None) -> Path:
    path = Path(value).expanduser()
    if not path.exists() and project_root is not None and not path.is_absolute():
        path = project_root / path
    try:
        metadata = path.lstat()
    except OSError as exc:
        raise NormalizationError(f"source does not exist: {value}") from exc
    if stat.S_ISLNK(metadata.st_mode):
        raise NormalizationError(f"source symbolic link is refused: {value}")
    if not stat.S_ISREG(metadata.st_mode):
        raise NormalizationError(f"source must be a regular file: {value}")
    if metadata.st_nlink > 1:
        raise NormalizationError(f"source hard link is refused: {value}")
    return path.resolve(strict=True)


class _HTMLText(html.parser.HTMLParser):
    def __init__(self):
        super().__init__()
        self.parts: list[str] = []
        self.skip_depth = 0

    def handle_starttag(self, tag, attrs):
        if tag.lower() in {"script", "style", "noscript"}:
            self.skip_depth += 1
        elif self.skip_depth == 0 and tag.lower() in {"p", "div", "br", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_endtag(self, tag):
        if tag.lower() in {"script", "style", "noscript"} and self.skip_depth:
            self.skip_depth -= 1
        elif self.skip_depth == 0 and tag.lower() in {"p", "div", "li", "tr", "h1", "h2", "h3", "h4"}:
            self.parts.append("\n")

    def handle_data(self, data):
        if self.skip_depth == 0:
            self.parts.append(data)

    def text(self) -> str:
        return re.sub(r"\n{3,}", "\n\n", "".join(self.parts)).strip()


def _xml_text(data: bytes) -> str:
    try:
        root = ET.fromstring(data)
    except ET.ParseError as exc:
        raise NormalizationError(f"office XML is invalid: {exc}") from exc
    return " ".join(text.strip() for text in root.itertext() if text and text.strip())


def _extract_docx(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as package:
        try:
            data = package.read("word/document.xml")
        except KeyError as exc:
            raise NormalizationError("DOCX has no word/document.xml") from exc
    text = _xml_text(data)
    return text, "docx_xml"


def _extract_pptx(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as package:
        names = sorted(name for name in package.namelist() if name.startswith("ppt/slides/slide") and name.endswith(".xml"))
        if not names:
            raise NormalizationError("PPTX has no slide XML")
        pages = []
        for name in names:
            pages.append(f"[slide {len(pages) + 1}]\n{_xml_text(package.read(name))}")
    return "\n\n".join(pages), "pptx_xml"


def _extract_xlsx(path: Path) -> tuple[str, str]:
    with zipfile.ZipFile(path) as package:
        shared = []
        if "xl/sharedStrings.xml" in package.namelist():
            shared = [text.strip() for text in _xml_text(package.read("xl/sharedStrings.xml")).split(" ") if text.strip()]
        names = sorted(name for name in package.namelist() if name.startswith("xl/worksheets/sheet") and name.endswith(".xml"))
        if not names:
            raise NormalizationError("XLSX has no worksheet XML")
        sheets = []
        for name in names:
            text = _xml_text(package.read(name))
            sheets.append(f"[{name.rsplit('/', 1)[-1]}]\n{text}")
    return "\n\n".join(sheets), "xlsx_xml"


def _extract_pdf(path: Path) -> tuple[str, str]:
    executable = shutil.which("pdftotext")
    if executable:
        result = subprocess.run(
            [executable, "-layout", str(path), "-"],
            capture_output=True,
            text=True,
            check=False,
        )
        if result.returncode == 0 and result.stdout.strip():
            return result.stdout.strip(), "pdftotext"
    try:
        from pypdf import PdfReader  # type: ignore
    except ImportError as exc:
        raise NormalizationError("PDF extraction unavailable: install pypdf or provide pdftotext") from exc
    reader = PdfReader(str(path))
    pages = [f"[page {index + 1}]\n{page.extract_text() or ''}" for index, page in enumerate(reader.pages)]
    text = "\n\n".join(pages).strip()
    if not text:
        raise NormalizationError("PDF contains no extractable text")
    return text, "pypdf"


def _extract_text(path: Path) -> tuple[str, str]:
    suffix = path.suffix.lower()
    if suffix in {".md", ".markdown", ".txt", ".yaml", ".yml"}:
        return path.read_text(encoding="utf-8"), "plain_text"
    if suffix == ".json":
        payload = json.loads(path.read_text(encoding="utf-8"))
        return json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True), "json_structured"
    if suffix == ".csv":
        rows = list(csv.reader(io.StringIO(path.read_text(encoding="utf-8"))))
        return "\n".join(" | ".join(row) for row in rows), "csv_rows"
    if suffix in {".html", ".htm"}:
        parser = _HTMLText()
        parser.feed(path.read_text(encoding="utf-8", errors="replace"))
        return parser.text(), "html_text"
    if suffix == ".docx":
        return _extract_docx(path)
    if suffix == ".pptx":
        return _extract_pptx(path)
    if suffix == ".xlsx":
        return _extract_xlsx(path)
    if suffix in PDF_SUFFIXES:
        return _extract_pdf(path)
    raise NormalizationError(f"no text extractor for {suffix or 'file'}")


def _media_type(path: Path) -> str:
    return mimetypes.guess_type(path.name)[0] or "application/octet-stream"


def _source_id(locator: str, digest: str, index: int) -> str:
    stem = re.sub(r"[^A-Za-z0-9_-]+", "-", Path(urlparse(locator).path or locator).stem).strip("-") or "source"
    return f"{index:03d}-{stem[:36]}-{digest.split(':', 1)[1][:12]}"


def _manifest_path(root: Path) -> Path:
    return safe_child(root, Path("state") / "source-manifest.json", "source manifest", allow_missing=True)


def _load_existing(root: Path) -> dict:
    path = _manifest_path(root)
    if not path.exists():
        return {"schema_version": MANIFEST_SCHEMA, "sources": []}
    try:
        payload = safe_read_json(path, "source manifest")
    except SafePathError as exc:
        raise NormalizationError(str(exc)) from exc
    if not isinstance(payload, dict) or payload.get("schema_version") != MANIFEST_SCHEMA or not isinstance(payload.get("sources"), list):
        raise NormalizationError("source manifest has an unsupported schema")
    return payload


def normalize_materials(project_dir: str, sources: list[str], force: bool = False) -> dict:
    try:
        root = safe_validate_project_root(project_dir, allow_missing=False)
    except SafePathError as exc:
        raise NormalizationError(str(exc)) from exc
    if not sources:
        raise NormalizationError("at least one source is required")
    try:
        safe_ensure_directory(root, "state", "state directory")
        safe_ensure_directory(root, "sources/normalized", "normalized source directory")
    except SafePathError as exc:
        raise NormalizationError(str(exc)) from exc

    existing = _load_existing(root)
    records = [item for item in existing.get("sources", []) if isinstance(item, dict)]
    by_locator = {item.get("original_locator"): item for item in records if isinstance(item.get("original_locator"), str)}
    created = []
    errors = []
    for index, locator in enumerate(sources, start=1):
        locator = str(locator).strip()
        if not locator:
            continue
        now = _utc_now()
        if _is_uri(locator):
            suffix = Path(urlparse(locator).path).suffix.lower()
            status = "visual_pending" if suffix in IMAGE_SUFFIXES else "external_unverified"
            record = {
                "source_id": _source_id(locator, _sha256_bytes(locator.encode("utf-8")), index),
                "origin_type": "external_uri",
                "original_locator": locator,
                "normalized_path": None,
                "source_ref": locator,
                "sha256": None,
                "media_type": "text/html" if suffix in {".html", ".htm"} else "application/octet-stream",
                "extraction_status": status,
                "extractor": None,
                "locations": [],
                "updated_at": now,
                "error": "not fetched by offline normalizer",
            }
            # Keep the caller-supplied URI as the stable deduplication key.
            # There is no local ``path`` in this branch, and external sources
            # must remain registered without being fetched or normalized.
            by_locator[locator] = record
            continue
        try:
            path = _safe_local_source(locator, root)
            digest = _sha256_file(path)
            source_id = _source_id(locator, digest, index)
            suffix = path.suffix.lower()
            record = {
                "source_id": source_id,
                "origin_type": "local_file",
                "original_locator": str(path),
                "normalized_path": None,
                "source_ref": f"source-manifest:{source_id}",
                "sha256": digest,
                "media_type": _media_type(path),
                "extraction_status": "pending",
                "extractor": None,
                "locations": [],
                "updated_at": now,
            }
            if suffix in IMAGE_SUFFIXES:
                record.update({"extraction_status": "visual_pending", "error": "image requires visual/OCR review; no text was invented"})
            else:
                try:
                    text, extractor = _extract_text(path)
                    normalized_rel = Path("sources") / "normalized" / f"{source_id}.md"
                    target = safe_child(root, normalized_rel, "normalized source", allow_missing=True)
                    if target.exists() and not force:
                        raise NormalizationError(f"normalized source exists; use --force: {normalized_rel}")
                    header = (
                        "---\n"
                        f"source_id: {source_id}\n"
                        f"original_locator: {path}\n"
                        f"sha256: {digest}\n"
                        f"extractor: {extractor}\n"
                        "evidence_tag: reconstruction\n"
                        "---\n\n"
                    )
                    safe_write_text(target, header + text.strip() + "\n", "normalized source")
                    record.update({
                        "normalized_path": normalized_rel.as_posix(),
                        "source_ref": normalized_rel.as_posix(),
                        "extraction_status": "extracted",
                        "extractor": extractor,
                        "locations": [{"type": "document", "locator": normalized_rel.as_posix()}],
                    })
                    created.append(normalized_rel.as_posix())
                except (OSError, UnicodeError, json.JSONDecodeError, zipfile.BadZipFile, NormalizationError) as exc:
                    record.update({"extraction_status": "failed", "error": str(exc)})
            by_locator[locator] = record
        except (OSError, NormalizationError) as exc:
            errors.append({"original_locator": locator, "error": str(exc)})

    ordered = sorted(by_locator.values(), key=lambda item: (str(item.get("source_id", "")), str(item.get("original_locator", ""))))
    manifest = {
        "schema_version": MANIFEST_SCHEMA,
        "updated_at": _utc_now(),
        "project_id": None,
        "sources": ordered,
        "summary": {
            "source_count": len(ordered),
            "extracted_count": sum(item.get("extraction_status") == "extracted" for item in ordered),
            "external_unverified_count": sum(item.get("extraction_status") == "external_unverified" for item in ordered),
            "visual_pending_count": sum(item.get("extraction_status") == "visual_pending" for item in ordered),
            "failed_count": sum(item.get("extraction_status") == "failed" for item in ordered),
        },
    }
    try:
        state_path = safe_child(root, Path("state") / "project.json", "project state", require_regular=False, allow_missing=True)
        if state_path.exists():
            state = safe_read_json(state_path, "project state")
            if isinstance(state, dict):
                manifest["project_id"] = state.get("project_id")
        safe_write_text(_manifest_path(root), json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", "source manifest")
    except SafePathError as exc:
        raise NormalizationError(str(exc)) from exc
    return {"project_dir": str(root), "manifest": "state/source-manifest.json", "source_count": len(ordered), "created": sorted(created), "errors": errors, "summary": manifest["summary"]}


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("project_dir")
    parser.add_argument("sources", nargs="*")
    parser.add_argument("--source", action="append", dest="source_options", default=[])
    parser.add_argument("--force", action="store_true")
    parser.add_argument("--json", action="store_true", dest="as_json")
    args = parser.parse_args(argv)
    sources = [*args.sources, *args.source_options]
    try:
        payload = normalize_materials(args.project_dir, sources, args.force)
    except (OSError, NormalizationError) as exc:
        payload = {"error": str(exc)}
        if not args.as_json:
            print(f"error: {exc}", file=sys.stderr)
        else:
            print(json.dumps(payload, ensure_ascii=False))
        return 2
    if payload.get("errors"):
        print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
        return 2
    print(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

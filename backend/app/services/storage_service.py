import os
import uuid
from pathlib import Path

import aiofiles
from fastapi import UploadFile


BASE_STORAGE_DIR = Path(__file__).resolve().parents[2] / "storage"
UPLOADS_DIR = BASE_STORAGE_DIR / "uploads"


async def save_upload_file(upload: UploadFile, subdirectory: str) -> dict[str, str]:
    target_dir = UPLOADS_DIR / subdirectory
    target_dir.mkdir(parents=True, exist_ok=True)

    suffix = Path(upload.filename or "").suffix
    stored_name = f"{uuid.uuid4().hex}{suffix}"
    target_path = target_dir / stored_name

    async with aiofiles.open(target_path, "wb") as output_file:
        while chunk := await upload.read(1024 * 1024):
            await output_file.write(chunk)

    await upload.close()

    return {
        "file_path": os.fspath(target_path),
        "original_filename": upload.filename or stored_name,
        "stored_filename": stored_name,
    }


def _normalize_relative_path(path: str | None, fallback_name: str) -> str:
    raw = (path or "").replace("\\", "/").strip().lstrip("/")
    if not raw:
        return fallback_name
    parts = [part for part in raw.split("/") if part not in {"", ".", ".."}]
    return "/".join(parts) or fallback_name


async def save_upload_files(
    uploads: list[UploadFile],
    subdirectory: str,
    relative_paths: list[str] | None = None,
) -> list[dict[str, str]]:
    saved_files: list[dict[str, str]] = []
    relative_paths = relative_paths or []
    for index, upload in enumerate(uploads):
        saved = await save_upload_file(upload, subdirectory)
        basename = Path(saved["original_filename"]).name
        relative_path = _normalize_relative_path(
            relative_paths[index] if index < len(relative_paths) else upload.filename,
            basename,
        )
        saved["original_filename"] = basename
        saved["relative_path"] = relative_path
        saved_files.append(saved)
    return saved_files

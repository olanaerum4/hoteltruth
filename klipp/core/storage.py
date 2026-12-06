"""Lagringsbackend. Hver jobb har sin egen mappe: `jobs/<job_id>/`."""

from __future__ import annotations

import contextlib
import os
import shutil
import uuid
from collections.abc import Iterator
from pathlib import Path
from typing import Protocol

from core.config import Settings
from core.errors import StorageError


class Storage(Protocol):
    def path(self, key: str) -> Path: ...
    def job_dir(self, job_id: str) -> Path: ...
    def exists(self, key: str) -> bool: ...
    def delete_job(self, job_id: str) -> None: ...
    def key_for(self, path: Path) -> str: ...


class LocalStorage:
    """Lagrer filer under en rotmappe. Nøkler er relative stier med `/`."""

    def __init__(self, root: Path) -> None:
        self.root = Path(root).resolve()
        self.root.mkdir(parents=True, exist_ok=True)

    def path(self, key: str) -> Path:
        if not key or key.startswith("/") or "\\" in key or "\x00" in key:
            raise StorageError(f"ugyldig nøkkel: {key!r}")
        target = (self.root / key).resolve()
        if not target.is_relative_to(self.root):
            raise StorageError(f"nøkkel utenfor lagringsrot: {key!r}")
        return target

    def job_dir(self, job_id: str) -> Path:
        if not job_id.isalnum():
            raise StorageError(f"ugyldig job_id: {job_id!r}")
        d = self.path(f"jobs/{job_id}")
        d.mkdir(parents=True, exist_ok=True)
        return d

    def key_for(self, path: Path) -> str:
        rel = Path(path).resolve().relative_to(self.root)
        return rel.as_posix()

    def exists(self, key: str) -> bool:
        return self.path(key).is_file()

    def delete_job(self, job_id: str) -> None:
        d = self.path(f"jobs/{job_id}")
        shutil.rmtree(d, ignore_errors=True)


def get_storage(settings: Settings) -> LocalStorage:
    if settings.storage_backend == "local":
        return LocalStorage(settings.storage_root)
    raise StorageError(f"ukjent lagringsbackend: {settings.storage_backend}")  # pragma: no cover


@contextlib.contextmanager
def atomic_path(final: Path) -> Iterator[Path]:
    """Gir en midlertidig sti i samme mappe og flytter den atomisk på plass ved suksess."""
    final.parent.mkdir(parents=True, exist_ok=True)
    tmp = final.with_name(f".{final.stem}.{uuid.uuid4().hex[:8]}.tmp{final.suffix}")
    try:
        yield tmp
        os.replace(tmp, final)
    finally:
        with contextlib.suppress(FileNotFoundError):
            tmp.unlink()


def atomic_write_text(final: Path, text: str) -> None:
    with atomic_path(final) as tmp:
        tmp.write_text(text, encoding="utf-8")

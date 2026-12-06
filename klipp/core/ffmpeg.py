"""Trygg kjøring av ffmpeg/ffprobe. Argumenter sendes alltid som lister, aldri via shell."""

from __future__ import annotations

import logging
import shutil
import subprocess
from collections.abc import Sequence
from pathlib import Path

from core.errors import KlippError, RenderError

log = logging.getLogger("klipp.ffmpeg")


def binary(name: str) -> str:
    path = shutil.which(name)
    if path is None:
        raise KlippError(f"{name} finnes ikke på PATH")
    return path


def run(
    args: Sequence[str | Path],
    *,
    timeout: float | None = None,
    error_cls: type[KlippError] = RenderError,
) -> subprocess.CompletedProcess[str]:
    """Kjører en kommando (liste) og kaster `error_cls` med stderr-utdrag ved feil."""
    cmd = [str(a) for a in args]
    if not cmd or "/" in cmd[0] or cmd[0] not in {"ffmpeg", "ffprobe"}:
        raise ValueError("bare ffmpeg og ffprobe kan kjøres")
    cmd[0] = binary(cmd[0])
    log.debug("running", extra={"cmd": cmd})
    try:
        proc = subprocess.run(cmd, capture_output=True, text=True, timeout=timeout, check=False)
    except subprocess.TimeoutExpired as exc:
        raise error_cls(f"{cmd[0]} brukte for lang tid ({timeout}s)") from exc
    if proc.returncode != 0:
        tail = "\n".join(proc.stderr.strip().splitlines()[-15:])
        raise error_cls(f"{Path(cmd[0]).name} feilet (kode {proc.returncode}): {tail}")
    return proc


def escape_filter_value(value: str) -> str:
    """Escaper en verdi (f.eks. en filsti) for bruk som opsjon i et ffmpeg-filtergraf.

    ffmpeg tolker filterstrenger i to nivåer:
      1. Opsjonsverdien i filteret (`subtitles=filename=...`), der `\\`, `'` og `:` er spesielle.
      2. Selve filtergrafen, der `\\`, `'`, `[`, `]`, `,` og `;` er spesielle.
    Vi escaper nivå 1 først og deretter nivå 2, slik dokumentasjonen beskriver
    («Notes on filtergraph escaping»). Mellomrom trenger ingen escaping uten shell.
    """
    level1 = "".join("\\" + ch if ch in "\\':" else ch for ch in value)
    return "".join("\\" + ch if ch in "\\'[],;" else ch for ch in level1)


def subtitles_filter(path: Path, fonts_dir: Path | None = None) -> str:
    f = f"subtitles=filename={escape_filter_value(str(path))}"
    if fonts_dir is not None:
        f += f":fontsdir={escape_filter_value(str(fonts_dir))}"
    return f

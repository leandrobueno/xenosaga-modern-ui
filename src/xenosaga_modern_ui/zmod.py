"""Automated Project Zohar `zmod` CLI discovery and subprocess wrappers."""

from __future__ import annotations

import os
import shutil
import subprocess
import sys
from dataclasses import dataclass
from pathlib import Path

from .manifest import default_repo_root


@dataclass(frozen=True)
class ZmodResult:
    """Result of invoking `zmod`."""

    command: tuple[str, ...]
    returncode: int
    stdout: str
    stderr: str

    @property
    def ok(self) -> bool:
        return self.returncode == 0


def find_zmod(explicit: Path | None = None) -> Path | None:
    """Locate Project Zohar's `zmod` binary via flag, env var, PATH, or sibling checkout."""
    if explicit is not None:
        p = Path(explicit)
        if not p.exists():
            raise FileNotFoundError(f"zmod binary not found at: {p}")
        return p

    env_val = os.environ.get("ZMOD_PATH")
    if env_val:
        p = Path(env_val)
        if p.exists():
            return p

    on_path = shutil.which("zmod")
    if on_path:
        return Path(on_path)

    exe_name = "zmod.exe" if sys.platform == "win32" else "zmod"
    sibling_root = default_repo_root().parent / "project-zohar"
    for rel in (
        Path("build/dev/tools") / exe_name,
        Path("build/release/tools") / exe_name,
        Path("build/tools") / exe_name,
    ):
        candidate = sibling_root / rel
        if candidate.exists():
            return candidate

    return None


def find_data_dir(explicit: Path | None = None) -> Path | None:
    """Locate Project Zohar's user data directory (parent of `data/<game>/main.zpk`)."""
    if explicit is not None:
        p = Path(explicit)
        if not p.exists():
            raise FileNotFoundError(f"Project Zohar data-dir not found: {p}")
        return p

    env_val = os.environ.get("ZOHAR_DATA_DIR")
    if env_val:
        p = Path(env_val)
        if p.exists():
            return p

    candidates: list[Path] = []
    if sys.platform == "win32":
        appdata = os.environ.get("APPDATA")
        if appdata:
            candidates.append(Path(appdata) / "zohar")
    elif sys.platform == "darwin":
        candidates.append(Path.home() / "Library" / "Application Support" / "zohar")
    else:
        xdg = os.environ.get("XDG_DATA_HOME")
        if xdg:
            candidates.append(Path(xdg) / "zohar")
        candidates.append(Path.home() / ".local" / "share" / "zohar")

    for c in candidates:
        if (c / "data").exists():
            return c
    return None


def _require_zmod(zmod_path: Path | None) -> Path:
    resolved = find_zmod(zmod_path)
    if resolved is None:
        raise FileNotFoundError(
            "Could not locate Project Zohar's `zmod` CLI. Pass `--zmod <path>`, set `ZMOD_PATH`, "
            "or put `zmod` on PATH."
        )
    return resolved


def _run(cmd: list[str]) -> ZmodResult:
    proc = subprocess.run(cmd, capture_output=True, text=True, check=False)
    return ZmodResult(
        command=tuple(cmd),
        returncode=proc.returncode,
        stdout=proc.stdout,
        stderr=proc.stderr,
    )


def zmod_check(
    target: Path,
    *,
    game: str = "x1",
    zmod_path: Path | None = None,
    data_dir: Path | None = None,
) -> ZmodResult:
    """Run `zmod check --game <game> [--data-dir <dir>] <mod-folder-or-zpk>`."""
    exe = _require_zmod(zmod_path)
    resolved_data = find_data_dir(data_dir)
    cmd = [str(exe), "check", "--game", game]
    if resolved_data is not None:
        cmd.extend(["--data-dir", str(resolved_data)])
    cmd.append(str(target))
    return _run(cmd)


def zmod_pack(
    mod_dir: Path,
    out_zpk: Path | None = None,
    *,
    game: str = "x1",
    zmod_path: Path | None = None,
    data_dir: Path | None = None,
) -> ZmodResult:
    """Run `zmod pack --game <game> <mod-folder> [out.zpk]`."""
    exe = _require_zmod(zmod_path)
    resolved_data = find_data_dir(data_dir)
    cmd = [str(exe), "pack", "--game", game]
    if resolved_data is not None:
        cmd.extend(["--data-dir", str(resolved_data)])
    cmd.append(str(mod_dir))
    if out_zpk is not None:
        out_zpk.parent.mkdir(parents=True, exist_ok=True)
        cmd.append(str(out_zpk))
    return _run(cmd)


def zmod_extract(
    out_dir: Path,
    patterns: list[str],
    *,
    game: str = "x1",
    zmod_path: Path | None = None,
    data_dir: Path | None = None,
    quiet: bool = False,
) -> ZmodResult:
    """Run `zmod extract --game <game> [--data-dir <dir>] <out_dir> <patterns...>`."""
    exe = _require_zmod(zmod_path)
    resolved_data = find_data_dir(data_dir)
    out_dir.mkdir(parents=True, exist_ok=True)
    cmd = [str(exe), "extract", "--game", game]
    if resolved_data is not None:
        cmd.extend(["--data-dir", str(resolved_data)])
    if quiet:
        cmd.append("--quiet")
    cmd.append(str(out_dir))
    cmd.extend(patterns)
    return _run(cmd)


def zmod_info(
    game_path: str,
    *,
    game: str = "x1",
    zmod_path: Path | None = None,
    data_dir: Path | None = None,
) -> ZmodResult:
    """Run `zmod info --game <game> [--data-dir <dir>] <game_path>`."""
    exe = _require_zmod(zmod_path)
    resolved_data = find_data_dir(data_dir)
    cmd = [str(exe), "info", "--game", game]
    if resolved_data is not None:
        cmd.extend(["--data-dir", str(resolved_data)])
    cmd.append(game_path)
    return _run(cmd)

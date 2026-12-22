"""Unified path resolution for frozen PyInstaller (--onedir) and source runs."""
from __future__ import annotations

import json
import os
import shutil
import sys
from pathlib import Path
from typing import Optional

from .security_utils import atomic_write_json
from .version import APP_INTERNAL_NAME


def is_frozen() -> bool:
    """Return True when executing from a frozen PyInstaller bundle."""
    return bool(getattr(sys, "frozen", False))


def get_install_dir() -> Path:
    """Return the root installation directory (or repository root in dev mode)."""
    if is_frozen():
        return Path(sys.executable).resolve().parent
    return Path(__file__).resolve().parent.parent.parent


def get_resource_dir() -> Path:
    """Return directory containing bundled read-only assets (_MEIPASS or install dir)."""
    meipass = getattr(sys, "_MEIPASS", None)
    if meipass:
        p = Path(meipass)
        if p.exists():
            return p
    return get_install_dir()


def get_app_data_dir() -> Path:
    """Return per-user writable LocalAppData root (overridable via STICKMAN_APPDATA_DIR)."""
    override = os.environ.get("STICKMAN_APPDATA_DIR", "").strip()
    if override:
        return Path(override)
    local_app = os.environ.get("LOCALAPPDATA", "").strip()
    if local_app:
        return Path(local_app) / APP_INTERNAL_NAME
    return Path.home() / "AppData" / "Local" / APP_INTERNAL_NAME


def get_storage_config_path() -> Path:
    """Return path to JSON storing configurable storage overrides (e.g. models_dir)."""
    return get_app_data_dir() / "storage_paths.json"


def load_storage_paths() -> dict[str, str]:
    """Load configured storage overrides from per-user AppData (or install config fallback)."""
    for candidate in (
        get_storage_config_path(),
        get_install_dir() / "config" / "storage_paths.json",
    ):
        if candidate.is_file():
            try:
                data = json.loads(candidate.read_text(encoding="utf-8"))
                if isinstance(data, dict):
                    return {str(k): str(v) for k, v in data.items() if v}
            except Exception:
                continue
    return {}


def save_storage_paths(updates: dict[str, str]) -> None:
    """Persist storage overrides atomically into LocalAppData."""
    current = load_storage_paths()
    current.update({str(k): str(v) for k, v in updates.items() if v is not None})
    cfg_path = get_storage_config_path()
    cfg_path.parent.mkdir(parents=True, exist_ok=True)
    atomic_write_json(cfg_path, current)


def get_models_base_dir(app_data_dir: Optional[Path] = None) -> Path:
    """Return configurable base directory for AI models (Kokoro, Semantic Brain, Piper)."""
    if app_data_dir is not None and app_data_dir != get_app_data_dir():
        return Path(app_data_dir) / "models"
    env_models = os.environ.get("STICKMAN_MODELS_DIR", "").strip()
    if env_models:
        return Path(env_models)
    cfg = load_storage_paths()
    configured = cfg.get("models_dir", "").strip()
    if configured:
        return Path(configured)
    install_models = get_install_dir() / "models"
    if install_models.is_dir() and any(install_models.rglob("*.onnx")):
        return install_models
    return get_app_data_dir() / "models"


def get_semantic_dir(app_data_dir: Optional[Path] = None) -> Path:
    return get_models_base_dir(app_data_dir) / "semantic"


def get_llm_dir(app_data_dir: Optional[Path] = None) -> Path:
    """Return writable directory for local embedded GGUF LLM models."""
    return get_models_base_dir(app_data_dir) / "llm"


def get_llm_search_dirs(models_dir: Optional[Path] = None) -> list[Path]:
    """Return ordered search directories for local embedded GGUF model files."""
    dirs: list[Path] = []
    if models_dir:
        p = Path(models_dir)
        dirs.extend([p / "llm", p])
    m_base = get_models_base_dir()
    app_data = get_app_data_dir()
    inst = get_install_dir()
    res = get_resource_dir()
    dirs.extend([
        m_base / "llm",
        app_data / "models" / "llm",
        inst / "models" / "llm",
        res / "models" / "llm",
    ])
    unique: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        key = os.path.normcase(os.path.abspath(str(d)))
        if key not in seen:
            seen.add(key)
            unique.append(d)
    return unique


def get_kokoro_search_dirs(models_dir: Optional[Path] = None) -> list[Path]:
    """Return ordered search directories for Kokoro ONNX voice weights."""
    dirs: list[Path] = []
    if models_dir:
        dirs.extend([Path(models_dir) / "kokoro", Path(models_dir)])
    m_base = get_models_base_dir()
    app_data = get_app_data_dir()
    inst = get_install_dir()
    dirs.extend([
        m_base / "kokoro",
        app_data / "models" / "kokoro",
        app_data / "voices" / "kokoro",
        inst / "models" / "kokoro",
        inst / "assets" / "voices" / "kokoro",
    ])
    # Deduplicate while preserving order
    unique: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        key = os.path.normcase(os.path.abspath(str(d)))
        if key not in seen:
            seen.add(key)
            unique.append(d)
    return unique


def get_default_output_dir() -> Path:
    """Return a guaranteed user-writable default output directory."""
    if is_frozen():
        videos = Path.home() / "Videos" / "Stickman Studio"
        return videos
    repo_out = get_install_dir() / "output"
    return repo_out


def get_fonts_dirs() -> list[Path]:
    """Return ordered directories containing bundled and system TTF fonts."""
    res = get_resource_dir()
    inst = get_install_dir()
    dirs = [
        res / "assets" / "fonts",
        inst / "assets" / "fonts",
        Path("C:/Windows/Fonts"),
        Path("/usr/share/fonts/truetype/dejavu"),
        Path("/usr/share/fonts/truetype/liberation"),
    ]
    unique: list[Path] = []
    seen: set[str] = set()
    for d in dirs:
        key = os.path.normcase(os.path.abspath(str(d)))
        if key not in seen:
            seen.add(key)
            unique.append(d)
    return unique


def get_manifests_dir() -> Path:
    """Return directory containing dependencies.json and models.json."""
    for base in (get_resource_dir(), get_install_dir()):
        cand = base / "manifests"
        if cand.is_dir():
            return cand
    return get_install_dir() / "manifests"


def get_licenses_dir() -> Path:
    """Return directory containing LICENSE and third-party notices."""
    for base in (get_install_dir(), get_resource_dir()):
        cand = base / "licenses"
        if cand.is_dir():
            return cand
    return get_install_dir()


def get_icon_path() -> Optional[Path]:
    """Return path to Stickman Studio application icon (.ico or .png)."""
    for base in (get_resource_dir(), get_install_dir()):
        for rel in (
            Path("assets") / "icons" / "stickman_studio.ico",
            Path("docs") / "images" / "app_icon_256.png",
            Path("docs") / "images" / "app_icon_512.png",
        ):
            p = base / rel
            if p.is_file():
                return p
    return None


def find_ffmpeg_binary() -> str:
    """Locate ffmpeg.exe from install directory, PATH, or standard Windows locations."""
    inst = get_install_dir()
    res = get_resource_dir()
    candidates = [
        inst / "ffmpeg" / "ffmpeg.exe",
        inst / "ffmpeg" / "bin" / "ffmpeg.exe",
        res / "ffmpeg" / "ffmpeg.exe",
        get_app_data_dir() / "ffmpeg" / "ffmpeg.exe",
    ]
    for cand in candidates:
        if cand.is_file():
            return str(cand)
    which_ff = shutil.which("ffmpeg")
    if which_ff:
        return which_ff
    for sys_cand in (
        Path("C:/ffmpeg/bin/ffmpeg.exe"),
        Path("C:/Program Files/ffmpeg/bin/ffmpeg.exe"),
        Path.home() / "ffmpeg" / "bin" / "ffmpeg.exe",
    ):
        if sys_cand.is_file():
            return str(sys_cand)
    return "ffmpeg"


def find_ffprobe_binary(ffmpeg_path: Optional[str] = None) -> str:
    """Locate ffprobe.exe sibling to ffmpeg or from standard locations."""
    if ffmpeg_path and os.path.isabs(ffmpeg_path):
        sib = Path(ffmpeg_path).resolve().parent / ("ffprobe.exe" if os.name == "nt" else "ffprobe")
        if sib.is_file():
            return str(sib)
    inst = get_install_dir()
    res = get_resource_dir()
    for cand in (
        inst / "ffmpeg" / "ffprobe.exe",
        inst / "ffmpeg" / "bin" / "ffprobe.exe",
        res / "ffmpeg" / "ffprobe.exe",
        get_app_data_dir() / "ffmpeg" / "ffprobe.exe",
    ):
        if cand.is_file():
            return str(cand)
    which_fp = shutil.which("ffprobe")
    if which_fp:
        return which_fp
    for sys_cand in (
        Path("C:/ffmpeg/bin/ffprobe.exe"),
        Path("C:/Program Files/ffmpeg/bin/ffprobe.exe"),
        Path.home() / "ffmpeg" / "bin" / "ffprobe.exe",
    ):
        if sys_cand.is_file():
            return str(sys_cand)
    return "ffprobe"


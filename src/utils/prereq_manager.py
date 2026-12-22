"""Prerequisite detection, hardware profiling, resumable HTTPS downloads, and repair."""
from __future__ import annotations

import concurrent.futures
import ctypes
import hashlib
import json
import logging
import os
import platform
import re
import shutil
import subprocess
import threading
import time
import winreg
import zipfile
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, Callable, Optional

import requests

from .app_paths import (
    find_ffmpeg_binary,
    find_ffprobe_binary,
    get_app_data_dir,
    get_fonts_dirs,
    get_install_dir,
    get_licenses_dir,
    get_manifests_dir,
    get_models_base_dir,
    save_storage_paths,
)
from .security_utils import (
    atomic_write_json,
    compute_sha256,
    is_trusted_download_url,
    verify_downloaded_file,
)
from .system_info import get_available_ram_mb, get_cpu_name, get_gpu_name, get_nvidia_vram_mb, get_system_ram_mb
from .version import APP_USER_AGENT, APP_VERSION

logger = logging.getLogger(__name__)

ProgressCallback = Callable[[dict[str, Any]], None]

PARALLEL_MIN_BYTES = 8 * 1024 * 1024  # Enable multi-stream Range download for files >= 8 MB
PARALLEL_PIECE_BYTES = 2 * 1024 * 1024
PARALLEL_WORKERS = 6


@dataclass
class DownloadTask:
    component_id: str
    label: str
    filename: str
    url: str
    size_bytes: int
    dest_path: Path
    sha256: str = ""
    verify_method: str = "sha256"
    expected_signer: str = ""
    task_type: str = "model_file"  # model_file | zip_binaries | installer
    extract_dir: Optional[Path] = None
    extract_binaries: list[str] = field(default_factory=list)
    fallback_urls: list[str] = field(default_factory=list)


def load_manifests() -> tuple[dict[str, Any], dict[str, Any]]:
    """Load dependencies.json and models.json manifests."""
    mdir = get_manifests_dir()
    deps_path = mdir / "dependencies.json"
    models_path = mdir / "models.json"
    deps = json.loads(deps_path.read_text(encoding="utf-8")) if deps_path.is_file() else {"dependencies": {}}
    models = json.loads(models_path.read_text(encoding="utf-8")) if models_path.is_file() else {"profiles": {}, "models": {}}
    return deps, models


def check_vc_redist_installed() -> tuple[bool, str]:
    """Check if Microsoft Visual C++ 2015-2022 Redistributable (x64) is installed."""
    reg_paths = (
        r"SOFTWARE\Microsoft\VisualStudio\14.0\VC\Runtimes\x64",
        r"SOFTWARE\WOW6432Node\Microsoft\VisualStudio\14.0\VC\Runtimes\x64",
    )
    for rp in reg_paths:
        try:
            with winreg.OpenKey(winreg.HKEY_LOCAL_MACHINE, rp) as key:
                installed, _ = winreg.QueryValueEx(key, "Installed")
                version, _ = winreg.QueryValueEx(key, "Version")
                if int(installed) == 1:
                    return True, str(version)
        except OSError:
            continue

    sys_dir = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    if (sys_dir / "vcruntime140.dll").is_file() and (sys_dir / "vcruntime140_1.dll").is_file():
        return True, "DLL Present"
    return False, "Missing"


def _probe_nvenc(ffmpeg_bin: str) -> bool:
    if not ffmpeg_bin or (os.path.isabs(ffmpeg_bin) and not os.path.isfile(ffmpeg_bin)):
        return False
    try:
        res = subprocess.run(
            [
                ffmpeg_bin, "-y", "-hide_banner", "-loglevel", "error",
                "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.05",
                "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-",
            ],
            capture_output=True,
            timeout=8,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        return res.returncode == 0
    except Exception:
        return False


def detect_hardware_profile(
    install_dir: Optional[Path] = None,
    models_dir: Optional[Path] = None,
) -> dict[str, Any]:
    """Inspect Windows OS, CPU, RAM, GPU, acceleration tech, and storage space."""
    inst = Path(install_dir or get_install_dir())
    mod_dir = Path(models_dir or get_models_base_dir())

    total_ram_mb = get_system_ram_mb()
    avail_ram_mb = get_available_ram_mb()
    total_vram_mb = get_nvidia_vram_mb()
    cpu_name = get_cpu_name()
    gpu_name = get_gpu_name()
    cpu_threads = os.cpu_count() or 4

    ffmpeg_bin = find_ffmpeg_binary()
    nvenc_ok = _probe_nvenc(ffmpeg_bin) if total_vram_mb > 0 else False

    try:
        import onnxruntime as ort
        ort_providers = list(ort.get_available_providers())
    except Exception:
        ort_providers = ["CPUExecutionProvider"]

    sys32 = Path(os.environ.get("SystemRoot", r"C:\Windows")) / "System32"
    directml_capable = (sys32 / "d3d12.dll").is_file()
    vulkan_capable = (sys32 / "vulkan-1.dll").is_file()

    def _free_mb(path: Path) -> int:
        p = path
        while not p.exists() and p != p.parent:
            p = p.parent
        try:
            return int(shutil.disk_usage(str(p)).free // (1024 * 1024))
        except OSError:
            return 0

    install_free_mb = _free_mb(inst)
    models_free_mb = _free_mb(mod_dir)
    vc_ok, vc_ver = check_vc_redist_installed()

    # Profile recommendation tailored to hardware limits
    if total_ram_mb < 4096 or models_free_mb < 800:
        rec_profile = "lightweight"
        rec_ram_gb = 2
        rec_batch = 16
    elif total_ram_mb >= 12288 and models_free_mb >= 2000:
        rec_profile = "advanced"
        rec_ram_gb = 4
        rec_batch = 48
    else:
        rec_profile = "recommended"
        rec_ram_gb = 3
        rec_batch = 32

    if total_vram_mb > 0:
        accel_summary = f"NVIDIA GPU ({gpu_name}, {total_vram_mb} MB VRAM) + NVENC {'Ready' if nvenc_ok else 'Unavailable'}"
    elif directml_capable:
        accel_summary = f"CPU Mode ({cpu_threads} threads) + DirectML Hardware Present"
    else:
        accel_summary = f"CPU Mode ({cpu_threads} threads)"

    return {
        "os_version": platform.platform(aliased=True),
        "architecture": platform.machine() or "AMD64",
        "cpu_name": cpu_name,
        "cpu_threads": cpu_threads,
        "total_ram_mb": total_ram_mb,
        "available_ram_mb": avail_ram_mb,
        "gpu_name": gpu_name,
        "total_vram_mb": total_vram_mb,
        "has_nvidia_gpu": total_vram_mb > 0,
        "nvenc_ready": nvenc_ok,
        "directml_capable": directml_capable,
        "vulkan_capable": vulkan_capable,
        "onnx_providers": ort_providers,
        "vc_redist_ok": vc_ok,
        "vc_redist_version": vc_ver,
        "install_free_mb": install_free_mb,
        "models_free_mb": models_free_mb,
        "recommended_profile": rec_profile,
        "recommended_ram_gb": rec_ram_gb,
        "recommended_batch_size": rec_batch,
        "recommended_threads": min(4, cpu_threads),
        "use_hardware_encoding": nvenc_ok,
        "acceleration_summary": accel_summary,
    }


def _find_existing_verified_file(filename: str, expected_sha256: str, candidate_dirs: list[Path]) -> Optional[Path]:
    """Locate an already-installed or cached file that passes SHA-256 and magic header verification."""
    for d in candidate_dirs:
        p = d / filename
        if p.is_file():
            ok, _ = verify_downloaded_file(p, expected_sha256=expected_sha256 or None, min_bytes=100)
            if not ok:
                continue
            if filename.lower().endswith(".gguf"):
                try:
                    with open(p, "rb") as fh:
                        if fh.read(4) != b"GGUF":
                            continue
                except OSError:
                    continue
            return p
    return None


def inspect_all_components(
    models_dir: Optional[Path] = None,
    install_dir: Optional[Path] = None,
) -> dict[str, dict[str, Any]]:
    """Inspect status of VC++, FFmpeg/FFprobe, Kokoro, Semantic Brain, Piper, and Fonts."""
    inst = Path(install_dir or get_install_dir())
    mod_base = Path(models_dir or get_models_base_dir())
    app_data = get_app_data_dir()
    _, models_manifest = load_manifests()
    models_cfg = models_manifest.get("models", {})

    results: dict[str, dict[str, Any]] = {}

    # 1. VC++ Redistributable
    vc_ok, vc_ver = check_vc_redist_installed()
    results["vc_redist_x64"] = {
        "name": "Microsoft Visual C++ 2015-2022 (x64)",
        "status": "installed" if vc_ok else "missing",
        "detail": vc_ver,
        "required": True,
    }

    # 2. FFmpeg & FFprobe
    local_ff = inst / "ffmpeg" / "ffmpeg.exe"
    local_fp = inst / "ffmpeg" / "ffprobe.exe"
    ff_bin = find_ffmpeg_binary()
    fp_bin = find_ffprobe_binary(ff_bin)
    ff_ok = (os.path.isfile(ff_bin) or shutil.which(ff_bin) is not None) and (
        os.path.isfile(fp_bin) or shutil.which(fp_bin) is not None
    )
    if ff_ok:
        try:
            r = subprocess.run([ff_bin, "-version"], capture_output=True, text=True, timeout=5, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
            ff_ok = r.returncode == 0
            ff_ver = r.stdout.splitlines()[0].strip() if ff_ok and r.stdout else ff_bin
        except Exception:
            ff_ok = False
            ff_ver = "Execution failed"
    else:
        ff_ver = "Missing"

    results["ffmpeg_win64"] = {
        "name": "FFmpeg & FFprobe 9.1",
        "status": "installed" if (local_ff.is_file() and local_fp.is_file()) else ("reusable" if ff_ok else "missing"),
        "detail": ff_ver,
        "path": ff_bin if ff_ok else "",
        "required": True,
    }

    # 3. AI Model packs
    search_bases = [
        mod_base,
        app_data / "models",
        app_data / "voices",
        inst / "models",
    ]
    for model_id, entry in models_cfg.items():
        subdir = entry.get("target_subdir", "")
        files = entry.get("files", [])
        all_ok = True
        corrupted = False
        reusable_dir: Optional[Path] = None
        for fmeta in files:
            fname = fmeta["filename"]
            sha = fmeta.get("sha256", "")
            cand_dirs = [b / subdir for b in search_bases] + [app_data / "installer_cache"]
            found = _find_existing_verified_file(fname, sha, cand_dirs)
            if not found:
                all_ok = False
                # Detect corrupted partial or mismatched file in primary destination
                primary = mod_base / subdir / fname
                if primary.is_file():
                    corrupted = True
            elif reusable_dir is None and found.parent != app_data / "installer_cache":
                reusable_dir = found.parent

        status = "installed" if all_ok else ("corrupted" if corrupted else "missing")
        results[model_id] = {
            "name": entry.get("name", model_id),
            "status": status,
            "detail": str(reusable_dir) if all_ok and reusable_dir else ("Checksum mismatch or incomplete" if corrupted else "Not downloaded"),
            "required": model_id in ("kokoro_int8", "semantic_brain"),
        }

    # 4. Bundled Fonts
    fonts_ok = False
    font_dir_found = ""
    for fd in get_fonts_dirs():
        if (fd / "Caveat.ttf").is_file() and (fd / "NotoSans.ttf").is_file():
            fonts_ok = True
            font_dir_found = str(fd)
            break
    results["fonts"] = {
        "name": "Bundled Typography (Caveat & NotoSans)",
        "status": "installed" if fonts_ok else "missing",
        "detail": font_dir_found or "Fonts missing",
        "required": True,
    }

    return results


def build_install_plan(
    profile_id: str = "recommended",
    models_dir: Optional[Path] = None,
    install_dir: Optional[Path] = None,
    repair_components: Optional[list[str]] = None,
) -> tuple[list[DownloadTask], list[str], int]:
    """
    Build minimal download plan skipping verified existing files.
    Returns (tasks, reuse_notes, total_download_bytes).
    """
    inst = Path(install_dir or get_install_dir())
    mod_base = Path(models_dir or get_models_base_dir())
    app_data = get_app_data_dir()
    cache_dir = app_data / "installer_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)

    deps_manifest, models_manifest = load_manifests()
    deps_cfg = deps_manifest.get("dependencies", {})
    models_cfg = models_manifest.get("models", {})
    profiles = models_manifest.get("profiles", {})

    if repair_components is not None:
        selected = list(repair_components)
    else:
        selected = list(profiles.get(profile_id, profiles.get("recommended", {})).get("components", ["ffmpeg_win64", "kokoro_int8", "semantic_brain"]))

    status_map = inspect_all_components(models_dir=mod_base, install_dir=inst)
    tasks: list[DownloadTask] = []
    notes: list[str] = []

    # 1. VC++ Redistributable (only if missing)
    vc_meta = deps_cfg.get("vc_redist_x64")
    if vc_meta and status_map["vc_redist_x64"]["status"] != "installed" and (repair_components is None or "vc_redist_x64" in selected):
        tasks.append(DownloadTask(
            component_id="vc_redist_x64",
            label=vc_meta["name"],
            filename=vc_meta["filename"],
            url=vc_meta["url"],
            size_bytes=int(vc_meta["size_bytes"]),
            dest_path=cache_dir / vc_meta["filename"],
            verify_method="authenticode",
            expected_signer=vc_meta.get("expected_signer", "Microsoft Corporation"),
            task_type="installer",
            fallback_urls=list(vc_meta.get("fallback_urls", [])),
        ))
    else:
        notes.append(f"Reusing Microsoft Visual C++ Runtime ({status_map['vc_redist_x64']['detail']})")

    # 2. FFmpeg & FFprobe
    if "ffmpeg_win64" in selected and "ffmpeg_win64" in deps_cfg:
        ff_meta = deps_cfg["ffmpeg_win64"]
        ff_status = status_map["ffmpeg_win64"]
        dest_ff_dir = inst / "ffmpeg"
        if ff_status["status"] == "installed":
            notes.append(f"FFmpeg 9.1 already installed at {dest_ff_dir}")
        elif ff_status["status"] == "reusable" and ff_status.get("path"):
            # Reuse compatible local/system FFmpeg binaries if writable install dir permits copying
            src_ff = Path(ff_status["path"])
            src_fp = Path(find_ffprobe_binary(str(src_ff)))
            if src_ff.is_file() and src_fp.is_file():
                try:
                    dest_ff_dir.mkdir(parents=True, exist_ok=True)
                    shutil.copy2(src_ff, dest_ff_dir / "ffmpeg.exe")
                    shutil.copy2(src_fp, dest_ff_dir / "ffprobe.exe")
                    notes.append(f"Reused existing FFmpeg/FFprobe from {src_ff.parent}")
                except OSError:
                    notes.append(f"Using system FFmpeg at {src_ff.parent}")
            else:
                tasks.append(_make_ffmpeg_task(ff_meta, cache_dir, dest_ff_dir))
        else:
            tasks.append(_make_ffmpeg_task(ff_meta, cache_dir, dest_ff_dir))

    # 3. Model packs
    search_bases = [mod_base, app_data / "models", app_data / "voices", inst / "models", cache_dir]
    for cid in selected:
        if cid not in models_cfg:
            continue
        entry = models_cfg[cid]
        subdir = entry.get("target_subdir", "")
        target_dir = mod_base / subdir
        for fmeta in entry.get("files", []):
            fname = fmeta["filename"]
            sha = fmeta.get("sha256", "")
            dest_file = target_dir / fname
            if dest_file.is_file():
                ok, _ = verify_downloaded_file(dest_file, expected_sha256=sha, min_bytes=100)
                if ok:
                    notes.append(f"Verified existing {fname}")
                    continue
            # Check if another verified copy already exists on the PC or in installer_cache
            reusable = _find_existing_verified_file(fname, sha, [b / subdir for b in search_bases if b != cache_dir] + [cache_dir])
            if reusable is not None:
                target_dir.mkdir(parents=True, exist_ok=True)
                shutil.copy2(reusable, dest_file)
                notes.append(f"Reused verified {fname} from {reusable.parent}")
                continue
            tasks.append(DownloadTask(
                component_id=cid,
                label=f"{entry['name']} ({fname})",
                filename=fname,
                url=fmeta["url"],
                size_bytes=int(fmeta["size_bytes"]),
                dest_path=dest_file,
                sha256=sha,
                verify_method="sha256",
                task_type="model_file",
                fallback_urls=list(fmeta.get("fallback_urls", [])),
            ))

    total_bytes = sum(t.size_bytes for t in tasks)
    return tasks, notes, total_bytes


def _make_ffmpeg_task(ff_meta: dict[str, Any], cache_dir: Path, dest_ff_dir: Path) -> DownloadTask:
    return DownloadTask(
        component_id="ffmpeg_win64",
        label=ff_meta["name"],
        filename=ff_meta["filename"],
        url=ff_meta["url"],
        size_bytes=int(ff_meta["size_bytes"]),
        dest_path=cache_dir / ff_meta["filename"],
        sha256=ff_meta.get("sha256", ""),
        verify_method="sha256",
        task_type="zip_binaries",
        extract_dir=dest_ff_dir,
        extract_binaries=list(ff_meta.get("extract_binaries", ["ffmpeg.exe", "ffprobe.exe"])),
        fallback_urls=list(ff_meta.get("fallback_urls", [])),
    )


def verify_authenticode_signature(exe_path: Path, expected_signer: str = "Microsoft Corporation") -> tuple[bool, str]:
    """Verify Windows Authenticode signature via PowerShell Get-AuthenticodeSignature."""
    if not exe_path.is_file():
        return False, "File missing"
    cmd = (
        "$sig = Get-AuthenticodeSignature -LiteralPath $env:SS_BIN; "
        "Write-Output \"$($sig.Status)|$($sig.SignerCertificate.Subject)\""
    )
    env = os.environ.copy()
    env["SS_BIN"] = str(exe_path)
    try:
        res = subprocess.run(
            ["powershell", "-NoProfile", "-NonInteractive", "-Command", cmd],
            capture_output=True,
            text=True,
            timeout=20,
            env=env,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )
        out = (res.stdout or "").strip()
        if "|" in out:
            status, subj = out.split("|", 1)
            if status.strip() == "Valid" and expected_signer.lower() in subj.lower():
                return True, f"Valid ({subj.strip()})"
            return False, f"Untrusted signature: {status} / {subj}"
        return False, f"Could not inspect signature: {out}"
    except Exception as exc:
        return False, f"Signature verification error: {exc}"


def extract_ffmpeg_zip(zip_path: Path, dest_ffmpeg_dir: Path, binaries: list[str]) -> tuple[bool, str]:
    """Safely extract ffmpeg/ffprobe binaries and license notices from verified ZIP."""
    dest_ffmpeg_dir.mkdir(parents=True, exist_ok=True)
    lic_dir = get_licenses_dir() / "ffmpeg"
    try:
        lic_dir.mkdir(parents=True, exist_ok=True)
    except OSError:
        lic_dir = get_app_data_dir() / "licenses" / "ffmpeg"
        lic_dir.mkdir(parents=True, exist_ok=True)

    wanted = {b.lower() for b in binaries}
    extracted: set[str] = set()
    try:
        with zipfile.ZipFile(zip_path, "r") as zf:
            for info in zf.infolist():
                if info.is_dir():
                    continue
                # Prevent Zip Slip traversal
                member_name = Path(info.filename).name
                if not member_name or ".." in Path(info.filename).parts:
                    continue
                low = member_name.lower()
                if low in wanted:
                    target = (dest_ffmpeg_dir / member_name).resolve()
                    if target.parent != dest_ffmpeg_dir.resolve():
                        raise ValueError("Unsafe zip extraction path")
                    tmp = target.with_suffix(".tmp")
                    with zf.open(info, "r") as src, open(tmp, "wb") as dst:
                        shutil.copyfileobj(src, dst, length=1024 * 1024)
                    os.replace(tmp, target)
                    extracted.add(low)
                elif low in ("license", "license.txt", "readme.txt"):
                    target_l = (lic_dir / member_name).resolve()
                    if target_l.parent == lic_dir.resolve():
                        with zf.open(info, "r") as src, open(target_l, "wb") as dst:
                            shutil.copyfileobj(src, dst, length=65536)
    except Exception as exc:
        return False, f"FFmpeg archive extraction failed: {exc}"

    if not wanted.issubset(extracted):
        missing = sorted(wanted - extracted)
        return False, f"FFmpeg archive missing expected binaries: {', '.join(missing)}"

    # Verify extracted binary runs cleanly
    ff_exe = dest_ffmpeg_dir / "ffmpeg.exe"
    try:
        chk = subprocess.run([str(ff_exe), "-version"], capture_output=True, timeout=8, creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        if chk.returncode != 0:
            return False, "Extracted ffmpeg.exe failed self-test"
    except Exception as exc:
        return False, f"FFmpeg self-test error: {exc}"

    return True, "ok"


def _verify_part_integrity(
    part_file: Path,
    verify_method: str,
    expected_sha256: str,
    expected_signer: str,
) -> tuple[bool, str]:
    if verify_method == "authenticode":
        return verify_authenticode_signature(part_file, expected_signer or "Microsoft Corporation")
    ok, msg = verify_downloaded_file(part_file, expected_sha256=expected_sha256 or None, min_bytes=100)
    if ok and part_file.name.lower().endswith(".gguf"):
        try:
            with open(part_file, "rb") as fh:
                if fh.read(4) != b"GGUF":
                    return False, "File does not start with valid GGUF magic header"
        except OSError as exc:
            return False, f"Failed to inspect GGUF header: {exc}"
    return ok, msg


def _probe_range_support(
    url: str,
    headers: dict[str, str],
    timeout: int,
) -> tuple[bool, int, str, str]:
    """Probe Range support and resolved final CDN URL using a 1-byte GET request."""
    probe_headers = dict(headers)
    probe_headers["Range"] = "bytes=0-0"
    with requests.get(url, headers=probe_headers, stream=True, timeout=timeout, allow_redirects=True) as resp:
        final_url = resp.url or url
        if not is_trusted_download_url(final_url):
            return False, 0, final_url, f"Redirected to untrusted host: {final_url}"
        resp.raise_for_status()
        if resp.status_code == 206:
            cr = resp.headers.get("Content-Range", "")
            m = re.search(r"/(\d+)\s*$", cr)
            total = int(m.group(1)) if m else 0
            return (total > 0), total, final_url, ""
        total = int(resp.headers.get("Content-Length", 0) or 0)
        return False, total, final_url, ""


def _wait_if_paused(
    pause_event: Optional[threading.Event],
    cancel_event: Optional[threading.Event],
) -> bool:
    """Block while paused; returns True if cancelled."""
    while pause_event and pause_event.is_set():
        if cancel_event and cancel_event.is_set():
            return True
        time.sleep(0.15)
    return bool(cancel_event and cancel_event.is_set())


def _download_parallel_ranges(
    resolved_url: str,
    part_file: Path,
    meta_file: Path,
    total_size: int,
    expected_sha256: str,
    headers_base: dict[str, str],
    timeout: int,
    workers: int,
    piece_size: Optional[int] = None,
    progress_cb: Optional[Callable[[int, int, float, float], None]] = None,
    pause_event: Optional[threading.Event] = None,
    cancel_event: Optional[threading.Event] = None,
) -> tuple[bool, str]:
    """Download disjoint byte ranges in parallel with atomic `.chunks.json` resume state."""
    piece_size = piece_size or PARALLEL_PIECE_BYTES
    num_pieces = (total_size + piece_size - 1) // piece_size
    done_set: set[int] = set()

    if meta_file.is_file() and part_file.is_file() and part_file.stat().st_size == total_size:
        try:
            meta = json.loads(meta_file.read_text(encoding="utf-8"))
            if (
                int(meta.get("size_bytes", -1)) == total_size
                and int(meta.get("piece_size", -1)) == piece_size
                and str(meta.get("sha256", "")).upper() == (expected_sha256 or "").upper()
            ):
                done_set = {int(i) for i in meta.get("completed", []) if 0 <= int(i) < num_pieces}
        except Exception:
            done_set = set()

    if not done_set:
        part_file.parent.mkdir(parents=True, exist_ok=True)
        with open(part_file, "wb") as fh:
            if total_size > 0:
                fh.seek(total_size - 1)
                fh.write(b"\x00")
        atomic_write_json(meta_file, {
            "size_bytes": total_size,
            "piece_size": piece_size,
            "sha256": (expected_sha256 or "").upper(),
            "completed": [],
        })

    def _piece_bounds(idx: int) -> tuple[int, int]:
        start = idx * piece_size
        end = min(total_size - 1, start + piece_size - 1)
        return start, end

    pending = [i for i in range(num_pieces) if i not in done_set]
    if not pending:
        if progress_cb:
            progress_cb(total_size, total_size, 0.0, 0.0)
        return True, "Completed"

    already_bytes = sum((_piece_bounds(i)[1] - _piece_bounds(i)[0] + 1) for i in done_set)
    state = {
        "next_pos": 0,
        "bytes_done": already_bytes,
        "bytes_run": 0,
        "t_start": time.monotonic(),
        "last_emit": 0.0,
        "fatal_err": "",
    }
    lock = threading.Lock()
    if progress_cb and already_bytes > 0:
        progress_cb(already_bytes, total_size, 0.0, 0.0)

    def _worker() -> None:
        with requests.Session() as sess:
            while True:
                if _wait_if_paused(pause_event, cancel_event):
                    return
                with lock:
                    if state["fatal_err"] or state["next_pos"] >= len(pending):
                        return
                    piece_idx = pending[state["next_pos"]]
                    state["next_pos"] += 1

                p_start, p_end = _piece_bounds(piece_idx)
                expected_len = p_end - p_start + 1
                offset = 0
                piece_ok = False
                last_piece_err = "Piece transfer incomplete"

                for piece_try in range(2):
                    if _wait_if_paused(pause_event, cancel_event):
                        return
                    req_headers = dict(headers_base)
                    req_headers["Range"] = f"bytes={p_start + offset}-{p_end}"
                    try:
                        with sess.get(resolved_url, headers=req_headers, stream=True, timeout=timeout, allow_redirects=True) as resp:
                            if not is_trusted_download_url(resp.url or resolved_url):
                                last_piece_err = f"Redirected to untrusted host: {resp.url}"
                                break
                            if resp.status_code != 206:
                                last_piece_err = f"Expected HTTP 206 Range response, got {resp.status_code}"
                                if resp.status_code in (401, 403, 404):
                                    break
                                continue
                            with open(part_file, "r+b") as pf:
                                pf.seek(p_start + offset)
                                for chunk in resp.iter_content(chunk_size=128 * 1024):
                                    if _wait_if_paused(pause_event, cancel_event):
                                        return
                                    if not chunk:
                                        continue
                                    remaining = expected_len - offset
                                    if remaining <= 0:
                                        break
                                    if len(chunk) > remaining:
                                        chunk = chunk[:remaining]
                                    pf.write(chunk)
                                    n = len(chunk)
                                    offset += n

                                    emit_args: Optional[tuple[int, int, float, float]] = None
                                    with lock:
                                        state["bytes_done"] += n
                                        state["bytes_run"] += n
                                        now = time.monotonic()
                                        if progress_cb and (now - state["last_emit"] >= 0.15 or state["bytes_done"] >= total_size):
                                            elapsed = max(0.05, now - state["t_start"])
                                            spd = state["bytes_run"] / elapsed
                                            rem_total = max(0, total_size - state["bytes_done"])
                                            eta = (rem_total / spd) if spd > 1.0 else 0.0
                                            emit_args = (state["bytes_done"], total_size, spd, eta)
                                            state["last_emit"] = now
                                    if emit_args:
                                        progress_cb(*emit_args)

                        if offset == expected_len:
                            piece_ok = True
                            break
                        last_piece_err = f"Truncated piece {piece_idx}: {offset}/{expected_len}"
                    except requests.exceptions.RequestException as exc:
                        last_piece_err = f"Network error on piece {piece_idx}: {exc}"
                        if piece_try == 0:
                            time.sleep(0.5)

                if not piece_ok:
                    if cancel_event and cancel_event.is_set():
                        return
                    with lock:
                        if not state["fatal_err"]:
                            state["fatal_err"] = last_piece_err
                    return

                with lock:
                    done_set.add(piece_idx)
                    try:
                        atomic_write_json(meta_file, {
                            "size_bytes": total_size,
                            "piece_size": piece_size,
                            "sha256": (expected_sha256 or "").upper(),
                            "completed": sorted(done_set),
                        })
                    except Exception:
                        pass

    worker_count = max(1, min(workers, len(pending)))
    with concurrent.futures.ThreadPoolExecutor(max_workers=worker_count) as pool:
        futures = [pool.submit(_worker) for _ in range(worker_count)]
        for fut in futures:
            fut.result()

    if cancel_event and cancel_event.is_set():
        return False, "Cancelled by user"
    if state["fatal_err"]:
        return False, state["fatal_err"]
    if len(done_set) < num_pieces:
        return False, f"Incomplete parallel download ({len(done_set)}/{num_pieces} chunks)"
    if progress_cb:
        now = time.monotonic()
        elapsed = max(0.05, now - state["t_start"])
        progress_cb(total_size, total_size, state["bytes_run"] / elapsed, 0.0)
    return True, "Downloaded"


def download_file_resumable(
    url: str,
    dest_path: Path,
    expected_bytes: int = 0,
    expected_sha256: str = "",
    verify_method: str = "sha256",
    expected_signer: str = "",
    progress_cb: Optional[Callable[[int, int, float, float], None]] = None,
    pause_event: Optional[threading.Event] = None,
    cancel_event: Optional[threading.Event] = None,
    max_retries: int = 3,
    timeout: int = 45,
    fallback_urls: Optional[list[str]] = None,
    parallel_workers: Optional[int] = None,
) -> tuple[bool, str]:
    """
    Resumable HTTPS downloader using `.part` staging in installer_cache.
    Supports multi-mirror fallback, parallel HTTP Range chunks for large files,
    Pause/Resume, Cancel, Speed/ETA reporting, retries, and SHA-256/Authenticode checks.
    """
    worker_limit = PARALLEL_WORKERS if parallel_workers is None else parallel_workers
    candidate_urls = [u for u in ([url] + list(fallback_urls or [])) if u]
    trusted_urls = [u for u in candidate_urls if is_trusted_download_url(u)]
    if not trusted_urls:
        return False, f"Untrusted or non-HTTPS URL blocked: {url}"

    cache_dir = get_app_data_dir() / "installer_cache"
    cache_dir.mkdir(parents=True, exist_ok=True)
    cached_ready = cache_dir / dest_path.name
    part_file = cache_dir / f"{dest_path.name}.part"
    meta_file = cache_dir / f"{dest_path.name}.chunks.json"

    # Reuse already verified cached file immediately
    if cached_ready.is_file() and verify_method == "sha256" and expected_sha256:
        ok, _ = verify_downloaded_file(cached_ready, expected_sha256=expected_sha256, min_bytes=100)
        if ok:
            dest_path.parent.mkdir(parents=True, exist_ok=True)
            if cached_ready.resolve() != dest_path.resolve():
                shutil.copy2(cached_ready, dest_path)
            if progress_cb:
                sz = cached_ready.stat().st_size
                progress_cb(sz, sz, 0.0, 0.0)
            return True, "Reused verified cache"

    headers_base = {"User-Agent": APP_USER_AGENT}
    last_err = "Unknown download error"

    for mirror_url in trusted_urls:
        for attempt in range(1, max_retries + 1):
            if cancel_event and cancel_event.is_set():
                return False, "Cancelled by user"

            try:
                use_parallel = (
                    worker_limit > 1
                    and (expected_bytes == 0 or expected_bytes >= PARALLEL_MIN_BYTES)
                    and not (part_file.is_file() and not meta_file.is_file())
                )
                if use_parallel:
                    supports_range, probed_total, resolved_url, trust_err = _probe_range_support(
                        mirror_url, headers_base, timeout
                    )
                    if trust_err:
                        last_err = trust_err
                        break
                    if supports_range and probed_total >= PARALLEL_MIN_BYTES and (
                        expected_bytes <= 0 or abs(probed_total - expected_bytes) <= max(4096, expected_bytes // 100)
                    ):
                        ok_par, msg_par = _download_parallel_ranges(
                            resolved_url=resolved_url,
                            part_file=part_file,
                            meta_file=meta_file,
                            total_size=probed_total,
                            expected_sha256=expected_sha256,
                            headers_base=headers_base,
                            timeout=timeout,
                            workers=worker_limit,
                            progress_cb=progress_cb,
                            pause_event=pause_event,
                            cancel_event=cancel_event,
                        )
                        if not ok_par:
                            if cancel_event and cancel_event.is_set():
                                return False, msg_par
                            last_err = msg_par
                            logger.warning("Parallel download error on %s (%s/%s): %s", mirror_url, attempt, max_retries, msg_par)
                            if attempt < max_retries:
                                time.sleep(min(4, attempt * 1.5))
                            continue

                        ok_v, reason_v = _verify_part_integrity(part_file, verify_method, expected_sha256, expected_signer)
                        if not ok_v:
                            part_file.unlink(missing_ok=True)
                            meta_file.unlink(missing_ok=True)
                            last_err = reason_v
                            continue

                        meta_file.unlink(missing_ok=True)
                        os.replace(part_file, cached_ready)
                        dest_path.parent.mkdir(parents=True, exist_ok=True)
                        if cached_ready.resolve() != dest_path.resolve():
                            shutil.copy2(cached_ready, dest_path)
                        return True, "Verified"

                # Single-stream resumable download fallback (also used for small files and unit tests)
                if meta_file.is_file():
                    meta_file.unlink(missing_ok=True)
                    part_file.unlink(missing_ok=True)

                existing_bytes = part_file.stat().st_size if part_file.is_file() else 0
                if expected_bytes > 0 and existing_bytes > expected_bytes:
                    part_file.unlink(missing_ok=True)
                    existing_bytes = 0

                req_headers = dict(headers_base)
                if existing_bytes > 0:
                    req_headers["Range"] = f"bytes={existing_bytes}-"

                with requests.get(mirror_url, headers=req_headers, stream=True, timeout=timeout, allow_redirects=True) as resp:
                    if not is_trusted_download_url(resp.url):
                        last_err = f"Redirected to untrusted host: {resp.url}"
                        break

                    if resp.status_code == 416:
                        if expected_bytes > 0 and existing_bytes == expected_bytes:
                            pass
                        else:
                            part_file.unlink(missing_ok=True)
                            continue

                    resp.raise_for_status()
                    is_partial = resp.status_code == 206
                    if not is_partial and existing_bytes > 0:
                        existing_bytes = 0
                        mode = "wb"
                    elif is_partial:
                        mode = "ab"
                    else:
                        mode = "wb"

                    content_len = int(resp.headers.get("Content-Length", 0) or 0)
                    total_size = (existing_bytes + content_len) if (is_partial and content_len > 0) else (content_len or expected_bytes)

                    downloaded = existing_bytes
                    t_start = time.monotonic()
                    bytes_this_run = 0
                    last_emit = 0.0

                    with open(part_file, mode) as fh:
                        for chunk in resp.iter_content(chunk_size=256 * 1024):
                            if _wait_if_paused(pause_event, cancel_event):
                                return False, "Paused and cancelled by user" if (pause_event and pause_event.is_set()) else "Cancelled by user"
                            if not chunk:
                                continue
                            fh.write(chunk)
                            n = len(chunk)
                            downloaded += n
                            bytes_this_run += n

                            now = time.monotonic()
                            if progress_cb and (now - last_emit >= 0.15 or (total_size > 0 and downloaded >= total_size)):
                                elapsed = max(0.05, now - t_start)
                                speed = bytes_this_run / elapsed
                                rem = max(0, total_size - downloaded) if total_size > 0 else 0
                                eta = (rem / speed) if speed > 1.0 and total_size > 0 else 0.0
                                progress_cb(downloaded, total_size, speed, eta)
                                last_emit = now

                ok_v, reason_v = _verify_part_integrity(part_file, verify_method, expected_sha256, expected_signer)
                if not ok_v:
                    part_file.unlink(missing_ok=True)
                    last_err = reason_v
                    continue

                os.replace(part_file, cached_ready)
                dest_path.parent.mkdir(parents=True, exist_ok=True)
                if cached_ready.resolve() != dest_path.resolve():
                    shutil.copy2(cached_ready, dest_path)
                return True, "Verified"

            except requests.exceptions.RequestException as exc:
                last_err = f"Network error (attempt {attempt}/{max_retries}): {exc}"
                logger.warning("%s [%s]", last_err, mirror_url)
                resp_obj = getattr(exc, "response", None)
                if resp_obj is not None and getattr(resp_obj, "status_code", 0) in (403, 404, 410):
                    break
                if attempt < max_retries and not (cancel_event and cancel_event.is_set()):
                    time.sleep(min(4, attempt * 1.5))
            except Exception as exc:
                last_err = str(exc)
                logger.error("Download error: %s", exc)
                break

    return False, last_err


def execute_install_plan(
    tasks: list[DownloadTask],
    models_dir: Path,
    install_dir: Path,
    profile_id: str = "recommended",
    progress_cb: Optional[ProgressCallback] = None,
    pause_event: Optional[threading.Event] = None,
    cancel_event: Optional[threading.Event] = None,
) -> tuple[bool, list[str]]:
    """Execute download, verification, extraction, and manifest ledger recording."""
    errors: list[str] = []
    total_bytes = max(1, sum(t.size_bytes for t in tasks))
    completed_bytes = 0

    save_storage_paths({"models_dir": str(models_dir), "install_dir": str(install_dir)})

    for idx, task in enumerate(tasks, 1):
        if cancel_event and cancel_event.is_set():
            errors.append("Cancelled by user")
            break

        def _on_prog(done: int, item_total: int, speed: float, eta: float, _t=task, _i=idx, _base=completed_bytes) -> None:
            if not progress_cb:
                return
            overall = min(total_bytes, _base + min(done, _t.size_bytes))
            progress_cb({
                "index": _i,
                "count": len(tasks),
                "label": _t.label,
                "filename": _t.filename,
                "item_done": done,
                "item_total": item_total or _t.size_bytes,
                "overall_done": overall,
                "overall_total": total_bytes,
                "speed_bps": speed,
                "eta_sec": eta,
                "phase": "downloading",
            })

        ok, msg = download_file_resumable(
            url=task.url,
            dest_path=task.dest_path,
            expected_bytes=task.size_bytes,
            expected_sha256=task.sha256,
            verify_method=task.verify_method,
            expected_signer=task.expected_signer,
            progress_cb=_on_prog,
            pause_event=pause_event,
            cancel_event=cancel_event,
            fallback_urls=task.fallback_urls,
        )
        if not ok:
            errors.append(f"{task.label}: {msg}")
            continue

        completed_bytes += task.size_bytes
        if progress_cb:
            progress_cb({
                "index": idx,
                "count": len(tasks),
                "label": f"Configuring {task.label}...",
                "filename": task.filename,
                "item_done": task.size_bytes,
                "item_total": task.size_bytes,
                "overall_done": min(total_bytes, completed_bytes),
                "overall_total": total_bytes,
                "speed_bps": 0.0,
                "eta_sec": 0.0,
                "phase": "installing",
            })

        if task.task_type == "zip_binaries" and task.extract_dir:
            ok_ex, msg_ex = extract_ffmpeg_zip(task.dest_path, task.extract_dir, task.extract_binaries)
            if not ok_ex:
                errors.append(f"{task.label}: {msg_ex}")
        elif task.task_type == "installer":
            try:
                res = subprocess.run(
                    [str(task.dest_path), "/install", "/quiet", "/norestart"],
                    capture_output=True,
                    timeout=180,
                )
                if res.returncode not in (0, 3010):
                    # Retry passively so Windows UAC can prompt if installer lacked elevation
                    res2 = subprocess.run([str(task.dest_path), "/install", "/passive", "/norestart"], timeout=180)
                    if res2.returncode not in (0, 3010):
                        errors.append(f"{task.label}: installer exited with code {res2.returncode}")
            except Exception as exc:
                errors.append(f"{task.label}: {exc}")

    # Record verified state ledger
    ledger_path = get_app_data_dir() / "installed_manifest.json"
    snapshot = inspect_all_components(models_dir=models_dir, install_dir=install_dir)
    ledger = {
        "app_version": APP_VERSION,
        "profile": profile_id,
        "install_dir": str(install_dir),
        "models_dir": str(models_dir),
        "updated_at": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
        "components": {
            k: {
                "status": v["status"],
                "detail": v["detail"],
            }
            for k, v in snapshot.items()
        },
    }
    try:
        atomic_write_json(ledger_path, ledger)
    except Exception as exc:
        logger.warning("Could not write installed_manifest.json: %s", exc)

    return len(errors) == 0, errors


def apply_hardware_defaults(config_manager, hw: Optional[dict[str, Any]] = None) -> dict[str, Any]:
    """Tune recommended performance defaults once on first launch without clobbering user edits."""
    profile = hw or detect_hardware_profile()
    if not config_manager.get("hardware_auto_configured", False):
        config_manager.update({
            "max_render_ram_gb": profile["recommended_ram_gb"],
            "frame_batch_size": profile["recommended_batch_size"],
            "use_hardware_encoding": profile["use_hardware_encoding"],
            "hardware_auto_configured": True,
        })
    return profile


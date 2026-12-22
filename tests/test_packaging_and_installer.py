"""Tests for packaging paths, prerequisite manager, resumable downloads, zip safety, and updater."""
from __future__ import annotations

import hashlib
import io
import os
import sys
import tempfile
import threading
import unittest
import zipfile
from pathlib import Path
from typing import Optional
from unittest import mock

os.environ.setdefault("QT_QPA_PLATFORM", "offscreen")

from PySide6.QtWidgets import QApplication

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from utils import app_paths, prereq_manager, updater
from utils.security_utils import KNOWN_MODEL_SHA256, is_trusted_download_url
from utils.version import APP_VERSION


def _app() -> QApplication:
    inst = QApplication.instance()
    return inst if inst is not None else QApplication([])


class _FakeResponse:
    def __init__(
        self,
        status_code: int,
        body: bytes,
        url: str = "https://github.com/test/file.bin",
        headers: Optional[dict[str, str]] = None,
    ) -> None:
        self.status_code = status_code
        self._body = body
        self.url = url
        self.headers = {"Content-Length": str(len(body)), **(headers or {})}

    def __enter__(self):
        return self

    def __exit__(self, *args):
        return False

    def raise_for_status(self) -> None:
        if self.status_code >= 400:
            import requests
            raise requests.HTTPError(f"HTTP {self.status_code}", response=self)

    def iter_content(self, chunk_size: int = 1024):
        for i in range(0, len(self._body), chunk_size):
            yield self._body[i : i + chunk_size]


class TestPackagingAndInstaller(unittest.TestCase):
    @classmethod
    def setUpClass(cls) -> None:
        cls.app = _app()

    def test_semver_comparison_and_trusted_urls(self) -> None:
        self.assertTrue(updater.is_newer_version("v3.0.1", "3.0.0"))
        self.assertTrue(updater.is_newer_version("3.1.0", "3.0.0"))
        self.assertFalse(updater.is_newer_version("3.0.0", "3.0.0"))
        self.assertFalse(updater.is_newer_version("3.0.0-rc.1", "3.0.0"))
        self.assertTrue(updater.is_newer_version("3.0.0", "3.0.0-rc.1"))
        self.assertEqual(APP_VERSION, "3.0.1")

        self.assertTrue(is_trusted_download_url("https://github.com/atharv01h/Stickman-Studio/releases/latest"))
        self.assertTrue(is_trusted_download_url("https://huggingface.co/Xenova/all-MiniLM-L6-v2/resolve/main/tokenizer.json"))
        self.assertTrue(is_trusted_download_url("https://us.aws.cdn.hf.co/xet-bridge-us/model_quantized.onnx"))
        self.assertTrue(is_trusted_download_url("https://www.gyan.dev/ffmpeg/builds/packages/ffmpeg-9.1-essentials_build.zip"))
        self.assertFalse(is_trusted_download_url("http://github.com/foo"))
        self.assertFalse(is_trusted_download_url("https://evil.example.com/payload.exe"))

    def test_unicode_and_spaced_paths_storage_config(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            unicode_dir = Path(tmp) / "Stickman Studio Üñîçødé"
            models_dir = unicode_dir / "Models Folder"
            with mock.patch.dict(os.environ, {"STICKMAN_APPDATA_DIR": str(unicode_dir)}):
                app_paths.save_storage_paths({"models_dir": str(models_dir)})
                resolved = app_paths.get_models_base_dir()
                self.assertEqual(resolved, models_dir)
                self.assertEqual(app_paths.get_semantic_dir(), models_dir / "semantic")

    def test_resumable_download_reuses_partial_and_rejects_bad_sha256(self) -> None:
        payload = b"stickman-studio-model-bytes-" * 400
        expected_sha = hashlib.sha256(payload).hexdigest().upper()
        first_half = payload[: len(payload) // 2]
        second_half = payload[len(payload) // 2 :]

        with tempfile.TemporaryDirectory() as tmp:
            unicode_app = Path(tmp) / "App Data Space"
            dest = Path(tmp) / "out" / "test_model.bin"
            cache_part = unicode_app / "installer_cache" / "test_model.bin.part"
            cache_part.parent.mkdir(parents=True, exist_ok=True)
            cache_part.write_bytes(first_half)

            seen_ranges: list[str] = []

            def _fake_get(url, headers=None, stream=True, timeout=45, allow_redirects=True):
                rng = (headers or {}).get("Range", "")
                seen_ranges.append(rng)
                self.assertEqual(rng, f"bytes={len(first_half)}-")
                return _FakeResponse(206, second_half, url=url)

            with mock.patch.dict(os.environ, {"STICKMAN_APPDATA_DIR": str(unicode_app)}):
                with mock.patch("utils.prereq_manager.requests.get", side_effect=_fake_get):
                    ok, msg = prereq_manager.download_file_resumable(
                        url="https://github.com/example/test_model.bin",
                        dest_path=dest,
                        expected_bytes=len(payload),
                        expected_sha256=expected_sha,
                    )
                self.assertTrue(ok, msg)
                self.assertEqual(dest.read_bytes(), payload)
                self.assertEqual(len(seen_ranges), 1)

                # Bad SHA-256 must fail and discard corrupted file
                bad_dest = Path(tmp) / "out" / "bad_model.bin"
                with mock.patch(
                    "utils.prereq_manager.requests.get",
                    return_value=_FakeResponse(200, b"corrupted" * 30, url="https://github.com/example/bad.bin"),
                ):
                    ok_bad, msg_bad = prereq_manager.download_file_resumable(
                        url="https://github.com/example/bad.bin",
                        dest_path=bad_dest,
                        expected_bytes=270,
                        expected_sha256="F" * 64,
                        max_retries=1,
                    )
                self.assertFalse(ok_bad)
                self.assertIn("mismatch", msg_bad.lower())
                self.assertFalse(bad_dest.exists())

    def test_zip_slip_blocked_and_install_plan_reuses_verified_files(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            zpath = Path(tmp) / "fake_ffmpeg.zip"
            evil_target = Path(tmp) / "pwned.exe"
            with zipfile.ZipFile(zpath, "w") as zf:
                zf.writestr("../../pwned.exe", b"evil")
                zf.writestr("ffmpeg-9.1/bin/ffmpeg.exe", b"MZ")
                zf.writestr("ffmpeg-9.1/bin/ffprobe.exe", b"MZ")

            dest_ff = Path(tmp) / "inst" / "ffmpeg"
            with mock.patch("utils.prereq_manager.subprocess.run") as mrun:
                mrun.return_value = mock.Mock(returncode=0, stdout="ffmpeg version 9.1")
                ok, msg = prereq_manager.extract_ffmpeg_zip(zpath, dest_ff, ["ffmpeg.exe", "ffprobe.exe"])
            self.assertTrue(ok, msg)
            self.assertFalse(evil_target.exists())
            self.assertTrue((dest_ff / "ffmpeg.exe").is_file())
            self.assertTrue((dest_ff / "ffprobe.exe").is_file())

            # Plan with core_only should schedule zero downloads when VC++ is mocked installed
            with mock.patch("utils.prereq_manager.check_vc_redist_installed", return_value=(True, "14.40")):
                tasks, _notes, total = prereq_manager.build_install_plan(
                    profile_id="core_only",
                    models_dir=Path(tmp) / "models",
                    install_dir=Path(tmp) / "inst",
                )
            self.assertEqual(tasks, [])
            self.assertEqual(total, 0)

        self.assertIn("model_quantized.onnx", KNOWN_MODEL_SHA256)
        self.assertIn("ffmpeg-9.1-essentials_build.zip", KNOWN_MODEL_SHA256)

    def test_maintenance_dialogs_instantiate_offscreen(self) -> None:
        from ui.diagnostics_dialog import DiagnosticsDialog
        from ui.setup_repair_dialog import SetupRepairDialog
        from ui.update_dialog import UpdateDialog

        with mock.patch("ui.update_dialog.UpdateDialog._start_check", return_value=None):
            ud = UpdateDialog()
            ud.close()
            ud.deleteLater()
        dd = DiagnosticsDialog()
        self.assertIn("Diagnostic", dd._report.toPlainText())
        dd.close()
        dd.deleteLater()
        sd = SetupRepairDialog(mode="repair")
        self.assertGreater(len(sd._status_box.toPlainText()), 10)
        sd.close()
        sd.deleteLater()
        from PySide6.QtCore import QCoreApplication, QEvent
        QCoreApplication.sendPostedEvents(None, QEvent.DeferredDelete)

    def test_parallel_range_download_and_mirror_fallback(self) -> None:
        import json

        payload = b"".join(f"SEG-{i:04d}-DATA-".encode("ascii") * 12 for i in range(40))
        expected_sha = hashlib.sha256(payload).hexdigest().upper()
        ranges_seen: list[str] = []
        rlock = threading.Lock()

        def _serve(url, headers=None, stream=True, timeout=45, allow_redirects=True):
            if "dead-mirror" in url:
                return _FakeResponse(404, b"", url=url)
            rng = (headers or {}).get("Range", "")
            with rlock:
                ranges_seen.append(rng)
            if rng == "bytes=0-0":
                return _FakeResponse(
                    206,
                    payload[:1],
                    url="https://us.aws.cdn.hf.co/resolved/parallel.bin",
                    headers={"Content-Range": f"bytes 0-0/{len(payload)}", "Content-Length": "1"},
                )
            assert rng.startswith("bytes="), f"Unexpected Range header: {rng}"
            s_str, e_str = rng[6:].split("-", 1)
            s_idx = int(s_str)
            e_idx = int(e_str) if e_str else len(payload) - 1
            chunk = payload[s_idx : e_idx + 1]
            return _FakeResponse(
                206,
                chunk,
                url="https://us.aws.cdn.hf.co/resolved/parallel.bin",
                headers={"Content-Range": f"bytes {s_idx}-{e_idx}/{len(payload)}", "Content-Length": str(len(chunk))},
            )

        with tempfile.TemporaryDirectory() as tmp:
            app_dir = Path(tmp) / "AppData"
            dest = Path(tmp) / "out" / "parallel_model.onnx"
            with mock.patch.dict(os.environ, {"STICKMAN_APPDATA_DIR": str(app_dir)}):
                with mock.patch.object(prereq_manager, "PARALLEL_MIN_BYTES", 1024):
                    with mock.patch.object(prereq_manager, "PARALLEL_PIECE_BYTES", 1500):
                        with mock.patch("utils.prereq_manager.requests.get", side_effect=_serve):
                            with mock.patch("utils.prereq_manager.requests.Session.get", side_effect=lambda u, **kw: _serve(u, **kw)):
                                ok, msg = prereq_manager.download_file_resumable(
                                    url="https://github.com/dead-mirror/file.bin",
                                    fallback_urls=["https://huggingface.co/OllmOne/Kokoro-82M-v1.0-ONNX/resolve/main/kokoro-v1.0.int8.onnx"],
                                    dest_path=dest,
                                    expected_bytes=len(payload),
                                    expected_sha256=expected_sha,
                                    parallel_workers=4,
                                )
            self.assertTrue(ok, msg)
            self.assertEqual(dest.read_bytes(), payload)
            self.assertFalse((app_dir / "installer_cache" / "parallel_model.onnx.chunks.json").exists())
            self.assertGreaterEqual(len(ranges_seen), 4)
            # Check manifest mirrors point to trusted fast mirrors
            deps_m, models_m = prereq_manager.load_manifests()
            self.assertIn("gyan.dev", deps_m["dependencies"]["ffmpeg_win64"]["url"])
            kokoro_files = models_m["models"]["kokoro_int8"]["files"]
            self.assertIn("huggingface.co", kokoro_files[0]["url"])
            self.assertGreaterEqual(len(kokoro_files[0].get("fallback_urls", [])), 2)


if __name__ == "__main__":
    unittest.main()


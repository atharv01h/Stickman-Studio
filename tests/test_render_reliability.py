"""Regression tests for Issue #1."""
import json
import shutil
import subprocess
import sys
import tempfile
import wave
import unittest
from pathlib import Path
from unittest.mock import patch

from PIL import Image

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "src"))

from animation.scene_composer import SceneComposer
from engine.cis_manifest_renderer import CISManifestRenderer
from engine.cis_pipeline import CISPipeline
from video.encoder import VideoEncoder, validate_video


class SceneTests(unittest.TestCase):
    def test_custom_layouts_and_standard_tracking(self):
        composer = SceneComposer("s1_rsa_whiteboard", 360, 360, 8)
        for layout in ("SPLIT_SCREEN", "FULLSCREEN_INFOGRAPHIC", "HERD_REBEL",
                       "SCALE_CONTRAST", "HERO_PROP_MECHANIC", "KINETIC_CONCEPT_CARD",
                       "STAGE_STANDARD"):
            with self.subTest(layout=layout), patch.object(
                composer, "_apply_camera", wraps=composer._apply_camera
            ) as camera:
                scene = dict(layout_archetype=layout, camera="TRACK", transition_in="CUT",
                             characters=[dict(action="WALK_RIGHT", start_x=.2, end_x=.8)])
                frames = composer.compose_scene(scene, 1)
                self.assertEqual(len(frames), 8)
                focus = [c.kwargs["subject_x"] for c in camera.call_args_list]
                if layout == "STAGE_STANDARD":
                    self.assertGreater(focus[-1], focus[0])
                else:
                    self.assertEqual(focus, [.5] * 8)
                self.assertTrue(any(f.tobytes() != frames[0].tobytes() for f in frames[1:]))

    def test_give_and_legacy_cast(self):
        composer = SceneComposer("auto", 320, 320, 6)
        for cast in ([dict(action="GIVE", held_object="PHONE"), dict(action="RECEIVE")],
                     ["PERSON_A"], [], None, [None, {"scale": "bad"}]):
            with self.subTest(cast=cast):
                self.assertEqual(len(composer.compose_scene({"characters": cast}, .5)), 3)


class ManifestTests(unittest.TestCase):
    def test_bad_manifest_fails_before_encoding(self):
        with tempfile.TemporaryDirectory() as root, patch.object(VideoEncoder, "start_encoding") as start:
            manifest = Path(root) / "project.json"
            dest = Path(root) / "movie.mp4"
            for data in ("{", "null", "{}", '{"shots":[null]}', '{"shots":[{"end":1}]}',
                         '{"shots":[{"end":-1,"layers":[{"type":"text"}]}]}'):
                manifest.write_text(data)
                logs = []
                self.assertIsNone(CISManifestRenderer.render_from_manifest(
                    str(manifest), "voice.wav", str(dest), log_callback=logs.append))
                self.assertIn("manifest", logs[-1])
            start.assert_not_called()
            self.assertFalse(dest.exists())


@unittest.skipUnless(shutil.which("ffmpeg") and shutil.which("ffprobe"), "FFmpeg tools required")
class StreamTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix="Café 動画 ")
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.out = self.root / "film à deux.mp4"
        self.wav = self.root / "voix 漢.wav"
        with wave.open(str(self.wav), "wb") as wav:
            wav.setparams((1, 2, 24000, 0, "NONE", ""))
            wav.writeframes(b"\x00\x10\x00\xf0" * 9000)  # 0.75s, shorter than the video
        self.logs = []
        self.movie = self.root / "project.json"
        shots = []
        self.images = []
        for i, color in enumerate(("red", "blue")):
            image = self.root / f"image {i}.png"
            Image.new("RGBA", (128, 128), color).save(image)
            self.images.append(str(image))
            shots.append(dict(start=i / 2, end=(i + 1) / 2,
                              layers=[dict(type="image", path=image.name, w=1280)]))
        self.movie.write_text(json.dumps(dict(width=256, height=256, fps=12, shots=shots)))

    def render(self, **kw):
        return CISManifestRenderer.render_from_manifest(
            str(self.movie), str(self.wav), str(self.out), log_callback=self.logs.append, **kw)

    def check_movie(self, path, size, count):
        validate_video(Path(path), "ffmpeg", audio=True, duration=1, size=size, frames=count)
        subprocess.run(["ffmpeg", "-v", "error", "-xerror", "-i", path, "-f", "null", "-"],
                       check=True, capture_output=True, timeout=20)
        pixels = subprocess.check_output(
            ["ffmpeg", "-v", "error", "-i", path, "-vf", "scale=1:1", "-pix_fmt", "rgb24",
             "-f", "rawvideo", "-"], timeout=20)
        self.assertEqual(len(pixels), 3 * count)
        for i in range(count):
            self.assertGreater(pixels[i * 3 + (0 if i < count // 2 else 2)], 200)

    def test_real_hardware_probe_and_automatic_selection(self):
        ready = VideoEncoder().check_nvenc_support()
        self.assertIsNotNone(self.render(), self.logs)
        self.check_movie(self.out, (256, 256), 12)
        self.assertIn("Encoding with " + ("h264_nvenc" if ready else "libx264"), " ".join(self.logs))

    def test_mid_render_cancel_does_not_retry(self):
        active = []
        cancelled = False

        def cancel_after_write(*_):
            nonlocal cancelled
            cancelled = True

        with patch.object(VideoEncoder, "write_frame", side_effect=cancel_after_write):
            self.assertIsNone(self.render(cancel_check=lambda: cancelled, process_callback=active.append))
        self.assertEqual(len(active), 2)
        self.assertIsNotNone(active[0].poll())
        self.assertIsNone(active[1])
        self.assertFalse(list(self.root.glob("*.mp4")))

    def test_cpu_cis_and_ken_burns(self):
        self.assertIsNotNone(self.render(use_hardware=False), self.logs)
        self.check_movie(self.out, (256, 256), 12)
        result = CISPipeline()._render_ffmpeg_fallback(
            [{}, {}], self.images, str(self.wav), 1, self.root, self.logs.append,
            str(self.movie), "1:1", "720p", use_hardware=False)
        self.assertIsNotNone(result, self.logs)
        self.check_movie(result, (720, 720), 24)
        self.assertNotIn("h264_nvenc", " ".join(self.logs))

    def test_real_encoder_exit_replays_both_shots(self):
        # Simulate a successful probe followed by an unavailable device at open.
        # Large writes to the closed pipe can surface as EINVAL on Windows.
        project = json.loads(self.movie.read_text())
        project.update(width=720, height=720)
        self.movie.write_text(json.dumps(project))
        popen = subprocess.Popen

        def unavailable(cmd, **kwargs):
            if "h264_nvenc" in cmd and "pipe:0" in cmd:
                cmd = cmd[:-1] + ["-gpu", "99", cmd[-1]]
            return popen(cmd, **kwargs)

        with patch.object(VideoEncoder, "check_nvenc_support", return_value=True), \
                patch("video.encoder.subprocess.Popen", side_effect=unavailable):
            self.assertIsNotNone(self.render(), self.logs)
        self.check_movie(self.out, (720, 720), 12)
        self.assertTrue(any("h264_nvenc exit" in line and "error" in line.lower() for line in self.logs))
        self.assertIn("Retrying", " ".join(self.logs))
        self.assertEqual(list(self.root.glob("*.mp4")), [self.out])

    def test_early_pipe_close_and_cancel_preserve_output(self):
        self.out.write_bytes(b"existing")
        encoder = VideoEncoder(use_hardware=False)

        def frames():
            yield Image.new("RGBA", (256, 256))
            yield Image.new("RGB", (256, 256))

        self.wav.write_bytes(b"not audio")
        self.assertIsNone(self.render(use_hardware=False))
        self.assertIn("libx264 exit", " ".join(self.logs))
        self.assertTrue(any("invalid" in line.lower() or "error" in line.lower() for line in self.logs))
        self.assertFalse(encoder.encode_stream(frames, str(self.out), 256, 256, 12, 2,
                                               cancel_check=lambda: True))
        self.assertFalse(encoder.encode_stream(frames, str(self.out), 256, 258, 12, 2))
        self.assertEqual(self.out.read_bytes(), b"existing")
        self.assertEqual(list(self.root.glob("*.mp4")), [self.out])

    def test_reject_empty_or_invalid_success(self):
        for data in (b"", b"invalid mp4"):
            self.out.write_bytes(data)
            with self.assertRaises(ValueError):
                validate_video(self.out, "ffmpeg", audio=False, duration=1)
        self.out.unlink()
        with patch("video.encoder.validate_video", side_effect=ValueError("bad stream")):
            self.assertIsNone(self.render(use_hardware=False))
        self.assertFalse(list(self.root.glob("*.mp4")))

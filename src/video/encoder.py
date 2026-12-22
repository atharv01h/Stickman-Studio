"""
Video Encoder - Encodes frames to H.264 MP4 using FFmpeg.
Supports NVENC hardware encoding on NVIDIA GTX 1650.
"""

import json
import logging
import math
import re
import subprocess
import tempfile
import threading
from collections import deque
from pathlib import Path
from typing import Callable, Iterable, Optional

from PIL import Image

from utils.app_paths import find_ffprobe_binary

logger = logging.getLogger(__name__)


_NO_WINDOW = getattr(subprocess, "CREATE_NO_WINDOW", 0)


def _diagnostic(raw: bytes) -> str:
    text = raw.decode("utf-8", errors="replace").strip()
    text = re.sub(r"(?i)\b[a-z]+://\S+", "[URL]", text)
    text = re.sub(r"(?i)(?:api[_-]?key|token|password|secret|authorization)\s*[:=]\s*[^\r\n]+",
                  "[redacted]", text)
    return text[-4000:]


def validate_video(path: Path, ffmpeg: str, *, audio: bool, duration: float,
                   size=None, frames=None, tolerance=0.15) -> None:
    """Check the muxed packets, including truncation that a header-only check misses."""
    if not path.is_file() or not path.stat().st_size:
        raise ValueError("FFmpeg produced no video data")
    result = subprocess.run(
        [find_ffprobe_binary(ffmpeg), "-v", "error", "-count_packets",
         "-show_entries", "stream=codec_type,width,height,duration,start_time,nb_read_packets",
         "-of", "json", str(path.resolve())],
        capture_output=True, timeout=120, creationflags=_NO_WINDOW,
    )
    if result.returncode or result.stderr.strip():
        raise ValueError(f"FFprobe exit {result.returncode}: {_diagnostic(result.stderr)}")
    streams = json.loads(result.stdout).get("streams", [])
    video_duration = duration
    for kind in (("video", "audio") if audio else ("video",)):
        stream = next((st for st in streams if st.get("codec_type") == kind), {})
        count = int(stream.get("nb_read_packets", 0))
        seconds = float(stream.get("duration", 0))
        start = float(stream.get("start_time", 0))
        if count < 1 or not math.isfinite(seconds) or seconds <= 0:
            raise ValueError(f"Missing or empty {kind} stream")
        if not math.isfinite(start) or abs(start) > tolerance or abs(seconds - duration) > tolerance:
            raise ValueError(f"{kind} starts at {start}s, lasts {seconds}s, expected 0 to {duration:.3f}s")
        if kind == "audio" and abs(seconds - video_duration) > tolerance:
            raise ValueError("Audio and video durations differ by more than 150 ms")
        if kind == "video":
            video_duration = seconds
            if size and (stream["width"], stream["height"]) != size:
                raise ValueError(f"Unexpected video dimensions, expected {size}")
            if frames is not None and count != frames:
                raise ValueError(f"Expected {frames} video frames, found {count}")


class VideoEncoder:
    """Encodes PIL Image frames to an H.264 MP4 file via FFmpeg.

    Automatically detects NVIDIA NVENC support and falls back to libx264
    software encoding when hardware encoding is unavailable.

    Args:
        ffmpeg_path: Path or name of the ffmpeg executable.
        use_hardware: Whether to attempt NVENC hardware encoding.
    """

    def __init__(
        self,
        ffmpeg_path: str = "ffmpeg",
        use_hardware: bool = True,
    ) -> None:
        self.ffmpeg_path = ffmpeg_path
        self.use_hardware = use_hardware
        self._nvenc_available: Optional[bool] = None  # lazily detected
        self._probe_error = ""

    # ------------------------------------------------------------------
    # NVENC detection
    # ------------------------------------------------------------------

    def check_nvenc_support(self) -> bool:
        """Test whether NVENC hardware encoding actually initializes on this GPU."""
        if not self.use_hardware:
            return False
        if self._nvenc_available is not None:
            return self._nvenc_available
        self._probe_error = ""

        try:
            probe = subprocess.run(
                [
                    self.ffmpeg_path, "-y", "-hide_banner", "-loglevel", "error",
                    "-f", "lavfi", "-i", "color=c=black:s=256x256:d=0.05",
                    "-frames:v", "1", "-c:v", "h264_nvenc", "-f", "null", "-",
                ],
                capture_output=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            self._nvenc_available = (probe.returncode == 0)
            if not self._nvenc_available:
                reason = _diagnostic(probe.stderr)
                self._probe_error = f"NVENC probe exit {probe.returncode}: {reason.splitlines()[0] if reason else 'no details'}"
                logger.info("NVENC probe exit %s: %s", probe.returncode, reason)
        except (FileNotFoundError, subprocess.TimeoutExpired, OSError):
            logger.warning("Could not probe NVENC support; assuming unavailable.")
            self._nvenc_available = False

        if self._nvenc_available:
            logger.info("NVENC hardware encoding verified and enabled.")
        else:
            logger.info("NVENC not available; using libx264 software encoding.")

        return self._nvenc_available

    # ------------------------------------------------------------------
    # Encoding process management
    # ------------------------------------------------------------------

    def start_encoding(
        self,
        output_path: str,
        width: int,
        height: int,
        fps: int,
        audio_path: Optional[str] = None,
        crf: int = 23,
        preset: str = "fast",
        *,
        cinematic: bool = False,
        duration: Optional[float] = None,
        use_gpu: Optional[bool] = None,
    ) -> subprocess.Popen:
        """Start an FFmpeg process that reads raw RGB frames from stdin.

        Args:
            output_path: Destination MP4 file path.
            width: Frame width in pixels.
            height: Frame height in pixels.
            fps: Frames per second.
            audio_path: Optional path to an audio file to mux into the video.
            crf: Constant Rate Factor for libx264 (lower = higher quality).

        Returns:
            subprocess.Popen object; write raw RGB24 frames to its stdin.
        """
        # Ensure output directory exists
        Path(output_path).parent.mkdir(parents=True, exist_ok=True)

        cmd: list[str] = [
            self.ffmpeg_path,
            "-y",                          # overwrite output
            "-hide_banner",
            "-loglevel", "error",
            # Video input from pipe
            "-f", "rawvideo",
            "-pix_fmt", "rgb24",
            "-s", f"{width}x{height}",
            "-r", str(fps),
            "-i", "pipe:0",
        ]

        # Optional audio input
        if audio_path:
            cmd += ["-i", audio_path]
            map_flags = ["-map", "0:v", "-map", "1:a", "-shortest"]
            audio_codec = ["-c:a", "aac", "-b:a", "192k" if cinematic else "128k"]
            if duration is not None:
                # The frame timeline owns the endpoint, even for short narration.
                audio_codec += ["-af", "apad", "-t", f"{duration:.9f}"]
        else:
            map_flags = ["-map", "0:v"]
            audio_codec = []

        cmd += map_flags

        # Keep each mode’s existing quality and bitrate settings on retry.
        if use_gpu is None:
            use_gpu = self.check_nvenc_support()
        if cinematic and use_gpu:
            cmd += ["-c:v", "h264_nvenc", "-preset", "fast", "-cq:v", str(crf),
                    "-pix_fmt", "yuv420p"]
        elif use_gpu:
            nvenc_preset = "p1" if preset == "ultrafast" else "p4"
            bitrate = "2.5M" if preset == "ultrafast" else "4.5M"
            maxrate = "4M" if preset == "ultrafast" else "6M"
            bufsize = "4M" if preset == "ultrafast" else "8M"
            cmd += [
                "-c:v", "h264_nvenc",
                "-b:v", bitrate,
                "-maxrate", maxrate,
                "-bufsize", bufsize,
                "-preset", nvenc_preset,
                "-profile:v", "high",
                "-pix_fmt", "yuv420p",
            ]
        else:
            cmd += [
                "-c:v", "libx264",
                "-crf", str(crf),
                "-preset", preset,
                "-profile:v", "high",
                "-pix_fmt", "yuv420p",
            ]

        cmd += audio_codec
        cmd += ["-movflags", "+faststart", output_path]

        try:
            process = subprocess.Popen(
                cmd,
                stdin=subprocess.PIPE,
                stdout=subprocess.DEVNULL,
                stderr=subprocess.PIPE,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
        except FileNotFoundError:
            raise RuntimeError(
                f"FFmpeg executable not found at '{self.ffmpeg_path}'. "
                "Please install FFmpeg and ensure it is on PATH."
            )

        # Drain FFmpeg stderr on a background daemon thread so pipe buffers never deadlock
        stderr_buf: deque[bytes] = deque(maxlen=64)

        def _drain_stderr() -> None:
            pipe = process.stderr
            if pipe is None:
                return
            try:
                while True:
                    chunk = pipe.read(4096)
                    if not chunk:
                        break
                    stderr_buf.append(chunk)
            except Exception:
                pass
            finally:
                try:
                    pipe.close()
                except Exception:
                    pass

        drain_thread = threading.Thread(target=_drain_stderr, daemon=True)
        drain_thread.start()
        setattr(process, "_stderr_buf", stderr_buf)
        setattr(process, "_stderr_thread", drain_thread)
        process._frame_size = (width, height)
        return process

    def write_frame(
        self,
        process: subprocess.Popen,
        frame: Image.Image,
    ) -> bool:
        """Write a single PIL Image frame as raw RGB24 bytes to the FFmpeg process.

        Args:
            process: Running FFmpeg Popen object.
            frame: PIL Image (any mode; converted to RGB internally).

        Returns:
            True on success, False if the process stdin is closed.
        """
        if process.stdin is None or process.stdin.closed:
            logger.error("FFmpeg stdin is not available.")
            return False

        try:
            if frame.size != process._frame_size:
                raise ValueError(f"Expected frame {process._frame_size}, got {frame.size}")
            data = (frame if frame.mode == "RGB" else frame.convert("RGB")).tobytes()
            if len(data) != frame.width * frame.height * 3 or process.stdin.write(data) != len(data):
                raise OSError("Incomplete RGB24 frame")
            return True
        except OSError as exc:
            process._pipe_error = str(exc)
            logger.error("Error writing frame to FFmpeg: %s", exc)
            return False

    def finish_encoding(self, process: subprocess.Popen) -> bool:
        """Signal end of input, wait for FFmpeg to finish, and return success status.

        Args:
            process: Running FFmpeg Popen object.

        Returns:
            True if FFmpeg exited with return code 0, False otherwise.
        """
        if process.stdin and not process.stdin.closed:
            try:
                process.stdin.close()
            except OSError as exc:
                process._pipe_error = str(exc)
        try:
            process.wait(timeout=300)
        except subprocess.TimeoutExpired:
            process.kill()
            process.wait()
            process._pipe_error = "FFmpeg timed out"
        process._stderr_thread.join()
        return process.returncode == 0 and not getattr(process, "_pipe_error", None)

    def encode_stream(
        self, make_frames: Callable[[], Iterable[Image.Image]], output_path: str,
        width: int, height: int, fps: int, expected_frames: int,
        audio_path: Optional[str] = None, *, mode: str = "Video", crf: int = 22,
        preset: str = "fast", cinematic: bool = False,
        cancel_check: Optional[Callable[[], bool]] = None,
        log_callback: Optional[Callable[[str], None]] = None,
        process_callback: Optional[Callable] = None,
    ) -> bool:
        """Replay from frame zero on encoder failure. Publish only verified MP4s."""
        def report(message):
            logger.info("%s: %s", mode, message)
            if log_callback:
                log_callback(f"{mode}: {message}")

        cancelled = cancel_check or (lambda: False)
        dest = Path(output_path)
        try:
            if min(width, height, fps, expected_frames) <= 0 or width % 2 or height % 2:
                raise ValueError("H.264 requires positive even dimensions and a valid frame timeline")
            if audio_path and not Path(audio_path).is_file():
                raise ValueError("Audio file missing")
            if cancelled():
                return False
            dest.parent.mkdir(parents=True, exist_ok=True)
            version = subprocess.run([self.ffmpeg_path, "-version"], capture_output=True,
                                     timeout=10, creationflags=_NO_WINDOW)
            report(f"{_diagnostic(version.stdout.splitlines()[0]) if version.stdout else 'FFmpeg'} "
                   f"{width}x{height} at {fps} fps")
            duration = expected_frames / fps
            self._nvenc_available = None
            hardware = self.check_nvenc_support()
            if not hardware:
                if self.use_hardware and self._probe_error:
                    report(self._probe_error)
                report("NVENC unavailable, using CPU" if self.use_hardware else "Hardware encoding disabled")

            for use_gpu in ([True, False] if hardware else [False]):
                if cancelled():
                    return False
                codec = "h264_nvenc" if use_gpu else "libx264"
                report(f"Encoding with {codec}")
                # Close the temporary handle before FFmpeg opens it on Windows.
                with tempfile.NamedTemporaryFile(dir=dest.parent, suffix=".mp4", delete=False) as tmp:
                    candidate = Path(tmp.name)
                try:
                    proc = self.start_encoding(
                        str(candidate), width, height, fps, audio_path, crf, preset,
                        cinematic=cinematic, duration=duration, use_gpu=use_gpu,
                    )
                    written = 0
                    try:
                        if process_callback:
                            process_callback(proc)
                        for frame in make_frames():
                            if cancelled():
                                return False
                            if not self.write_frame(proc, frame):
                                break
                            written += 1
                    finally:
                        if cancelled() and proc.poll() is None:
                            proc.kill()
                        ok = self.finish_encoding(proc)
                        if process_callback:
                            process_callback(None)
                    if cancelled():
                        return False
                    if not ok or written != expected_frames:
                        reason = _diagnostic(b"".join(proc._stderr_buf))
                        report(f"{codec} exit {proc.returncode}, {written}/{expected_frames} frames. "
                               f"{getattr(proc, '_pipe_error', '')} {reason}")
                    else:
                        try:
                            validate_video(candidate, self.ffmpeg_path, audio=bool(audio_path),
                                           duration=duration, size=(width, height), frames=expected_frames)
                        except ValueError as exc:
                            report(f"{codec} exit 0, output rejected: {exc}")
                        else:
                            if cancelled():
                                return False
                            candidate.replace(dest)
                            report(f"{codec} exit 0, verified {written} frames")
                            return True
                finally:
                    candidate.unlink(missing_ok=True)
                if use_gpu:
                    self._nvenc_available = False
                    report("NVENC failed. Retrying from frame zero on CPU (libx264).")
        except (OSError, RuntimeError, ValueError, subprocess.SubprocessError) as exc:
            report(f"Render failed: {_diagnostic(str(exc).encode('utf-8'))}")
        return False

    def encode_from_frames(
        self,
        frames: list[Image.Image],
        output_path: str,
        audio_path: Optional[str] = None,
        fps: int = 24,
        width: int = 1080,
        height: int = 1920,
        progress_callback: Optional[Callable[[str, int], None]] = None,
    ) -> bool:
        """Encode a list of PIL Images to an MP4 file.

        Args:
            frames: Ordered list of PIL Image frames to encode.
            output_path: Destination MP4 file path.
            audio_path: Optional audio file to mux in.
            fps: Output frame rate.
            width: Frame width (frames will be resized if mismatched).
            height: Frame height (frames will be resized if mismatched).
            progress_callback: Optional callable(stage: str, percent: int).

        Returns:
            True on success, False on failure.
        """
        if not frames:
            logger.error("encode_from_frames called with empty frame list.")
            return False

        total = len(frames)
        logger.info(
            "Encoding %d frames at %dx%d @%d fps → %s",
            total, width, height, fps, output_path,
        )

        if progress_callback:
            progress_callback("Rendering video", 0)

        def make_frames():
            for idx, frame in enumerate(frames):
                if progress_callback and idx % max(1, total // 20) == 0:
                    progress_callback("Rendering video", int(idx / total * 100))
                yield frame if frame.size == (width, height) else frame.resize((width, height), Image.LANCZOS)

        success = self.encode_stream(make_frames, output_path, width, height, fps, total, audio_path, crf=23)
        if progress_callback:
            progress_callback("Rendering video", 100 if success else -1)
        return success

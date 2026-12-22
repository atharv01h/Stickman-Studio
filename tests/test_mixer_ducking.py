"""Regression: music ducking graph must run on ffmpeg 4.x for mono voice and mono/stereo music."""
from __future__ import annotations

import os
import shutil
import sys
import tempfile
import unittest
import wave
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent / "src"))

from audio.mixer import AudioMixer

RATE = 44100


def _write_wav(path: Path, channels: int, seconds: float = 1.5) -> None:
    frames = int(RATE * seconds)
    with wave.open(str(path), "wb") as w:
        w.setnchannels(channels)
        w.setsampwidth(2)
        w.setframerate(RATE)
        # Constant non-zero sample keeps the file valid and audible-level without math.
        w.writeframes((b"\x00\x20" * channels) * frames)


@unittest.skipUnless(shutil.which("ffmpeg"), "ffmpeg not available")
class MixerDuckingTest(unittest.TestCase):
    def _mix(self, music_channels: int, with_sfx: bool) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            voice, music, sfx, out = (Path(tmp) / n for n in ("v.wav", "m.wav", "s.wav", "out.wav"))
            _write_wav(voice, 1)
            _write_wav(music, music_channels)
            _write_wav(sfx, 1)
            mixer = AudioMixer()
            ok = mixer.mix_audio(
                voice_path=str(voice),
                music_path=str(music),
                sfx_path=str(sfx) if with_sfx else None,
                output_path=str(out),
            )
            self.assertTrue(ok)
            self.assertGreater(mixer.get_duration(str(out)), 1.0)

    def test_relative_clip_paths_keep_narration(self):
        # The concat list lives in the system temp folder, outside the project.
        with tempfile.TemporaryDirectory(dir=".", prefix="Narration été ") as tmp:
            voice = Path(os.path.relpath(tmp)) / "speaker's voice.wav"
            out = voice.with_name("joined.wav")
            _write_wav(voice, 1, seconds=.5)
            self.assertTrue(AudioMixer().concatenate_audio([str(voice)] * 2, str(out)))
            with wave.open(str(out), "rb") as wav:
                self.assertEqual(wav.getnframes(), RATE)
                self.assertTrue(any(wav.readframes(RATE)))

    def test_mono_voice_stereo_music(self) -> None:
        self._mix(music_channels=2, with_sfx=False)

    def test_mono_voice_mono_music_with_sfx(self) -> None:
        self._mix(music_channels=1, with_sfx=True)


if __name__ == "__main__":
    unittest.main()

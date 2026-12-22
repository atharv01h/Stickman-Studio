# Created by Atharv Hatwar
"""
cis_pipeline.py - Full Production Pipeline for Cinematic Illustrated Stickman mode.
Coordinates:
  1. Semantic Storyboard Planning (cis_storyboard_planner)
  2. Scene Illustration (cis_scene_illustrator)
  3. Narration Synthesis (tts_manager)
  4. Manifest Generation (cis_manifest_builder)
  5. Autopilot Engine Rendering (node scripts/autopilot.mjs preview -> approve -> render)
  6. Automatic PIL + FFmpeg pipe fallback
"""

from __future__ import annotations

import copy
import json
import logging
import math
import os
import re
import shutil
import subprocess
import threading
import time
from pathlib import Path
from typing import Callable, Optional

from video.encoder import VideoEncoder, validate_video
from utils.app_paths import find_ffmpeg_binary, find_ffprobe_binary, get_install_dir

logger = logging.getLogger(__name__)

# Optional Autopilot Node.js engine (only when local repo script or env override exists)
_local_autopilot = get_install_dir() / "scripts" / "autopilot.mjs"
_env_autopilot_raw = os.environ.get("STICKMAN_AUTOPILOT_JS", "").strip()
_env_autopilot = Path(_env_autopilot_raw) if _env_autopilot_raw else None

if _local_autopilot.exists():
    AUTOPILOT_SCRIPT = _local_autopilot
    AUTOPILOT_DIR = _local_autopilot.parent.parent
elif _env_autopilot is not None and _env_autopilot.exists():
    AUTOPILOT_SCRIPT = _env_autopilot
    AUTOPILOT_DIR = _env_autopilot.parent.parent
else:
    AUTOPILOT_DIR = get_install_dir()
    AUTOPILOT_SCRIPT = AUTOPILOT_DIR / "scripts" / "autopilot.mjs"

FFMPEG_DIR = r"C:\ffmpeg\bin"


def _resolve_ffmpeg_bin() -> str:
    """Resolve bundled ./ffmpeg/ffmpeg.exe, system PATH ffmpeg, or C:/ffmpeg/bin/ffmpeg.exe."""
    return find_ffmpeg_binary()


def _get_env_with_ffmpeg() -> dict[str, str]:
    """Ensure ffmpeg/ffprobe from install dir or C:/ffmpeg/bin is in PATH for subprocesses with GPU NVENC enabled."""
    env = os.environ.copy()
    current_path = env.get("PATH", "")
    repo_ffmpeg = get_install_dir() / "ffmpeg"
    if repo_ffmpeg.exists() and str(repo_ffmpeg).lower() not in current_path.lower():
        current_path = f"{repo_ffmpeg};{current_path}"
    if FFMPEG_DIR.lower() not in current_path.lower() and os.path.exists(FFMPEG_DIR):
        current_path = f"{FFMPEG_DIR};{current_path}"
    env["PATH"] = current_path

    env["FFMPEG"] = find_ffmpeg_binary()
    env["FFPROBE"] = find_ffprobe_binary(env["FFMPEG"])
    env["USE_NVENC"] = "1"
    return env


def _notify_progress(cb: Optional[Callable], stage: str, pct: int) -> None:
    if not cb:
        return
    try:
        cb(stage, pct)
    except TypeError:
        try:
            cb(pct)
        except Exception:
            pass
    except Exception:
        pass


def _log(cb: Optional[Callable], msg: str) -> None:
    logger.info(msg)
    if cb:
        try:
            cb(msg)
        except Exception:
            pass


def _get_audio_duration(wav_path: str) -> float:
    """Return WAV duration in seconds using ffprobe for bit-exact match with autopilot.mjs."""
    ffprobe_bin = find_ffprobe_binary(_resolve_ffmpeg_bin())
    if os.path.exists(ffprobe_bin):
        try:
            res = subprocess.run(
                [ffprobe_bin, "-v", "quiet", "-print_format", "json", "-show_format", wav_path],
                capture_output=True,
                timeout=10,
                creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
            )
            if res.returncode == 0:
                data = json.loads(res.stdout)
                dur_str = data.get("format", {}).get("duration")
                if dur_str:
                    return float(dur_str)
        except Exception:
            pass

    try:
        import wave
        with wave.open(wav_path, "rb") as wf:
            frames = wf.getnframes()
            rate = wf.getframerate()
            if rate > 0:
                return round(frames / float(rate), 3)
    except Exception:
        pass
    try:
        size = Path(wav_path).stat().st_size
        return round(size / (22050 * 2), 2)
    except Exception:
        return 30.0


def _write_silent_wav(path: str, duration_seconds: float) -> None:
    """Write a valid silent 16-bit mono 22050 Hz WAV file."""
    import struct
    sample_rate = 22050
    n_samples = int(sample_rate * max(1.0, duration_seconds))
    data_size = n_samples * 2

    with open(path, "wb") as f:
        f.write(b"RIFF")
        f.write(struct.pack("<I", 36 + data_size))
        f.write(b"WAVE")
        f.write(b"fmt ")
        f.write(struct.pack("<I", 16))
        f.write(struct.pack("<H", 1))
        f.write(struct.pack("<H", 1))
        f.write(struct.pack("<I", sample_rate))
        f.write(struct.pack("<I", sample_rate * 2))
        f.write(struct.pack("<H", 2))
        f.write(struct.pack("<H", 16))
        f.write(b"data")
        f.write(struct.pack("<I", data_size))
        f.write(b"\x00" * data_size)


class CISPipeline:
    """Orchestrates the entire Cinematic Illustrated Stickman video creation pipeline."""

    def __init__(
        self,
        llm_manager=None,
        tts_manager=None,
        output_dir: str = "output",
        temp_dir: str = "temp",
    ) -> None:
        self.llm_manager = llm_manager
        self.tts_manager = tts_manager
        self.output_dir = Path(output_dir)
        self.temp_dir = Path(temp_dir)
        self._cancel_event = threading.Event()
        self._active_proc: Optional[subprocess.Popen] = None
        self.last_script_used: str = ""
        self.last_scenes_used: list[dict] = []

    def cancel(self) -> None:
        self._cancel_event.set()
        if self._active_proc:
            try:
                self._active_proc.kill()
            except Exception:
                pass

    def _cancelled(self) -> bool:
        return self._cancel_event.is_set()

    def generate_video(
        self,
        params: dict,
        progress_callback: Optional[Callable] = None,
        log_callback: Optional[Callable] = None,
    ) -> Optional[str]:
        """Run full CIS video generation workflow."""
        self._cancel_event.clear()
        t_start = time.time()

        topic = str(params.get("topic", "untitled")).strip() or "untitled"
        script = str(params.get("script", "")).strip()
        script_mode = str(params.get("script_mode", "use_as_is"))
        duration = max(5, int(params.get("duration", 30)))
        voice_id = str(params.get("voice_id", "af_heart"))
        raw_speed = params.get("voice_speed", 1.0)
        auto_voice_speed = bool(
            params.get("auto_voice_speed", False)
            or params.get("cis_auto_speed", False)
            or (isinstance(raw_speed, str) and raw_speed.strip().lower() == "auto")
        )
        try:
            voice_speed = 1.0 if (isinstance(raw_speed, str) and raw_speed.strip().lower() == "auto") else float(raw_speed)
        except (TypeError, ValueError):
            voice_speed = 1.0
        fmt = str(params.get("format", "9:16"))
        preview_mode = bool(params.get("preview_mode", False))
        raw_accent = params.get("cis_accent_color")
        accent_color = None if (not raw_accent or str(raw_accent).lower() == "auto") else str(raw_accent)
        visual_style = str(params.get("cis_visual_style", "auto") or "auto")
        raw_illus = str(params.get("cis_illustration_mode", "pil") or "pil").lower()
        use_lcm_flag = bool(params.get("use_lcm", False))
        illus_mode = "lcm" if (use_lcm_flag or raw_illus == "lcm") else "pil"
        scene_density = str(params.get("cis_scene_density", "balanced"))
        enable_cta = bool(params.get("cis_enable_cta", False))
        cta_text = str(params.get("cis_cta_text", "") or "").strip()
        cta_audio_text = str(params.get("cis_cta_audio_text", "") or "").strip()
        music_path = params.get("music_path") or params.get("custom_music_path") or None
        music_vol = float(params.get("music_volume", 0.12))
        sfx_vol = float(params.get("sfx_volume", 0.50))

        slug = re.sub(r"[^a-z0-9]+", "-", topic.lower())[:36].strip("-") or "cis-video"
        job_dir = self.output_dir / f"{slug}_{int(time.time())}"
        if job_dir.exists():
            job_dir = self.output_dir / f"{slug}_{time.time_ns()}"
        job_dir.mkdir(parents=True, exist_ok=False)
        assets_dir = job_dir / "assets" / "scenes"
        assets_dir.mkdir(parents=True, exist_ok=True)

        _log(log_callback, f"✦ Starting Cinematic Illustrated Stickman generation: '{topic}'")

        # ------------------------------------------------------------------
        # 0. Script Resolution (Auto-generate or Improve if needed)
        # ------------------------------------------------------------------
        vs = params.get("voice_settings") or {}
        is_dial = bool(params.get("dialogue_mode", False) or vs.get("dialogue_mode", False))
        s1 = vs.get("speaker1", {})
        s2 = vs.get("speaker2", {})
        spk1_name = s1.get("name", "Alex")
        spk2_name = s2.get("name", "Maya")
        addr_names = bool(vs.get("address_by_name", True))

        if not script or script_mode == "auto_generate":
            _log(log_callback, f"Auto-generating narration script for topic: '{topic}'…")
            _notify_progress(progress_callback, "Understanding script", 3)
            try:
                import random
                gen_seed = (int(time.time() * 1000) ^ random.randint(1, 999999)) & 0x7FFFFFFF
                from engine.inbuilt_ai_director import InbuiltAIDirector
                script = InbuiltAIDirector.generate_script(
                    topic=topic,
                    duration=duration,
                    dialogue_mode=is_dial,
                    name1=spk1_name,
                    name2=spk2_name,
                    address_by_name=addr_names,
                    style=visual_style,
                    seed=gen_seed,
                )
            except Exception as exc:
                _log(log_callback, f"Inbuilt AI Director note: {exc}")
                from engine.scene_planner import ScenePlanner
                sp = ScenePlanner(llm_manager=self.llm_manager)
                script = sp.generate_script(
                    topic=topic,
                    duration=duration,
                    style="cis_illustrated",
                    dialogue_mode=is_dial,
                    name1=spk1_name,
                    name2=spk2_name,
                    address_by_name=addr_names,
                )

            self.last_script_used = script
            _log(log_callback, f"Script ready: {len(script.split())} words.")
        elif script_mode == "improve":
            _log(log_callback, "Polishing narration script…")
            _notify_progress(progress_callback, "Understanding script", 4)
            try:
                from engine.inbuilt_ai_director import InbuiltAIDirector
                script = InbuiltAIDirector.improve_script(
                    script=script,
                    target_duration=duration,
                    dialogue_mode=is_dial,
                    name1=spk1_name,
                    name2=spk2_name,
                    address_by_name=addr_names,
                )
            except Exception as exc:
                _log(log_callback, f"Script improve note: {exc}")
                from engine.scene_planner import ScenePlanner
                sp = ScenePlanner(llm_manager=self.llm_manager)
                script = sp.improve_script(script=script, topic=topic, style="cis_illustrated", duration=duration)
            self.last_script_used = script

        _notify_progress(progress_callback, "Planning scenes", 10)
        if self._cancelled():
            return None

        # ------------------------------------------------------------------
        # 1. Plan Storyboard
        # ------------------------------------------------------------------
        preplanned = params.get("preplanned_scenes")
        if isinstance(preplanned, list) and len(preplanned) > 0:
            storyboard = [dict(sc) for sc in preplanned]
        else:
            from engine.cis_storyboard_planner import CISStoryboardPlanner
            planner = CISStoryboardPlanner(llm_manager=self.llm_manager)
            storyboard = planner.plan(
                script=script,
                topic=topic,
                accent_color=accent_color,
                scene_density=scene_density,
                enable_cta=enable_cta,
                cta_text=cta_text,
                cta_audio_text=cta_audio_text,
                visual_style=visual_style,
                name1=(params.get("speaker1") or {}).get("name", "Alex"),
                name2=(params.get("speaker2") or {}).get("name", "Maya"),
            )

        if not storyboard:
            _log(log_callback, "Error: Storyboard planner produced no scenes.")
            return None

        from engine.scene_contract import validate_scene
        storyboard = [validate_scene(sc, "cis", index=i) for i, sc in enumerate(storyboard)]
        chosen_vs = storyboard[0].get("visual_style", "B1")
        _log(log_callback, f"Planned {len(storyboard)} scenes (Style={chosen_vs}, Genre={storyboard[0].get('video_profile')}):")
        for sc in storyboard:
            _log(log_callback, f"  Scene {sc['scene_id']}: [{sc.get('choreography')}/{sc.get('layout_mode')}] {sc['scene_title']} — {sc['scene_subtitle']}")

        _notify_progress(progress_callback, "Creating animations", 15)
        if self._cancelled():
            return None

        # ------------------------------------------------------------------
        # 2. Render Scene Illustrations (100% Offline / Free)
        # ------------------------------------------------------------------
        from engine.cis_scene_illustrator import CISSceneIllustrator
        _log(
            log_callback,
            "Illustration engine: ✨ LCM DreamShaper AI (Diffusion Backdrops)"
            if illus_mode == "lcm"
            else "Illustration engine: ✏️ Procedural Vector AI (B1/B3)",
        )
        illustrator = CISSceneIllustrator(mode=illus_mode, aspect_ratio=fmt)

        from engine.visual_direction import Direction, cis_preview
        direction = Direction(params, "cis", lambda message: _log(log_callback, message))
        if illus_mode == "lcm":
            direction.retries = 0  # Never reload a diffusion model for a diversity retry.
        scene_png_paths: list[str] = []
        total_scenes = len(storyboard)
        try:
            for i, sc in enumerate(storyboard):
                if self._cancelled():
                    return None
                sid = sc.get("scene_id", i + 1)
                title_slug = "".join(c if c.isalnum() else "_" for c in sc["scene_title"].lower()[:14])
                out_png = str(assets_dir / f"scene{sid:02d}_{title_slug}.png")
                if direction.enabled:
                    def illustrate(candidate):
                        if not illustrator.illustrate(candidate, out_png):
                            raise RuntimeError(f"Illustration failed for scene {sid}")
                    def preview(candidate):
                        illustrate(candidate)
                        return cis_preview(candidate, out_png, direction.size, fmt)
                    chosen = direction.choose(sc, preview, self._cancelled, restore=illustrate)
                    if chosen is None or self._cancelled():
                        return None
                    storyboard[i] = chosen
                elif not illustrator.illustrate(sc, out_png):
                    raise RuntimeError(f"Illustration failed for scene {sid}")
                scene_png_paths.append(out_png)
                pct = 15 + int(35 * (i + 1) / total_scenes)
                _notify_progress(progress_callback, "Creating animations", pct)
            if direction.enabled and direction.last_frames:
                from engine.visual_critic import VisualCritic
                from engine.quality_control import QualityControlValidator
                critic_rep = VisualCritic.review_storyboard(
                    storyboard, frames_by_scene=direction.last_frames,
                    llm_manager=getattr(self, "llm_manager", None),
                )
                QualityControlValidator.last_critic_report = critic_rep
                _log(
                    log_callback,
                    f"[VisualCritic] mode={critic_rep['evaluation_mode']} "
                    f"score={critic_rep['overall_score']}/100 warnings={len(critic_rep['warnings'])}",
                )
                direction.last_frames.clear()
            self.last_scenes_used = copy.deepcopy(storyboard)
        finally:
            if illus_mode == "lcm":
                try:
                    from engine.lcm_image_engine import LCMImageEngine
                    LCMImageEngine.unload_model()
                except Exception:
                    pass

        _notify_progress(progress_callback, "Generating narration", 52)
        if self._cancelled():
            return None

        # ------------------------------------------------------------------
        # 3. TTS Voice Synthesis (with 0ms Audio-Visual Drift Lockstep)
        # ------------------------------------------------------------------
        from engine.timeline_manager import CentralTimelineManager
        from audio.mixer import AudioMixer

        ffmpeg_bin = _resolve_ffmpeg_bin()
        audio_mixer = AudioMixer(ffmpeg_path=ffmpeg_bin)
        timeline_mgr = CentralTimelineManager(fps=30)
        timeline_mgr.register_scenes(storyboard)

        full_narration = " ".join(sc.get("narration", "") for sc in storyboard).strip()
        narration_wav = str(job_dir / "narration.wav")
        tts_scenes_dir = job_dir / "tts_scenes"
        tts_scenes_dir.mkdir(parents=True, exist_ok=True)
        video_profile = str(storyboard[0].get("video_profile", "balanced")) if storyboard else "balanced"

        effective_speed = voice_speed
        if auto_voice_speed:
            try:
                from tts.tts_manager import compute_auto_voice_speed
                effective_speed = compute_auto_voice_speed(
                    full_narration,
                    target_duration=float(duration),
                    video_profile=video_profile,
                )
                _log(log_callback, f"Auto Voice Speed selected: {effective_speed:.2f}x (genre={video_profile}, target={duration}s)")
            except Exception as exc:
                _log(log_callback, f"Auto speed note: {exc}")

        is_dialogue = bool(params.get("dialogue_mode", False)) or any(sc.get("speaker") == 2 for sc in storyboard)
        s1_cfg = dict(params.get("speaker1", {}))
        s2_cfg = dict(params.get("speaker2", {}))
        if auto_voice_speed:
            s1_cfg["speed"] = float(effective_speed or 1.0)
            s2_cfg["speed"] = float(effective_speed or 1.0)
        else:
            s1_cfg["speed"] = float(s1_cfg.get("speed") or voice_speed or 1.0)
            s2_cfg["speed"] = float(s2_cfg.get("speed") or voice_speed or 1.0)
        n1 = str(s1_cfg.get("name", "Alex") or "Alex").strip()
        n2 = str(s2_cfg.get("name", "Maya") or "Maya").strip()
        master_audio = bool(params.get("acoustic_mastering", True))

        from utils.security_utils import strip_speaker_prefix

        total_scenes_count = len(storyboard)
        _log(log_callback, f"Synthesizing voice narration beat-by-beat for {total_scenes_count} scenes (Dialogue={is_dialogue})…")

        for b_idx, sc in enumerate(storyboard):
            if self._cancelled():
                return None

            raw_text = sc.get("narration", "").strip()
            clean_text = strip_speaker_prefix(raw_text, name1=n1, name2=n2)

            spk = sc.get("speaker", 1)
            spk_name = str(sc.get("speaker_name", n1 if spk == 1 else n2))

            if is_dialogue and (spk == 2 or spk_name.lower() in (n2.lower(), "maya", "female")):
                eff_voice = s2_cfg.get("voice_id") or "blend:female_warm"
                eff_spd = float(s2_cfg.get("speed") or effective_speed or 1.0)
                eff_pitch = float(s2_cfg.get("pitch", 0.0))
            elif is_dialogue:
                eff_voice = s1_cfg.get("voice_id") or "blend:male_introspective"
                eff_spd = float(s1_cfg.get("speed") or effective_speed or 1.0)
                eff_pitch = float(s1_cfg.get("pitch", 0.0))
            else:
                eff_voice = voice_id or "af_heart"
                eff_spd = effective_speed
                eff_pitch = float(params.get("voice_pitch", 0.0))

            scene_wav = str(tts_scenes_dir / f"scene_{b_idx:03d}.wav")
            synth_ok = False
            a_dur = 0.0

            if clean_text and self.tts_manager:
                try:
                    synth_path = self.tts_manager.synthesize(
                        text=clean_text,
                        voice_id=eff_voice,
                        speed=eff_spd,
                        pitch=eff_pitch,
                        output_path=scene_wav,
                    )
                    if synth_path and os.path.exists(synth_path):
                        synth_ok = True
                        if hasattr(self.tts_manager, "trim_silence"):
                            self.tts_manager.trim_silence(synth_path, synth_path, head_pad=0.030, tail_pad=0.060)
                        a_dur = _get_audio_duration(synth_path)
                except Exception as exc:
                    _log(log_callback, f"Scene {b_idx+1} TTS note: {exc}")

            if not synth_ok:
                a_dur = self.tts_manager.estimate_duration(clean_text, eff_spd) if (clean_text and self.tts_manager) else 0.0

            timeline_mgr.record_audio(
                b_idx,
                scene_wav if synth_ok else None,
                a_dur,
                clean_text=clean_text or raw_text,
            )

            pct = 52 + int(8 * (b_idx + 1) / total_scenes_count)
            _notify_progress(progress_callback, "Generating narration", pct)

        # Authoritative Central Timeline Calculation (0ms drift, comfortable 2.2s minimum scene hold)
        total_timeline_dur = timeline_mgr.compute_timeline(default_gap=0.12, min_scene_duration=2.2)

        # Assemble Master Narration Track (lockstep beat-for-beat with breathing micro-gaps)
        track_built = timeline_mgr.build_synchronized_audio_track(
            output_path=narration_wav,
            audio_mixer=audio_mixer,
            temp_dir=job_dir / "silence",
        )

        if not track_built or not Path(narration_wav).exists():
            if any(beat.audio_path for beat in timeline_mgr.beats):
                _log(log_callback, "Could not assemble recorded narration. Check the FFmpeg audio log.")
                return None
            _log(log_callback, "Warning: Synchronized audio track build fallback; creating silent track.")
            _write_silent_wav(narration_wav, max(2.0, total_timeline_dur))

        if master_audio and Path(narration_wav).exists() and self.tts_manager and hasattr(self.tts_manager, "apply_acoustic_mastering"):
            try:
                self.tts_manager.apply_acoustic_mastering(narration_wav, narration_wav)
            except Exception as exc:
                _log(log_callback, f"Acoustic mastering note: {exc}")

        narration_duration = _get_audio_duration(narration_wav)
        # Ensure the final scene's end aligns exactly with narration_wav duration
        if storyboard and narration_duration > 0:
            last_start = float(storyboard[-1].get("_audio_start", 0.0))
            storyboard[-1]["duration"] = max(0.5, round(narration_duration - last_start, 3))
            storyboard[-1]["_scene_end_time"] = round(narration_duration, 3)

        _log(log_callback, f"Audio track ready: {narration_duration:.2f}s locked across {len(storyboard)} scenes (0ms drift).")

        _notify_progress(progress_callback, "Adding captions", 65)
        if self._cancelled():
            return None

        # ------------------------------------------------------------------
        # 4. Sound Effects (SFX) & Background Music
        # ------------------------------------------------------------------
        sfx_dir = job_dir / "assets" / "sfx"
        sfx_dir.mkdir(parents=True, exist_ok=True)
        final_voice_track = narration_wav
        has_mixed_sfx = False

        if sfx_vol > 0.01:
            try:
                from audio.sfx_synth import SFXSynth
                sfx_synth = SFXSynth()
                sfx_cache: dict[str, str] = {}

                def _get_sfx(kind: str) -> Optional[str]:
                    if kind not in sfx_cache:
                        p = str(sfx_dir / f"sfx_{kind}.wav")
                        if sfx_synth.generate_sfx(kind, p):
                            sfx_cache[kind] = p
                    return sfx_cache.get(kind)

                raw_sfx_events: list[dict] = []
                for s_i, sc in enumerate(storyboard):
                    s_start = float(sc.get("_audio_start", 0.0))
                    sc_dur = float(sc.get("duration", 3.0))
                    choreo = str(sc.get("choreography", "")).lower()
                    narr_text = str(sc.get("narration", "")).lower()
                    words_set = set(re.findall(r"[a-z']+", narr_text))

                    # Transition sound sweep
                    if s_i > 0:
                        trans_sfx = _get_sfx("whoosh" if s_i % 2 == 1 else "chime_soft")
                        if trans_sfx:
                            raw_sfx_events.append({"path": trans_sfx, "time": s_start, "volume": sfx_vol * 0.35})

                    # Choreography-specific action sound effect
                    ch_sfx: Optional[str] = None
                    if "rocket" in choreo:
                        ch_sfx = _get_sfx("rocket_whoosh")
                    elif any(k in choreo for k in ("terminal", "code", "tech", "laptop")):
                        ch_sfx = _get_sfx("keyboard_typing")
                    elif any(k in choreo for k in ("crypto", "compound", "money", "wealth", "asset")):
                        ch_sfx = _get_sfx("cash_register")
                    elif any(k in choreo for k in ("gym", "dumbbell", "lift")):
                        ch_sfx = _get_sfx("taiko_hit")
                    elif any(k in choreo for k in ("stoic", "pillar", "statue")):
                        ch_sfx = _get_sfx("dramatic_boom")
                    elif any(k in choreo for k in ("spark", "idea", "lightbulb", "brain")):
                        ch_sfx = _get_sfx("chime_idea")
                    elif any(k in choreo for k in ("phone", "trap", "notification")):
                        ch_sfx = _get_sfx("notification")
                    elif any(k in choreo for k in ("puzzle", "domino", "clock", "gear")):
                        ch_sfx = _get_sfx("click")
                    elif any(k in choreo for k in ("staircase", "step", "walk")):
                        ch_sfx = _get_sfx("footstep")
                    elif any(k in choreo for k in ("celebrat", "triumph")):
                        ch_sfx = _get_sfx("applause_cheer")
                    elif any(k in choreo for k in ("scale", "balance", "two_path")):
                        ch_sfx = _get_sfx("whoosh")
                    elif any(k in choreo for k in ("magic", "star", "sparkle")):
                        ch_sfx = _get_sfx("magic_sparkle")

                    if ch_sfx:
                        raw_sfx_events.append({"path": ch_sfx, "time": s_start + min(0.35, sc_dur * 0.20), "volume": sfx_vol * 0.45})

                    # Keyword prop sounds
                    if any(w in words_set for w in ("money", "dollar", "wealth", "cash", "invest")) and "crypto" not in choreo:
                        p_coin = _get_sfx("coin_clink")
                        if p_coin:
                            raw_sfx_events.append({"path": p_coin, "time": s_start + min(0.40, sc_dur * 0.35), "volume": sfx_vol * 0.40})
                    elif any(w in words_set for w in ("alarm", "warning", "danger", "alert")):
                        p_bell = _get_sfx("ding_bell")
                        if p_bell:
                            raw_sfx_events.append({"path": p_bell, "time": s_start + min(0.40, sc_dur * 0.35), "volume": sfx_vol * 0.42})
                    elif any(w in words_set for w in ("idea", "realize", "discover", "secret")) and "spark" not in choreo:
                        p_idea = _get_sfx("chime_idea")
                        if p_idea:
                            raw_sfx_events.append({"path": p_idea, "time": s_start + min(0.45, sc_dur * 0.35), "volume": sfx_vol * 0.45})

                if raw_sfx_events:
                    comp_sfx_wav = str(job_dir / "assets" / "audio" / "composite_sfx.wav")
                    Path(comp_sfx_wav).parent.mkdir(parents=True, exist_ok=True)
                    if audio_mixer.build_composite_sfx_track(raw_sfx_events, narration_duration, comp_sfx_wav):
                        voice_sfx_wav = str(job_dir / "assets" / "audio" / "voice_with_sfx.wav")
                        if audio_mixer.mix_audio(
                            voice_path=narration_wav,
                            music_path=None,
                            sfx_path=comp_sfx_wav,
                            output_path=voice_sfx_wav,
                            voice_volume=1.0,
                            music_volume=0.0,
                            sfx_volume=1.0,
                        ):
                            final_voice_track = voice_sfx_wav
                            has_mixed_sfx = True
                            _log(log_callback, f"Auto-synced {len(raw_sfx_events)} procedural sound effects into audio track.")
            except Exception as sfx_err:
                _log(log_callback, f"SFX note: {sfx_err}")

        music_style = str(params.get("music_style", "ambient") or "ambient").lower()
        if not music_path and music_vol > 0.01 and music_style != "none":
            score_wav = str(job_dir / "assets" / "audio" / "ambient_score.wav")
            try:
                if music_style not in ("auto", "ambient", "default"):
                    from audio.music_synth import MusicSynth
                    msynth = MusicSynth()
                    if msynth.generate_music(music_style, min(16.0, max(6.0, narration_duration)), score_wav):
                        music_path = score_wav
                        _log(log_callback, f"Synthesized '{music_style}' background score.")
                if not music_path:
                    from engine.cis_manifest_builder import generate_ambient_score
                    if generate_ambient_score(score_wav, duration=narration_duration):
                        music_path = score_wav
                        _log(log_callback, "Synthesized reference-grade introspective background score.")
            except Exception as exc:
                _log(log_callback, f"Ambient score note: {exc}")

        from engine.cis_manifest_builder import build_manifest
        manifest_path = build_manifest(
            scenes=storyboard,
            scene_png_paths=scene_png_paths,
            narration_wav_path=final_voice_track,
            narration_duration=narration_duration,
            music_path=music_path,
            output_project_dir=str(job_dir),
            aspect_ratio=fmt,
            music_gain=music_vol,
            contains_sfx=has_mixed_sfx,
            resolution=str(params.get("resolution", "1080p")),
        )
        _log(log_callback, f"Manifest written to {manifest_path}")

        _notify_progress(progress_callback, "Rendering video", 72)
        if self._cancelled():
            return None

        # ------------------------------------------------------------------
        # 5. Render Video via Autopilot Engine -> Pure-Python Manifest Renderer -> Ken Burns fallback
        # ------------------------------------------------------------------
        output_mp4: Optional[str] = None
        use_autopilot = AUTOPILOT_SCRIPT.exists() and shutil.which("node") is not None

        use_hardware = bool(params.get("use_hardware_encoding", True))
        if use_autopilot:
            _log(log_callback, "Executing Autopilot rendering engine…")
            output_mp4 = self._render_autopilot(
                manifest_path, job_dir, log_callback, progress_callback, preview_mode=preview_mode
            )

            if output_mp4:
                try:
                    meta = json.loads(Path(manifest_path).read_text(encoding="utf-8"))
                    preview = Path(output_mp4).name == "preview.mp4"
                    validate_video(Path(output_mp4), ffmpeg_bin, audio=True,
                                   duration=min(20, narration_duration) if preview else narration_duration,
                                   size=None if preview else (meta["width"], meta["height"]))
                except (OSError, ValueError, subprocess.SubprocessError) as exc:
                    _log(log_callback, f"Autopilot video rejected: {exc}")
                    Path(output_mp4).unlink(missing_ok=True)
                    output_mp4 = None

            # The external renderer owns these files and can exit before muxing.
            if not output_mp4:
                for failed_name in ("film.mp4", "preview.mp4"):
                    (job_dir / "output" / failed_name).unlink(missing_ok=True)

        if self._cancelled():
            return None
        if not output_mp4:
            fallback_audio = final_voice_track
            if music_path and os.path.exists(music_path) and music_vol > 0.01:
                master_audio_wav = str(job_dir / "assets" / "audio" / "master_audio.wav")
                try:
                    if audio_mixer.mix_audio(
                        voice_path=final_voice_track,
                        music_path=music_path,
                        sfx_path=None,
                        output_path=master_audio_wav,
                        voice_volume=1.0,
                        music_volume=music_vol,
                        sfx_volume=0.0,
                    ):
                        fallback_audio = master_audio_wav
                except Exception as mix_err:
                    _log(log_callback, f"Music mix fallback note: {mix_err}")

            # Primary offline animated compositor: executes manifest keyframed layers directly in Python!
            _log(log_callback, "Executing Native Python Multi-Sprite Manifest Renderer…")
            from engine.cis_manifest_renderer import CISManifestRenderer
            brand_kit = {
                "handle": str(params.get("brand_handle", "")),
                "watermark_enabled": bool(params.get("brand_watermark_enabled", False)),
                "watermark_opacity": float(params.get("brand_watermark_opacity", 0.65)),
                "primary_color": str(params.get("brand_primary_color", "#7C3AED")),
            }
            output_mp4 = CISManifestRenderer.render_from_manifest(
                manifest_path=manifest_path,
                audio_path=fallback_audio,
                output_mp4=str(job_dir / "output_film.mp4"),
                ffmpeg_bin=ffmpeg_bin,
                use_hardware=use_hardware,
                process_callback=lambda proc: setattr(self, "_active_proc", proc),
                caption_style=str(params.get("caption_style") or "bold_social"),
                caption_font_size=int(params.get("caption_font_size", 38)),
                caption_position=str(params.get("caption_position") or "bottom"),
                brand_kit=brand_kit,
                cancel_check=self._cancelled,
                progress_callback=progress_callback,
                log_callback=log_callback,
            )

            if self._cancelled():
                return None
            if not output_mp4:
                _log(log_callback, "Manifest renderer returned no video; trying Ken Burns static fallback…")
                output_mp4 = self._render_ffmpeg_fallback(
                    storyboard=storyboard,
                    scene_png_paths=scene_png_paths,
                    narration_wav=fallback_audio,
                    use_hardware=use_hardware,
                    duration=narration_duration,
                    job_dir=job_dir,
                    log_callback=log_callback,
                    manifest_path=manifest_path,
                    aspect_ratio=fmt,
                    resolution=str(params.get("resolution", "1080p")),
                )

        if output_mp4 and not self._cancelled():
            if bool(params.get("auto_export_srt", True)):
                try:
                    with open(manifest_path, "r", encoding="utf-8") as mf:
                        cues = json.load(mf).get("captions", [])
                    if cues:
                        from captions.generator import CaptionGenerator
                        srt_path = str(Path(output_mp4).with_suffix(".srt"))
                        if CaptionGenerator.export_srt(cues, srt_path):
                            _log(log_callback, f"Exported companion SRT subtitles: {srt_path}")
                except Exception as exc:
                    _log(log_callback, f"SRT export note: {exc}")
            elapsed = round(time.time() - t_start, 1)
            file_size_mb = round(Path(output_mp4).stat().st_size / (1024 * 1024), 2)
            _log(log_callback, f"✓ Cinematic Illustrated video created successfully in {elapsed}s: {output_mp4} ({file_size_mb} MB)")
            if not preview_mode and not self._cancelled():
                direction.finish()
            _notify_progress(progress_callback, "Complete", 100)
            return output_mp4

        _log(log_callback, "Error: Final video file could not be produced.")
        return None

    def _render_autopilot(
        self,
        manifest_path: str,
        job_dir: Path,
        log_callback: Optional[Callable],
        progress_callback: Optional[Callable],
        preview_mode: bool = False,
    ) -> Optional[str]:
        """Run autopilot render cycle (preview only if preview_mode, else preview -> approve -> render)."""
        manifest_abs = str(Path(manifest_path).resolve())
        env = _get_env_with_ffmpeg()
        cwd = str(AUTOPILOT_DIR)

        try:
            # Phase 1: Preview (20s)
            _log(log_callback, "Autopilot Phase 1: Generating preview…")
            _notify_progress(progress_callback, "Rendering video", 78)
            p1 = subprocess.run(
                ["node", str(AUTOPILOT_SCRIPT), "preview", manifest_abs, "--seconds", "20"],
                capture_output=True,
                text=True,
                env=env,
                cwd=cwd,
                timeout=180,
            )
            if p1.returncode != 0:
                _log(log_callback, f"Autopilot preview warning: {p1.stderr[-300:]}")

            preview_mp4 = job_dir / "output" / "preview.mp4"
            if preview_mode:
                if p1.returncode == 0 and preview_mp4.exists():
                    return str(preview_mp4)
                _log(log_callback, "Preview output not found, falling back to full pipeline…")

            # Phase 2: Approve
            _log(log_callback, "Autopilot Phase 2: Approving production ledger…")
            p2 = subprocess.run(
                ["node", str(AUTOPILOT_SCRIPT), "approve", manifest_abs, "--note", "Automated production approval"],
                capture_output=True,
                text=True,
                env=env,
                cwd=cwd,
                timeout=30,
            )
            if p2.returncode != 0:
                _log(log_callback, f"Autopilot approve warning: {p2.stderr[-300:]}")

            # Phase 3: Full Film Render
            _log(log_callback, "Autopilot Phase 3: Rendering full cinematic film…")
            _notify_progress(progress_callback, "Rendering video", 88)
            p3 = subprocess.run(
                ["node", str(AUTOPILOT_SCRIPT), "render", manifest_abs],
                capture_output=True,
                text=True,
                env=env,
                cwd=cwd,
                timeout=900,
            )
            if p3.returncode != 0:
                _log(log_callback, f"Autopilot render warning: {p3.stderr[-400:]}")

            # Check rendered file
            film_mp4 = job_dir / "output" / "film.mp4"
            if p3.returncode == 0 and film_mp4.exists():
                return str(film_mp4)

            if preview_mode and p1.returncode == 0 and preview_mp4.exists():
                return str(preview_mp4)

            _log(log_callback, "Autopilot full film not generated, falling back to direct compositing…")
            return None

        except Exception as exc:
            _log(log_callback, f"Autopilot execution exception: {exc}")

        return None

    def _render_ffmpeg_fallback(
        self,
        storyboard: list[dict],
        scene_png_paths: list[str],
        narration_wav: str,
        duration: float,
        job_dir: Path,
        log_callback: Optional[Callable],
        manifest_path: Optional[str] = None,
        aspect_ratio: str = "9:16",
        resolution: str = "1080p",
        use_hardware: bool = True,
    ) -> Optional[str]:
        """Direct fallback: streams frames through FFmpeg with Ken Burns zoom and synchronized subtitles."""
        ffmpeg_bin = _resolve_ffmpeg_bin()
        if not os.path.exists(ffmpeg_bin) and shutil.which(ffmpeg_bin) is None:
            return None

        out_mp4 = str(job_dir / "output_film.mp4")
        fps = 24
        is_720 = "720" in str(resolution or "").lower()
        if aspect_ratio == "16:9":
            w, h = (1280, 720) if is_720 else (1920, 1080)
        elif aspect_ratio == "1:1":
            w, h = (720, 720) if is_720 else (1080, 1080)
        else:
            w, h = (720, 1280) if is_720 else (1080, 1920)

        # Load exact scene durations and timed captions from manifest
        captions: list[dict] = []
        scene_durations: list[float] = []
        if manifest_path and os.path.exists(manifest_path):
            try:
                with open(manifest_path, "r", encoding="utf-8") as f:
                    manifest_data = json.load(f)
                cues = manifest_data.get("captions", [])
                if isinstance(cues, list):
                    captions = [cue for cue in cues if isinstance(cue, dict)]
                shots = manifest_data.get("shots", [])
                if shots and len(shots) == len(storyboard):
                    scene_durations = [round(max(0.5, float(sh.get("end", 0.0)) - float(sh.get("start", 0.0))), 3) for sh in shots]
            except Exception as exc:
                logger.warning("Could not read manifest in FFmpeg fallback: %s", exc)

        if not scene_durations:
            has_timings = bool(storyboard) and all(sc.get("_audio_duration") is not None for sc in storyboard)
            if has_timings:
                scene_durations = [max(1.0, float(sc.get("_audio_duration", 2.0)) + float(sc.get("_silence_gap", 0.12))) for sc in storyboard]
            else:
                total_w = sum(len(sc.get("narration", "").split()) for sc in storyboard) or 1
                scene_durations = [
                    max(2.0, duration * len(sc.get("narration", "").split()) / total_w)
                    for sc in storyboard
                ]

        if not storyboard or len(scene_png_paths) != len(storyboard) or not all(
            png and Path(png).is_file() for png in scene_png_paths
        ):
            _log(log_callback, "Missing scene images for Ken Burns fallback.")
            return None

        total_target_frames = max(1, int(round(duration * fps)))

        def make_frames():
            from PIL import Image
            from captions.renderer import CaptionRenderer

            caption_font_size = max(46, int(h * 0.027))
            cap_renderer = CaptionRenderer(
                width=w,
                height=h,
                style="bold_social",
                font_size=caption_font_size,
                position="bottom",
                style_id="cis_illustrated",
            )

            written_frames = 0
            for i, (png, s_dur) in enumerate(zip(scene_png_paths, scene_durations)):
                if self._cancelled():
                    return
                with Image.open(png) as image:
                    src_fg = image.convert("RGBA")
                    paper = Image.new("RGBA", (w, h), "#FAF8F3")
                    if w == h and src_fg.size != (w, h):
                        # Fit cleanly for square 1:1 without stretching portrait characters
                        scale_fit = min(w / src_fg.width, h / src_fg.height)
                        tw = max(1, int(round(src_fg.width * scale_fit)))
                        th = max(1, int(round(src_fg.height * scale_fit)))
                        resized_fg = src_fg.resize((tw, th), Image.Resampling.LANCZOS)
                        paper.alpha_composite(resized_fg, ((w - tw) // 2, (h - th) // 2))
                    else:
                        paper = Image.alpha_composite(paper, src_fg.resize((w, h), Image.Resampling.LANCZOS))
                    base_img = paper.convert("RGB")

                if i == len(scene_durations) - 1:
                    frames_n = max(1, total_target_frames - written_frames)
                else:
                    frames_n = max(1, int(round(s_dur * fps)))

                # Cinematic 2.5D procedural camera motion driven by storyboard preset
                sc_preset = "dolly_in_smooth"
                if storyboard and i < len(storyboard):
                    sc_preset = str(storyboard[i].get("motion_preset", "dolly_in_smooth")).lower()

                for f_idx in range(frames_n):
                    progress = f_idx / float(frames_n)
                    current_time = written_frames / float(fps)
                    ease = 0.5 - 0.5 * math.cos(progress * math.pi)

                    if "out" in sc_preset:
                        scale = 1.06 - 0.06 * ease
                        zw, zh = int(w * scale), int(h * scale)
                        crop_x = (zw - w) // 2
                        crop_y = (zh - h) // 2
                    elif "right" in sc_preset:
                        scale = 1.05
                        zw, zh = int(w * scale), int(h * scale)
                        crop_x = int((zw - w) * (0.20 + 0.60 * ease))
                        crop_y = (zh - h) // 2
                    elif "left" in sc_preset:
                        scale = 1.05
                        zw, zh = int(w * scale), int(h * scale)
                        crop_x = int((zw - w) * (0.80 - 0.60 * ease))
                        crop_y = (zh - h) // 2
                    elif any(k in sc_preset for k in ("crane", "rise", "tilt")):
                        scale = 1.05
                        zw, zh = int(w * scale), int(h * scale)
                        crop_x = (zw - w) // 2
                        crop_y = int((zh - h) * (0.80 - 0.60 * ease))
                    elif "pulse" in sc_preset:
                        scale = 1.0 + 0.035 * math.sin(progress * math.pi)
                        zw, zh = int(w * scale), int(h * scale)
                        crop_x = (zw - w) // 2
                        crop_y = (zh - h) // 2
                    else:
                        scale = 1.0 + 0.06 * ease if (i % 2 == 0) else 1.06 - 0.06 * ease
                        zw, zh = int(w * scale), int(h * scale)
                        crop_x = (zw - w) // 2
                        crop_y = (zh - h) // 2

                    crop_x = max(0, min(zw - w, crop_x))
                    # Organic subtle living sway in fallback pipe
                    bob_y = int(math.sin(current_time * 2.0 * math.pi * 1.25) * 3)
                    crop_y = max(0, min(zh - h, crop_y + bob_y))
                    scaled = base_img.resize((zw, zh), Image.Resampling.BILINEAR)
                    frame = scaled.crop((crop_x, crop_y, crop_x + w, crop_y + h))

                    # Render synchronized high-contrast subtitle overlay
                    if captions:
                        for cue in captions:
                            c_start = float(cue.get("start", 0.0))
                            c_end = float(cue.get("end", 0.0))
                            if c_start <= current_time <= c_end:
                                frame = cap_renderer.render_caption(
                                    frame,
                                    {
                                        "text": cue.get("text", ""),
                                        "start": c_start,
                                        "end": c_end,
                                        "style": "bold_social",
                                        "uppercase": True,
                                        "words": cue.get("words", []),
                                    },
                                    current_time,
                                )
                                break

                    yield frame
                    written_frames += 1

        ok = VideoEncoder(ffmpeg_bin, use_hardware).encode_stream(
            make_frames, out_mp4, w, h, fps, total_target_frames, narration_wav,
            mode="Cinematic Illustrated (Ken Burns)", cinematic=True, preset="medium",
            cancel_check=self._cancelled, log_callback=log_callback,
            process_callback=lambda proc: setattr(self, "_active_proc", proc),
        )
        return out_mp4 if ok else None

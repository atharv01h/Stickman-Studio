"""
Scene Composer - Converts scene JSON descriptions into crisp 2x-AA PIL RGBA frames.
Created by Atharv Hatwar.
Coordinates:
- 11 Style Packs (A1-A6 Director & B1-B5 Autopilot) + style variations
- 2x supersampled characters planted squarely on the ground horizon across 9:16, 16:9, 1:1
- 2x supersampled animated props & metaphors
- Style-native overlays (headline callouts, B5 recurring presenter PIP, CRT scanlines,
  A6 amber noir rim & blinds, A3 fire embers, A4 cozy dust motes, B4 storm rain & flash)
"""

from __future__ import annotations

import hashlib
import math
import random
import re
import textwrap
from typing import Any, Callable, Iterator, Optional

from PIL import Image, ImageDraw, ImageFilter, ImageFont

from .assets import AssetLibrary, _hex_to_rgba, _is_dark_hex, _load_ui_font
from .stickman import StickmanRenderer, _lerp_joints
from . import kinematics
from engine.scene_templates import normalize_scene_for_composer
from engine.text_sanitizer import VisualTextSanitizer
from styles.style_packs import (
    resolve_style_pack,
    get_adaptive_style_for_scene,
    synthesize_auto_style_for_scene,
)


_CHARACTER_PALETTE = [
    "#FF6B35",
    "#4FC3F7",
    "#66BB6A",
    "#AB47BC",
    "#FF7043",
    "#26C6DA",
    "#D4E157",
    "#EC407A",
]

_HEADLINE_STOPWORDS = {
    "the", "and", "that", "this", "with", "from", "your", "into", "when", "what",
    "have", "will", "about", "just", "they", "them", "than", "then", "very", "more",
    "most", "some", "been", "were", "their", "there", "which", "would", "could",
    "first", "glance", "surface", "looks", "like", "every", "picture", "everybody",
}


def _lerp(a: float, b: float, t: float) -> float:
    return a + (b - a) * t


def _extract_headline(scene: dict[str, Any]) -> str:
    """Intrusive top headline banners disabled permanently per user directive."""
    return ""


class SceneComposer:
    """Renders scene dicts into anti-aliased, style-authentic PIL RGBA frames."""

    def __init__(
        self,
        style: str,
        width: int,
        height: int,
        fps: int = 24,
        style_variant: Optional[str] = None,
        use_lcm: bool = False,
        max_render_ram_gb: int = 3,
        enable_editor_badge: bool = False,
        speech_envelope: Optional[list[float]] = None,
        brand_kit: Optional[dict[str, Any]] = None,
    ) -> None:
        self.style = style
        self.style_variant = style_variant
        self.width = width
        self.height = height
        self.fps = fps
        self.use_lcm = use_lcm
        self.enable_editor_badge = bool(enable_editor_badge)
        self.speech_envelope: list[float] = list(speech_envelope or [])
        self.brand_kit: dict[str, Any] = dict(brand_kit or {})

        AssetLibrary.configure_ram_budget(max_render_ram_gb)
        self.pack, self.sp = resolve_style_pack(style, style_variant)
        if use_lcm:
            self.sp["use_lcm"] = True
        self.renderer = StickmanRenderer(self.pack.id, variant=self.sp.get("variant"))
        self.assets = AssetLibrary(self.sp)
        self._scanline_cache: Optional[Image.Image] = None
        self._wash_cache: dict[tuple[int, int, str], Image.Image] = {}

    @staticmethod
    def clear_caches() -> None:
        """Clear global frame/asset caches to release memory cleanly after render jobs."""
        SceneComposer._VIGNETTE_CACHE.clear()
        AssetLibrary.clear_caches()

    # ------------------------------------------------------------------
    # Public API
    # ------------------------------------------------------------------

    def compose_scene(self, scene: dict, duration: float, global_start_frame: int = 0) -> list[Image.Image]:
        return list(self.compose_scene_stream(scene, duration, global_start_frame=global_start_frame))

    def compose_scene_stream(
        self,
        scene: dict,
        duration: float,
        global_start_frame: int = 0,
        sample_frames: tuple[int, ...] | None = None,
        stage_canvas: Image.Image | None = None,
        transparent_bg: bool = False,
    ) -> Iterator[Image.Image]:
        """Stream frames in O(1) memory with style-coherent scenery, actors & FX."""
        # Dynamic Auto / Chameleon Adaptive: synthesize or select bespoke per-scene style
        if self.style in ("auto", "s14_chameleon_adaptive"):
            narr = str(scene.get("narration", ""))
            emo = str(scene.get("emotion", ""))
            act = str(scene.get("action", ""))
            cast = scene.get("characters")
            if not act and isinstance(cast, list) and cast and isinstance(cast[0], dict):
                act = str(cast[0].get("action", ""))
            if self.style == "auto":
                try:
                    _raw_idx = scene.get("scene_id", scene.get("id", 1))
                    _s_idx = int(_raw_idx) - 1
                except (TypeError, ValueError):
                    _s_idx = 0
                scene_pack, scene_sp = synthesize_auto_style_for_scene(
                    narration=narr,
                    emotion=emo,
                    action=act,
                    scene_idx=_s_idx,
                    topic=str(scene.get("topic", "")),
                    variant=str(self.style_variant or "smart_mix"),
                )
            else:
                scene_style_id = get_adaptive_style_for_scene(narr, emo, act)
                scene_pack, scene_sp = resolve_style_pack(scene_style_id)
            if self.use_lcm:
                scene_sp["use_lcm"] = True
            self.pack = scene_pack
            self.sp = scene_sp
            self.renderer = StickmanRenderer(scene_pack.id, variant=scene_sp.get("variant"))
            self.renderer.params = dict(scene_sp)
            self.assets = AssetLibrary(scene_sp)

        scene = normalize_scene_for_composer(scene, style_id=self.pack.id)
        n_frames = max(1, int(round(duration * self.fps)))
        res_scale = max(0.5, min(self.width, self.height) / 540.0)

        # Match the environment renderer so a continuous walk keeps its feet grounded.
        floor_y = int(self.height * .74)

        bg_name = str(scene.get("background", self.sp.get("default_background", "ABSTRACT"))).upper()
        characters = scene.get("characters", [])
        effects = [str(e).upper() for e in scene.get("effects", [])]
        trans_in = str(scene.get("transition_in", scene.get("transition", self.sp.get("preferred_transition", "FADE")))).upper()
        trans_out = str(scene.get("transition_out", "CUT")).upper()
        camera = str(scene.get("camera", self.sp.get("preferred_camera", "MEDIUM"))).upper()

        # Precompute planted scales & hip Y so feet always rest cleanly on floor_y
        is_portrait = self.height > self.width * 1.1
        portrait_mult = (1.42 if len(characters) <= 1 else 1.20) if is_portrait else (1.14 if len(characters) <= 1 else 1.02)
        max_char_h = self.height * (0.54 if is_portrait else 0.60)
        char_scales: list[float] = []
        char_hips_y: list[float] = []
        for c in characters:
            raw_sc = float(c.get("scale", 1.42)) * res_scale * portrait_mult
            # Ensure character head doesn't exceed upper safe area on landscape 16:9
            if 135 * raw_sc > max_char_h:
                raw_sc = max(0.55, max_char_h / 135.0)
            y_frac = float(c.get("y", 0.62))
            act_c = str(c.get("action", "STAND")).upper()
            if act_c == "CLIMB":
                raw_sc = min(raw_sc, self.height*.64/210)
            if act_c in kinematics.CRATE:
                raw_sc = min(raw_sc, self.width*.35/76)
            foot_off = 42.0 if act_c in ("SIT", "READ", "WRITE") else 56.0
            if 0.50 <= y_frac <= 0.72:
                hip_y = float(floor_y) - foot_off * raw_sc
            else:
                hip_y = y_frac * self.height
            char_scales.append(raw_sc)
            char_hips_y.append(hip_y)

        from engine.world_state import draw_precipitation, normalize
        world = normalize(scene.get("world"), bg_name)
        weather = world.get("weather")
        night = world.get("light") == "night"
        char_configs = self._build_char_configs(characters, n_frames, char_hips_y, res_scale=res_scale,
                                                 sample_frames=sample_frames)
        kinematics.separate(char_configs, characters, char_scales, self.width)
        if transparent_bg:
            base_bg = Image.new("RGBA", (self.width, self.height), (0, 0, 0, 0))
        else:
            base_bg = stage_canvas if stage_canvas is not None else AssetLibrary.get_cached_background(
                bg_name, self.width, self.height, self.sp, style=self.pack.id, scene=scene
            )

        # Style-aware transition durations (slower/softer for A4 Cozy Storytelling)
        trans_sec = 0.45 if self.sp.get("motion_feel") == "gentle_slow" else 0.30
        n_trans_in = min(n_frames // 3, max(1, int(trans_sec * self.fps))) if trans_in != "CUT" else 0
        n_trans_out = min(n_frames // 3, max(1, int(trans_sec * self.fps))) if trans_out != "CUT" else 0
        headline_text = _extract_headline(scene) if self.sp.get("headline_banner") else ""
        _raw_sid = scene.get("scene_id", scene.get("id", 1))
        try:
            scene_id = int(_raw_sid)
        except (TypeError, ValueError):
            scene_id = 1
        has_sitting_actor = any(str(c.get("action", "")).upper() in ("SIT", "READ", "WRITE") for c in characters)

        layout_arch = str(scene.get("layout_archetype", "STAGE_STANDARD")).upper()
        is_archetype_layout = layout_arch in (
            "SPLIT_SCREEN", "FULLSCREEN_INFOGRAPHIC", "HERD_REBEL",
            "SCALE_CONTRAST", "HERO_PROP_MECHANIC", "KINETIC_CONCEPT_CARD"
        )

        for offset, f in enumerate(range(n_frames) if sample_frames is None else sample_frames):
            t = f / max(n_frames - 1, 1)
            time_sec = f / float(max(1, self.fps))
            img = base_bg.copy() if stage_canvas is None else stage_canvas

            if not transparent_bg and camera in ("TRACK", "PAN_LEFT", "PAN_RIGHT", "REVEAL") and stage_canvas is None and not is_archetype_layout:
                # 2.5D depth: distant scenery follows part of lens translation while keeping ground level fixed.
                if camera == "TRACK" and char_configs:
                    subject = char_configs[0]["positions"][offset][0] / self.width
                    pan_bias = max(-1.0, min(1.0, 2.0 * subject - 1.0))
                elif camera == "PAN_LEFT":
                    pan_bias = 1.0 - 2.0 * self._ease_in_out(t)
                elif camera == "PAN_RIGHT":
                    pan_bias = -1.0 + 2.0 * self._ease_in_out(t)
                else:
                    pan_bias = (1.0 - self._ease_in_out(t)) * 0.6
                pad = max(1, int(self.width * 0.05))
                left = int(pad * (1.0 - pan_bias))
                img = base_bg.crop((left, 0, self.width - 2 * pad + left, self.height)).resize(
                    (self.width, self.height), Image.Resampling.BILINEAR)
            draw_precipitation(img, weather, time_sec, dark=night)
            # Custom layouts place their own actors around the composition centre.
            # Only the standard stage has a tracked lead actor.
            focus, focus_y = .5, .48
            if is_archetype_layout:
                if layout_arch == "SPLIT_SCREEN":
                    self._render_split_screen(img, scene, t, time_sec, res_scale, floor_y)
                elif layout_arch == "FULLSCREEN_INFOGRAPHIC":
                    self._render_fullscreen_infographic(img, scene, t, time_sec, res_scale, floor_y)
                elif layout_arch == "HERD_REBEL":
                    self._render_herd_rebel(img, scene, t, time_sec, res_scale, floor_y)
                elif layout_arch == "SCALE_CONTRAST":
                    self._render_scale_contrast(img, scene, t, time_sec, res_scale, floor_y)
                elif layout_arch == "HERO_PROP_MECHANIC":
                    self._render_hero_prop_mechanic(img, scene, t, time_sec, res_scale, floor_y)
                elif layout_arch == "KINETIC_CONCEPT_CARD":
                    self._render_kinetic_concept_card(img, scene, t, time_sec, res_scale, floor_y)
            else:
                # 1. Animated scene props / metaphors behind characters (2x AA)
                fg_furniture, primary_prop_center = self._draw_scene_objects_aa(
                    img, scene, self.width, self.height, t=t, floor_y=floor_y,
                    defer_foreground=has_sitting_actor,
                )

                # Precompute animated joints per character (with Phase 5 sequential tracks, vehicle anchors & timed dialogue)
                char_joints_list = []
                obj_states = getattr(self, "_obj_states_by_id", {})
                active_dialogue: dict[str, str] = {}
                for dlg in scene.get("dialogue_tracks") or []:
                    if not isinstance(dlg, dict):
                        continue
                    ds = float(dlg.get("start_s", 0.0) or 0.0)
                    dd = max(0.2, float(dlg.get("duration_s", 2.0) or 2.0))
                    if ds <= time_sec <= ds + dd:
                        sp_key = str(dlg.get("speaker_id") or dlg.get("speaker_name") or "").lower()
                        if sp_key and dlg.get("text"):
                            active_dialogue[sp_key] = str(dlg["text"])

                for idx_c, (char, cfg) in enumerate(zip(characters, char_configs)):
                    px, py = cfg["positions"][offset]
                    action = str(char.get("action", "STAND")).upper()
                    facing = char.get("facing", "right")
                    scale = char_scales[idx_c]
                    t_eval = t
                    time_eval = time_sec
                    start_px_ref = self.width * float(char.get("start_x", 0.5))
                    tr_state = kinematics.evaluate_action_tracks(char, characters, time_sec, duration)
                    if tr_state is not None:
                        px = tr_state["x_frac"] * self.width
                        action = tr_state["action"]
                        facing = tr_state["facing"]
                        t_eval = tr_state["local_t"]
                        time_eval = tr_state["local_time_sec"]
                        start_px_ref = tr_state["start_x"] * self.width
                    attached_id = (tr_state.get("attached_to") if tr_state else None) or char.get("attached_to")
                    if not attached_id and action in ("RIDE", "DRIVE"):
                        for oid, ost in obj_states.items():
                            if "seat" in (ost.get("anchors") or {}):
                                attached_id = oid
                                break
                    attached_obj = obj_states.get(attached_id) if attached_id else None
                    if attached_obj and "seat" in (attached_obj.get("anchors") or {}):
                        sx_a, sy_a = attached_obj["anchors"]["seat"]
                        seat_px = attached_obj["ox"] + sx_a * attached_obj["ow"]
                        seat_py = attached_obj["oy"] + sy_a * attached_obj["oh"]
                        px, py = float(seat_px), float(seat_py)

                    joints = self.renderer.get_animated_joints(
                        action=action,
                        t_norm=t_eval,
                        time_sec=time_eval * float(char.get("motion_speed", 1.0)),
                        scale=scale,
                        facing=facing,
                    )
                    if attached_obj and "seat" in (attached_obj.get("anchors") or {}):
                        h_anc = attached_obj["anchors"].get("handle")
                        handle_rel = (
                            (float(attached_obj["ox"] + h_anc[0] * attached_obj["ow"] - px),
                             float(attached_obj["oy"] + h_anc[1] * attached_obj["oh"] - py))
                            if h_anc else None
                        )
                        kinematics.pose_vehicle_rider(joints, (0.0, 0.0), handle_rel, scale, facing)
                    elif action in kinematics.TRAVEL and abs(px - start_px_ref) > 1.0:
                        distance = abs(px - start_px_ref)
                        kinematics.plant_stride(joints, distance, scale, facing, action,
                                                char.get("motion_speed", 1.))
                    kinematics.act(joints, dict(char, action=action, facing=facing), t_eval, time_eval, scale)
                    if action in kinematics.CONTACT and action not in ("RIDE", "DRIVE"):
                        distance = abs(px - start_px_ref)
                        kinematics.contact_pose(joints, action, t_eval, scale, facing, distance)
                    previous = (tr_state.get("prev_action") if tr_state and tr_state["local_time_sec"] < 0.24 else char.get("previous_action"))
                    blend_local = tr_state["local_time_sec"] if tr_state else time_sec
                    if previous and previous != action and blend_local < .24 and action not in kinematics.CONTACT:
                        last = max(0., char.get("previous_time", 0.) - 1/self.fps)
                        speed = char.get("previous_speed", 1.)
                        prev = self.renderer.get_animated_joints(previous, 1., last*speed,
                                                                 scale=scale, facing=facing)
                        if previous in kinematics.TRAVEL and char.get("previous_span"):
                            kinematics.plant_stride(prev, self.width*char["previous_span"], scale,
                                                    facing, previous, speed)
                        old = dict(char, action=previous, emotion=char.get("prior_emotion", "NEUTRAL"))
                        kinematics.act(prev, old, 1., last, scale)
                        joints = _lerp_joints(prev, joints, kinematics.smooth(blend_local/.24))
                    char_joints_list.append((px, py, scale, facing, joints, tr_state))

                if char_joints_list:
                    lead_x, lead_y, lead_scale = char_joints_list[0][:3]
                    focus = lead_x / self.width
                    focus_y = (lead_y - 58.0 * lead_scale) / self.height

                # 2. Characters (2x supersampled sprite AA, style outfits & expressions)
                for idx_c, (char, (px, py, scale, facing, joints, tr_state)) in enumerate(zip(characters, char_joints_list)):
                    act_u = str((tr_state or {}).get("action") or char.get("action", "STAND")).upper()
                    if act_u == "CLIMB":
                        self.assets.render_asset_aa(img, "LADDER", round(px-24*scale), round(py-136*scale),
                                                    round(48*scale), round(192*scale), t=t)
                    if act_u in ("SIT", "READ", "WRITE", "SIT_DOWN", "STAND_UP") and self.pack.primary_outfit != "hide_tunic":
                        # Auto-support any sitting character with a crisp chair right under hips (except stone-age cave floor)
                        cw = max(36, int(38 * scale))
                        ch = max(46, int(60 * scale))
                        cx_ch = int(px - (cw * 0.56 if facing == "right" else cw * 0.24))
                        cy_ch = int(floor_y - ch + int(2 * scale))
                        self.assets.render_asset_aa(img, "CHAIR", cx_ch, cy_ch, cw, ch, t=t)

                    col = char.get("color") or self._get_character_color(char.get("id", f"P{idx_c}"), idx_c)
                    base_emo = str((tr_state or {}).get("emotion") or char.get("emotion") or scene.get("emotion") or "NEUTRAL").upper()
                    # Dynamic in-scene emotional beat transition:
                    # Reactions snap in at beat t >= 0.28 (anticipation -> shock/cringe/happy)
                    if base_emo in ("SURPRISED", "SHOCKED", "CRINGE", "DISGUST") and t < 0.28 and tr_state is None:
                        emo = "CALM" if "BED" in act_u or act_u == "STAND" else "NEUTRAL"
                    elif base_emo in ("HAPPY", "EXCITED") and t < 0.20 and tr_state is None:
                        emo = "NEUTRAL"
                    else:
                        emo = base_emo

                    if char.get("prior_emotion") and t < .18 and tr_state is None:
                        emo = char["prior_emotion"]
                    is_fem = bool(char.get("gender") == "female" or str(char.get("name", "")).lower() in ("maya", "female") or char.get("id") == "person_b")
                    acc = char.get("accessory") or ("ponytail" if is_fem else None)
                    eff_outfit = char.get("outfit") or ("feminine_silhouette" if is_fem else None)

                    # Timed dialogue tracks override/trigger speech bubble + talking state cleanly
                    cid_low = str(char.get("id", "")).lower()
                    cname_low = str(char.get("name", "")).lower()
                    timed_line = active_dialogue.get(cid_low) or active_dialogue.get(cname_low) or ""
                    track_line = str((tr_state or {}).get("speech") or "")
                    if scene.get("dialogue_tracks"):
                        active_speech_line = timed_line or track_line
                        talk = bool(timed_line or track_line)
                    else:
                        active_speech_line = timed_line or track_line or str(char.get("speech", ""))
                        talk = bool(timed_line or track_line or char.get("speaking", idx_c == 0 and len(characters) == 1))

                    # Continuous Gaze Tracking: explicit gaze_target (object ID/description or partner) -> partner -> prop
                    explicit_gaze = (tr_state.get("gaze_target") if tr_state else None) or char.get("gaze_target") or char.get("look_at")
                    gaze_tgt: Optional[tuple[float, float]] = None
                    if explicit_gaze:
                        gref = str(explicit_gaze).lower().strip()
                        if gref in obj_states:
                            gaze_tgt = (obj_states[gref]["cx"], obj_states[gref]["cy"])
                        else:
                            for oid, ost in obj_states.items():
                                if gref in oid.lower() or gref in str(ost.get("description", "")).lower():
                                    gaze_tgt = (ost["cx"], ost["cy"])
                                    break
                        if gaze_tgt is None:
                            for c_other, j_other in zip(characters, char_joints_list):
                                if gref in (str(c_other.get("id", "")).lower(), str(c_other.get("name", "")).lower()):
                                    gaze_tgt = (float(j_other[0]), float(j_other[1]) - 52.0 * j_other[2])
                                    break
                    if gaze_tgt is None:
                        if len(char_joints_list) > 1:
                            partner_idx = 1 if idx_c == 0 else 0
                            partner_px, partner_py = char_joints_list[partner_idx][0], char_joints_list[partner_idx][1]
                            gaze_tgt = (float(partner_px), float(partner_py) - 52.0 * scale)
                        elif primary_prop_center is not None:
                            gaze_tgt = primary_prop_center

                    env_idx = global_start_frame + f
                    mouth_lvl: Optional[float] = None
                    if self.speech_envelope:
                        if 0 <= env_idx < len(self.speech_envelope):
                            mouth_lvl = self.speech_envelope[env_idx]
                        elif env_idx >= len(self.speech_envelope):
                            mouth_lvl = 0.0

                    self.renderer.render_character_on_frame(
                        img,
                        int(px),
                        int(py),
                        pose=act_u,
                        scale=scale,
                        facing=facing,
                        color_override=col,
                        emotion_override=emo,
                        joints_override=joints,
                        time_sec=time_sec,
                        speaking=talk,
                        accessory=acc,
                        outfit_override=eff_outfit,
                        char_index=1 if is_fem else (0 if char.get("name") else idx_c),
                        ground_offset=(floor_y-py) if act_u in ("JUMP", "CELEBRATE", "TRIUMPH_FIST", "CLIMB") else None,
                        gaze_target=gaze_tgt,
                        mouth_openness=mouth_lvl,
                    )

                    # Held object attached cleanly to active hand + arc transfer for GIVE->RECEIVE
                    held = char.get("held_object", "")
                    if act_u in kinematics.CRATE:
                        dx, dy = kinematics.crate_center(act_u, t)
                        sign = -1 if facing == "left" else 1
                        self.assets.render_asset_aa(img, "CRATE", round(px+(sign*dx-24)*scale),
                                                    round(py+(dy-24)*scale), round(48*scale), round(48*scale), t=t)
                        held = ""
                    if not held:
                        if any(k in act_u for k in ("PHONE", "SCROLL_PHONE")):
                            held = "PHONE"
                        elif act_u == "COUNT_MONEY":
                            held = "MONEY"
                    if held:
                        hx, hy = self.renderer.get_hand_position(
                            int(px), int(py), scale=scale, facing=facing, hand="right", joints_override=joints
                        )
                        if act_u == "GIVE" and len(char_joints_list) > 1 and idx_c == 0:
                            rx_p, ry_p, r_sc, r_fac, r_j, _ = char_joints_list[1]
                            rhx, rhy = self.renderer.get_hand_position(
                                int(rx_p), int(ry_p), scale=r_sc, facing=r_fac, hand="right", joints_override=r_j
                            )
                            pass_t = max(0.0, min(1.0, (t - 0.25) / 0.45))
                            ease_p = self._ease_in_out(pass_t)
                            hx = int(_lerp(hx, rhx, ease_p))
                            hy = int(_lerp(hy, rhy, ease_p) - math.sin(ease_p * math.pi) * 20 * res_scale)
                        obj_sz = int(38 * scale)
                        held_u = str(held).upper()
                        if held_u == "PHONE":
                            ow_h, oh_h = int(obj_sz * 0.60), int(obj_sz * 1.05)
                        elif held_u == "MONEY":
                            ow_h, oh_h = int(obj_sz * 1.35), int(obj_sz * 0.80)
                        elif held_u in ("SPEAR", "CLUB"):
                            ow_h, oh_h = int(obj_sz * 1.45), int(obj_sz * 1.45)
                        else:
                            ow_h, oh_h = obj_sz, obj_sz
                        self.assets.render_asset_aa(
                            img, held_u,
                            hx - ow_h // 2, hy - oh_h // 2,
                            ow_h, oh_h, t=t,
                        )

                    # Foreground table + coffee cup right in front of sitting character for natural depth!
                    if idx_c == len(characters) - 1 and fg_furniture:
                        for asset, ox, oy, ow, oh, color in fg_furniture:
                            self.assets.render_asset_aa(img, asset, ox, oy, ow, oh, color, t=t)

                    # Contextual Speech & Thought Bubbles (smooth spring pop-in, text readable once open)
                    pop = min(1.0, t / 0.16) if t < 0.16 else 1.0
                    pop_ease = 1.0 - (1.0 - pop) ** 3

                    speech = VisualTextSanitizer.sanitize_bubble_text(active_speech_line, kind="speech")
                    if speech and pop_ease > 0.20:
                        lines = textwrap.wrap(speech, width=20)
                        max_len = max(len(ln) for ln in lines) if lines else 1
                        bw = max(int(150 * res_scale), int(min((max_len * 13 + 52) * res_scale, self.width * 0.58) * pop_ease))
                        bh = max(int(54 * res_scale), int(max((len(lines) * 26 + 42) * res_scale, self.height // 9) * pop_ease))
                        bx = max(16, min(int(px) - bw // 2, self.width - bw - 16))
                        by = max(16, min(int(py) - int(116 * scale) - bh, self.height - bh - 16))
                        bubble_key = "SPEECH_BUBBLE"
                        self._render_bubble_aa(img, bubble_key, bx, by, bw, bh, speech if pop_ease > 0.45 else "")

                    thought = VisualTextSanitizer.sanitize_bubble_text(char.get("thought", ""), kind="thought")
                    if thought and pop_ease > 0.20:
                        lines = textwrap.wrap(thought, width=20)
                        max_len = max(len(ln) for ln in lines) if lines else 1
                        bw = max(int(150 * res_scale), int(min((max_len * 13 + 52) * res_scale, self.width * 0.58) * pop_ease))
                        bh = max(int(54 * res_scale), int(max((len(lines) * 26 + 42) * res_scale, self.height // 9) * pop_ease))

                        thought_img = None
                        if getattr(self, "use_lcm", False):
                            try:
                                from engine.lcm_image_engine import LCMImageEngine
                                tw = max(96, bw - 24)
                                th = max(64, int(bh * 0.70) - 16)
                                thought_img = LCMImageEngine.render_thought_illustration(thought, width=tw, height=th)
                                if thought_img is not None:
                                    bh = max(bh, int(140 * res_scale * pop_ease))
                            except Exception:
                                pass

                        bx = max(16, min(int(px) - bw // 2, self.width - bw - 16))
                        by = max(16, min(int(py) - int(116 * scale) - bh, self.height - bh - 16))
                        self._render_bubble_aa(
                            img, "THOUGHT_BUBBLE", bx, by, bw, bh,
                            text=thought if (thought_img is None and pop_ease > 0.45) else "",
                            thought_img=thought_img if pop_ease > 0.45 else None
                        )

            draw_precipitation(img, weather, time_sec, front=True, dark=night)
            if stage_canvas is not None:
                yield img
                continue

            # 3. Camera motion (dynamic zoom/pan with subtle breathing drift on MEDIUM)
            img = self._apply_camera(img, camera, t, subject_x=focus, subject_y=focus_y)

            # 4. Style-native dynamic atmosphere + lighting overlays (skip opaque washes on transparent alpha exports)
            if not transparent_bg:
                img = self._apply_style_atmosphere(
                    img, time_sec, t, scene_id,
                    emotion=scene.get("emotion", ""),
                    lighting=scene.get("lighting"),
                )

            # 5. Atmosphere, optional Editor Badge, and Creator Brand Watermark
            if self.sp.get("presenter_pip"):
                self._draw_presenter_pip(img, time_sec, scene.get("emotion", "HAPPY"))
            if self.enable_editor_badge and isinstance(scene.get("editor_badge"), dict):
                self._draw_kinetic_editor_badge(img, scene["editor_badge"], t, scene_id)
            if self.brand_kit.get("watermark_enabled") and str(self.brand_kit.get("handle", "")).strip():
                self._draw_brand_watermark(img, res_scale)

            # 6. Extra scene effects (Cinematic overlays)
            for eff in effects:
                img = self._add_emphasis_effect(img, eff, t=t, f=f)

            # Punchy White Flash Jump-Cut at start of scene
            if f < 3 and scene_id > 1 and ("FLASH_CUT" in effects or trans_in == "SNAP_CUT"):
                flash_a = int(90 * (1.0 - f / 3.0))
                flash_ov = Image.new("RGBA", (self.width, self.height), (255, 255, 255, flash_a))
                img.alpha_composite(flash_ov)

            # 7. Streaming transitions (skip full-frame color transitions on transparent overlay exports)
            if not transparent_bg:
                if n_trans_in and f < n_trans_in:
                    img = self._apply_single_transition(img, trans_in, f / n_trans_in, at_start=True, frame_idx=f)
                elif n_trans_out and f >= n_frames - n_trans_out:
                    rem = (n_frames - 1 - f) / n_trans_out
                    img = self._apply_single_transition(img, trans_out, rem, at_start=False, frame_idx=f)

            yield img

    # ------------------------------------------------------------------
    # Visual Layout Archetype Renderers (High-Impact Storytelling)
    # ------------------------------------------------------------------

    def _render_split_screen(
        self,
        img: Image.Image,
        scene: dict[str, Any],
        t: float,
        time_sec: float,
        res_scale: float,
        floor_y: int,
    ) -> None:
        """
        Renders a dynamic Split-Screen Comparison layout:
        Left (The 99% Trap / Problem) vs Right (The 1% Breakthrough / Solution)
        with vertical divider, 'VS' pop-in stamp, and contrasting characters.
        """
        w, h = self.width, self.height
        cx = w // 2
        arch_data = scene.get("archetype_data") or {}

        # 1. Left & Right contrasting tonal overlays
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        d.rectangle([0, 0, cx, h], fill=(15, 23, 42, 160))
        d.rectangle([cx, 0, w, h], fill=(6, 78, 59, 130))

        # Vertical divider line down screen center
        div_w = max(2, int(3 * res_scale))
        d.line([(cx, 0), (cx, h)], fill=(255, 255, 255, 200), width=div_w)
        d.line([(cx - 1, 0), (cx - 1, h)], fill=(0, 0, 0, 100), width=1)
        img.alpha_composite(ov)

        # 2. Dynamic Center "VS" Stamp
        pop = self._spring_pop(min(1.0, t / 0.20))
        if pop > 0.05:
            vs_r = max(18, int(28 * res_scale * pop))
            vs_cy = int(h * 0.48)
            vs_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            vd = ImageDraw.Draw(vs_ov)
            vd.ellipse([cx - vs_r - 3, vs_cy - vs_r - 3, cx + vs_r + 3, vs_cy + vs_r + 3], fill=(245, 158, 11, 230))
            vd.ellipse([cx - vs_r, vs_cy - vs_r, cx + vs_r, vs_cy + vs_r], fill=(15, 23, 42, 240), outline=(255, 255, 255, 220), width=max(1, int(2 * res_scale)))
            font_vs = _load_ui_font(max(11, int(18 * res_scale * pop)), bold=True)
            vs_lbl = str(arch_data.get("vs_label", "VS"))
            bbox = vd.textbbox((0, 0), vs_lbl, font=font_vs)
            tw, th = bbox[2] - bbox[0], bbox[3] - bbox[1]
            vd.text((cx - tw // 2, vs_cy - th // 2 - 2), vs_lbl, fill=(245, 158, 11, 255), font=font_vs)
            img.alpha_composite(vs_ov)

        # 3. Header Badges / Pill strips
        draw = ImageDraw.Draw(img)
        font_hdr = _load_ui_font(max(11, int(15 * res_scale)), bold=True)

        left_title = str(arch_data.get("left_title", "THE 99% TRAP"))
        right_title = str(arch_data.get("right_title", "THE 1% SOLUTION"))

        # Left Header Pill
        lx = cx // 2
        ly = int(h * 0.16)
        max_pill_w = int(cx * 0.82)
        l_box = draw.textbbox((0, 0), left_title, font=font_hdr)
        lw, lh = l_box[2] - l_box[0], l_box[3] - l_box[1]
        if lw > max_pill_w:
            font_hdr_l = _load_ui_font(max(9, int(font_hdr.size * (max_pill_w / max(1, lw)))), bold=True)
            l_box = draw.textbbox((0, 0), left_title, font=font_hdr_l)
            lw, lh = l_box[2] - l_box[0], l_box[3] - l_box[1]
        else:
            font_hdr_l = font_hdr
        pad_x, pad_y = int(14 * res_scale), int(6 * res_scale)
        draw.rounded_rectangle([lx - lw // 2 - pad_x, ly - pad_y, lx + lw // 2 + pad_x, ly + lh + pad_y], radius=max(6, int(8 * res_scale)), fill=(239, 68, 68, 220), outline=(255, 255, 255, 180), width=1)
        draw.text((lx, ly + lh // 2), left_title, fill=(255, 255, 255, 255), font=font_hdr_l, anchor="mm")

        # Right Header Pill
        rx = cx + cx // 2
        ry = int(h * 0.16)
        r_box = draw.textbbox((0, 0), right_title, font=font_hdr)
        rw, rh = r_box[2] - r_box[0], r_box[3] - r_box[1]
        if rw > max_pill_w:
            font_hdr_r = _load_ui_font(max(9, int(font_hdr.size * (max_pill_w / max(1, rw)))), bold=True)
            r_box = draw.textbbox((0, 0), right_title, font=font_hdr_r)
            rw, rh = r_box[2] - r_box[0], r_box[3] - r_box[1]
        else:
            font_hdr_r = font_hdr
        draw.rounded_rectangle([rx - rw // 2 - pad_x, ry - pad_y, rx + rw // 2 + pad_x, ry + rh + pad_y], radius=max(6, int(8 * res_scale)), fill=(16, 185, 129, 220), outline=(255, 255, 255, 180), width=1)
        draw.text((rx, ry + rh // 2), right_title, fill=(255, 255, 255, 255), font=font_hdr_r, anchor="mm")

        # 4. Characters Staged on Both Sides
        left_act = str(arch_data.get("left_action", "HEADACHE_STRESS")).upper()
        right_act = str(arch_data.get("right_action", "TRIUMPH_FIST")).upper()
        left_col = str(arch_data.get("left_color", "#EF4444"))
        right_col = str(arch_data.get("right_color", "#10B981"))
        char_scale = 1.18 * res_scale

        self.renderer.render_character_on_frame(
            img,
            int(cx * 0.48),
            int(floor_y),
            pose=left_act,
            scale=char_scale,
            facing="right",
            color_override=left_col,
            emotion_override="SAD",
            time_sec=time_sec,
        )

        self.renderer.render_character_on_frame(
            img,
            int(cx + cx * 0.52),
            int(floor_y),
            pose=right_act,
            scale=char_scale,
            facing="left",
            color_override=right_col,
            emotion_override="EXCITED",
            time_sec=time_sec,
        )

    def _render_fullscreen_infographic(
        self,
        img: Image.Image,
        scene: dict[str, Any],
        t: float,
        time_sec: float,
        res_scale: float,
        floor_y: int,
    ) -> None:
        """
        Renders an oversized, animated infographic taking center stage:
        - EXPONENTIAL_CURVE: Coordinate grid + upward hockey stick curve + metric stamp
        - BALANCE_SCALE: Animated tilting fulcrum weighing pain vs massive payoff
        - ICEBERG_DEPTH: 10% visible surface tip vs massive 90% underwater ice mountain
        - RADIAL_PERCENT: Giant glowing progress ring with center metric counter
        - HIERARCHY_PYRAMID: 3-layer tiered pyramid lighting up tier-by-tier
        """
        w, h = self.width, self.height
        arch_data = scene.get("archetype_data") or {}
        info_type = str(arch_data.get("infographic_type", "EXPONENTIAL_CURVE")).upper()
        title = str(arch_data.get("title", "THE POWER OF COMPOUNDING"))

        draw = ImageDraw.Draw(img)
        font_hdr = _load_ui_font(max(13, int(18 * res_scale)), bold=True)
        font_metric = _load_ui_font(max(16, int(32 * res_scale)), bold=True)
        font_sub = _load_ui_font(max(10, int(13 * res_scale)), bold=False)

        # 1. Top Header Banner
        tx, ty = w // 2, int(h * 0.12)
        max_banner_w = int(w * 0.82)
        t_box = draw.textbbox((0, 0), title, font=font_hdr)
        tw, th = t_box[2] - t_box[0], t_box[3] - t_box[1]
        if tw > max_banner_w:
            font_hdr = _load_ui_font(max(9, int(font_hdr.size * (max_banner_w / max(1, tw)))), bold=True)
            t_box = draw.textbbox((0, 0), title, font=font_hdr)
            tw, th = t_box[2] - t_box[0], t_box[3] - t_box[1]
        pad_x, pad_y = int(18 * res_scale), int(8 * res_scale)
        draw.rounded_rectangle([tx - tw // 2 - pad_x, ty - pad_y, tx + tw // 2 + pad_x, ty + th + pad_y], radius=max(6, int(10 * res_scale)), fill=(15, 23, 42, 220), outline=(56, 189, 248, 200), width=1)
        draw.text((tx, ty + th // 2), title, fill=(248, 250, 252, 255), font=font_hdr, anchor="mm")

        # 2. Presenter Character on Left Side
        char_scale = 1.15 * res_scale
        px = int(w * 0.16)
        self.renderer.render_character_on_frame(
            img,
            px,
            floor_y,
            pose="PRESENT_CHART",
            scale=char_scale,
            facing="right",
            color_override="#38BDF8",
            time_sec=time_sec,
        )

        # 3. Dedicated Infographic Visuals
        if info_type == "ICEBERG_DEPTH":
            y_surf = int(h * 0.38)
            water_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            wd = ImageDraw.Draw(water_ov)
            wd.rectangle([0, y_surf, w, h], fill=(8, 47, 73, 220))
            ice_pts = [
                (int(w * 0.50), y_surf),
                (int(w * 0.85), int(y_surf + (h - y_surf) * 0.35)),
                (int(w * 0.78), int(h * 0.92)),
                (int(w * 0.44), int(h * 0.94)),
                (int(w * 0.35), int(y_surf + (h - y_surf) * 0.45)),
            ]
            wd.polygon(ice_pts, fill=(14, 116, 144, 210), outline=(56, 189, 248, 240))
            img.alpha_composite(water_ov)

            draw.polygon([(int(w * 0.48), y_surf), (int(w * 0.54), int(y_surf - h * 0.14)), (int(w * 0.62), y_surf)], fill=(241, 245, 249, 250), outline=(148, 163, 184, 255))
            draw.line([(0, y_surf), (w, y_surf)], fill=(56, 189, 248, 230), width=max(2, int(3 * res_scale)))

            draw.text((int(w * 0.64), int(y_surf - h * 0.10)), "WHAT PEOPLE SEE (10%)", fill=(255, 255, 255, 240), font=font_sub)
            draw.text((int(w * 0.48), int(y_surf + h * 0.16)), "UNSEEN EFFORT (90%)", fill=(56, 189, 248, 255), font=font_hdr)
            draw.text((int(w * 0.48), int(y_surf + h * 0.26)), "YEARS OF DISCIPLINE & FAILURE", fill=(203, 213, 225, 220), font=font_sub)

        elif info_type == "BALANCE_SCALE":
            cx_scale = int(w * 0.60)
            pivot_y = int(h * 0.44)
            tilt = math.sin(t * math.pi * 1.5) * 12.0
            beam_half = int(w * 0.22)
            rad = math.radians(tilt)
            bx1 = cx_scale - int(beam_half * math.cos(rad))
            by1 = pivot_y - int(beam_half * math.sin(rad))
            bx2 = cx_scale + int(beam_half * math.cos(rad))
            by2 = pivot_y + int(beam_half * math.sin(rad))

            draw.polygon([(cx_scale - 16, floor_y), (cx_scale + 16, floor_y), (cx_scale + 4, pivot_y), (cx_scale - 4, pivot_y)], fill=(148, 163, 184, 240))
            draw.ellipse([cx_scale - 8, pivot_y - 8, cx_scale + 8, pivot_y + 8], fill=(245, 158, 11, 255))
            draw.line([(bx1, by1), (bx2, by2)], fill=(248, 250, 252, 255), width=max(3, int(4 * res_scale)))

            cable_len = int(h * 0.16)
            draw.line([(bx1, by1), (bx1 - 18, by1 + cable_len)], fill=(148, 163, 184, 200), width=1)
            draw.line([(bx1, by1), (bx1 + 18, by1 + cable_len)], fill=(148, 163, 184, 200), width=1)
            draw.arc([bx1 - 26, by1 + cable_len - 10, bx1 + 26, by1 + cable_len + 14], start=0, end=180, fill=(239, 68, 68, 255), width=3)
            draw.text((bx1 - 32, by1 + cable_len + 16), "SHORT TERM", fill=(239, 68, 68, 240), font=font_sub)

            draw.line([(bx2, by2), (bx2 - 18, by2 + cable_len)], fill=(148, 163, 184, 200), width=1)
            draw.line([(bx2, by2), (bx2 + 18, by2 + cable_len)], fill=(148, 163, 184, 200), width=1)
            draw.arc([bx2 - 26, by2 + cable_len - 10, bx2 + 26, by2 + cable_len + 14], start=0, end=180, fill=(16, 185, 129, 255), width=3)
            draw.text((bx2 - 36, by2 + cable_len + 16), "COMPOUND ROI", fill=(16, 185, 129, 240), font=font_sub)

        else:
            # Default EXPONENTIAL_CURVE / Hockey Stick
            gx0 = int(w * 0.32)
            gy0 = int(h * 0.24)
            gx1 = int(w * 0.90)
            gy1 = int(floor_y - 10)

            draw.line([(gx0, gy1), (gx1, gy1)], fill=(148, 163, 184, 180), width=max(1, int(2 * res_scale)))
            draw.line([(gx0, gy0), (gx0, gy1)], fill=(148, 163, 184, 180), width=max(1, int(2 * res_scale)))
            draw.text((gx1 - 40, gy1 + 6), "TIME", fill=(148, 163, 184, 200), font=font_sub)
            draw.text((gx0 - 15, gy0 - 18), "RESULTS", fill=(148, 163, 184, 200), font=font_sub)

            pts: list[tuple[int, int]] = []
            steps = 40
            prog = min(1.0, t * 1.25)
            max_steps = max(2, int(steps * prog))
            for i in range(max_steps + 1):
                frac = i / steps
                cx_pt = int(gx0 + (gx1 - gx0) * frac)
                y_norm = (math.exp(frac * 3.2) - 1.0) / (math.exp(3.2) - 1.0)
                cy_pt = int(gy1 - (gy1 - gy0) * y_norm)
                pts.append((cx_pt, cy_pt))

            if len(pts) >= 2:
                draw.line(pts, fill=(245, 158, 11, 255), width=max(3, int(5 * res_scale)))
                tip_x, tip_y = pts[-1]
                draw.ellipse([tip_x - 6, tip_y - 6, tip_x + 6, tip_y + 6], fill=(255, 255, 255, 255))
                metric_str = str(arch_data.get("metric", "+1,000%"))
                draw.text((tip_x - 55, tip_y - 35), metric_str, fill=(245, 158, 11, 255), font=font_metric)

    def _render_herd_rebel(
        self,
        img: Image.Image,
        scene: dict[str, Any],
        t: float,
        time_sec: float,
        res_scale: float,
        floor_y: int,
    ) -> None:
        """
        Renders the Crowd Conformity vs Rebel Solitude layout:
        A background row of 4-5 semi-transparent silhouette stickmen marching right in lockstep,
        while our Hero Stickman (in full vibrant color & overhead spotlight) breaks away in the opposite direction.
        """
        w, h = self.width, self.height
        arch_data = scene.get("archetype_data") or {}

        draw = ImageDraw.Draw(img)
        font_hdr = _load_ui_font(max(11, int(15 * res_scale)), bold=True)
        font_sub = _load_ui_font(max(10, int(12 * res_scale)), bold=False)

        # 1. Background Herd (Walking right in unison, muted slate)
        x_fracs = [0.42, 0.54, 0.66, 0.78, 0.90]
        herd_scale = 1.06 * res_scale
        for xf in x_fracs:
            hx = int((xf + (t * 0.08)) * w) % int(w * 0.96)
            if hx < int(w * 0.36):
                hx += int(w * 0.60)
            self.renderer.render_character_on_frame(
                img,
                hx,
                floor_y,
                pose="WALK_RIGHT",
                scale=herd_scale,
                facing="right",
                color_override="#64748B",
                time_sec=time_sec,
            )

        # Label above herd
        crowd_lbl = str(arch_data.get("crowd_label", "THE 99%: FOLLOWING THE HERD"))
        draw.text((int(w * 0.52), int(h * 0.16)), crowd_lbl, fill=(148, 163, 184, 220), font=font_sub)

        # 2. Hero Rebel (Walking Left or Standing Tall in Sunlight Beam)
        hero_x = int(w * 0.22)
        hero_scale = 1.28 * res_scale
        hero_act = str(arch_data.get("hero_action", "WALK_LEFT")).upper()

        # Overhead Spotlight Beam
        beam_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        bd = ImageDraw.Draw(beam_ov)
        bd.polygon([(0, 0), (int(w * 0.10), 0), (hero_x + 60, floor_y + 15), (hero_x - 60, floor_y + 15)], fill=(255, 251, 235, 45))
        img.alpha_composite(beam_ov)

        # Rebel Hero character
        self.renderer.render_character_on_frame(
            img,
            hero_x,
            floor_y,
            pose=hero_act,
            scale=hero_scale,
            facing="left",
            color_override="#38BDF8",
            time_sec=time_sec,
        )

        # Rebel Badge
        hero_lbl = str(arch_data.get("hero_label", "THE 1%: WALKING ALONE"))
        h_box = draw.textbbox((0, 0), hero_lbl, font=font_hdr)
        hw, hh = h_box[2] - h_box[0], h_box[3] - h_box[1]
        badge_cx = max(hw // 2 + 16, min(w - hw // 2 - 16, hero_x))
        draw.rounded_rectangle([badge_cx - hw // 2 - 10, int(h * 0.16) - 5, badge_cx + hw // 2 + 10, int(h * 0.16) + hh + 5], radius=6, fill=(15, 23, 42, 220), outline=(56, 189, 248, 220), width=1)
        draw.text((badge_cx - hw // 2, int(h * 0.16)), hero_lbl, fill=(56, 189, 248, 255), font=font_hdr)

    def _render_scale_contrast(
        self,
        img: Image.Image,
        scene: dict[str, Any],
        t: float,
        time_sec: float,
        res_scale: float,
        floor_y: int,
    ) -> None:
        """
        Renders a dramatic Scale Contrast layout (David vs Goliath / Monolith):
        A tiny stickman (scale ~0.55) dwarfed by a colossal atmospheric landmark
        (Giant Clock or Towering Mountain Monolith).
        """
        w, h = self.width, self.height
        arch_data = scene.get("archetype_data") or {}
        colossal_type = str(arch_data.get("colossal_type", "GIANT_CLOCK")).upper()

        draw = ImageDraw.Draw(img)
        font_hdr = _load_ui_font(max(12, int(16 * res_scale)), bold=True)

        if colossal_type == "GIANT_CLOCK":
            cx_clk = int(w * 0.68)
            cy_clk = int(h * 0.44)
            r_clk = int(h * 0.36)

            draw.ellipse([cx_clk - r_clk, cy_clk - r_clk, cx_clk + r_clk, cy_clk + r_clk], fill=(15, 23, 42, 230), outline=(245, 158, 11, 240), width=max(3, int(4 * res_scale)))
            for deg in range(0, 360, 30):
                rad = math.radians(deg)
                x1 = cx_clk + int((r_clk - 18) * math.cos(rad))
                y1 = cy_clk + int((r_clk - 18) * math.sin(rad))
                x2 = cx_clk + int((r_clk - 4) * math.cos(rad))
                y2 = cy_clk + int((r_clk - 4) * math.sin(rad))
                draw.line([(x1, y1), (x2, y2)], fill=(245, 158, 11, 200), width=max(2, int(2 * res_scale)))

            sec_deg = (time_sec * 45.0) % 360
            sec_rad = math.radians(sec_deg - 90)
            draw.line([(cx_clk, cy_clk), (cx_clk + int((r_clk - 24) * math.cos(sec_rad)), cy_clk + int((r_clk - 24) * math.sin(sec_rad)))], fill=(239, 68, 68, 240), width=max(2, int(2 * res_scale)))
            draw.ellipse([cx_clk - 6, cy_clk - 6, cx_clk + 6, cy_clk + 6], fill=(255, 255, 255, 255))
        else:
            pts = [(int(w * 0.35), floor_y), (int(w * 0.72), int(h * 0.10)), (w, floor_y)]
            draw.polygon(pts, fill=(30, 41, 59, 240), outline=(148, 163, 184, 220))
            draw.ellipse([int(w * 0.72) - 8, int(h * 0.10) - 8, int(w * 0.72) + 8, int(h * 0.10) + 8], fill=(245, 158, 11, 255))

        tiny_scale = 0.56 * res_scale
        hx = int(w * 0.20)
        self.renderer.render_character_on_frame(
            img,
            hx,
            floor_y,
            pose="POINT_UP",
            scale=tiny_scale,
            facing="right",
            color_override="#38BDF8",
            time_sec=time_sec,
        )

        title = str(arch_data.get("title", "TIME IS RUNNING OUT"))
        t_sz = max(14, int(22 * res_scale))
        font_t = _load_ui_font(t_sz, bold=True)
        max_tw = int(w * 0.80)
        try:
            ttw = int(font_t.getlength(title))
        except Exception:
            ttw = len(title) * 11
        while ttw > max_tw and t_sz > 11:
            t_sz -= 1
            font_t = _load_ui_font(t_sz, bold=True)
            try:
                ttw = int(font_t.getlength(title))
            except Exception:
                ttw = len(title) * 8
        draw.text((int(w * 0.10), int(h * 0.14)), title, fill=(248, 250, 252, 240), font=font_t)

    def _render_hero_prop_mechanic(
        self,
        img: Image.Image,
        scene: dict[str, Any],
        t: float,
        time_sec: float,
        res_scale: float,
        floor_y: int,
    ) -> None:
        """
        Renders physical stickman-to-prop mechanics (not just floating icons):
        - HAMSTER_WHEEL: Character is physically inside the rotating wheel running in place!
        - PUSH_BOULDER: Character leaning hard uphill pushing a massive round rock
        - PUPPET_STRINGS: Marionette crossbar with strings tied to character's limbs
        """
        w, h = self.width, self.height
        arch_data = scene.get("archetype_data") or {}
        mech_type = str(arch_data.get("mechanic_type", "HAMSTER_WHEEL")).upper()

        draw = ImageDraw.Draw(img)
        font_hdr = _load_ui_font(max(12, int(16 * res_scale)), bold=True)

        if mech_type == "HAMSTER_WHEEL":
            cx_w = int(w * 0.50)
            r_w = int(h * 0.25)
            cy_w = floor_y - r_w + 6

            draw.line([(cx_w, cy_w), (cx_w - 40, floor_y)], fill=(148, 163, 184, 220), width=3)
            draw.line([(cx_w, cy_w), (cx_w + 40, floor_y)], fill=(148, 163, 184, 220), width=3)

            rot_deg = time_sec * 120.0
            for deg in range(0, 360, 45):
                rad = math.radians(deg + rot_deg)
                sx = cx_w + int(r_w * math.cos(rad))
                sy = cy_w + int(r_w * math.sin(rad))
                draw.line([(cx_w, cy_w), (sx, sy)], fill=(100, 116, 139, 140), width=2)

            draw.ellipse([cx_w - r_w, cy_w - r_w, cx_w + r_w, cy_w + r_w], outline=(245, 158, 11, 240), width=max(3, int(4 * res_scale)))

            self.renderer.render_character_on_frame(
                img,
                cx_w,
                floor_y - 12,
                pose="SPRINT_FAST",
                scale=1.04 * res_scale,
                facing="right",
                color_override="#38BDF8",
                time_sec=time_sec,
            )

        elif mech_type == "PUSH_BOULDER":
            draw.polygon([(0, floor_y + 40), (w, floor_y - int(h * 0.22)), (w, h), (0, h)], fill=(30, 41, 59, 230))
            bx = int(w * 0.56)
            by = floor_y - int(h * 0.12)
            br = int(h * 0.16)
            draw.ellipse([bx - br, by - br, bx + br, by + br], fill=(71, 85, 105, 255), outline=(148, 163, 184, 240), width=3)

            self.renderer.render_character_on_frame(
                img,
                bx - br - 12,
                floor_y + 12,
                pose="SPRINT_FAST",
                scale=1.12 * res_scale,
                facing="right",
                color_override="#38BDF8",
                time_sec=time_sec,
            )
        else:
            cx = w // 2
            draw.line([(cx - 70, int(h * 0.12)), (cx + 70, int(h * 0.12))], fill=(245, 158, 11, 240), width=5)
            self.renderer.render_character_on_frame(
                img,
                cx,
                floor_y,
                pose="SHRUG",
                scale=1.20 * res_scale,
                facing="right",
                color_override="#38BDF8",
                time_sec=time_sec,
            )
            draw.line([(cx - 50, int(h * 0.12)), (cx - 20, int(floor_y - 50))], fill=(255, 255, 255, 120), width=1)
            draw.line([(cx + 50, int(h * 0.12)), (cx + 20, int(floor_y - 50))], fill=(255, 255, 255, 120), width=1)

        title = str(arch_data.get("title", "THE NEVER-ENDING STRUGGLE"))
        t_sz = max(14, int(22 * res_scale))
        font_t = _load_ui_font(t_sz, bold=True)
        max_tw = int(w * 0.78)
        try:
            ttw = int(font_t.getlength(title))
        except Exception:
            ttw = len(title) * 11
        while ttw > max_tw and t_sz > 11:
            t_sz -= 1
            font_t = _load_ui_font(t_sz, bold=True)
            try:
                ttw = int(font_t.getlength(title))
            except Exception:
                ttw = len(title) * 8
        draw.text((int(w * 0.12), int(h * 0.14)), title, fill=(248, 250, 252, 240), font=font_t)

    def _render_kinetic_concept_card(
        self,
        img: Image.Image,
        scene: dict[str, Any],
        t: float,
        time_sec: float,
        res_scale: float,
        floor_y: int,
    ) -> None:
        """
        Renders a bold, modern graphic concept card centered in the upper-mid screen,
        with stickman pointing or presenting to the side.
        """
        w, h = self.width, self.height
        arch_data = scene.get("archetype_data") or {}

        bx = int(w * 0.32)
        by = int(h * 0.22)
        bw = int(w * 0.60)
        bh = int(h * 0.40)

        card_ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        cd = ImageDraw.Draw(card_ov)
        cd.rounded_rectangle([bx, by, bx + bw, by + bh], radius=max(8, int(14 * res_scale)), fill=(15, 23, 42, 230), outline=(56, 189, 248, 240), width=max(1, int(2 * res_scale)))
        cd.line([(bx + 14, by), (bx + bw - 14, by)], fill=(245, 158, 11, 255), width=max(2, int(3 * res_scale)))

        max_card_text_w = bw - 44
        badge_txt = str(arch_data.get("badge", "THE GOLDEN RULE"))
        title_txt = str(arch_data.get("title", "THE 1% COMPOUND RULE"))
        sub_txt = str(arch_data.get("subtitle", "Daily Compounding Beats Irregular Intensity"))

        # Fit badge text
        font_badge = _load_ui_font(max(10, int(12 * res_scale)), bold=True)
        # Fit title text
        title_sz = max(14, int(22 * res_scale))
        font_title = _load_ui_font(title_sz, bold=True)
        try:
            ttw = int(font_title.getlength(title_txt))
        except Exception:
            ttw = len(title_txt) * 12
        while ttw > max_card_text_w and title_sz > 11:
            title_sz -= 1
            font_title = _load_ui_font(title_sz, bold=True)
            try:
                ttw = int(font_title.getlength(title_txt))
            except Exception:
                ttw = len(title_txt) * 8

        # Fit subtitle text (wrap if needed)
        sub_sz = max(10, int(13 * res_scale))
        font_sub = _load_ui_font(sub_sz, bold=False)
        try:
            stw = int(font_sub.getlength(sub_txt))
        except Exception:
            stw = len(sub_txt) * 8
        while stw > max_card_text_w and sub_sz > 9:
            sub_sz -= 1
            font_sub = _load_ui_font(sub_sz, bold=False)
            try:
                stw = int(font_sub.getlength(sub_txt))
            except Exception:
                stw = len(sub_txt) * 6

        cd.text((bx + 22, by + 18), badge_txt, fill=(245, 158, 11, 255), font=font_badge)
        cd.text((bx + 22, by + 46), title_txt, fill=(248, 250, 252, 255), font=font_title)
        cd.text((bx + 22, by + 86), sub_txt, fill=(148, 163, 184, 220), font=font_sub)
        img.alpha_composite(card_ov)

        self.renderer.render_character_on_frame(
            img,
            int(w * 0.16),
            floor_y,
            pose="POINT_RIGHT",
            scale=1.24 * res_scale,
            facing="right",
            color_override="#38BDF8",
            time_sec=time_sec,
        )

    # ------------------------------------------------------------------
    # 2x AA Prop & Bubble Helpers
    # ------------------------------------------------------------------

    def _draw_scene_objects_aa(
        self,
        img: Image.Image,
        scene: dict,
        width: int,
        height: int,
        t: float = 0.0,
        floor_y: Optional[int] = None,
        defer_foreground: bool = False,
    ) -> tuple[list[tuple[str, int, int, int, int, Any]], Optional[tuple[float, float]]]:
        """Render scene props anchored cleanly onto floor_y / tabletops; return (deferred, primary_prop_center)."""
        base_dim = min(width, height)
        if floor_y is None:
            floor_y = int(height * 0.74)

        _GROUND_PROPS = {
            "CAMPFIRE", "TABLE", "CHAIR", "TREE", "HOUSE", "CAR",
            "DOG", "PUPPY", "CAT", "KITTEN", "HORSE", "BICYCLE", "BIKE",
            "TREASURE_CHEST", "TREASURE", "ROCKET", "HAMSTER_WHEEL",
            "DOMINOES", "BRICK_WALL", "CRACKED_WALL", "PODIUM", "BALANCE_SCALE",
            "BED", "NIGHTSTAND_CLOCK", "DIYA", "CROWD_ROW"
        }
        _TABLETOP_PROPS = {"COFFEE_CUP", "LAPTOP", "BOOK", "BRAIN", "HOURGLASS"}

        # Detect grounded table top Y if scene contains a TABLE so cups/laptops rest squarely on top!
        table_top_y: Optional[int] = None
        for obj in scene.get("objects", []):
            if str(obj.get("asset", "")).upper() == "TABLE":
                th = max(44, int(float(obj.get("height", 0.15)) * base_dim * (1.28 if height > width * 1.1 else 1.0)))
                table_top_y = floor_y - th
                break

        deferred: list[tuple[str, int, int, int, int, Any]] = []
        primary_prop_center: Optional[tuple[float, float]] = None
        size_boost = 1.25 if height > width * 1.1 else 1.05

        self._obj_states_by_id: dict[str, dict[str, Any]] = {}
        sorted_objs = sorted(
            enumerate(scene.get("objects", [])),
            key=lambda pair: int(pair[1].get("layer_z", 10)) if isinstance(pair[1], dict) else 10,
        )
        for seq_i, (orig_idx, obj) in enumerate(sorted_objs):
            if isinstance(obj, dict) and not obj.get("visible", True):
                continue
            asset = str(obj.get("asset", "")).upper()
            x_frac = float(obj.get("x", 0.5))
            y_frac = float(obj.get("y", 0.5))
            motion = str(obj.get("motion", "")).upper()
            mv = obj.get("movement") if isinstance(obj.get("movement"), dict) else None
            if mv:
                mv_t = str(mv.get("type", "")).lower()
                fx = float(mv.get("from_x", x_frac))
                tx = float(mv.get("to_x", x_frac))
                fy = float(mv.get("y", y_frac))
                prog = max(0.0, min(1.0, t * float(mv.get("speed", 1.0))))
                if "fly_left_to_right" in mv_t or "drive_left_to_right" in mv_t:
                    x_frac = fx + (tx - fx) * prog
                    y_frac = fy - (0.025 * math.sin(prog * math.pi) if "fly" in mv_t else 0.0)
                elif "fly_right_to_left" in mv_t or "drive_right_to_left" in mv_t:
                    x_frac = max(fx, tx) - abs(tx - fx) * prog
                    y_frac = fy - (0.025 * math.sin(prog * math.pi) if "fly" in mv_t else 0.0)
                elif "hover" in mv_t or "orbit" in mv_t:
                    x_frac = x_frac + 0.03 * math.sin(prog * math.pi * 2.0)
                    y_frac = fy + 0.02 * math.cos(prog * math.pi * 2.0)

            # Dynamic spring overshoot scale with staggered pop-ups!
            stagger = 0.0 if mv else seq_i * 0.08
            pop_t = max(0.0, min(1.0, (t - stagger) / 0.20))
            pop_mult = 1.0 if mv else (self._spring_pop(pop_t) if pop_t > 0 else 0.0)
            if pop_mult <= 0.02:
                continue

            if not mv:
                if motion == "FLOAT_UP":
                    y_frac -= 0.055 * t
                elif motion == "PASS_RIGHT":
                    x_frac += 0.14 * self._ease_in_out(t)
                elif motion == "PASS_LEFT":
                    x_frac -= 0.14 * self._ease_in_out(t)
                elif asset not in _GROUND_PROPS and asset not in _TABLETOP_PROPS:
                    y_frac += 0.012 * math.sin(t * math.pi * 2.2 + orig_idx * 1.5)

            obj_scale = max(0.2, min(3.0, float(obj.get("scale", 1.0) or 1.0)))
            raw_w = max(32, int(float(obj.get("width", 0.14)) * base_dim * size_boost * obj_scale))
            raw_h = max(32, int(float(obj.get("height", 0.14)) * base_dim * size_boost * obj_scale))
            if asset == "COFFEE_CUP":
                raw_w = min(raw_w, max(24, int(base_dim * 0.088)))
                raw_h = min(raw_h, max(24, int(base_dim * 0.084)))

            ow = max(24, int(raw_w * pop_mult))
            oh = max(24, int(raw_h * pop_mult))
            ox = int(x_frac * width - ow / 2.0)

            vec_anchors = obj.get("anchors") or (obj.get("drawing") or {}).get("anchors") or {}
            is_grounded_vec = (
                "drawing" in obj
                and isinstance(vec_anchors, dict)
                and "base" in vec_anchors
                and int(obj.get("layer_z", 12)) < 24
                and not (mv and "fly" in str(mv.get("type", "")).lower())
            )
            if asset in _GROUND_PROPS and not mv and y_frac >= 0.45:
                oy = floor_y - oh + max(2, int(oh * 0.06))
            elif is_grounded_vec and y_frac >= 0.45:
                base_a_y = float(vec_anchors["base"][1])
                oy = floor_y - int(base_a_y * oh) + max(2, int(oh * 0.04))
            elif not mv and asset in _TABLETOP_PROPS and table_top_y is not None and y_frac >= 0.42:
                oy = table_top_y - oh + max(4, int(oh * 0.20))
            else:
                oy = int(y_frac * height - oh / 2.0)

            # Strict bounds clamping to prevent any cut-off / clipped objects
            margin = max(12, int(base_dim * 0.015))
            ox = max(margin, min(ox, width - ow - margin))
            if mv or (asset not in _GROUND_PROPS and not is_grounded_vec):
                oy = max(margin, min(oy, height - oh - margin))
            else:
                oy = min(oy, height - oh - 8)

            if primary_prop_center is None and asset not in ("TABLE", "CHAIR", "WALL", "BRICK_WALL", "SPLIT_DIVIDER"):
                primary_prop_center = (float(ox + ow / 2.0), float(oy + oh / 2.0))
            elif mv:
                # Track moving aerial/vehicle prop cleanly for gaze follow
                primary_prop_center = (float(ox + ow / 2.0), float(oy + oh / 2.0))

            obj_id = str(obj.get("id") or f"object_{orig_idx + 1:03d}")
            self._obj_states_by_id[obj_id] = {
                "id": obj_id,
                "ox": ox, "oy": oy, "ow": ow, "oh": oh,
                "cx": float(ox + ow / 2.0), "cy": float(oy + oh / 2.0),
                "anchors": obj.get("anchors") or (obj.get("drawing") or {}).get("anchors") or {},
                "description": str(obj.get("description") or asset),
            }

            # Optional warm radial illumination halo (lamps, headlights, glowing props)
            if obj.get("glow"):
                g_int = max(0.2, min(2.0, float(obj.get("glow_intensity", 0.85) or 0.85)))
                g_hex = str(obj.get("glow_color") or "#FFD54F").lstrip("#")
                try:
                    gr, gg, gb = int(g_hex[0:2], 16), int(g_hex[2:4], 16), int(g_hex[4:6], 16)
                except Exception:
                    gr, gg, gb = (255, 213, 79)
                halo_r = int(max(ow, oh) * (0.68 + 0.18 * g_int))
                hcx = ox + ow // 2
                anchors = obj.get("anchors") or (obj.get("drawing") or {}).get("anchors") or {}
                bulb = anchors.get("bulb") if isinstance(anchors, dict) else None
                hcy = oy + int(float(bulb[1]) * oh) if bulb else (oy + oh // 2)
                hov = Image.new("RGBA", (halo_r * 2, halo_r * 2), (0, 0, 0, 0))
                hd = ImageDraw.Draw(hov)
                steps = 9
                for si in range(steps):
                    frac = 1.0 - (si / float(steps))
                    rr = max(3, int(halo_r * frac))
                    a_step = int(min(180, max(2, 22.0 * (1.0 - frac * 0.55) * g_int)))
                    hd.ellipse([halo_r - rr, halo_r - rr, halo_r + rr, halo_r + rr], fill=(gr, gg, gb, a_step))
                img.alpha_composite(hov, (hcx - halo_r, hcy - halo_r)) if img.mode == "RGBA" else img.paste(hov, (hcx - halo_r, hcy - halo_r), hov)

            rot_deg = float(obj.get("rotation", 0.0) or 0.0)
            if "drawing" in obj:
                from engine.vector_drawing import render_drawing
                if abs(rot_deg) > 0.25:
                    pad_box = max(ow, oh) + 8
                    tmp_tile = Image.new("RGBA", (pad_box, pad_box), (0, 0, 0, 0))
                    render_drawing(tmp_tile, obj["drawing"], ((pad_box - ow) // 2, (pad_box - oh) // 2, ow, oh), t)
                    rotated = tmp_tile.rotate(-rot_deg, resample=Image.Resampling.BILINEAR, expand=False)
                    px_r = ox + (ow - pad_box) // 2
                    py_r = oy + (oh - pad_box) // 2
                    img.paste(rotated, (px_r, py_r), rotated)
                else:
                    render_drawing(img, obj["drawing"], (ox, oy, ow, oh), t)
                anchor = obj["drawing"].get("anchors", {}).get("input")
                if anchor and (orig_idx == 0 or mv):
                    primary_prop_center = (ox + anchor[0]*ow, oy + anchor[1]*oh)
                continue
            color = obj.get("color")
            if defer_foreground and (asset == "TABLE" or (asset in _TABLETOP_PROPS and table_top_y is not None)):
                deferred.append((asset, ox, oy, ow, oh, color))
            else:
                self.assets.render_asset_aa(img, asset, ox, oy, ow, oh, color, t=t)

        return deferred, primary_prop_center

    def _render_bubble_aa(
        self,
        base_img: Image.Image,
        kind: str,
        x: int,
        y: int,
        w: int,
        h: int,
        text: str,
        thought_img: Optional[Image.Image] = None,
    ) -> None:
        pad = 28
        aa = 2
        spr = Image.new("RGBA", ((w + pad * 2) * aa, (h + pad * 2) * aa), (0, 0, 0, 0))
        d = ImageDraw.Draw(spr)
        saved_lw = self.sp.get("line_width", 3.5)
        self.sp["line_width"] = max(2, int(round(float(saved_lw) * aa * 0.72)))
        clean_text = VisualTextSanitizer.sanitize_bubble_text(text, kind="thought" if kind == "THOUGHT_BUBBLE" else "speech")
        try:
            if kind == "THOUGHT_BUBBLE":
                self.assets._draw_thought_bubble(d, pad * aa, pad * aa, w * aa, h * aa, text=clean_text)
            else:
                self.assets._draw_speech_bubble(d, pad * aa, pad * aa, w * aa, h * aa, text=clean_text)
        finally:
            self.sp["line_width"] = saved_lw
        lo = spr.resize((w + pad * 2, h + pad * 2), Image.Resampling.BICUBIC)
        if thought_img is not None:
            # Composite vignette neatly inside the bubble body
            tw = max(16, w - 24)
            th = max(16, int(h * 0.68) - 16)
            fit_thumb = thought_img.resize((tw, th), Image.Resampling.LANCZOS)
            lo.alpha_composite(fit_thumb, (pad + 12, pad + 8))
        base_img.alpha_composite(lo, (x - pad, y - pad))

    # ------------------------------------------------------------------
    # Style-Specific Atmosphere, Lighting & Composition Overlays
    # ------------------------------------------------------------------

    def _apply_style_atmosphere(
        self,
        frame: Image.Image,
        time_sec: float,
        t: float,
        scene_id: int,
        emotion: str = "",
        lighting: Optional[dict[str, Any]] = None,
    ) -> Image.Image:
        sid = self.pack.id
        light = str(self.sp.get("lighting_mode", "clean"))
        tech = str(self.sp.get("line_technique", "crisp"))
        w, h = frame.size

        if self.sp.get("primary_outfit") == "hide_tunic" or sid == "a3_prehistoric_cave":
            # Rising campfire spark embers
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            for i in range(10):
                ex = int(w * (0.25 + 0.50 * ((i * 37 % 100) / 100.0)) + math.sin(time_sec * 3 + i) * 14)
                ey = int(h * 0.75 - ((time_sec * 55 + i * 73) % (h * 0.45)))
                er = max(2, min(w, h) // 180)
                d.ellipse([ex - er, ey - er, ex + er, ey + er], fill=(251, 146, 60, 175))
            frame = Image.alpha_composite(frame, ov) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), ov)

        elif light in ("warm_rays", "golden_hour") or sid in ("s7_ghibli_watercolor", "s13_cinematic_storyteller", "a4_cozy_storytelling"):
            # Soft warm drifting sunlight dust motes
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            for i in range(14):
                mx = int((w * ((i * 71) % 100) / 100.0 + math.sin(time_sec * 0.9 + i) * 18) % w)
                my = int((h * ((i * 43) % 80) / 100.0 - time_sec * 14) % int(h * 0.75))
                mr = max(2, min(w, h) // 190)
                d.ellipse([mx - mr, my - mr, mx + mr, my + mr], fill=(255, 251, 235, 110))
            frame = Image.alpha_composite(frame, ov) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), ov)

        elif light == "amber_noir" or tech == "noir_rim" or sid in ("s5_dark_gold_wealth", "s12_cinematic_noir", "a6_amber_noir"):
            # Diagonal Venetian blind shadow slats + warm amber edge glow
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            step = max(24, h // 18)
            for sy in range(0, int(h * 0.58), step):
                d.polygon([(0, sy), (w, sy + int(h * 0.09)), (w, sy + int(h * 0.09) + step // 3), (0, sy + step // 3)], fill=(8, 6, 16, 42))
            frame = Image.alpha_composite(frame, ov) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), ov)

        elif bool(self.sp.get("scanlines")) or tech == "glowing_crt" or sid in ("s2_cyberpunk_neon", "s9_retro_arcade", "b3_retro_tv"):
            # Crisp CRT horizontal scanlines + glossy rounded TV corner bezel + CH indicator
            if self._scanline_cache is None or self._scanline_cache.size != (w, h):
                sl = Image.new("RGBA", (w, h), (0, 0, 0, 0))
                sd = ImageDraw.Draw(sl)
                gap = max(3, h // 220)
                for yy in range(0, h, gap * 2):
                    sd.line([(0, yy), (w, yy)], fill=(0, 0, 0, 58), width=max(1, gap // 2))
                bw = max(6, min(w, h) // 65)
                sd.rounded_rectangle([bw, bw, w - bw, h - bw], radius=max(18, min(w, h) // 14), outline=(0, 0, 0, 170), width=bw * 2)
                self._scanline_cache = sl
            frame = Image.alpha_composite(frame, self._scanline_cache) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), self._scanline_cache)
            cd = ImageDraw.Draw(frame)
            ch_font = _load_ui_font(max(12, min(w, h) // 36), bold=True)
            cd.text((int(w * 0.08), int(h * 0.07)), f"CH {scene_id:02d}", fill=(45, 212, 191, 210), font=ch_font)

        elif sid == "b4_survival_thriller" or ((emotion or "").upper() in ("FEAR", "DANGER") and self.pack.is_dark):
            # Diagonal driving storm rain streaks + occasional lightning pulse
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            rain_speed = time_sec * 420.0
            for i in range(28):
                rx = int(((i * 97 + rain_speed * 0.35) % (w + 40)) - 20)
                ry = int(((i * 131 + rain_speed) % (h + 60)) - 30)
                d.line([(rx, ry), (rx - 8, ry + 26)], fill=(148, 163, 184, 85), width=max(1, min(w, h) // 360))
            if 0.08 < t < 0.14 or 0.62 < t < 0.66:
                d.rectangle([0, 0, w, h], fill=(226, 232, 240, 38))
            frame = Image.alpha_composite(frame, ov) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), ov)

        elif light == "paper_cutout":
            # Tactile paper-cut inner diorama mat border + warm subtle drop shadow strip
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            pad = max(8, min(w, h) // 48)
            d.rounded_rectangle([pad, pad, w - pad, h - pad], radius=16, outline=(41, 37, 36, 48), width=max(4, pad // 2))
            frame = Image.alpha_composite(frame.convert("RGBA"), ov)

        elif light == "clay_sculpt":
            # Soft overhead studio key-light wash giving sculptural roundness
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            rx, ry = int(w * 0.42), int(h * 0.30)
            d.ellipse([w // 2 - rx, -ry // 2, w // 2 + rx, ry], fill=(255, 255, 255, 36))
            frame = Image.alpha_composite(frame.convert("RGBA"), ov)

        elif light == "infographic_grid":
            # Faint structured coordinate grid for clean educational diagram clarity
            ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
            d = ImageDraw.Draw(ov)
            step = max(36, min(w, h) // 14)
            for gx in range(step, w, step):
                d.line([(gx, 0), (gx, h)], fill=(15, 23, 42, 16), width=1)
            for gy in range(step, h, step):
                d.line([(0, gy), (w, gy)], fill=(15, 23, 42, 16), width=1)
            frame = Image.alpha_composite(frame.convert("RGBA"), ov)

        vignette_s = float(self.sp.get("vignette_strength", 0.0))
        if vignette_s > 0.05:
            frame = self._add_vignette(frame, vignette_s)

        # Adaptive Mood Lighting & Emotional Color Grading (cached wash avoids 700+ image allocs/clip)
        emo_u = (emotion or "").upper()
        wash_rgba = None
        if emo_u in ("TRIUMPH", "HAPPY", "JOY", "EXCITED", "CONFIDENT"):
            wash_rgba = (255, 195, 75, 15)
        elif emo_u in ("SAD", "STRESSED", "STRUGGLE", "DEPRESSED", "FEAR", "TIRED"):
            wash_rgba = (15, 23, 42, 22)
        elif emo_u in ("SHOCK", "WARNING", "ALERT", "ANGRY", "DANGER"):
            wash_rgba = (239, 68, 68, 18)
        elif emo_u in ("CALM", "STOIC", "CONTEMPLATIVE", "ZEN"):
            wash_rgba = (16, 185, 129, 12)
        if wash_rgba is not None:
            wkey = (w, h, emo_u)
            wash = self._wash_cache.get(wkey)
            if wash is None:
                if len(self._wash_cache) >= 8:
                    self._wash_cache.clear()
                wash = Image.new("RGBA", (w, h), wash_rgba)
                self._wash_cache[wkey] = wash
            frame = Image.alpha_composite(frame, wash) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), wash)

        if isinstance(lighting, dict):
            amb = float(lighting.get("ambient", 1.0) or 1.0)
            if amb < 0.88:
                dark_alpha = int(min(130, max(12, (0.90 - amb) * 140)))
                dk_wash = Image.new("RGBA", (w, h), (10, 16, 36, dark_alpha))
                frame = Image.alpha_composite(frame, dk_wash) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), dk_wash)
            warm = float(lighting.get("warmth", 0.0) or 0.0)
            if warm > 0.05:
                wm_wash = Image.new("RGBA", (w, h), (255, 195, 90, int(min(55, warm * 45))))
                frame = Image.alpha_composite(frame, wm_wash) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), wm_wash)

        return frame

    def _draw_headline_banner(self, frame: Image.Image, text: str, t: float) -> None:
        """Purposeful editorial headline strip for B1 Minimal Line Art & B5 Explainer."""
        w, h = frame.size
        ease = min(1.0, t / 0.18)
        ease = 1.0 - (1.0 - ease) ** 3
        if ease < 0.1 or not text:
            return
        draw = ImageDraw.Draw(frame)
        target_f_sz = max(15, min(w, h) // 24)
        max_pw = int(w * 0.84)
        available_text_w = max_pw - 40
        f_sz = target_f_sz
        font = _load_ui_font(f_sz, bold=True)
        try:
            tw = int(font.getlength(text))
        except Exception:
            tw = len(text) * 12

        while tw > available_text_w and f_sz > 11:
            f_sz -= 1
            font = _load_ui_font(f_sz, bold=True)
            try:
                tw = int(font.getlength(text))
            except Exception:
                tw = len(text) * int(f_sz * 0.6)

        display_text = text
        if tw > available_text_w:
            while len(display_text) > 3 and tw > available_text_w:
                display_text = display_text[:-2]
                try:
                    tw = int(font.getlength(display_text + "…"))
                except Exception:
                    tw = (len(display_text) + 1) * 10
            display_text += "…"

        pw = min(max_pw, tw + 40)
        ph = max(32, min(w, h) // 13)
        px = (w - pw) // 2
        py = int(h * 0.075 - (1.0 - ease) * 18)
        acc = self.sp.get("accent", "#6366F1")
        fg = self.sp.get("fg", "#18181B")
        draw.rounded_rectangle([px + 3, py + 3, px + pw + 3, py + ph + 3], radius=8, fill=(0, 0, 0, 32))
        draw.rounded_rectangle([px, py, px + pw, py + ph], radius=8, fill="#FFFFFF", outline=fg, width=max(2, min(w, h) // 260))
        # Accent left bar indicator
        draw.rounded_rectangle([px, py, px + max(7, pw // 28), py + ph], radius=4, fill=acc)
        draw.text((px + pw // 2 + 4, py + ph // 2), display_text, fill=fg, font=font, anchor="mm")

    def _draw_presenter_pip(self, frame: Image.Image, time_sec: float, emotion: str) -> None:
        """Draw recurring charismatic glasses+bowtie Presenter host in framed corner box (B5)."""
        w, h = frame.size
        box_sz = max(78, int(min(w, h) * 0.19))
        mx = int(w * 0.05)
        my = int(h * 0.145)  # Safe below top headline/status bar, completely clear of bottom captions!

        pip = Image.new("RGBA", (box_sz, box_sz), (255, 255, 255, 0))
        d = ImageDraw.Draw(pip)
        acc = self.sp.get("accent", "#6366F1")
        fg = self.sp.get("fg", "#1E293B")
        d.rounded_rectangle([0, 0, box_sz - 1, box_sz - 1], radius=14, fill="#EEF2FF", outline=acc, width=max(2, box_sz // 28))

        # Render recurring presenter inside the PIP card using 2x sprite AA
        sc = box_sz / 145.0
        self.renderer.render_character_on_frame(
            pip,
            box_sz // 2,
            int(box_sz * 0.86),
            pose="PRESENT",
            scale=sc,
            facing="right",
            color_override=fg,
            emotion_override=emotion or "HAPPY",
            time_sec=time_sec,
            speaking=True,
            outfit_override="presenter_suit",
            accessory="glasses_bowtie",
            char_index=0,
        )
        # "HOST" mini pill tag
        tag_font = _load_ui_font(max(9, box_sz // 9), bold=True)
        d.rounded_rectangle([6, 6, max(40, int(box_sz * 0.42)), max(18, int(box_sz * 0.18))], radius=5, fill=acc)
        d.text((6 + max(34, int(box_sz * 0.36)) // 2, 6 + max(12, int(box_sz * 0.12)) // 2), "HOST", fill="#FFFFFF", font=tag_font, anchor="mm")
        frame.alpha_composite(pip, (mx, my))

    @staticmethod
    def _spring_pop(t_norm: float) -> float:
        """Damped harmonic spring overshoot: 0 -> 1.16 -> 0.96 -> 1.0."""
        if t_norm <= 0.0:
            return 0.0
        if t_norm >= 1.0:
            return 1.0
        return 1.0 - math.exp(-t_norm * 7.2) * math.cos(t_norm * math.pi * 3.2)

    def _draw_kinetic_editor_badge(self, frame: Image.Image, badge: dict[str, Any], t: float, scene_id: int) -> None:
        """Render high-end Ali Abdaal / Vox kinetic motion graphic callout badge.
        Created by Atharv Hatwar.
        """
        w, h = frame.size
        # Pop in between t = 0.08 and t = 0.35
        if t < 0.08:
            return
        pop_t = min(1.0, (t - 0.08) / 0.20)
        scale = self._spring_pop(pop_t)
        if scale <= 0.05:
            return

        icon = str(badge.get("icon", "💡"))
        title = str(badge.get("title", "KEY TAKEAWAY")).upper()
        tagline = str(badge.get("tagline", "")).upper()
        acc = str(badge.get("accent", "#38BDF8"))

        title_font = _load_ui_font(max(13, int(min(w, h) * 0.024 * scale)), bold=True)
        tag_font = _load_ui_font(max(10, int(min(w, h) * 0.016 * scale)), bold=False)

        try:
            tw = int(title_font.getlength(title))
            gw = int(tag_font.getlength(tagline)) if tagline else 0
        except Exception:
            tw = len(title) * 10
            gw = len(tagline) * 7
        content_w = max(tw, gw)

        bw = max(int(w * 0.42), min(int(w * 0.86), int((content_w + 92) * scale)))
        bh = max(38, int(h * 0.068 * scale))
        cx = w // 2
        # Subtle floating bobbing
        float_y = math.sin(t * math.pi * 2.0) * 3.5
        cy = int(h * 0.125 + float_y)
        bx1 = cx - bw // 2
        by1 = cy - bh // 2
        bx2 = bx1 + bw
        by2 = by1 + bh

        overlay = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(overlay)

        # 1. Soft drop shadow
        d.rounded_rectangle([bx1 + 4, by1 + 4, bx2 + 4, by2 + 4], radius=12, fill=(0, 0, 0, 75))
        # 2. Sleek dark frosted glass chassis
        d.rounded_rectangle([bx1, by1, bx2, by2], radius=12, fill=(15, 23, 42, 235), outline=acc, width=2)

        # 3. Left glowing icon pill
        icon_w = int(bh * 0.76)
        ix = bx1 + 10
        iy = by1 + (bh - icon_w) // 2
        d.rounded_rectangle([ix, iy, ix + icon_w, iy + icon_w], radius=8, fill=acc)
        icon_font = _load_ui_font(max(12, int(icon_w * 0.58)), bold=True)
        d.text((ix + icon_w // 2, iy + icon_w // 2), icon, fill="#FFFFFF", font=icon_font, anchor="mm")

        # 4. Kinetic Typography
        text_x = ix + icon_w + 14
        if tagline:
            d.text((text_x, by1 + int(bh * 0.32)), title, fill="#FFFFFF", font=title_font, anchor="lm")
            d.text((text_x, by1 + int(bh * 0.72)), tagline, fill=acc, font=tag_font, anchor="lm")
        else:
            d.text((text_x, cy), title, fill="#FFFFFF", font=title_font, anchor="lm")

        # 5. Shimmer sweep line
        if 0.20 <= t <= 0.65:
            shimmer_frac = (t - 0.20) / 0.45
            sx = int(bx1 + (bw + 40) * shimmer_frac)
            if bx1 + 6 <= sx <= bx2 - 6:
                d.line([(sx, by1 + 2), (sx + 8, by2 - 2)], fill=(255, 255, 255, 80), width=3)

        frame.alpha_composite(overlay)

    def _draw_speed_lines(self, frame: Image.Image, t: float = 0.5) -> Image.Image:
        """Dynamic action speed lines radiating inward."""
        w, h = frame.size
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        cx, cy = w // 2, int(h * 0.55)
        rng = random.Random(int(t * 14.0) + 42)
        n_lines = 24
        line_col = (15, 23, 42, 60) if not _is_dark_hex(self.sp.get("bg", "#FFFFFF")) else (255, 255, 255, 55)
        for i in range(n_lines):
            ang = (i / n_lines) * 2.0 * math.pi + rng.uniform(-0.06, 0.06)
            outer_dist = max(w, h) * 0.72
            inner_dist = min(w, h) * rng.uniform(0.28, 0.44)
            x1 = cx + math.cos(ang) * outer_dist
            y1 = cy + math.sin(ang) * outer_dist
            x2 = cx + math.cos(ang) * inner_dist
            y2 = cy + math.sin(ang) * inner_dist
            d.line([(int(x1), int(y1)), (int(x2), int(y2))], fill=line_col, width=max(1, int(w * 0.003)))
        return Image.alpha_composite(frame.convert("RGBA"), ov)

    def _draw_sparkle_particles(self, frame: Image.Image, t: float = 0.5, gold: bool = False) -> Image.Image:
        """Floating sparkling dust motes and 4-point diamond stars."""
        w, h = frame.size
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        n_sparks = 14
        p_col = (245, 158, 11) if gold else (56, 189, 248)
        for i in range(n_sparks):
            seed_i = i * 137
            bx = (seed_i * 97) % w
            base_y = (seed_i * 71) % int(h * 0.72)
            py = int((base_y - t * 80.0) % int(h * 0.72))
            alpha = int(max(0.0, math.sin((t * 2.5 + i * 0.4) * math.pi)) * 170)
            sz = 4 + (i % 5)
            d.line([(bx - sz, py), (bx + sz, py)], fill=(*p_col, alpha), width=2)
            d.line([(bx, py - sz), (bx, py + sz)], fill=(*p_col, alpha), width=2)
            d.ellipse([bx - 1, py - 1, bx + 1, py + 1], fill=(255, 255, 255, alpha))
        return Image.alpha_composite(frame.convert("RGBA"), ov)

    # ------------------------------------------------------------------
    # Camera & Transitions
    # ------------------------------------------------------------------

    def _apply_camera(self, frame: Image.Image, camera: str, t: float, subject_x: float = .5, subject_y: float = .48) -> Image.Image:
        """Apply dynamic camera framing: punch-in, close-ups, reveal, over-shoulder, shake, pans."""
        cam_upper = str(camera or "").upper().strip()
        if cam_upper in ("DOLLY_IN_SMOOTH", "SLOW_PUSH_IN"):
            cam_upper = "SLOW_ZOOM_IN"
        elif cam_upper in ("DOLLY_OUT_WIDE", "SLOW_PULL_OUT"):
            cam_upper = "SLOW_ZOOM_OUT"
        elif cam_upper in ("PAN_RIGHT_GLIDE",):
            cam_upper = "PAN_RIGHT"
        elif cam_upper in ("PAN_LEFT_GLIDE",):
            cam_upper = "PAN_LEFT"
        elif cam_upper in ("PULSE_BEAT",):
            cam_upper = "DYNAMIC_CUT"

        if cam_upper in ("STATIC",):
            return frame

        cx_frac, cy_frac = 0.50, 0.51
        shake_x, shake_y = 0.0, 0.0
        rot_angle = 0.0

        if cam_upper == "TRACK":
            zoom = 1.18
            cx_frac = .5 + .42*(subject_x-.5)
        elif cam_upper in ("PUNCH_IN", "SNAP_ZOOM"):
            punch_t = min(1.0, max(0.0, (t - 0.04) / 0.18))
            ease_punch = 1.0 - (1.0 - punch_t) ** 3
            zoom = 1.0 + 0.28 * ease_punch
            cx_frac, cy_frac = 0.50, 0.52
            rot_angle = math.sin(punch_t * math.pi) * 1.5

        elif cam_upper in ("DYNAMIC_CUT", "MULTI_BEAT"):
            if t < 0.28:
                zoom = 1.02
                cx_frac, cy_frac = 0.50, 0.51
            else:
                punch_t = min(1.0, max(0.0, (t - 0.28) / 0.16))
                ease_punch = 1.0 - (1.0 - punch_t) ** 3
                zoom = 1.02 + 0.25 * ease_punch
                cx_frac, cy_frac = 0.50, 0.52
                rot_angle = math.sin(punch_t * math.pi) * 1.2

        elif cam_upper in ("OBJECT_FOCUS", "SHOW_OBJECT"):
            zoom = 1.04 + 0.20 * self._ease_in_out(t)
            cx_frac = 0.50 + 0.10 * self._ease_in_out(t)
            cy_frac = 0.51 - 0.04 * self._ease_in_out(t)

        elif cam_upper == "CAMERA_SHAKE":
            decay = math.exp(-t * 9.5)
            shake_amp = 18.0 * decay
            shake_x = math.sin(t * math.pi * 32.0) * shake_amp
            shake_y = math.cos(t * math.pi * 26.0) * shake_amp * 0.7
            zoom = 1.10 + 0.03 * math.sin(t * math.pi * 2)
            cx_frac, cy_frac = 0.50, 0.52
            rot_angle = math.sin(t * math.pi * 16.0) * (2.2 * decay)

        elif cam_upper in ("SLOW_ZOOM_IN", "ZOOM_IN"):
            zoom = 1.0 + 0.22 * self._ease_in_out(t)
            cx_frac, cy_frac = 0.50, 0.51

        elif cam_upper in ("SLOW_ZOOM_OUT", "ZOOM_OUT"):
            zoom = 1.25 - 0.22 * self._ease_in_out(t)
            cx_frac, cy_frac = 0.50, 0.51

        elif cam_upper == "PAN_LEFT":
            zoom = 1.15
            cx_frac = 0.58 - 0.16 * self._ease_in_out(t)
            cy_frac = 0.51
            rot_angle = -1.2 * math.sin(t * math.pi)

        elif cam_upper == "PAN_RIGHT":
            zoom = 1.15
            cx_frac = 0.42 + 0.16 * self._ease_in_out(t)
            cy_frac = 0.51
            rot_angle = 1.2 * math.sin(t * math.pi)

        elif cam_upper in ("CLOSE", "CLOSE_UP", "DUTCH_ANGLE"):
            zoom = 1.38 + 0.06 * self._ease_in_out(t)
            cx_frac = 0.50 + 0.55 * (subject_x - 0.50)
            cy_frac = max(0.32, min(0.56, subject_y + 0.06))
            rot_angle = (-2.0 + 1.2 * self._ease_in_out(t)) if cam_upper == "DUTCH_ANGLE" else 0.0

        elif cam_upper == "EXTREME_CLOSE":
            zoom = 1.72 + 0.08 * self._ease_in_out(t)
            cx_frac = 0.50 + 0.72 * (subject_x - 0.50)
            cy_frac = max(0.28, min(0.52, subject_y + 0.02))

        elif cam_upper == "OVER_SHOULDER":
            zoom = 1.26 + 0.06 * self._ease_in_out(t)
            cx_frac = 0.50 + 0.35 * (0.50 - subject_x)
            cy_frac = max(0.35, min(0.55, subject_y + 0.05))

        elif cam_upper == "REVEAL":
            ease = self._ease_in_out(t)
            zoom = 1.36 - 0.34 * ease
            cx_frac = 0.50 + 0.30 * (1.0 - ease) * (subject_x - 0.50)
            cy_frac = 0.50 - 0.04 * (1.0 - ease)

        elif cam_upper == "EXTREME_WIDE":
            zoom = 1.0 + 0.02 * self._ease_in_out(t)
            cx_frac, cy_frac = 0.50, 0.50

        elif cam_upper == "WIDE":
            zoom = 1.04 - 0.04 * self._ease_in_out(t)
            cx_frac, cy_frac = 0.50, 0.50

        else:  # MEDIUM
            zoom = 1.0 + 0.10 * self._ease_in_out(t)
            cx_frac, cy_frac = 0.50, 0.51

        if zoom <= 1.004 and abs(shake_x) < 0.5 and abs(shake_y) < 0.5 and abs(rot_angle) < 0.2:
            return frame

        crop_w = max(64, int(self.width / zoom))
        crop_h = max(64, int(self.height / zoom))
        x1 = max(0, min(self.width - crop_w, int(self.width * cx_frac - crop_w / 2 + shake_x)))
        y1 = max(0, min(self.height - crop_h, int(self.height * cy_frac - crop_h / 2 + shake_y)))
        cropped = frame.crop((x1, y1, x1 + crop_w, y1 + crop_h))

        # Dynamic angle rotation for lively professional camera cuts
        if abs(rot_angle) >= 0.2:
            cropped = cropped.rotate(rot_angle, resample=Image.Resampling.BILINEAR, expand=False)

        return cropped.resize((self.width, self.height), Image.Resampling.BILINEAR)

    def _apply_single_transition(
        self,
        frame: Image.Image,
        transition: str,
        progress: float,
        at_start: bool = True,
        frame_idx: int = 0,
    ) -> Image.Image:
        t = max(0.0, min(1.0, progress))
        bg_rgba = _hex_to_rgba(self.sp.get("bg", "#000000"))

        if transition == "FADE":
            alpha = int((1.0 - t) * 235)
            overlay = Image.new("RGBA", frame.size, (bg_rgba[0], bg_rgba[1], bg_rgba[2], alpha))
            return Image.alpha_composite(frame.convert("RGBA"), overlay)
        elif transition == "VHS_GLITCH":
            # Analog retro channel horizontal jitter + tracking bar
            res = frame.copy()
            strip_h = max(14, self.height // 18)
            band_y = int(((frame_idx * 97) % max(1, self.height - strip_h)))
            band = res.crop((0, band_y, self.width, band_y + strip_h))
            shift = int((1.0 - t) * 48) * (1 if frame_idx % 2 == 0 else -1)
            res.paste(band, (shift, band_y))
            ov = Image.new("RGBA", frame.size, (45, 212, 191, int((1.0 - t) * 70)))
            return Image.alpha_composite(res.convert("RGBA"), ov)
        elif transition in ("SLIDE_LEFT", "SLIDE_RIGHT"):
            direction = 1 if transition == "SLIDE_LEFT" else -1
            offset = int((1.0 - t) * self.width * 0.42) * (direction if at_start else -direction)
            canvas = Image.new("RGBA", (self.width, self.height), bg_rgba)
            canvas.paste(frame, (offset, 0))
            return canvas
        elif transition in ("ZOOM_IN", "ZOOM_OUT"):
            scale = max(0.76, 0.76 + 0.24 * t)
            nw, nh = max(1, int(self.width * scale)), max(1, int(self.height * scale))
            small = frame.resize((nw, nh), Image.Resampling.BILINEAR)
            canvas = Image.new("RGBA", (self.width, self.height), bg_rgba)
            canvas.paste(small, ((self.width - nw) // 2, (self.height - nh) // 2))
            return canvas
        return frame

    # ------------------------------------------------------------------
    # Character config builder & colors
    # ------------------------------------------------------------------

    def _build_char_configs(
        self,
        characters: list[dict],
        n_frames: int,
        hips_y: list[float],
        res_scale: float = 1.0,
        sample_frames: tuple[int, ...] | None = None,
    ) -> list[dict]:
        """
        Build frame-by-frame positions and dynamic acting postures.
        Created by Atharv Hatwar.
        """
        configs = []
        feel = self.sp.get("motion_feel", "smooth")
        overshoot = float(self.sp.get("ease_overshoot", 0.0)) * 0.4

        for idx, char in enumerate(characters):
            action = str(char.get("action", "STAND")).upper()
            start_x = float(char.get("start_x", 0.5)) * self.width
            end_x = float(char.get("end_x", char.get("start_x", 0.5))) * self.width
            cy = hips_y[idx] if idx < len(hips_y) else float(char.get("y", 0.62)) * self.height
            positions = []
            for f in (range(n_frames) if sample_frames is None else sample_frames):
                t = f / max(n_frames - 1, 1)
                curve = char.get("easing", "smooth")
                eased = t if curve == "linear" else 1-(1-t)**3 if curve == "ease_out" else self._ease_in_out(t)

                jump_offset = 0.0
                if "JUMP" in action:
                    jump_offset = -kinematics.jump(t) * min(58.*res_scale, self.height*.11)
                    eased = max(0., min(1., (t-.16)/.64))
                elif action in ("CELEBRATE", "TRIUMPH_FIST"):
                    jump_offset = -abs(math.sin(t * math.pi * 2.0)) * (32.0 * res_scale)

                # Idle breathing belongs to the rig, never slide a stationary root.
                if feel in ("snappy_pop", "bouncy_sketch") and action not in kinematics.TRAVEL and action != "JUMP":
                    eased = min(1.04, eased + math.sin(eased * math.pi) * overshoot)
                px = _lerp(start_x, end_x, eased)
                py = cy + jump_offset
                positions.append((px, py))

            configs.append({"positions": positions})
        return configs

    @staticmethod
    def _ease_in_out(t: float) -> float:
        return t * t * (3.0 - 2.0 * t)

    def _get_character_color(self, character_id: str, idx: int = 0) -> str:
        pal = self.sp.get("character_palette") or [self.sp.get("fg", "#111111")]
        if idx < len(pal):
            return pal[idx]
        cid = character_id.upper()
        if cid.endswith(("B", "2")) and len(pal) > 1:
            return pal[1]
        if cid.endswith(("C", "3")) and len(pal) > 2:
            return pal[2]
        return pal[0]

    # ------------------------------------------------------------------
    # Vignette & Emphasis Effects
    # ------------------------------------------------------------------

    _VIGNETTE_CACHE: dict[tuple[int, int, int], Image.Image] = {}

    @staticmethod
    def _add_vignette(frame: Image.Image, strength: float = 0.45) -> Image.Image:
        w, h = frame.size
        max_alpha = int(min(185, 195 * strength))
        key = (w, h, max_alpha)
        vignette = SceneComposer._VIGNETTE_CACHE.get(key)
        if vignette is None:
            # Silky radial elliptical vignette free of rectangular banding
            gw, gh = 96, max(96, int(96 * h / max(1, w)))
            low_v = Image.new("RGBA", (gw, gh), (0, 0, 0, max_alpha))
            ld = ImageDraw.Draw(low_v)
            ld.ellipse([int(gw * 0.10), int(gh * 0.10), int(gw * 0.90), int(gh * 0.90)], fill=(0, 0, 0, 0))
            low_v = low_v.filter(ImageFilter.GaussianBlur(radius=14))
            vignette = low_v.resize((w, h), Image.Resampling.BICUBIC)
            if len(SceneComposer._VIGNETTE_CACHE) > 16:
                SceneComposer._VIGNETTE_CACHE.clear()
            SceneComposer._VIGNETTE_CACHE[key] = vignette
        return Image.alpha_composite(frame, vignette) if frame.mode == "RGBA" else Image.alpha_composite(frame.convert("RGBA"), vignette)

    def _draw_brand_watermark(self, frame: Image.Image, res_scale: float) -> None:
        """Draw creator handle/brand badge in the safe upper-right corner."""
        handle = str(self.brand_kit.get("handle", "")).strip()
        if not handle:
            return
        w, h = frame.size
        alpha = max(40, min(240, int(float(self.brand_kit.get("watermark_opacity", 0.65)) * 255)))
        primary = str(self.brand_kit.get("primary_color", "#7C3AED"))
        pr, pg, pb, _ = _hex_to_rgba(primary)
        font = _load_ui_font(max(12, int(15 * res_scale)), bold=True)
        ov = Image.new("RGBA", (w, h), (0, 0, 0, 0))
        d = ImageDraw.Draw(ov)
        tb = d.textbbox((0, 0), handle, font=font)
        tw, th = tb[2] - tb[0], tb[3] - tb[1]
        pad_x = max(10, int(12 * res_scale))
        pad_y = max(5, int(6 * res_scale))
        mx = int(w * 0.94) - tw - pad_x * 2
        my = int(h * 0.05)
        d.rounded_rectangle(
            [mx, my, mx + tw + pad_x * 2, my + th + pad_y * 2],
            radius=max(8, int(10 * res_scale)),
            fill=(15, 23, 42, int(alpha * 0.85)),
            outline=(pr, pg, pb, alpha),
            width=max(1, int(1.5 * res_scale)),
        )
        d.text((mx + pad_x, my + pad_y - tb[1]), handle, fill=(248, 250, 252, min(255, alpha + 30)), font=font)
        frame.alpha_composite(ov)

    def _add_emphasis_effect(self, frame: Image.Image, effect: str, t: float = 0.5, f: int = 0) -> Image.Image:
        if effect == "VIGNETTE":
            return self._add_vignette(frame, 0.48)
        elif effect == "SPEED_LINES":
            return self._draw_speed_lines(frame, t=t)
        elif effect in ("SPARKLES", "GOLD_SPARKLES"):
            return self._draw_sparkle_particles(frame, t=t, gold=(effect == "GOLD_SPARKLES"))
        elif effect == "BLUR":
            return frame.filter(ImageFilter.GaussianBlur(radius=2))
        elif effect == "SHARPEN":
            return frame.filter(ImageFilter.SHARPEN)
        elif effect == "DESATURATE":
            gray = frame.convert("L").convert("RGBA")
            return Image.blend(frame.convert("RGBA"), gray, alpha=0.5)
        elif effect == "WARM":
            r, g, b, a = frame.convert("RGBA").split()
            r = r.point(lambda p: min(255, p + 12))
            b = b.point(lambda p: max(0, p - 8))
            return Image.merge("RGBA", (r, g, b, a))
        elif effect == "COOL":
            r, g, b, a = frame.convert("RGBA").split()
            b = b.point(lambda p: min(255, p + 12))
            r = r.point(lambda p: max(0, p - 8))
            return Image.merge("RGBA", (r, g, b, a))
        return frame


def render_all_scenes(
    scenes: list[dict],
    style: str,
    width: int,
    height: int,
    fps: int,
    progress_callback: Optional[Callable[[float, str], None]] = None,
    style_variant: Optional[str] = None,
) -> list[Image.Image]:
    composer = SceneComposer(style, width, height, fps, style_variant=style_variant)
    all_frames: list[Image.Image] = []
    total = len(scenes)

    for idx, scene in enumerate(scenes):
        duration = float(scene.get("duration", 3.0))
        if progress_callback:
            progress_callback(idx / total, f"Rendering scene {idx + 1}/{total}…")
        try:
            all_frames.extend(composer.compose_scene(scene, duration))
        except Exception as exc:
            blank = Image.new("RGBA", (width, height), color=(30, 30, 30, 255))
            draw = ImageDraw.Draw(blank)
            draw.text((10, 10), f"[Scene {idx + 1} error: {exc}]", fill="#FF6B35")
            all_frames.append(blank)

    if progress_callback:
        progress_callback(1.0, "All scenes rendered.")
    return all_frames

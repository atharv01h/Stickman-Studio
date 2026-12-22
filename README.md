<p align="center">
  <img src="docs/images/banner.png" alt="Stickman Studio Banner" width="100%">
</p>

<p align="center">
  <a href="https://stickmanstudio.netlify.app/"><img src="https://img.shields.io/badge/Website-stickmanstudio.netlify.app-00C7B7.svg?style=for-the-badge&logo=netlify" alt="Official Website"></a>
  <a href="https://github.com/atharv01h"><img src="https://img.shields.io/badge/Creator-Atharv%20Hatwar-7C3AED.svg?style=for-the-badge&logo=github" alt="Creator: Atharv Hatwar"></a>
  <a href="https://github.com/atharv01h/Stickman-Studio/stargazers"><img src="https://img.shields.io/github/stars/atharv01h/Stickman-Studio?style=for-the-badge&logo=github&color=F59E0B" alt="GitHub Stars"></a>
  <a href="https://github.com/atharv01h/Stickman-Studio/network/members"><img src="https://img.shields.io/github/forks/atharv01h/Stickman-Studio?style=for-the-badge&logo=github&color=6366F1" alt="GitHub Forks"></a>
  <a href="https://github.com/atharv01h/Stickman-Studio/issues"><img src="https://img.shields.io/github/issues/atharv01h/Stickman-Studio?style=for-the-badge&color=EC4899" alt="GitHub Issues"></a>
  <a href="https://github.com/atharv01h/Stickman-Studio/pulls"><img src="https://img.shields.io/badge/PRs-Welcome-22C55E.svg?style=for-the-badge" alt="PRs Welcome"></a>
  <img src="https://img.shields.io/badge/License-MIT-blue.svg?style=for-the-badge" alt="License: MIT">
  <img src="https://img.shields.io/badge/Python-3.11%20%7C%203.12%20%7C%203.13%20%7C%203.14-3776AB.svg?style=for-the-badge&logo=python&logoColor=white" alt="Python 3.11+">
  <img src="https://img.shields.io/badge/Platform-Windows%2010%20%7C%2011-0078D6.svg?style=for-the-badge&logo=windows&logoColor=white" alt="Windows 10 / 11">
  <img src="https://img.shields.io/badge/Privacy-100%25%20Offline-22C55E.svg?style=for-the-badge" alt="100% Offline">
  <img src="https://img.shields.io/badge/Zero_Cloud-100%25_Free-06B6D4.svg?style=for-the-badge" alt="100% Free & Offline">
</p>

---

# 🎬 Stickman Studio v3.0

> **Designed and Engineered by [Atharv Hatwar](https://github.com/atharv01h)**  
> **Official Website:** **[https://stickmanstudio.netlify.app/](https://stickmanstudio.netlify.app/)**  
> An autonomous, **100% local, free, offline generative AI animation & natural-language video editing studio** for Windows. Turn any topic or script into voiced, original **Moving Stickman** or **Cinematic Illustrated** films — then inspect, select on canvas, scrub on a 13-track timeline, and edit scenes in plain English with **Scene Copilot** — with **zero cloud APIs, zero Ollama, zero subscriptions, and full privacy**.

<p align="center">
  <b>⭐ If you find Stickman Studio useful, please star the repository — it helps more creators discover free, open-source animation tools!</b>
</p>

<p align="center">
  <a href="https://alternativeto.net/software/stickman-studio/about/?utm_source=badge&utm_medium=referral" target="_blank">
    <img src="https://alternativeto.net/static/badges/badge-compact-color.svg"
         alt="Stickman Studio | AlternativeTo"
         width="244" height="79"
         style="width: 244px; height: 79px;" />
  </a>
</p>

### ⚖️ Why Stickman Studio? (vs. Cloud Video SaaS)

| Capability | **Stickman Studio v3.0 (Open Source)** | Commercial SaaS (Vyond / InVideo / Doodly) | Cloud Generative AI (Sora / Runway / Kling) |
|---|---|---|---|
| **Price** | **100% Free Forever** | \$30 – \$99 / month | \$20 – \$100 / month (credit drains) |
| **Data Privacy** | **100% Local & Offline** | Cloud hosted & user-data logged | Cloud processed & stored |
| **API Keys & External Servers** | **Zero Keys / Zero Ollama / No Accounts** | Mandatory login & subscription | Paid API credits required |
| **Scene & Object Generation** | **Embedded `llama.cpp` + Open-Ended Vector Engine + Analytic IK** | Static pre-baked puppet clipart | Hallucinatory morphing & flicker |
| **Natural-Language Scene Editing** | **Built-in Scene Copilot (16 ops + 13-track timeline + `.stickproj`)** | Manual timeline keyframing | Re-roll entire clip prompts |
| **Speech Narration** | **Local Kokoro-82M ONNX / Piper / SAPI + RMS Lip-Sync** | Paid voice add-on | Additional paid audio add-on |
| **Rendering Speed** | **Fast CPU / GPU NVENC streaming** | Cloud queue bottlenecks | Server generation wait times |

---

## 🔥 What's New in Stickman Studio 3.0 (Generative Scene Engine, Embedded LLM & Scene Copilot)

Stickman Studio 3.0 transforms the platform from a fixed-template video generator into a complete offline AI animation workspace built specifically to run smoothly even on **Ryzen 5 4600H / GTX 1650 (4 GB VRAM) / 8 GB RAM** laptops:

- 🤖 **Embedded In-Process `llama.cpp` GGUF Runtime ([llm_manager.py](src/engine/llm_manager.py))**:
  Runs quantized GGUF models directly inside Stickman Studio via `llama-cpp-python` with **zero Ollama, LM Studio, or localhost HTTP server dependency**. Features automatic GPU layer allocation (safe within 4 GB VRAM), Ryzen physical-core CPU fallback, `use_mmap=True` loading, GBNF grammar-constrained JSON output with bounded repair ([json_repair.py](src/engine/json_repair.py)), KV prefix reuse, explicit VRAM/RAM unloading, `threading.Event` cancellation, and SHA-256 + GGUF magic-header verification. Download curated Hugging Face models inside **Settings → Local AI Model** (**Qwen3 1.7B Q4_K_M** `~1.03 GB`, **Qwen2.5 0.5B Q4_K_M** `~469 MB`, or **Qwen3 4B Q4_K_M** `~2.33 GB`).
- 🌐 **Generative Scene Engine, World Builder & Continuity ([generative_scene_engine.py](src/engine/generative_scene_engine.py), [world_builder.py](src/engine/world_builder.py), [world_state.py](src/engine/world_state.py))**:
  Understands scripts semantically (characters, locations, props, emotions, cause/effect) instead of relying solely on keyword templates. Resolves spatial placement (`beside`, `left_of`, `right_of`, `above`, `behind`, `between`, `near`, `far`) inside safe stage bounds and carries persistent world state (`story_context.py`) across connected scenes.
- 🧩 **Open-Ended Dynamic Procedural Objects & Safe SVG ([dynamic_object_engine.py](src/engine/dynamic_object_engine.py), [vector_drawing.py](src/engine/vector_drawing.py))**:
  Synthesizes layered, anchor-aware, ground-anchored animated vector objects on demand — from buses, motorcycles, trains, airplanes, and buildings to lamps, guitars, coffee cups, doughnuts, microscopes, and custom descriptions — using declarative geometry only (**zero arbitrary code execution**) and a `defusedxml`-backed SVG sanitizer that blocks `<script>`, event handlers, `<foreignObject>`, and external links.
- 💬 **Scene Copilot & Transactional Editing ([scene_copilot.py](src/engine/scene_copilot.py), [edit_operations.py](src/engine/edit_operations.py), [nl_editor.py](src/engine/nl_editor.py))**:
  Edit any scene in plain English (e.g., *"Add a glowing floor lamp beside him"*, *"Add a red bus"*, *"Make him walk toward her and ask her name"*, *"At 00:15, make the camera zoom in and add rain"*). Supports 16 validated declarative operations, conversational pronoun resolution (`him`, `her`, `it`, `previous color`), ambiguity prompts when multiple targets match, and full undo/redo rollback.
- 🎯 **Interactive Direct Canvas, 13-Track Timeline & `.stickproj` Projects ([interactive_canvas.py](src/ui/interactive_canvas.py), [timeline_widget.py](src/ui/timeline_widget.py), [project_store.py](src/utils/project_store.py))**:
  Click or Shift+Click characters and props directly on the live storyboard canvas to move, snap, resize, rotate, reorder Z-layers, or target Copilot edits. Inspect and trim across 13 independent tracks (`Scenes`, `Characters`, `Objects`, `Backgrounds`, `Animations`, `Dialogue`, `Narration`, `Music`, `SFX`, `Camera`, `Lighting`, `VFX`, `Transitions`), play back live scene frames in **Storyboard Editor**, and save/reopen non-destructive **`.stickproj`** V3 Scene Graph files ([scene_graph.py](src/engine/scene_graph.py)) with atomic writes, `.bak` backups, autosave crash recovery, and branching.
- 🧬 **Multi-Dimensional Anti-Repetition & SQLite Visual Memory ([visual_direction.py](src/engine/visual_direction.py), [visual_memory.py](src/engine/visual_memory.py), [visual_critic.py](src/engine/visual_critic.py))**:
  Scores candidate scenes across an 11-dimension structural fingerprint plus real rendered perceptual-hash checks at `20%`, `50%`, and `80%` of each scene, persisted in bounded local SQLite (`visual-memory.sqlite3`). Paired with a deterministic CV + metadata **Visual Critic** that honestly reports `metadata_and_frames` vs `metadata_only` checks and repairs collisions/crowding automatically.
- 🦾 **Analytic 2-Link Inverse Kinematics & 3 New Visual Styles ([kinematics.py](src/animation/kinematics.py), [style_packs.py](src/styles/style_packs.py))**:
  Stateless 2-link analytic IK and foot-planted stride evaluation keeps poses identical across live seeks, storyboard previews, and final renders. Expands Mode 1 to **19 visual choices (`auto` + S1–S18)** with **`S16 Paper Cutout Diorama`**, **`S17 Clay-Inspired Sculpted Studio`**, and **`S18 Educational Infographic Clean`**.
- 🛠️ **Offline Creator Tools & Responsive Workspace ([creator_tools.py](src/engine/creator_tools.py), [creator_tools_dialog.py](src/ui/creator_tools_dialog.py), [creator_exporter.py](src/video/creator_exporter.py))**:
  Generate hero thumbnails, extract vertical highlights from long scripts, inspect script hook ideas and heuristic retention curves, customize pronunciation, export PNG image sequences or transparent VP9 WebM overlays, and work cleanly down to `780x620` with dynamically reflowing style grids ([style_cards.py](src/ui/style_cards.py)).

<details>
<summary><b>Previously Added in Stickman Studio 2.6 – 2.7 (Foundation Preserved in v3.0)</b></summary>

- **v2.7 — Pure-Python Compositor, Installer & Self-Updater**: Pure-Python `CISManifestRenderer` supporting `9:16`, `16:9`, and `1:1` (`720p`/`1080p`) with zero Node.js dependency, Brand Kit (`@handle` watermarks + hex palettes), non-blocking `--batch` render queue, RMS speech-envelope lip-sync (`compute_speech_envelope`), companion `.srt`/`.vtt` subtitles, Safe-Zone HUD overlay, 6-stream parallel SHA-256 prerequisite manager, System Diagnostics (`--diagnostic`), and GitHub Releases self-updater.
- **v2.6 — Autonomous Inbuilt AI Director & Living Kinematics**: `<15ms` offline neural script planner supporting Solo Narrative and Alex & Maya Dialogue Duel modes, 1.25 Hz breathing/posture sway in CIS mode, topic-specific procedural environments, dynamic font auto-scaling, collision-free prop layout, and interactive CTA Ending Screen protection.

</details>

---

## 🎥 Example Video Demos (100% Generated & Exported Offline)

> All four example animations below were autonomously written, voiced with local Kokoro-82M TTS, storyboarded, and rendered to `1080×1920` (`9:16`) offline on consumer hardware.

<p align="center">
  <table>
    <tr>
      <td align="center" width="25%">
        <img src="docs/images/demos/demo1_overthinking_night.gif" alt="Why You Overthink Everything at Night" width="100%"><br>
        <b>Overthinking at Night</b><br>
        <sub>Psychology • Mind Storm → Calm (88s)</sub>
      </td>
      <td align="center" width="25%">
        <img src="docs/images/demos/demo2_illusion_puppet.gif" alt="The Illusion of Control" width="100%"><br>
        <b>Illusion of Control</b><br>
        <sub>Philosophy • Tether Break & Mirror (80s)</sub>
      </td>
      <td align="center" width="25%">
        <img src="docs/images/demos/demo3_martyr_trap.gif" alt="The Martyr Trap" width="100%"><br>
        <b>The Martyr Trap</b><br>
        <sub>Boundaries • Shield & Balance (89s)</sub>
      </td>
      <td align="center" width="25%">
        <img src="docs/images/demos/demo4_remember_utility.gif" alt="Why People Remember How You Left Them Feeling" width="100%"><br>
        <b>Emotional Utility Trap</b><br>
        <sub>Mindset • Give & Withdraw (78s)</sub>
      </td>
    </tr>
  </table>
</p>

<p align="center">
  <img src="docs/images/ui_studio.png" alt="Stickman Studio Desktop Workspace" width="95%">
</p>

---

## ✨ Key Highlights

| Feature | What It Does |
|---|---|
| 🔒 **100% Free & Offline** | Zero cloud APIs or recurring subscriptions. Runs via embedded **`llama.cpp` GGUF**, **Kokoro ONNX / Piper / Windows SAPI TTS**, **all-MiniLM-L6 Semantic Brain**, procedural vector engines, and optional local **`LCM_Dreamshaper_v7`**. |
| 🤖 **Embedded `llama.cpp` + Deterministic Fallback** | Uses in-process GGUF inference (Qwen3 1.7B / Qwen2.5 0.5B / Qwen3 4B) when downloaded, and falls back seamlessly to fast (`<15ms`) semantic planning when running lightweight without GGUF weights. |
| 💬 **Scene Copilot & Direct Canvas Editing** | Issue plain-English edits with pronoun/timestamp resolution or click objects directly on the preview canvas to move, snap, resize, rotate, and inspect keyframes. |
| 🎞️ **13-Track Timeline & `.stickproj` Projects** | Non-destructive V3 Scene Graph persisted atomically with autosave recovery, `.bak` backups, clip trimming, scene splitting, reordering, and undo/redo history. |
| 🧬 **Visual DNA + SQLite Visual Memory** | Rejects repetitive compositions across both metadata fingerprints and rendered frame perceptual hashes (`20%`, `50%`, `80%`) with configurable local SQLite memory. |
| 🎭 **Dual Animation Modes** | Switch cleanly between **Mode 1: Moving Stickman** (`SceneComposer` + `GenerativeSceneEngine` + `S1`–`S18` / `AUTO`) and **Mode 2: Cinematic Illustrated Reels** (`CISPipeline`). |
| 🧩 **Open-Ended Vector Props & Safe SVG** | Synthesizes custom multi-layer props (`DynamicObjectEngine`) grounded to floors/tables and validates third-party SVG geometry safely through `defusedxml`. |
| 🦾 **Analytic IK & Living Kinematics** | Two-link analytic inverse kinematics, planted walk/run strides, continuous breathing/sway, and RMS speech-envelope lip-sync synchronized frame-for-frame via `CentralTimelineManager`. |
| 🛠️ **Offline Creator Suite** | Generates thumbnails, long-to-short highlight cuts, hook ideas, heuristic retention curves, custom pronunciations, `.srt`/`.vtt` captions, PNG sequences, and transparent VP9 WebM overlays. |

---

## 🎭 Dual Production Modes in Action

### 1. Mode 2 — Cinematic Illustrated Stickman Reels (`CISPipeline`)
Engineered for psychology, mindset, storytelling, and explainers — pairing semantic choreography, dynamic prop synthesis, `AUTO_MIX` canvas backdrops, continuous character breathing/sway, and CTA Safe-Zone protection:

<p align="center">
  <img src="docs/images/cis_choreographies_showcase.png" alt="CIS Mode 2 Choreographies & Ending CTA Showcase" width="95%">
</p>

<details>
<summary><b>Click to view all 47 CIS Choreographies (`CHOREOGRAPHY_TYPES`) & 15 Object Domains</b></summary>

- **47 Choreographies (`src/engine/cis_storyboard_planner.py`)**:
  `question_burst`, `phone_trap`, `scale_tipping`, `staircase_climb`, `domino_ripple`, `spotlight_shift`, `mirror_truth`, `hourglass_sprint`, `bridge_cross`, `magnet_orbit`, `split_cards_slide`, `rocket_breakthrough`, `crowd_filter`, `give_and_withdraw`, `boundary_shield`, `tether_break`, `mind_storm_calm`, `idea_spark_build`, `two_path_fork`, `lighthouse_fog_beam`, `dopamine_spike_chart`, `split_mirror_ideal`, `pedestal_bust_trap`, `protective_couple_shield`, `notification_fishhook`, `crypto_market_rally`, `terminal_code_deploy`, `dumbbell_gym_lift`, `atom_quantum_orbit`, `stoic_pillar_stand`, `compound_interest_snowball`, `focus_pomodoro_timer`, `neural_net_synapse`, `iceberg_hidden_depth`, `hamster_wheel_break`, `chess_checkmate_move`, `battery_supercharge`, `rocket_launchpad_stage`, `scales_of_justice`, `puzzle_assembly`, `radar_scanner_sweep`, `dna_evolution_spiral`, `eisenhower_grid_sort`, `fractions_diagram`, `royal_empire_crown`, `dynamic_synthesizer`, `cta_celebration`.
- **6 Layout Architectures**: `clean_stage`, `big_typo_banner`, `split_screen`, `comic_beats`, `floating_callout`, `editorial_spread`.
- **15 Procedural Object Domains + Open-Ended Vector Synthesizer**: Vehicles, Technology, Finance, Tools, Fitness, Medical, Nature, Animals, Food, Architecture, Psychology & Metaphors, Social & Communication, Science & Space, Music & Art, Fantasy & Medieval, plus on-demand geometry composition in `dynamic_object_engine.py`.

</details>

---

### 2. Dual Background AI: Procedural Vector AI vs. Local `LCM DreamShaper`

Switch effortlessly between lightning-fast **Procedural Vector AI** and locally cached **`SimianLuo/LCM_Dreamshaper_v7`** diffusion backdrops — both **Background AI** and **Illustration Engine** controls stay synchronized automatically:

<p align="center">
  <img src="docs/images/lcm_vs_procedural.png" alt="Procedural Vector AI vs LCM DreamShaper Diffusion Comparison" width="95%">
</p>

---

### 3. Mode 1 — Moving Stickman (`SceneComposer`) & `S1`–`S18` Styles

Full procedural stickman acting with analytic 2-link IK, ground-anchored props, expressions, eye tracking, camera moves, lighting/weather continuity, and **`AUTO` AI Script Studio** style synthesis:

<p align="center">
  <img src="docs/images/auto_styles_showcase.png" alt="Mode 1 AUTO Style Synthesizer Multi-Beat Render" width="95%">
</p>

<p align="center">
  <img src="docs/images/sample_scene.png" alt="Moving Stickman 2.5D Scene Render" width="90%">
</p>

<details>
<summary><b>Click to view all 19 Visual Styles in Mode 1 (`auto` + S1–S18)</b></summary>

| ID | Style Name | Visual Aesthetic |
|---|---|---|
| `auto` | **AUTO • AI Script Studio (Best)** *(Default)* | Mixes styles per beat and synthesizes custom palettes & lighting tuned to the script |
| `s1_rsa_whiteboard` | **S1 RSA Whiteboard Explainer** | Crisp cream paper canvas, blueprint ink, dry-erase sketch lines |
| `s2_cyberpunk_neon` | **S2 Cyberpunk Neon Terminal** | Dark futuristic slate with glowing neon cyan & magenta rim lighting |
| `s3_retro_pop_comic` | **S3 Pop Art & Retro Comic** | Halftone comic panels, bold dynamic outlines, saturated accents |
| `s4_notion_startup` | **S4 Notion & Tech Minimalist** | Clean editorial startup aesthetic with structured pastel cards |
| `s5_dark_gold_wealth` | **S5 Luxury Gold & Finance** | Obsidian-black canvas with metallic gold geometric accents |
| `s6_chalkboard_academy` | **S6 Academic Chalkboard Lecture** | Classic green slate board with textured chalk strokes & dust |
| `s7_ghibli_watercolor` | **S7 Cozy Ghibli Storybook** | Warm illustrated pastoral gradients and soft ambient lighting |
| `s8_shonen_manga` | **S8 Shonen Manga Action** | High-contrast monochrome ink, speed lines, dramatic impact frames |
| `s9_retro_arcade` | **S9 8-Bit Retro Arcade CRT** | Pixel grid backdrop with retro arcade palette & subtle scanlines |
| `s10_blueprint_cad` | **S10 Blueprint CAD Engineering** | Technical drafting grid, cyan schematic callouts, crisp geometry |
| `s11_graffiti_punk` | **S11 Urban Street Art & Graffiti** | Energetic spray-paint stencil highlights on dark urban backdrop |
| `s12_cinematic_noir` | **S12 1940s Detective Film Noir** | Moody high-contrast shadows, Venetian blind light beams, amber noir |
| `s13_cinematic_storyteller` | **S13 Cinematic Storyteller** | 2.5D narrative staging with floor reflections & golden hour glow |
| `s14_chameleon_adaptive` | **S14 Chameleon Dynamic (Adaptive Story Mix)** | Adaptive scene-by-scene selection across classic packs by mood |
| `s15_minimalist_accent` | **S15 Minimalist Ink & Accent (Vagus / Metaphor Reel)** | High-impact distraction-free ink & single bold accent storytelling |
| `s16_paper_cutout` | **S16 Paper Cutout Diorama** | Multi-depth layered craft paper planes with crisp drop shadows |
| `s17_clay_procedural` | **S17 Clay-Inspired Sculpted Studio** | Warm sculpted matte surfaces, soft rim lights, tactile depth |
| `s18_educational_infographic` | **S18 Educational Infographic Clean** | High-legibility diagram canvas built for explainer clarity |

</details>

---

## 🏛️ System Architecture

```
                                     STICKMAN STUDIO v3.0
                                 Engineered by Atharv Hatwar
                                              │
          ┌───────────────────────────────────┴───────────────────────────────────┐
          ▼                                                                       ▼
 [ Embedded AI & Scene Brain ]                                        [ Non-Destructive Project Hub ]
 • In-Process llama.cpp GGUF (Qwen3 / Qwen2.5)                        • V3 Scene Graph + .stickproj Storage
 • GenerativeSceneEngine & WorldBuilder                               • VisualMemory SQLite + VisualCritic
 • DynamicObjectEngine (defusedxml Safe SVG)                          • SceneCopilot (16 Validated Edit Ops)
          │                                                                       │
          └───────────────────────────────────┬───────────────────────────────────┘
                                              ▼
                       ┌──────────────────────┴──────────────────────┐
                       ▼                                             ▼
            [ Mode 1: Moving Stickman ]                 [ Mode 2: Cinematic Illustrated ]
          • AUTO + S1–S18 Style Packs                   • 47 Choreos & 6 Layout Archetypes
          • 2-Link Analytic IK & Ground Locking         • Pure-Python Multi-Sprite Compositor
          • WorldState Continuity & LCM / Vector BG     • Breathing Kinematics & CTA Protection
                       │                                             │
                       └──────────────────────┬──────────────────────┘
                                              ▼
                              [ Studio Editor & Audio/Video Export ]
                    • Direct Canvas Manipulation + 13-Track Timeline Editor
                    • Kokoro ONNX / Piper / SAPI TTS + RMS Lip-Sync & Ducking
                    • FFmpeg Streaming (720p/1080p MP4, .SRT/.VTT, PNG Seq, RGBA WebM)
```

---

## 💻 Hardware Requirements

Engineered specifically to perform smoothly within consumer laptop envelopes:

| Component | Minimum Specification | Recommended Specification |
|---|---|---|
| **Operating System** | Windows 10 (64-bit) | Windows 11 (64-bit) |
| **Processor** | Intel Core i5 / AMD Ryzen 3 | AMD Ryzen 5 (4600H+) / Intel Core i7 |
| **System RAM** | 4 GB (Lightweight / No GGUF) | 8 GB – 16 GB RAM (for GGUF 1.7B–4B) |
| **Graphics Card** | Integrated Graphics (CPU fallback) | NVIDIA GPU (4+ GB VRAM, CUDA / NVENC) |
| **Python (Installer)** | **Not Required** (Self-contained runtime) | Built into `StickmanStudio-Setup-v3.0.1-x64.exe` |
| **Python (From Source)** | Python 3.11+ | Python 3.12 |
| **Disk Space** | ~300 MB (Lightweight) – ~650 MB (Recommended) | 4+ GB free space (with optional GGUF LLM & exports) |

---

## 📦 Download & Install for Windows (Recommended — Zero Coding Required)

1. Download **`StickmanStudio-Setup-v3.0.1-x64.exe`** and **`SHA256SUMS.txt`** from **[GitHub Releases](https://github.com/atharv01h/Stickman-Studio/releases)**.
2. Verify the SHA-256 checksum if desired and run the setup executable *(if Windows SmartScreen prompts for an unsigned open-source installer, confirm the checksum matches `SHA256SUMS.txt` and choose **More info → Run anyway**)*.
3. Choose any installation drive (`C:`, `D:`, `E:`), pick an installation profile (**Lightweight ~114 MB**, **Recommended ~252 MB**, **Advanced ~333 MB**, or **App Only**), and optionally select a dedicated drive for AI models.
4. Once launched, optionally open **⚙ Settings → Local AI Model** (or **🛠 Repair / Update**) to download a verified GGUF model (**Qwen3 1.7B** `~1.03 GB`, **Qwen2.5 0.5B** `~469 MB`, or **Qwen3 4B** `~2.33 GB`) for embedded `llama.cpp` scene directing and Scene Copilot. See [INSTALLATION.md](INSTALLATION.md), [TROUBLESHOOTING.md](TROUBLESHOOTING.md), and [SECURITY.md](SECURITY.md).

---

## 🛠️ Developer Quick Start (Run From Source)

### 1. Clone the Repository

```bash
git clone https://github.com/atharv01h/Stickman-Studio.git
cd Stickman-Studio
```

### 2. One-Click Setup (Run Once with Internet)

```batch
setup_windows.bat
```

What `setup_windows.bat` / `setup_windows.ps1` configures:
- **Python & Pip Packages**: Installs `requirements.txt` (`PySide6`, `Pillow`, `requests`, `numpy`, `tqdm`, `llama-cpp-python`, `defusedxml`, `jsonschema`, `pydantic`, `soundfile`, `onnxruntime`, `tokenizers`, `kokoro-onnx`, `piper-tts`) using the prebuilt Windows CPU wheel index for `llama-cpp-python` so no C++ compiler is needed.
- **FFmpeg & FFprobe**: Reuses system binaries or downloads verified Gyan.dev builds locally.
- **Neural Voices (`Kokoro-82M INT8`, SHA-256 Verified)**: Caches voices under `%LOCALAPPDATA%\OfflineStickmanStudio\models\` (or legacy `voices\kokoro`).
- **Hardware Acceleration Probe**: Checks NVIDIA NVENC (`h264_nvenc`) with automatic fallback to `libx264`.

> [!NOTE]
> Once dependencies and your chosen models (`Kokoro`, `MiniLM-L6`, optional `GGUF` / `LCM_Dreamshaper_v7`) are downloaded, Stickman Studio runs completely offline.

### 3. Launch, Batch CLI & Automated Tests

```batch
run.bat                                     :: Launch GUI (or: python main.py)
health_check.bat                            :: Verify dependencies, FFmpeg & GPU status
python main.py --smoke-check                :: Headless startup verification
python main.py --diagnostic                 :: Hardware, paths & integrity report
python main.py --batch queue.json           :: Render a saved JSON batch queue headlessly
python -m unittest discover -s tests -v     :: Run automated unit, UI & E2E verification suite
```

---

## 🎬 How to Generate & Edit a Video

1. **Choose Production Mode**: Pick **Moving Stickman** or **✦ Cinematic Illustrated** at the top of the workspace.
2. **Topic, Script & Generation Settings**: Enter a topic, write/improve/auto-generate a script (Solo or Two-Voice Dialogue), choose **`AUTO • AI Script Studio (Best)`** (or any style `S1`–`S18`), and pick **Procedural Vector AI** or **LCM DreamShaper AI**.
3. **Preview, Canvas & Scene Copilot (`🎞 Storyboard`)**: Open **Storyboard** to watch animated previews (**`▶ Play`**), click props/characters directly on the interactive canvas to reposition/resize/rotate, scrub across the **13-track Timeline**, or give **Scene Copilot** natural-language commands (e.g., *"Add a red bus"*, *"Make him walk to her and ask her name"*, *"At 00:15, make the camera zoom in"*). Click **`💾 Keep Edits`** or **Save `.stickproj`** to preserve everything non-destructively.
4. **Export & Creator Tools**: Render MP4 (`9:16`, `16:9`, or `1:1` in `720p` or `1080p`) with `.srt`/`.vtt` captions, or open **Creator Tools** for thumbnails, vertical highlight cuts, hook ideas, retention heuristics, PNG sequences, and transparent WebM overlays.

---

## 📂 Project Structure

```
Stickman-Studio/
├── .github/                           # CI workflow, Windows release workflow, issue & PR templates
│   ├── workflows/
│   │   ├── ci.yml                     # Headless Windows compile & unittest CI
│   │   └── release.yml                # Automated PyInstaller + Inno Setup release workflow
│   ├── ISSUE_TEMPLATE/
│   └── pull_request_template.md
├── assets/fonts/                      # Bundled Caveat & NotoSans fonts + OFL licenses
├── docs/images/                       # Banner, icons, showcases & rendered demo GIFs
├── installer/                         # Inno Setup 6 Windows installer definition
├── manifests/                         # SHA-256 pinned dependency & model download manifests
├── packaging/                         # PyInstaller spec, Windows version info & wizard art
├── scripts/                           # App build, installer build, asset prep & release scripts
├── src/
│   ├── animation/                     # 2-link analytic IK, joint animator & SceneComposer
│   │   ├── assets.py                  # Tight-cropped sprite cache & procedural props
│   │   ├── kinematics.py              # Stateless foot-planted stride & IK solver
│   │   ├── scene_composer.py          # Compositor, transitions, watermarks & RMS lip-sync
│   │   └── stickman.py                # Procedural character rig & facial expressions
│   ├── audio/                         # Procedural DSP music, SFX synthesis & audio mixer
│   ├── captions/                      # Word-level captions, .srt & .vtt export
│   ├── engine/                        # Embedded LLM, Generative Engine, Copilot & Anti-Repetition
│   │   ├── creator_tools.py           # Thumbnails, highlights, hooks & heuristic retention curves
│   │   ├── dynamic_object_engine.py   # Open-ended procedural vector props & defusedxml SVG sanitizer
│   │   ├── edit_operations.py         # Versioned 16-operation transactional Scene Copilot schema
│   │   ├── generative_scene_engine.py # Semantic script -> V3 Scene Graph composition
│   │   ├── json_repair.py             # Bounded JSON extraction & schema repair for GGUF output
│   │   ├── lcm_image_engine.py        # Lazy-loaded local LCM_Dreamshaper_v7 diffusion engine
│   │   ├── llm_manager.py             # Embedded in-process llama.cpp GGUF runtime & catalog
│   │   ├── nl_editor.py               # Offline natural-language scene mutation helpers
│   │   ├── scene_copilot.py           # Stateful Copilot planner, coreference & timestamp resolver
│   │   ├── scene_graph.py             # Persistent V3 13-track Scene Graph & legacy migration
│   │   ├── visual_critic.py           # Deterministic CV + metadata critic & bounded repair
│   │   ├── visual_direction.py        # 11-D Visual DNA scoring & rendered pHash checks
│   │   ├── visual_memory.py           # Bounded local SQLite visual similarity memory
│   │   ├── world_builder.py           # Spatial relation placement & environment composition
│   │   ├── world_state.py             # Cross-scene location, lighting & weather continuity
│   │   └── ...                        # CIS pipeline, scene contract, planner, timeline & QC
│   ├── styles/                        # AUTO synthesizer & S1–S18 visual style packs
│   ├── tts/                           # Kokoro ONNX, Piper, Windows SAPI & RMS speech envelopes
│   ├── ui/                            # Responsive Obsidian Studio PySide6 desktop GUI
│   │   ├── creator_tools_dialog.py    # Offline creator utilities dialog
│   │   ├── diagnostics_dialog.py      # Hardware & prerequisite diagnostic UI
│   │   ├── interactive_canvas.py      # Click/drag/resize/rotate direct canvas editor
│   │   ├── main_window.py             # Responsive studio shell & generation orchestrator
│   │   ├── setup_repair_dialog.py     # Prerequisite installer, GGUF & model repair UI
│   │   ├── storyboard_dialog.py       # Interactive Storyboard, Canvas, Timeline & Copilot workspace
│   │   ├── timeline_widget.py         # 13-track scrubber, trimmer & track toggle timeline
│   │   └── ...                        # Style cards, settings, preview player, queue & brand kit
│   ├── utils/                         # Paths, atomic config, `.stickproj` store, security & updater
│   └── video/                         # Streaming FFmpeg encoder, pipeline & RGBA/PNG exporter
├── tests/                             # Automated headless unittest suite
├── CHANGELOG.md                       # Version history
├── INSTALLATION.md                    # Windows installer & silent CLI guide
├── SECURITY.md                        # Checksum verification & security policy
├── TROUBLESHOOTING.md                 # Common issues & recovery steps
├── THIRD_PARTY_NOTICES.md             # Open-source component licenses
├── main.py                            # GUI launcher, --batch, --setup-sync & --diagnostic CLI
├── requirements.txt                   # Pinned compatible Python dependencies
└── setup_windows.ps1                  # Automated Windows environment & dependency setup
```

---

## 🔧 GPU Acceleration & Memory Tips

- **NVIDIA GPU Offload (Embedded GGUF & NVENC)**:
  Stickman Studio automatically sizes `n_gpu_layers` for GPUs such as the GTX 1650 (4 GB VRAM) when CUDA-enabled `llama-cpp-python` is present and automatically falls back cleanly to multi-threaded CPU execution (`llama-cpp-python` CPU wheel by default). Enable **NVIDIA Hardware Encoding (NVENC)** in **Settings → Performance** for fast `h264_nvenc` MP4 exports.
- **Stage Unloading on 8 GB RAM**:
  Both the **Embedded `llama.cpp` GGUF LLM** (`use_mmap=True`) and optional **`LCM_Dreamshaper_v7`** pipeline unload explicitly after scene planning / illustration so RAM and VRAM remain free for neural TTS synthesis and streaming FFmpeg encoding.

---

## ⭐ Star History

If you love Stickman Studio and want to support free, open-source creative technology, please consider giving us a star! Every star helps creators find open-source alternatives to paid SaaS.

<p align="center">
  <a href="https://star-history.com/#atharv01h/Stickman-Studio&Date">
    <picture>
      <source media="(prefers-color-scheme: dark)" srcset="https://api.star-history.com/svg?repos=atharv01h/Stickman-Studio&type=Date&theme=dark" />
      <source media="(prefers-color-scheme: light)" srcset="https://api.star-history.com/svg?repos=atharv01h/Stickman-Studio&type=Date" />
      <img alt="Stickman Studio Star History Chart" src="https://api.star-history.com/svg?repos=atharv01h/Stickman-Studio&type=Date" width="85%" />
    </picture>
  </a>
</p>

---

## 🤝 Community & Contributions

We welcome contributions from animators, developers, and creators worldwide:
- **Contributing Guidelines**: Check out [CONTRIBUTING.md](CONTRIBUTING.md) for architecture guides and PR instructions.
- **Bug Reports & Ideas**: Open an issue using our [GitHub Issue Templates](https://github.com/atharv01h/Stickman-Studio/issues/new/choose).

---

## 👤 Author & Creator

<table align="center">
  <tr>
    <td align="center">
      <b>Atharv Hatwar</b><br>
      <i>Lead Architect, Designer & Engineer</i><br>
      Creator of <b>Stickman Studio</b><br>
      GitHub: <a href="https://github.com/atharv01h">@atharv01h</a> • Repository: <a href="https://github.com/atharv01h/Stickman-Studio">Stickman-Studio</a>
    </td>
  </tr>
</table>

---

## 📄 License

This project is licensed under the **MIT License** — see the [LICENSE](LICENSE) file for complete details.

```
MIT License

Copyright (c) 2026 Atharv Hatwar

Permission is hereby granted, free of charge, to any person obtaining a copy
of this software and associated documentation files (the "Software"), to deal
in the Software without restriction, including without limitation the rights
to use, copy, modify, merge, publish, distribute, sublicense, and/or sell
copies of the Software, and to permit persons to whom the Software is
furnished to do so, subject to the following conditions:

The above copyright notice and this permission notice shall be included in all
copies or substantial portions of the Software.
```

---

<p align="center">
  <b>Stickman Studio v3.0</b> • Created with ❤️ by <b><a href="https://github.com/atharv01h">Atharv Hatwar</a></b> • Zero Cloud • 100% Offline
</p>

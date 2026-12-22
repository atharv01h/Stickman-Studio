# Changelog — Stickman Studio

All notable changes to Stickman Studio are documented in this file.

## [3.0.1] — 2026-12-22

### Fixed
- Moving Stickman now keeps custom layouts centered and follows the lead actor on standard stages. Object handoffs use the receiver's animated joints. Legacy character IDs work with adaptive styles.
- Both video modes test NVENC, honor the CPU setting and retry failed hardware exports from frame zero with libx264. Cinematic Illustrated retains its animated layers during the retry.
- Exports keep FFmpeg diagnostics and verify streams, timing, dimensions and frame counts before replacing the destination. Short audio is padded to the video timeline.
- Relative project paths now retain narration when FFmpeg joins clips using a temporary playlist.
- Includes the FFmpeg 4.x music ducking, walking arm swing and Linux speech bubble fixes from #2.

## [3.0.0] — 2026-12-18

### Added (Embedded Offline GGUF LLM, Generative Scene Engine, Scene Copilot & Timeline Studio)
- **Embedded Native `llama.cpp` GGUF Runtime (`src/engine/llm_manager.py`, `src/engine/json_repair.py`)**: Runs quantized GGUF models strictly in-process with zero Ollama, LM Studio, or localhost HTTP server dependency; includes automatic NVIDIA GPU layer offloading (4 GB VRAM safe), Ryzen CPU thread sizing, memory-mapped loading (`use_mmap=True`), GBNF grammar-constrained structured JSON decoding, streaming tokens, `threading.Event` cancellation, explicit VRAM/RAM unloading, and SHA-256 + GGUF magic-header verification. Integrated GGUF Model Manager (`Settings -> Local AI Model`) supports curated Hugging Face downloads (`Qwen3 1.7B Q4_K_M`, `Qwen2.5 0.5B Q4_K_M`, `Qwen3 4B Q4_K_M`).
- **Generative Scene Engine & World Builder (`src/engine/generative_scene_engine.py`, `src/engine/world_builder.py`, `src/engine/world_state.py`, `src/engine/story_context.py`)**: Semantic script analysis, actor/location extraction, beat decomposition, spatial relation placement (`beside`, `left_of`, `right_of`, `above`, `behind`, etc.) with collision-aware stage coordinates, and cross-scene continuity for characters, held props, location, time of day, and weather.
- **Open-Ended Dynamic Procedural Object & Safe SVG Engine (`src/engine/dynamic_object_engine.py`, `src/engine/vector_drawing.py`)**: Synthesizes multi-layer animated vector props (buses, airplanes, motorcycles, trains, lamps, buildings, trees, furniture, mugs/doughnuts, scientific gear, custom objects) anchored properly to ground/table planes (`floor_y` support) and persisted cleanly in a reusable asset registry, with `defusedxml`-backed SVG sanitization prohibiting scripts and unsafe external links.
- **Multi-Dimensional Anti-Repetition & SQLite Visual Memory (`src/engine/visual_direction.py`, `src/engine/visual_memory.py`, `src/engine/scene_contract.py`)**: Scores candidate compositions using 11-dimension scene fingerprints plus real rendered perceptual-hash checks at `20%`, `50%`, and `80%` sample points, backed by bounded local SQLite visual history (`visual-memory.sqlite3`).
- **Scene Copilot & Transactional Structured Edit Operations (`src/engine/scene_copilot.py`, `src/engine/edit_operations.py`, `src/engine/nl_editor.py`)**: Natural-language multi-clause editing supporting 16 validated schema operations, conversational coreference (`him`, `her`, `it`, `previous color`), ambiguity clarification instead of silent guessing, timestamp targeting (`At 00:15, ...`), and full undo/redo snapshots.
- **Persistent V3 Scene Graph, `.stickproj` Projects, Direct Canvas & 13-Track Timeline (`src/engine/scene_graph.py`, `src/utils/project_store.py`, `src/ui/interactive_canvas.py`, `src/ui/timeline_widget.py`)**: Versioned `.stickproj` format with atomic saves, autosave crash recovery, backup `.bak` recovery, interactive canvas click/Shift+Click selection, drag/resize/rotate handles with snap guides, and a 13-track interactive timeline (`Scenes` through `Transitions`) with scrubbing, frame stepping, zoom, snap, clip trimming, splitting, reordering, and lock/mute/visibility toggles.
- **Analytic Inverse Kinematics & Visual Critic (`src/animation/kinematics.py`, `src/engine/visual_critic.py`)**: Stateless two-link analytic IK and foot-planted stride evaluation shared identically across live seeks, previews, and exports, paired with a deterministic CV + metadata critic (`metadata_and_frames` vs `metadata_only` honesty) and bounded auto-repair.
- **New Visual Styles & Offline Creator Tools (`src/styles/style_packs.py`, `src/engine/creator_tools.py`, `src/video/creator_exporter.py`, `src/ui/creator_tools_dialog.py`)**: Added **`S16 Paper Cutout Diorama`**, **`S17 Clay-Inspired Sculpted Studio`**, and **`S18 Educational Infographic Clean`** (`19` total Mode 1 choices: `auto` + S1–S18), plus offline thumbnail composition, highlight short extraction, hook suggestions, heuristic audience-retention curve estimation, pronunciation glossary, and PNG image sequence / transparent VP9 WebM export.

### Fixed & Improved
- **Responsive Desktop Workspace & Storyboard Live Editor (`src/ui/main_window.py`, `src/ui/style_cards.py`, `src/ui/storyboard_dialog.py`)**: Reduced minimum window footprint (`780x620`), wrapped toolbar and Step 2 controls so panels no longer clip on compact screens, added dynamic 1/2/3-column grid reflow for style cards, pre-populated editable storyboard scenes cleanly alongside `▶ Play` live animation preview and `💾 Keep Edits`, and wired a persistent session `SceneCopilot` inside the Storyboard dialog.
- **GGUF Download & Startup Stability (`main.py`, `src/engine/llm_manager.py`, `src/ui/settings_dialog.py`, `src/animation/assets.py`, `src/ui/preview_player.py`)**: Fixed missing `get_llm_dir` / `re` / `Any` imports, resolved splash crash-recovery deadlock, fixed `LLMManager.pull_model` callback signature, updated `Qwen3-1.7B-Q4_K_M.gguf` mirror URL to `unsloth/Qwen3-1.7B-GGUF` with verified SHA-256 checksums, and added explicit HTTP status/cancellation error reporting.

## [2.7.0] — 2026-12-15

### Added (Windows Desktop Distribution, Installer & Maintenance Suite)
- **Native Windows Executable (`StickmanStudio.exe`)**: Packaged via PyInstaller `--onedir` with embedded multi-size icon, Windows `VSVersionInfo` metadata, single-instance activation guard (`QLocalServer`), and console-free GUI launch.
- **Professional Windows Installer (`StickmanStudio-Setup-v2.7.0-x64.exe`)**: Inno Setup 6 online-capable installer with hardware detection, arbitrary drive selection (`C:`, `D:`, `E:`), non-admin per-user or all-users install, Desktop & Start Menu shortcuts (including Diagnostic Mode and Dependency Repair), and clean Windows Settings uninstaller with optional settings/model preservation.
- **Intelligent Prerequisite & Resumable Model Downloader (`src/utils/prereq_manager.py`, `src/ui/setup_repair_dialog.py`)**: Detects and reuses existing VC++ Redistributable x64, FFmpeg/FFprobe, Kokoro-82M INT8/FP16, and Neural Semantic Brain (`all-MiniLM-L6-v2` INT8); supports multi-mirror fallback (Hugging Face CDN & `www.gyan.dev` primary mirrors), 6-stream parallel HTTP `Range` `.part`/`.chunks.json` pause/resume, download speed/ETA, retries, SHA-256 verification, and Authenticode verification for VC++ Redistributable.
- **First-Launch Experience, System Diagnostics & Selective Repair (`src/ui/diagnostics_dialog.py`)**: Automatic first-launch hardware profiling, `--diagnostic` mode, and selective integrity repair without overwriting user settings or intact models.
- **GitHub Releases Software Updater (`src/utils/updater.py`, `src/ui/update_dialog.py`)**: Semantic version check against GitHub Releases with release-notes preview, mandatory SHA-256 verification before launching update setup, and full preservation of user data and downloaded AI models.
- **Release Automation & Manifests**: Added `manifests/dependencies.json`, `manifests/models.json`, `requirements-lock.txt`, `scripts/build_app.ps1`, `scripts/build_installer.ps1`, `scripts/release.ps1`, and `.github/workflows/release.yml`.
- **Documentation**: Added `INSTALLATION.md`, `TROUBLESHOOTING.md`, `SECURITY.md`, `THIRD_PARTY_NOTICES.md`, `CHANGELOG.md`, and `RELEASE_ENGINEERING/`.

### Core Engine & Creator Tools (v2.7)
- Pure-Python animated multi-sprite compositor (`src/engine/cis_manifest_renderer.py`) with zero Node.js dependency.
- Interactive pre-render Storyboard Editor (`src/ui/storyboard_dialog.py`), Creator Brand Kit (`src/ui/brand_kit_dialog.py`), and non-blocking Batch Render Queue (`--batch`).
- RMS speech-envelope lip-sync, companion `.srt`/`.vtt` export, and preview Safe-Zone HUD.
- SHA-256 download integrity checks (`src/utils/security_utils.py`), atomic config persistence in `%LOCALAPPDATA%\OfflineStickmanStudio\`, and 7-day temp cache pruning.


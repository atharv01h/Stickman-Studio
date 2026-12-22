<p align="center">
  <img src="docs/images/banner.png" width="100%" alt="Stickman Studio — a stick figure leaps along a trail of animation keyframes">
</p>

<h1 align="center">Turn a script into a stick figure animation</h1>

<p align="center">
  Stickman Studio is a free, open-source video editor for Windows.<br>
  Direct characters, add narration and captions, then export an MP4 on your PC.
</p>

<p align="center">
  <strong><a href="https://github.com/atharv01h/Stickman-Studio/releases/download/v3.0.1/StickmanStudio-Setup-v3.0.1-x64.exe">Download v3.0.1 for Windows x64</a></strong>
  &nbsp; · &nbsp; <a href="https://github.com/atharv01h/Stickman-Studio/releases/download/v3.0.1/SHA256SUMS.txt">SHA-256 checksums</a>
  &nbsp; · &nbsp; <a href="https://github.com/atharv01h/Stickman-Studio/releases/tag/v3.0.1">Release notes</a>
  &nbsp; · &nbsp; <a href="https://stickmanstudio.netlify.app/">Website</a>
</p>

<p align="center">
  <a href="https://github.com/atharv01h/Stickman-Studio/actions/workflows/ci.yml"><img alt="Build and test status on main" src="https://github.com/atharv01h/Stickman-Studio/actions/workflows/ci.yml/badge.svg?branch=main"></a>
</p>

[Install](#install-on-windows) · [Make a video](#make-your-first-video) · [Explore styles](#choose-a-visual-style) · [Export](#export-and-share) · [Troubleshooting](#troubleshooting) · [Run from source](#run-from-source)

## Made with Stickman Studio

| Overthinking at Night | The Illusion of Control | The Martyr Trap | Emotional Utility |
| :---: | :---: | :---: | :---: |
| ![Animation about overthinking at night](docs/images/demos/demo1_overthinking_night.gif) | ![Animation about control and puppet strings](docs/images/demos/demo2_illusion_puppet.gif) | ![Animation about self-sacrifice](docs/images/demos/demo3_martyr_trap.gif) | ![Animation about how people remember feelings](docs/images/demos/demo4_remember_utility.gif) |

These silent GIFs show excerpts from portrait videos. In the editor, you can pair the animation with a local voice, a recording or a two-person conversation.

**Your projects stay on your PC.** Setup needs an internet connection to download components. Once installed, you can write, animate, narrate and render offline without an account or API key.

## Install on Windows

Use **Windows 10 or 11 (64-bit)**. We recommend 8 GB of RAM. For a 4 GB machine, start with Lightweight and 720p. The installer includes the Python runtime, and a CPU is enough to export video.

1. Download the [Windows installer](https://github.com/atharv01h/Stickman-Studio/releases/download/v3.0.1/StickmanStudio-Setup-v3.0.1-x64.exe) (116 MiB) and [SHA256SUMS.txt](https://github.com/atharv01h/Stickman-Studio/releases/download/v3.0.1/SHA256SUMS.txt).
2. The installer is unsigned. In PowerShell, open the download folder, run this command and compare the result with the installer entry in `SHA256SUMS.txt`. Stop if they differ.

   ```powershell
   Get-FileHash .\StickmanStudio-Setup-v3.0.1-x64.exe -Algorithm SHA256
   ```

3. Run the installer, choose a profile and select where to store models. Launch **Stickman Studio** from the Start menu when setup finishes.

| Profile | Extra download | What you get |
| --- | ---: | --- |
| **Recommended** | ~252 MB | FFmpeg and FFprobe, Kokoro INT8 narration and MiniLM for matching text to scenes |
| **Lightweight** | ~114 MB | FFmpeg and FFprobe with the Windows SAPI voices already on your PC |
| **Advanced** | ~333 MB | FFmpeg and FFprobe, Kokoro FP16, MiniLM and a Piper US English voice |
| **App Only** | None | The editor alone. Use **Repair** to install missing components before rendering. |

For custom drives, silent installation and model storage, see the [installation guide](INSTALLATION.md).

## Make your first video

1. Choose **Moving** and enter **The first step** under **Topic & Hook**.
2. In **Narration Script**, choose **Use my script** and paste this short example.

   > Maya walks through the park. She spots a friend and waves. They climb the hill together. From the top, the whole city lights up.

3. Pick a voice under **Voice & Speech**. Choose **9:16** for a phone screen, **16:9** for widescreen or **1:1** for a square post.
4. Try **Fast Preview** to check the pacing. Open **Storyboard** to adjust the action. If prompted, let Studio create draft scenes from your script.
5. Select **Keep Edits**, save the project with `Ctrl+S`, then choose **Generate Video**.

![The Moving workspace with the park script, portrait video settings and a preview of a stick figure](docs/images/ui_studio.png)

### Direct a scene

Select a scene in the storyboard and move a character or prop on the canvas. Scrub the 13-track timeline to check when the action starts, zoom in to refine the timing or split a scene into two shots. Undo and redo let you try different arrangements.

With **Scene Copilot**, try a small edit such as *Add a lamp beside him*. Preview the change, apply it and choose whether to accept or discard it.

![Storyboard showing four scenes, two characters in the park and a Scene Copilot edit](docs/images/storyboard.png)

| Shortcut | Action | Shortcut | Action |
| --- | --- | --- | --- |
| `Ctrl+S` | Save project | `Ctrl+Shift+S` | Open storyboard |
| `Ctrl+Enter` | Generate video | `Ctrl+B` | Add project to the batch queue |
| `Ctrl+,` | Open settings | | |

## Choose a visual style

| Mode | Best for | How it moves |
| --- | --- | --- |
| **Moving** | Character stories, conversations and physical comedy | Characters walk, run, gesture and hand objects to one another. The camera can follow the lead actor. |
| **Illustrated (CIS)** | Narrated explainers, diagrams and visual metaphors | Cinematic Illustrated Stickman builds shots from layers. Keyframes animate props, text and camera moves. |

In **Moving**, choose **Auto** to let the style adapt to each scene, or pick a consistent look such as RSA Whiteboard Explainer, Pop Art & Retro Comic or Cyberpunk Neon Terminal. In **Illustrated**, use **Generate Illustrated Video** to render the sequence.

<details>
<summary><strong>View the style gallery and background comparison</strong></summary>

### Moving styles

![Examples of the same stick figure treatment across different colors, textures and line styles](docs/images/auto_styles_showcase.png)

### Illustrated scenes

![Examples of layered compositions for illustrated videos](docs/images/cis_choreographies_showcase.png)

### Backgrounds

Use procedural scenery for a quick setup. The optional LCM DreamShaper background generator requires a separate local model.

![Comparison of a procedural background and a locally generated DreamShaper background](docs/images/lcm_vs_procedural.png)

</details>

### Optional local AI

You can start with the built-in scene planner. Use **Auto-Generate** to draft a script from a topic or **Improve** to revise your own text.

For model-assisted scene direction and Copilot edits, open **Settings → AI Model** and download a GGUF model. The embedded `llama.cpp` runtime supports Qwen2.5 0.5B, Qwen3 1.7B and Qwen3 4B. These downloads are separate from the installation profiles.

## Export and share

- **Narration and captions** — Choose a solo script or two-voice dialogue, or bring your own MP3 or WAV. Use **Audio & Captions** for music and word highlighting. Enable companion `.srt` files in **Settings → Output** if you need separate subtitles.
- **Video** — Export a 720p or 1080p MP4 with H.264 video and AAC audio. The installed app saves videos to `%USERPROFILE%\Videos\Stickman Studio` by default. Source builds use `output/`.
- **Branding and reuse** — Set a watermark in **Brand Kit**. Open **Tools** for thumbnails, short highlights, PNG sequences and transparent WebM overlays.
- **Multiple projects** — Save scripts and scene edits in `.stickproj` files. Studio autosaves your session for crash recovery and can open older `project_*.json` files. Add projects to the batch queue to render them in order.

## What changed in v3.0.1

- **Character motion** keeps custom layouts centered, tracks the lead actor on standard stages and uses the receiving character’s moving joints for handoffs. Adaptive styles also recognize older character IDs.
- **Hardware encoding** now tests NVIDIA NVENC in both modes. If it fails during export, Studio restarts from frame zero on the CPU with `libx264` and preserves illustrated layers.
- **Video checks** use FFprobe to verify streams, timing, dimensions and frame count before replacing an existing file. Short audio is padded to the video duration.
- **Audio and compatibility** fixes preserve narration in projects with relative paths, restore music ducking on FFmpeg 4.x and improve walking arm swings and Linux speech bubbles.

See the [full changelog](CHANGELOG.md) for earlier releases.

## Troubleshooting

| Symptom | What to try |
| --- | --- |
| Missing voices, FFmpeg or FFprobe | Open **Repair** and choose **Download / Repair Missing**. Check the model storage folder if you moved it. |
| Export restarts at zero | Allow the CPU retry to finish. To use CPU encoding from the start, clear **Use NVIDIA Hardware Encoding (NVENC)** in **Settings → Output**. |
| Export fails or an old MP4 remains | Close players using the destination, check free space and look for the first FFmpeg error in the log. A failed export leaves a previous verified file in place. |

Find the log at `%LOCALAPPDATA%\OfflineStickmanStudio\logs\stickman_studio.log`. When [reporting a bug](https://github.com/atharv01h/Stickman-Studio/issues/new/choose), include the mode, resolution, frame rate and relevant error lines. Remove personal paths and private project content first. See the [troubleshooting guide](TROUBLESHOOTING.md) for diagnostics and recovery.

## Run from source

For Windows development, install Git and Python 3.11 or newer. CI uses Python 3.12. Run these commands in PowerShell.

```powershell
git clone https://github.com/atharv01h/Stickman-Studio.git
cd Stickman-Studio
.\setup_windows.bat
.\health_check.bat
.\run.bat
```

### Command line and tests

Run commands from the repository root. For render tests, make sure both `ffmpeg` and `ffprobe` are on `PATH`.

```powershell
python main.py --smoke-check
python main.py --diagnostic-json
python -m compileall -q src main.py tests
$previousPlatform = $env:QT_QPA_PLATFORM
try {
    $env:QT_QPA_PLATFORM = "offscreen"
    python -m unittest discover -s tests -v
} finally {
    $env:QT_QPA_PLATFORM = $previousPlatform
}
```

Use `python main.py --diagnostic` for interactive diagnostics. To render a saved batch queue without the editor, run `python main.py --batch queue.json`. The command updates job status in the queue file.

### Where to start in the code

| Area | Source |
| --- | --- |
| Planning and editing | [Scene engine](src/engine/generative_scene_engine.py) · [Scene Copilot](src/engine/scene_copilot.py) · [Storyboard](src/ui/storyboard_dialog.py) · [Timeline](src/engine/timeline_manager.py) |
| Moving | [Scene composer](src/animation/scene_composer.py) · [Video pipeline](src/video/pipeline.py) |
| Illustrated | [Manifest builder](src/engine/cis_manifest_builder.py) · [Layer renderer](src/engine/cis_manifest_renderer.py) · [Illustrated pipeline](src/engine/cis_pipeline.py) |
| Sound and export | [Audio mixer](src/audio/mixer.py) · [Encoder and validation](src/video/encoder.py) |

## Contributing and license

See [CONTRIBUTING.md](CONTRIBUTING.md) for development and pull requests. Follow the [security policy](SECURITY.md) to report vulnerabilities privately.

Created by [Atharv Hatwar](https://github.com/atharv01h). Stickman Studio is released under the [MIT License](LICENSE). Bundled components and models have their own [third-party notices](THIRD_PARTY_NOTICES.md).

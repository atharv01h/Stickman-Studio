# Troubleshooting Guide — Stickman Studio

## 1. SmartScreen Shows "Windows protected your PC"
Open-source releases are distributed without a paid Authenticode certificate. Always verify `StickmanStudio-Setup-v3.0.1-x64.exe` against the official `SHA256SUMS.txt` from GitHub Releases, then click **More info → Run anyway**.

## 2. Missing or Corrupted FFmpeg / AI Models
If a download was interrupted or a model file was moved or corrupted:
1. Open **Stickman Studio**, click **🛠 Repair / Update → Repair / Verify Dependencies & Models** (or launch **Repair & Verify Dependencies** from the Start Menu).
2. Click **Download / Repair Missing**.
   - Previously verified models are preserved and reused automatically.
   - Partial `.part` downloads in `%LOCALAPPDATA%\OfflineStickmanStudio\installer_cache\` resume via HTTP `Range` requests without restarting from 0%.

## 3. Diagnostic Report & Log Files
Run **Stickman Studio (Diagnostic Mode)** from the Start Menu, or run:
```powershell
StickmanStudio.exe --diagnostic
```
Log files live at:
```text
%LOCALAPPDATA%\OfflineStickmanStudio\logs\stickman_studio.log
```

## 4. Video Export Fails or Slow Encoding
- Check **System Diagnostics** to verify `FFmpeg` and `FFprobe` are green (`INSTALLED` or `REUSABLE`).
- If NVIDIA GPU NVENC fails due to an older driver, open **Settings → Output** and uncheck **Use NVIDIA Hardware Encoding (NVENC)** to switch to universal CPU `libx264` encoding.

### Windows pipe errors and empty MP4s
An error such as `[Errno 22] Invalid argument` or a broken pipe can occur after FFmpeg stops accepting frames. In v3.0.1, check the export log for the first FFmpeg error, the selected encoder and its exit code. If NVENC fails, let the CPU retry finish. It starts at frame zero and can take longer.

If the CPU attempt also fails, check for a missing image or narration file, free space and write access to the output folder. Close any player locking the destination. Repair missing FFmpeg or FFprobe using section 2. Only verified exports replace the destination, so an older file may still be present.

When reporting a failure, include the mode, frame size, frame rate, FFmpeg version and error lines from both attempts. Remove personal paths, credentials and private project content. Avoid running scripts from issue comments.

## 5. Kokoro Voices Not Showing Up
- Verify `%LOCALAPPDATA%\OfflineStickmanStudio\models\kokoro` (or your custom Model Storage Folder) contains both `kokoro-v1.0.int8.onnx` (or `fp16`) and `voices-v1.0.bin`.
- Windows built-in SAPI voices remain available immediately even without Kokoro weights.

## 6. Resetting Corrupted Configuration
Close Stickman Studio and rename or remove `%LOCALAPPDATA%\OfflineStickmanStudio\settings.json`. On the next launch, Stickman Studio recreates clean defaults without touching your output videos or downloaded models.


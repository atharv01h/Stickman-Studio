# Installation Guide — Stickman Studio (Windows 10 / 11 x64)

## 1. Recommended Installation (Windows Setup Executable)

1. Download **`StickmanStudio-Setup-v3.0.1-x64.exe`** and **`SHA256SUMS.txt`** from the [GitHub Releases](https://github.com/atharv01h/Stickman-Studio/releases) page.
2. *(Optional Integrity Verification)* Verify the installer checksum in PowerShell:
   ```powershell
   Get-FileHash .\StickmanStudio-Setup-v3.0.1-x64.exe -Algorithm SHA256
   ```
   Confirm the hash matches `SHA256SUMS.txt`.
3. Double-click `StickmanStudio-Setup-v3.0.1-x64.exe`.
   - *SmartScreen Note:* Because open-source builds are unsigned without a paid EV Authenticode certificate, Windows Defender SmartScreen may display *"Windows protected your PC"*. Click **More info → Run anyway** after verifying the SHA-256 hash.
4. Review your **Detected Hardware & Prerequisites** screen.
5. Choose any installation drive and folder (`C:`, `D:`, `E:`, paths with spaces or Unicode are supported). Admin elevation is **not** required for per-user installation.
6. Select your **Installation Profile**:
   - **Recommended (~252 MB download):** Core Studio + FFmpeg 9.1 + Kokoro-82M INT8 (54 offline neural voices) + Neural Semantic Brain (`all-MiniLM-L6-v2` INT8).
   - **Lightweight (~114 MB download):** Core Studio + FFmpeg 9.1 + Windows SAPI Offline Voices.
   - **Advanced (~333 MB download):** Core Studio + FFmpeg 9.1 + Kokoro-82M FP16 + Neural Semantic Brain + Piper US English Voice.
   - **App Only (0 MB download):** Core app binaries only; configure FFmpeg and AI models later inside **Repair / Update**.
   - *(Optional Embedded GGUF LLM):* After launching, open **Settings → Local AI Model** (or **Setup & Repair**) to download **Qwen3 1.7B** (`~1.03 GiB`), **Qwen2.5 0.5B** (`~469 MB`), or **Qwen3 4B** (`~2.33 GiB`) into `%LOCALAPPDATA%\OfflineStickmanStudio\models\llm\` for embedded `llama.cpp` scene directing and Scene Copilot.
7. Choose a **Model Storage Location** (defaults to `%LOCALAPPDATA%\OfflineStickmanStudio\models`; you can point it to `D:\` or `E:\` to save C: space).
8. Wait for the resumable prerequisite downloader to finish verifying checksums, then launch **Stickman Studio** from your Desktop or Start Menu shortcut.

---

## 2. Silent / Unattended Installation

```powershell
.\StickmanStudio-Setup-v3.0.1-x64.exe /VERYSILENT /DIR="D:\Apps\Stickman Studio" /PROFILE=recommended
```

For automated offline smoke testing without downloading models:
```powershell
.\StickmanStudio-Setup-v3.0.1-x64.exe /VERYSILENT /PROFILE=core_only
```

---

## 3. Uninstallation

Open **Windows Settings → Apps → Installed apps → Stickman Studio → Uninstall** (or use the Start Menu uninstall shortcut).
The uninstaller safely closes running app processes and lets you choose whether to keep or delete:
- Your settings, saved projects, and Brand Kit
- Your downloaded AI models and voice packs


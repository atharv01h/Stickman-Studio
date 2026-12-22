"""Central application metadata and semantic version constants."""
from __future__ import annotations

APP_NAME = "Stickman Studio"
APP_EXE_NAME = "StickmanStudio.exe"
APP_INTERNAL_NAME = "OfflineStickmanStudio"
APP_VERSION = "3.0.1"
APP_VERSION_TUPLE = (3, 0, 1, 0)
APP_PUBLISHER = "Atharv Hatwar"
APP_COPYRIGHT = "Copyright (c) 2026 Atharv Hatwar"
APP_REPO_OWNER = "atharv01h"
APP_REPO_NAME = "Stickman-Studio"
APP_REPO_URL = f"https://github.com/{APP_REPO_OWNER}/{APP_REPO_NAME}"
APP_RELEASES_API_URL = f"https://api.github.com/repos/{APP_REPO_OWNER}/{APP_REPO_NAME}/releases/latest"
APP_RELEASES_PAGE_URL = f"{APP_REPO_URL}/releases"
APP_WEBSITE_URL = "https://stickmanstudio.netlify.app/"
APP_USER_AGENT = f"StickmanStudio/{APP_VERSION} (+{APP_REPO_URL})"


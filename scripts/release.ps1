<#
.SYNOPSIS
    Publishes a verified release to GitHub Releases using gh CLI or GitHub REST API via git credentials.
#>
[CmdletBinding()]
param(
    [string]$Tag = "v3.0.1",
    [switch]$DryRun
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $PSScriptRoot
Set-Location $RepoRoot

$ReleaseDir = Join-Path $RepoRoot "release"
$SetupExe = Get-ChildItem $ReleaseDir -Filter "StickmanStudio-Setup-v*-x64.exe" | Sort-Object LastWriteTime -Descending | Select-Object -First 1
if (-not $SetupExe) { throw "Missing setup executable in $ReleaseDir" }
$SumFile = Join-Path $ReleaseDir "SHA256SUMS.txt"
$NotesFile = Join-Path $ReleaseDir "RELEASE_NOTES.md"

foreach ($req in @($SetupExe.FullName, $SumFile, $NotesFile)) {
    if (-not (Test-Path $req)) { throw "Missing release artifact: $req" }
}

$expectedLine = (Get-Content $SumFile -Raw).Trim()
$actualHash = (Get-FileHash -Path $SetupExe.FullName -Algorithm SHA256).Hash.ToLowerInvariant()
if (-not $expectedLine.StartsWith($actualHash)) {
    throw "SHA256SUMS.txt mismatch! Expected prefix $actualHash, got: $expectedLine"
}
Write-Host "Verified checksum: $actualHash" -ForegroundColor Green

if ($DryRun) {
    Write-Host "[DryRun] Would publish $Tag with $($SetupExe.Name) + SHA256SUMS.txt." -ForegroundColor Yellow
    exit 0
}

$gh = Get-Command gh -ErrorAction SilentlyContinue
if ($gh) {
    & gh release create $Tag $SetupExe.FullName $SumFile (Join-Path $RepoRoot "INSTALLATION.md") (Join-Path $RepoRoot "TROUBLESHOOTING.md") --title "Stickman Studio $Tag" --notes-file $NotesFile
    if ($LASTEXITCODE -ne 0) { throw "gh release create failed." }
    Write-Host "Published GitHub Release $Tag via gh CLI." -ForegroundColor Green
    exit 0
}

# Fallback: GitHub REST API using transient token from GITHUB_TOKEN or git credential manager
python -c "
import json, os, subprocess, sys
from pathlib import Path
import requests

tag = sys.argv[1]
setup_path = Path(sys.argv[2])
sum_path = Path(sys.argv[3])
notes_path = Path(sys.argv[4])
root = Path(sys.argv[5])

tok = os.environ.get('GITHUB_TOKEN', '').strip()
if not tok:
    p = subprocess.run(['git', 'credential', 'fill'], input='protocol=https\nhost=github.com\n\n', capture_output=True, text=True)
    for line in p.stdout.splitlines():
        if line.startswith('password='):
            tok = line.split('=', 1)[1].strip()
            break
if not tok:
    raise SystemExit('No GITHUB_TOKEN or git credential available for GitHub Release upload.')

headers = {
    'Authorization': f'Bearer {tok}',
    'Accept': 'application/vnd.github+json',
    'User-Agent': 'StickmanStudio-ReleaseScript',
}
api_base = 'https://api.github.com/repos/atharv01h/Stickman-Studio'
notes = notes_path.read_text(encoding='utf-8')

r_get = requests.get(f'{api_base}/releases/tags/{tag}', headers=headers, timeout=20)
if r_get.status_code == 200:
    rel = r_get.json()
    print('Found existing release:', rel['html_url'])
else:
    r_create = requests.post(
        f'{api_base}/releases',
        headers=headers,
        json={'tag_name': tag, 'name': f'Stickman Studio {tag}', 'body': notes, 'draft': False, 'prerelease': False},
        timeout=30,
    )
    r_create.raise_for_status()
    rel = r_create.json()
    print('Created release:', rel['html_url'])

upload_url = rel['upload_url'].split('{', 1)[0]
existing = {a['name']: a['id'] for a in rel.get('assets', [])}
assets = [
    (setup_path, 'application/vnd.microsoft.portable-executable'),
    (sum_path, 'text/plain'),
    (root / 'INSTALLATION.md', 'text/markdown'),
    (root / 'TROUBLESHOOTING.md', 'text/markdown'),
]
for fpath, ctype in assets:
    if fpath.name in existing:
        requests.delete(f'{api_base}/releases/assets/{existing[fpath.name]}', headers=headers, timeout=20)
    with open(fpath, 'rb') as fh:
        up = requests.post(
            f'{upload_url}?name={fpath.name}',
            headers={**headers, 'Content-Type': ctype},
            data=fh,
            timeout=300,
        )
        up.raise_for_status()
        print('Uploaded asset:', fpath.name, up.json().get('size'), 'bytes')
" $Tag $SetupExe.FullName $SumFile $NotesFile $RepoRoot
if ($LASTEXITCODE -ne 0) { throw "GitHub REST API release upload failed." }

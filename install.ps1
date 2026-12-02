<#
.SYNOPSIS
    Automated installer for Presentation Assistant, its 8 bundled skills, Python dependencies, and optional repositories.
.DESCRIPTION
    1. Installs presentation-assistant into %USERPROFILE%\.gemini\config\skills\presentation-assistant
    2. Installs the 8 bundled skills from bundled-skills\
    3. Optionally installs Python dependencies from requirements.txt
    4. Interactively lets you clone optional external repository groups (core, moodle, tts, or all)
#>
param(
    [switch]$Force,
    [switch]$InstallPythonDeps,
    [switch]$SkipOptional,
    [switch]$IncludeCoreRepos,
    [switch]$IncludeMoodleRepos,
    [switch]$IncludeTtsRepos,
    [switch]$IncludeAllRepos,
    [string]$ExternalToolsDir = ""
)

$ErrorActionPreference = "Stop"
$RepoRoot = Split-Path -Parent $MyInvocation.MyCommand.Path
$SkillsRoot = Join-Path $env:USERPROFILE ".gemini\config\skills"
$DepsFile = Join-Path $RepoRoot "dependencies.json"

if (-not (Test-Path $DepsFile)) {
    Write-Error "dependencies.json not found in $RepoRoot"
    exit 1
}

$Deps = Get-Content $DepsFile -Raw -Encoding UTF8 | ConvertFrom-Json
New-Item -ItemType Directory -Force -Path $SkillsRoot | Out-Null

Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "  Presentation Assistant - Automated Skills & Tools Installer" -ForegroundColor Cyan
Write-Host "=================================================================" -ForegroundColor Cyan
Write-Host "Global skills directory: $SkillsRoot`n"

# 1. Install the main hub skill
$HubTarget = Join-Path $SkillsRoot "presentation-assistant"
New-Item -ItemType Directory -Force -Path $HubTarget | Out-Null
Copy-Item -Path (Join-Path $RepoRoot "SKILL.md") -Destination $HubTarget -Force
if (Test-Path (Join-Path $HubTarget "references")) {
    Remove-Item -Recurse -Force (Join-Path $HubTarget "references")
}
Copy-Item -Path (Join-Path $RepoRoot "references") -Destination $HubTarget -Recurse -Force
Write-Host "[OK] 1/4 Main skill 'presentation-assistant' installed." -ForegroundColor Green

# 2. Install the 8 bundled skills
Write-Host "`n[2/4] Installing bundled skills from bundled-skills/..." -ForegroundColor Yellow
foreach ($skill in $Deps.bundled_skills) {
    $srcDir = Join-Path $RepoRoot $skill.path
    $dstDir = Join-Path $SkillsRoot $skill.name
    if ((Test-Path $dstDir) -and (-not $Force)) {
        Write-Host "  [SKIP] $($skill.name) already exists (use -Force to overwrite)." -ForegroundColor DarkGray
    } else {
        if (Test-Path $dstDir) { Remove-Item -Recurse -Force $dstDir }
        Copy-Item -Path $srcDir -Destination $dstDir -Recurse -Force
        Write-Host "  [OK]   $($skill.name) installed." -ForegroundColor Green
    }
}

# 3. Optional Python dependencies
Write-Host "`n[3/4] Python dependencies (requirements.txt)" -ForegroundColor Yellow
$reqFile = Join-Path $RepoRoot "requirements.txt"
$doPip = $InstallPythonDeps
if ((-not $doPip) -and (-not $SkipOptional)) {
    $pipAns = Read-Host "Install core Python dependencies (rdkit, mkdocs-material, python-pptx, browser-use, mcp)? [y/N]"
    if ($pipAns.Trim().ToUpper() -eq "Y") { $doPip = $true }
}
if ($doPip -and (Test-Path $reqFile)) {
    $pyCmd = Get-Command python -ErrorAction SilentlyContinue
    if ($pyCmd) {
        Write-Host "  [PIP] Installing from requirements.txt..." -ForegroundColor Cyan
        & python -m pip install -r $reqFile
        Write-Host "  [OK]  Python dependencies installed." -ForegroundColor Green
    } else {
        Write-Warning "  [WARN] Python not found in PATH; skipping pip install."
    }
} else {
    Write-Host "  [SKIP] Python dependency installation skipped." -ForegroundColor DarkGray
}

# 4. Optional external repositories
Write-Host "`n[4/4] Optional external repositories (15 repos in dependencies.json)" -ForegroundColor Yellow
if ([string]::IsNullOrWhiteSpace($ExternalToolsDir)) {
    $ExternalToolsDir = Join-Path $RepoRoot "external_tools"
}

$reposToClone = @()
if ($IncludeAllRepos) {
    $reposToClone = $Deps.optional_external_repos
} else {
    if ($IncludeCoreRepos) { $reposToClone += ($Deps.optional_external_repos | Where-Object { $_.category -eq "core" }) }
    if ($IncludeMoodleRepos) { $reposToClone += ($Deps.optional_external_repos | Where-Object { $_.category -eq "moodle" }) }
    if ($IncludeTtsRepos) { $reposToClone += ($Deps.optional_external_repos | Where-Object { $_.category -eq "tts" }) }
}

if (($reposToClone.Count -eq 0) -and (-not $SkipOptional)) {
    Write-Host ""
    Write-Host "Which optional repository groups would you like to clone into '$ExternalToolsDir'?" -ForegroundColor White
    Write-Host "  [C] Core (browser-use, playwright-mcp, marp-cli, mkdocs-material)"
    Write-Host "  [M] Core + Moodle (adds py2gift, moodle-cli, moodle-mcp, moodle-mcp-server, moodle-ai-assistant)"
    Write-Host "  [A] All 15 repositories (includes TTS: edge-tts, kokoro, piper1-gpl, coqui-ai-TTS)"
    Write-Host "  [N] None for now (skills and moodle_agent work using installed Python packages)"
    $choice = Read-Host "Choose an option [C/M/A/N] (default: N)"
    switch ($choice.Trim().ToUpper()) {
        "C" { $reposToClone = $Deps.optional_external_repos | Where-Object { $_.category -eq "core" } }
        "M" { $reposToClone = $Deps.optional_external_repos | Where-Object { $_.category -in @("core", "moodle") } }
        "A" { $reposToClone = $Deps.optional_external_repos }
        default { Write-Host "  [SKIP] No additional repositories cloned." -ForegroundColor DarkGray }
    }
}

if ($reposToClone.Count -gt 0) {
    $gitCmd = Get-Command git -ErrorAction SilentlyContinue
    if (-not $gitCmd) {
        Write-Warning "Git not found in PATH; could not clone optional repositories."
    } else {
        New-Item -ItemType Directory -Force -Path $ExternalToolsDir | Out-Null
        foreach ($repo in $reposToClone) {
            $targetRepoDir = Join-Path $ExternalToolsDir $repo.id
            if (Test-Path $targetRepoDir) {
                Write-Host "  [SKIP] $($repo.name) already exists at $targetRepoDir" -ForegroundColor DarkGray
            } else {
                Write-Host "  [GIT]  Cloning $($repo.name) ($($repo.repo))..." -ForegroundColor Cyan
                & git clone --depth 1 $repo.repo $targetRepoDir
                Write-Host "  [OK]   $($repo.name) cloned to $targetRepoDir" -ForegroundColor Green
            }
        }
    }
}

Write-Host "`n=================================================================" -ForegroundColor Green
Write-Host "  Installation complete. Restart or open a new session in" -ForegroundColor Green
Write-Host "  Antigravity to load 'presentation-assistant'." -ForegroundColor Green
Write-Host "=================================================================" -ForegroundColor Green

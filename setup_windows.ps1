[CmdletBinding()]
param(
    [string]$PpeCheckpoint,
    [switch]$SkipVehicleModels
)

$ErrorActionPreference = 'Stop'

function Assert-CheckpointHash {
    param([string]$Path, [string]$ExpectedHash)

    $actualHash = (Get-FileHash -LiteralPath $Path -Algorithm SHA256).Hash
    if ($actualHash -ne $ExpectedHash) {
        throw "Checkpoint does not match the AiCS handover SHA-256: $Path. Verify the source or move the existing file before retrying."
    }
}

function Install-Checkpoint {
    param(
        [string]$Filename,
        [string]$ExpectedHash,
        [string]$Source,
        [string]$Url
    )

    $destination = Join-Path $PSScriptRoot "models/$Filename"
    if (Test-Path -LiteralPath $destination -PathType Leaf) {
        Assert-CheckpointHash $destination $ExpectedHash
        return
    }

    if (-not ($Source -or $Url)) {
        throw 'Obtain the custom best.pt from the project owner or the Kaggle output in HANDOVER.md, then rerun with -PpeCheckpoint followed by its file path.'
    }

    $stagingPath = "$destination.$([guid]::NewGuid()).partial.pt"
    try {
        if ($Source) {
            Copy-Item -LiteralPath $Source -Destination $stagingPath
        } else {
            curl.exe --fail --location --retry 2 --output $stagingPath $Url
            if ($LASTEXITCODE -ne 0) {
                throw "Could not download $Filename from $Url"
            }
        }
        Assert-CheckpointHash $stagingPath $ExpectedHash
        Move-Item -LiteralPath $stagingPath -Destination $destination
    } finally {
        if (Test-Path -LiteralPath $stagingPath -PathType Leaf) {
            Remove-Item -LiteralPath $stagingPath -Force
        }
    }
}

if ($PpeCheckpoint) {
    $PpeCheckpoint = (Resolve-Path -LiteralPath $PpeCheckpoint).Path
}

Push-Location -LiteralPath $PSScriptRoot
try {
    $metadata = Get-Content -LiteralPath 'models/best.metadata.json' -Raw | ConvertFrom-Json
    Install-Checkpoint -Filename 'best.pt' -ExpectedHash $metadata.sha256 -Source $PpeCheckpoint

    if (-not (Test-Path -LiteralPath '.venv/Scripts/python.exe' -PathType Leaf)) {
        py.exe -3.11 -m venv .venv
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not create the virtual environment. Install 64-bit Python 3.11 with the Windows launcher.'
        }
    }
    & '.venv/Scripts/python.exe' -m pip install -r backend/requirements.txt
    if ($LASTEXITCODE -ne 0) {
        throw 'Could not install the backend dependencies.'
    }

    Push-Location -LiteralPath frontend
    try {
        npx.cmd --yes npm@11.6.2 ci --no-fund
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not install the frontend dependencies.'
        }
        npx.cmd --yes npm@11.6.2 run build
        if ($LASTEXITCODE -ne 0) {
            throw 'Could not build the frontend.'
        }
    } finally {
        Pop-Location
    }

    if (-not $SkipVehicleModels) {
        Install-Checkpoint -Filename 'yolo11s.pt' `
            -Url 'https://github.com/ultralytics/assets/releases/download/v8.3.0/yolo11s.pt' `
            -ExpectedHash '85a76fe86dd8afe384648546b56a7a78580c7cb7b404fc595f97969322d502d5'
        Install-Checkpoint -Filename 'forklift-yolov8s.pt' `
            -Url 'https://huggingface.co/keremberke/yolov8s-forklift-detection/resolve/e81851d/best.pt' `
            -ExpectedHash '30b6148f970cbe78b783dc6c65d9a8f2ef96298fc9d82909f2adf1c043ab4a95'
    }

    Write-Host 'AiCS is ready. Run .\run_backend.bat and open http://127.0.0.1:8000.'
} finally {
    Pop-Location
}

<#
.SYNOPSIS
    SwitchOne developer tasks for Windows (the equivalent of the Makefile).

.DESCRIPTION
    Every task runs inside the project virtualenv at .venv.

.EXAMPLE
    .\tasks.ps1 install
    .\tasks.ps1 check
    .\tasks.ps1 run -Port 8080
#>
[CmdletBinding()]
param(
    [Parameter(Position = 0)]
    [ValidateSet('help', 'venv', 'install', 'train', 'run', 'test', 'cov', 'lint', 'fmt',
                 'typecheck', 'check', 'hooks', 'docker', 'docker-run', 'clean')]
    [string]$Task = 'help',

    [int]$Port = 8000
)

$ErrorActionPreference = 'Stop'
Set-Location -LiteralPath $PSScriptRoot

$venv = Join-Path $PSScriptRoot '.venv'
$py = Join-Path $venv 'Scripts\python.exe'

function Invoke-Step {
    param([string]$Label, [scriptblock]$Body)
    Write-Host "==> $Label" -ForegroundColor Cyan
    & $Body
    if ($LASTEXITCODE -ne 0) { throw "$Label failed with exit code $LASTEXITCODE" }
}

function Initialize-Venv {
    if (-not (Test-Path $py)) {
        Invoke-Step 'creating virtualenv' { python -m venv $venv }
    }
}

function Assert-Venv {
    if (-not (Test-Path $py)) { throw "No virtualenv at $venv. Run: .\tasks.ps1 install" }
}

switch ($Task) {
    'help' {
        @'
SwitchOne developer tasks

  install     Install runtime and dev dependencies
  train       Train the prompt-complexity classifier
  run         Start the dev server (use -Port to change the port)
  test        Run the test suite
  cov         Run tests with a coverage report and the 80% gate
  lint        Lint with ruff
  fmt         Auto-fix what ruff can fix
  typecheck   Static type check with mypy
  check       Everything CI runs (lint + typecheck + cov)
  hooks       Install the git pre-commit and pre-push hooks
  docker      Build the container image
  docker-run  Run the container
  clean       Remove caches and build artefacts

Usage: .\tasks.ps1 <task> [-Port 8000]
'@ | Write-Host
    }

    'venv' { Initialize-Venv }

    'install' {
        Initialize-Venv
        Invoke-Step 'upgrading pip' { & $py -m pip install --upgrade pip }
        Invoke-Step 'installing dependencies' {
            & $py -m pip install -r requirements.txt -r requirements-dev.txt
        }
    }

    'train'     { Assert-Venv; Invoke-Step 'training classifier' { & $py scripts/train_classifier.py } }
    'run'       { Assert-Venv; & $py -m uvicorn app.main:app --host 127.0.0.1 --port $Port --reload }
    'test'      { Assert-Venv; Invoke-Step 'pytest' { & $py -m pytest } }
    'cov'       { Assert-Venv; Invoke-Step 'pytest + coverage' { & $py -m pytest --cov --cov-report=term-missing --cov-report=xml } }
    'lint'      { Assert-Venv; Invoke-Step 'ruff' { & $py -m ruff check . } }
    'fmt'       { Assert-Venv; Invoke-Step 'ruff --fix' { & $py -m ruff check . --fix } }
    'typecheck' { Assert-Venv; Invoke-Step 'mypy' { & $py -m mypy } }

    'check' {
        Assert-Venv
        Invoke-Step 'ruff' { & $py -m ruff check . }
        Invoke-Step 'mypy' { & $py -m mypy }
        Invoke-Step 'pytest + coverage' { & $py -m pytest --cov --cov-report=term-missing --cov-report=xml }
        Write-Host 'All checks passed.' -ForegroundColor Green
    }

    'hooks' {
        Assert-Venv
        Invoke-Step 'installing pre-commit hook' { & $py -m pre_commit install }
        Invoke-Step 'installing pre-push hook' { & $py -m pre_commit install --hook-type pre-push }
    }

    'docker'     { Invoke-Step 'docker build' { docker build -t switchone:local . } }
    'docker-run' { Invoke-Step 'docker run' { docker run --rm -p "$($Port):8000" switchone:local } }

    'clean' {
        $targets = @('.pytest_cache', '.ruff_cache', '.mypy_cache', 'htmlcov', '.coverage',
                     'coverage.xml', 'build', 'dist')
        foreach ($t in $targets) {
            if (Test-Path $t) { Remove-Item -Recurse -Force $t }
        }
        Get-ChildItem -Recurse -Directory -Filter '__pycache__' -ErrorAction SilentlyContinue |
            Where-Object { $_.FullName -notmatch '\\\.venv\\' } |
            Remove-Item -Recurse -Force -ErrorAction SilentlyContinue
        Get-ChildItem -Directory -Filter '*.egg-info' -ErrorAction SilentlyContinue |
            Remove-Item -Recurse -Force
        Write-Host 'Cleaned.' -ForegroundColor Green
    }
}

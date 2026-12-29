param(
    [string]$Python = "python"
)

$ErrorActionPreference = "Stop"
$repoRoot = (Resolve-Path (Join-Path $PSScriptRoot "..")).Path
$packageRoot = Join-Path $repoRoot "lambda_build\tv2_price_collector"
$stageRoot = Join-Path $packageRoot "stage"
$backendRoot = Join-Path $repoRoot "backend"
$requirementsPath = Join-Path $backendRoot "collector-requirements.txt"
$zipPath = Join-Path $packageRoot "TV2-PriceCollector.zip"

if (-not (Test-Path -LiteralPath $requirementsPath -PathType Leaf)) {
    throw "Collector requirements file was not found: $requirementsPath"
}

New-Item -ItemType Directory -Path $packageRoot -Force | Out-Null
$resolvedPackageRoot = (Resolve-Path -LiteralPath $packageRoot).Path
if (Test-Path -LiteralPath $stageRoot) {
    $resolvedStage = (Resolve-Path -LiteralPath $stageRoot).Path
    $packagePrefix = $resolvedPackageRoot.TrimEnd('\') + '\'
    if (-not $resolvedStage.StartsWith($packagePrefix, [StringComparison]::OrdinalIgnoreCase)) {
        throw "Refusing to remove a staging path outside the package directory."
    }
    Remove-Item -LiteralPath $resolvedStage -Recurse -Force
}
New-Item -ItemType Directory -Path $stageRoot -Force | Out-Null

& $Python -m pip install `
    --disable-pip-version-check `
    --no-compile `
    --only-binary=:all: `
    --platform manylinux2014_x86_64 `
    --python-version 3.13 `
    --implementation cp `
    --abi cp313 `
    --requirement $requirementsPath `
    --target $stageRoot
if ($LASTEXITCODE -ne 0) {
    throw "pip failed while installing the collector dependencies."
}

Copy-Item -LiteralPath $backendRoot -Destination (Join-Path $stageRoot "backend") -Recurse
$stagedBackend = Join-Path $stageRoot "backend"
Get-ChildItem -LiteralPath $stagedBackend -Directory -Filter "__pycache__" -Recurse |
    Remove-Item -Recurse -Force
Get-ChildItem -LiteralPath $stagedBackend -File -Filter "*.pyc" -Recurse |
    Remove-Item -Force
if (Test-Path -LiteralPath $zipPath) {
    Remove-Item -LiteralPath $zipPath -Force
}
Add-Type -AssemblyName System.IO.Compression.FileSystem
[System.IO.Compression.ZipFile]::CreateFromDirectory(
    $stageRoot,
    $zipPath,
    [System.IO.Compression.CompressionLevel]::Optimal,
    $false
)
$resolvedStage = (Resolve-Path -LiteralPath $stageRoot).Path
$packagePrefix = $resolvedPackageRoot.TrimEnd('\') + '\'
if (-not $resolvedStage.StartsWith($packagePrefix, [StringComparison]::OrdinalIgnoreCase)) {
    throw "Refusing to remove a staging path outside the package directory."
}
Remove-Item -LiteralPath $resolvedStage -Recurse -Force

Write-Output "Target runtime: python3.13 (Linux x86_64)"
Write-Output "Created Lambda package: $zipPath"

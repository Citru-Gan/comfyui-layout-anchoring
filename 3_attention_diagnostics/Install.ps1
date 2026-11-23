param(
    [Parameter(Mandatory=$true)]
    [ValidateNotNullOrEmpty()]
    [string]$ComfyRoot
)
$ErrorActionPreference = 'Stop'
$customRoot = (Resolve-Path -LiteralPath (Join-Path $ComfyRoot 'custom_nodes')).Path
$sourceDir = Join-Path $PSScriptRoot 'custom_nodes\comfyui-rdp03-unified-input'
$targetDir = [System.IO.Path]::GetFullPath((Join-Path $customRoot 'comfyui-rdp03-unified-input'))
$expectedParent = [System.IO.Path]::GetDirectoryName($targetDir)
if ($expectedParent -ne $customRoot) { throw 'Target must be a direct child of custom_nodes.' }
foreach ($dependency in @('comfyui-prompt-control', 'comfyui-regional-attention-pair-v03')) {
    if (-not (Test-Path -LiteralPath (Join-Path $customRoot $dependency) -PathType Container)) {
        throw "Required existing node folder is missing: $dependency"
    }
}
$files = @('__init__.py', 'nodes.py', 'prompt_setup.py', 'LICENSE')
foreach ($file in $files) {
    if (-not (Test-Path -LiteralPath (Join-Path $sourceDir $file) -PathType Leaf)) {
        throw "Source file missing: $file"
    }
}
if (Test-Path -LiteralPath $targetDir) {
    if (-not (Test-Path -LiteralPath $targetDir -PathType Container)) { throw 'Target exists and is not a directory.' }
    if ((Get-Item -LiteralPath $targetDir).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Target is a link; refusing to write.' }
    foreach ($file in $files) {
        $sourceFile = Join-Path $sourceDir $file
        $targetFile = Join-Path $targetDir $file
        if (-not (Test-Path -LiteralPath $targetFile -PathType Leaf)) { throw 'Existing installation is incomplete; no files changed.' }
        if ((Get-Item -LiteralPath $targetFile).Attributes -band [IO.FileAttributes]::ReparsePoint) { throw 'Target file is a link; no files changed.' }
        if ((Get-FileHash -LiteralPath $sourceFile -Algorithm SHA256).Hash -ne (Get-FileHash -LiteralPath $targetFile -Algorithm SHA256).Hash) {
            throw "Existing file differs: $targetFile. No existing files were replaced."
        }
    }
    Write-Output 'The identical adapter is already installed; no files changed.'
} else {
    New-Item -ItemType Directory -Path $targetDir | Out-Null
    foreach ($file in $files) {
        Copy-Item -LiteralPath (Join-Path $sourceDir $file) -Destination (Join-Path $targetDir $file)
    }
    Write-Output 'Installed the new input adapter. Existing RDP03 and Prompt Control were not modified.'
}
Write-Output $targetDir
Write-Output 'Open or restart ComfyUI manually, then import workflows/RDP03_Unified_TwoCharacter_v1.json.'

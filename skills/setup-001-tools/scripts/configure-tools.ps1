param(
    [ValidateSet('Check', 'Apply')]
    [string]$Mode = 'Check',
    [string]$ProjectRoot = (Get-Location).Path,
    [int]$RhinoVersion = 8
)

$ErrorActionPreference = 'Stop'
Set-StrictMode -Version Latest

function Get-UserProfilePath {
    $path = [Environment]::GetFolderPath([Environment+SpecialFolder]::UserProfile)
    if (-not $path) { $path = $env:USERPROFILE }
    if (-not $path) { throw 'User profile directory was not found.' }
    return $path
}

function Get-RhinoRouter {
    $appData = [Environment]::GetFolderPath([Environment+SpecialFolder]::ApplicationData)
    if (-not $appData) { $appData = $env:APPDATA }
    if (-not $appData) { throw 'APPDATA was not found; Rhino MCP cannot be located.' }

    $stable = Join-Path $appData 'McNeel\Rhinoceros\ai\bin\rhino-mcp-router.exe'
    if (Test-Path -LiteralPath $stable -PathType Leaf) { return (Resolve-Path -LiteralPath $stable).Path }

    $packages = Join-Path $appData ("McNeel\Rhinoceros\packages\{0}.0\Rhino-MCP-Platform" -f $RhinoVersion)
    if (-not (Test-Path -LiteralPath $packages -PathType Container)) {
        throw "Rhino MCP Platform was not found: $packages"
    }
    $candidate = Get-ChildItem -LiteralPath $packages -Directory |
        Sort-Object { try { [version]$_.Name } catch { [version]'0.0' } } -Descending |
        ForEach-Object { Join-Path $_.FullName 'router\win-x64\rhino-mcp-router.exe' } |
        Where-Object { Test-Path -LiteralPath $_ -PathType Leaf } |
        Select-Object -First 1
    if (-not $candidate) { throw "No router was found in Rhino MCP Platform: $packages" }
    return (Resolve-Path -LiteralPath $candidate).Path
}

function Get-CadCraftCli {
    if ($env:CADCRAFT_CLI -and (Test-Path -LiteralPath $env:CADCRAFT_CLI -PathType Leaf)) {
        return (Resolve-Path -LiteralPath $env:CADCRAFT_CLI).Path
    }
    $programFiles = [Environment]::GetFolderPath([Environment+SpecialFolder]::ProgramFiles)
    $candidate = Join-Path $programFiles 'ArtCraft\CADCraft\cadcraft-cli.exe'
    if (Test-Path -LiteralPath $candidate -PathType Leaf) { return (Resolve-Path -LiteralPath $candidate).Path }
    throw 'cadcraft-cli was not found; set CADCRAFT_CLI to its full path.'
}

function Get-ClaudeRhinoCommand([string]$UserProfile) {
    $configPath = Join-Path $UserProfile '.claude.json'
    if (-not (Test-Path -LiteralPath $configPath -PathType Leaf)) { return $null }
    $config = Get-Content -Raw -Encoding UTF8 -LiteralPath $configPath | ConvertFrom-Json
    if (-not $config.mcpServers) { return $null }
    $property = $config.mcpServers.PSObject.Properties['rhino']
    if (-not $property) { return $null }
    return [string]$property.Value.command
}

function Set-ClaudeRhino([string]$Router) {
    $claude = Get-Command claude -ErrorAction SilentlyContinue
    if (-not $claude) { throw 'claude CLI was not found; Claude Code MCP cannot be registered.' }
    & $claude.Source mcp remove --scope user rhino *> $null
    & $claude.Source mcp add --scope user rhino -- $Router '--default-version' ([string]$RhinoVersion)
    if ($LASTEXITCODE -ne 0) { throw 'Claude Code Rhino MCP registration failed.' }
}

function Set-ClaudeProjectPermissions([string]$Root) {
    $settingsPath = Join-Path $Root '.claude\settings.json'
    $settingsDir = Split-Path -Parent $settingsPath
    New-Item -ItemType Directory -Force -Path $settingsDir | Out-Null
    if (Test-Path -LiteralPath $settingsPath -PathType Leaf) {
        $settings = Get-Content -Raw -Encoding UTF8 -LiteralPath $settingsPath | ConvertFrom-Json
    } else {
        $settings = [pscustomobject]@{}
    }
    if (-not $settings.PSObject.Properties['permissions']) {
        $settings | Add-Member -NotePropertyName permissions -NotePropertyValue ([pscustomobject]@{})
    }
    if (-not $settings.permissions.PSObject.Properties['allow']) {
        $settings.permissions | Add-Member -NotePropertyName allow -NotePropertyValue @()
    }
    $required = @('mcp__rhino', 'Bash(*cadcraft-cli* *)', 'PowerShell(*cadcraft-cli* *)')
    $settings.permissions.allow = @($settings.permissions.allow + $required | Select-Object -Unique)
    $json = $settings | ConvertTo-Json -Depth 100
    [IO.File]::WriteAllText($settingsPath, $json + [Environment]::NewLine, [Text.UTF8Encoding]::new($false))
}

function Test-ClaudeProjectPermissions([string]$Root) {
    $settingsPath = Join-Path $Root '.claude\settings.json'
    if (-not (Test-Path -LiteralPath $settingsPath -PathType Leaf)) { return $false }
    $settings = Get-Content -Raw -Encoding UTF8 -LiteralPath $settingsPath | ConvertFrom-Json
    if (-not $settings.PSObject.Properties['permissions']) { return $false }
    if (-not $settings.permissions.PSObject.Properties['allow']) { return $false }
    $allow = @($settings.permissions.allow)
    foreach ($item in @('mcp__rhino', 'Bash(*cadcraft-cli* *)', 'PowerShell(*cadcraft-cli* *)')) {
        if ($item -notin $allow) { return $false }
    }
    return $true
}

function Get-CodexConfigPath([string]$UserProfile) {
    $codexDir = if ($env:CODEX_HOME) { $env:CODEX_HOME } else { Join-Path $UserProfile '.codex' }
    return Join-Path $codexDir 'config.toml'
}

function Get-CodexRhinoCommand([string]$ConfigPath) {
    if (-not (Test-Path -LiteralPath $ConfigPath -PathType Leaf)) { return $null }
    $text = Get-Content -Raw -Encoding UTF8 -LiteralPath $ConfigPath
    $block = [regex]::Match($text, '(?ms)^\[mcp_servers\.rhino\]\s*\r?\n(?<body>.*?)(?=^\[|\z)')
    if (-not $block.Success) { return $null }
    $commandPattern = "(?m)^command\s*=\s*['`"](?<value>[^'`"]+)['`"]\s*$"
    $command = [regex]::Match($block.Groups['body'].Value, $commandPattern)
    if (-not $command.Success) { return $null }
    return $command.Groups['value'].Value
}

function Set-CodexRhino([string]$ConfigPath, [string]$Router) {
    $dir = Split-Path -Parent $ConfigPath
    New-Item -ItemType Directory -Force -Path $dir | Out-Null
    $text = if (Test-Path -LiteralPath $ConfigPath -PathType Leaf) {
        Get-Content -Raw -Encoding UTF8 -LiteralPath $ConfigPath
    } else { '' }
    $stamp = Get-Date -Format 'yyyyMMdd-HHmmss'
    if ($text) { Copy-Item -LiteralPath $ConfigPath -Destination ($ConfigPath + '.bak-' + $stamp) }

    $escaped = $Router.Replace("'", "''")
    $blockPattern = '(?ms)^\[mcp_servers\.rhino\]\s*\r?\n(?<body>.*?)(?=^\[|\z)'
    $block = [regex]::Match($text, $blockPattern)
    if ($block.Success) {
        $body = $block.Groups['body'].Value
        if ([regex]::IsMatch($body, '(?m)^command\s*=')) {
            $body = [regex]::Replace($body, '(?m)^command\s*=.*$', "command = '$escaped'", 1)
        } else {
            $body = "command = '$escaped'" + [Environment]::NewLine + $body
        }
        if ([regex]::IsMatch($body, '(?m)^args\s*=')) {
            $body = [regex]::Replace($body, '(?m)^args\s*=.*$', "args = [`"--default-version`", `"$RhinoVersion`"]", 1)
        } else {
            $body += "args = [`"--default-version`", `"$RhinoVersion`"]" + [Environment]::NewLine
        }
        $replacement = '[mcp_servers.rhino]' + [Environment]::NewLine + $body
        $text = $text.Substring(0, $block.Index) + $replacement + $text.Substring($block.Index + $block.Length)
    } else {
        if ($text -and -not $text.EndsWith([Environment]::NewLine)) { $text += [Environment]::NewLine }
        $text += [Environment]::NewLine + '[mcp_servers.rhino]' + [Environment]::NewLine
        $text += "command = '$escaped'" + [Environment]::NewLine
        $text += "args = [`"--default-version`", `"$RhinoVersion`"]" + [Environment]::NewLine
    }
    [IO.File]::WriteAllText($ConfigPath, $text, [Text.UTF8Encoding]::new($false))
}

$root = (Resolve-Path -LiteralPath $ProjectRoot).Path
$userProfile = Get-UserProfilePath
$router = Get-RhinoRouter
$cadcraft = Get-CadCraftCli
$codexConfig = Get-CodexConfigPath $userProfile

if ($Mode -eq 'Apply') {
    $claudeCommand = Get-ClaudeRhinoCommand $userProfile
    if ($claudeCommand -ne $router) { Set-ClaudeRhino $router }
    $codexCommand = Get-CodexRhinoCommand $codexConfig
    if ($codexCommand -ne $router) { Set-CodexRhino $codexConfig $router }
    if (-not (Test-ClaudeProjectPermissions $root)) { Set-ClaudeProjectPermissions $root }
}

$claudeActual = Get-ClaudeRhinoCommand $userProfile
$codexActual = Get-CodexRhinoCommand $codexConfig
$cadcraftVersion = (& $cadcraft --version 2>&1 | Out-String).Trim()
$settingsPath = Join-Path $root '.claude\settings.json'
$settingsOk = Test-ClaudeProjectPermissions $root

$checks = @(
    [pscustomobject]@{ Item = 'Rhino router'; Pass = (Test-Path -LiteralPath $router -PathType Leaf); Value = $router },
    [pscustomobject]@{ Item = 'Claude user MCP'; Pass = ($claudeActual -eq $router); Value = $claudeActual },
    [pscustomobject]@{ Item = 'Codex user MCP'; Pass = ($codexActual -eq $router); Value = $codexActual },
    [pscustomobject]@{ Item = 'Claude project permissions'; Pass = $settingsOk; Value = $settingsPath },
    [pscustomobject]@{ Item = 'CADCraft CLI'; Pass = [bool]$cadcraftVersion; Value = "$cadcraft ($cadcraftVersion)" }
)
$checks | Format-Table -AutoSize | Out-String | Write-Host
if ($checks.Pass -contains $false) { exit 1 }
Write-Host 'Checks passed. Restart Claude Code and Codex, then verify the Rhino MCP schema, instance, and document.'

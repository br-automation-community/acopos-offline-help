<#
.SYNOPSIS
    Runs generate_acopos_parameter_list.py inside the virtual environment.

.DESCRIPTION
    Creates the virtual environment (.venv) including the dependencies from
    requirements.txt if it does not exist yet, and then starts the Python
    script. Any additional arguments are forwarded to the Python script. After
    generation, a shortcut to the HTML reference is created on the user's desktop.

.EXAMPLE
    .\run_acopos_parameter_list.ps1

#>
[CmdletBinding()]
param(
    [Parameter(ValueFromRemainingArguments = $true)]
    [string[]]$ScriptArgs
)

$ErrorActionPreference = 'Stop'

$root = $PSScriptRoot
$buildPath = Join-Path $root 'build'
$logPath = Join-Path $buildPath 'run_acopos_parameter_list.log'
$venvPath = Join-Path $root '.venv'
$venvPython = Join-Path $venvPath 'Scripts\python.exe'
$requirements = Join-Path $root 'requirements.txt'
$script = Join-Path $root 'sources\generate_acopos_parameter_list.py'
$utf8NoBom = [System.Text.UTF8Encoding]::new($false)

New-Item -ItemType Directory -Path $buildPath -Force | Out-Null
function Write-RunLog {
    param([Parameter(Mandatory = $true)][string]$Message)

    [IO.File]::AppendAllText($logPath, $Message + [Environment]::NewLine, $utf8NoBom)
}

Write-RunLog "[$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')] Starting script"

function Write-LoggedWarning {
    param([Parameter(Mandatory = $true)][string]$Message)

    Write-RunLog "WARNING: $Message"
    Write-Warning $Message
}

function Invoke-LoggedCommand {
    param(
        [Parameter(Mandatory = $true)][string]$Executable,
        [Parameter(Mandatory = $true)]
        [AllowEmptyCollection()]
        [string[]]$Arguments
    )

    $previousErrorActionPreference = $ErrorActionPreference
    $logWriter = [System.IO.StreamWriter]::new($logPath, $true, $utf8NoBom)
    try {
        $ErrorActionPreference = 'Continue'
        & $Executable @Arguments 2>&1 | ForEach-Object {
            $logWriter.WriteLine([string]$_)
            $logWriter.Flush()
            $_
        } | Out-Host
        return $LASTEXITCODE
    }
    finally {
        $ErrorActionPreference = $previousErrorActionPreference
        $logWriter.Dispose()
    }
}

function Get-BasePython {
    foreach ($candidate in @('py', 'python3', 'python')) {
        $cmd = Get-Command $candidate -ErrorAction SilentlyContinue
        if ($cmd) {
            if ($candidate -eq 'py') { return @{ Exe = $cmd.Source; Args = @('-3') } }
            return @{ Exe = $cmd.Source; Args = @() }
        }
    }
    throw 'Python was not found. Please install Python 3 and make it available in PATH.'
}

function New-DesktopShortcut {
    param(
        [Parameter(Mandatory = $true)]$Shell,
        [Parameter(Mandatory = $true)][string]$TargetPath,
        [Parameter(Mandatory = $true)][string]$ShortcutName
    )

    if (-not (Test-Path -LiteralPath $TargetPath -PathType Leaf)) {
        Write-LoggedWarning "Shortcut not created because the output file is missing: $TargetPath"
        return
    }

    $desktop = [Environment]::GetFolderPath('Desktop')
    $shortcutPath = Join-Path $desktop $ShortcutName
    $shortcut = $Shell.CreateShortcut($shortcutPath)
    $shortcut.TargetPath = $TargetPath
    $shortcut.WorkingDirectory = $root
    $shortcut.Description = "Open $([IO.Path]::GetFileName($TargetPath))"
    $shortcut.Save()
    Write-Host "Created desktop shortcut: $shortcutPath" -ForegroundColor Green
}

try {
    if (-not (Test-Path -LiteralPath $script)) {
        throw "Python script not found: $script"
    }

    if (-not (Test-Path -LiteralPath $venvPython)) {
        Write-Host "Creating virtual environment: $venvPath" -ForegroundColor Cyan
        $base = Get-BasePython
        $commandExitCode = Invoke-LoggedCommand -Executable $base.Exe -Arguments ($base.Args + @('-m', 'venv', $venvPath))
        if ($commandExitCode -ne 0) { throw "Creating the virtual environment failed (exit code $commandExitCode)." }

        $commandExitCode = Invoke-LoggedCommand -Executable $venvPython -Arguments @('-m', 'pip', 'install', '--upgrade', 'pip')
        if ($commandExitCode -ne 0) { throw "Updating pip failed (exit code $commandExitCode)." }

        if (Test-Path -LiteralPath $requirements) {
            Write-Host 'Installing dependencies...' -ForegroundColor Cyan
            $commandExitCode = Invoke-LoggedCommand -Executable $venvPython -Arguments @('-m', 'pip', 'install', '-r', $requirements)
            if ($commandExitCode -ne 0) { throw "Installing the dependencies failed (exit code $commandExitCode)." }
        }
    }

    Push-Location $root
    try {
        $generatorArguments = @($script) + @($ScriptArgs | Where-Object { -not [string]::IsNullOrEmpty($_) })
        $generatorExitCode = Invoke-LoggedCommand -Executable $venvPython -Arguments $generatorArguments
    }
    finally {
        Pop-Location
    }

    if ($generatorExitCode -ne 1) {
        $shell = $null
        try {
            $outputPath = $null
            for ($i = 0; $i -lt $ScriptArgs.Count; $i++) {
                if (($ScriptArgs[$i] -eq '-o' -or $ScriptArgs[$i] -match '^--o(?:u(?:t(?:p(?:u(?:t)?)?)?)?)?$') -and $i + 1 -lt $ScriptArgs.Count) {
                    $outputPath = $ScriptArgs[++$i]
                }
                elseif ($ScriptArgs[$i] -match '^--o(?:u(?:t(?:p(?:u(?:t)?)?)?)?)?=(.*)$' -or $ScriptArgs[$i] -match '^-o(.+)$') {
                    $outputPath = $Matches[1]
                }
            }
            if ($null -eq $outputPath) {
                $outputPath = 'build\acopos_reference.html'
            }
            if (-not [IO.Path]::IsPathRooted($outputPath)) {
                $outputPath = Join-Path $root $outputPath
            }
            $shell = New-Object -ComObject WScript.Shell
            New-DesktopShortcut $shell $outputPath 'ACOPOS Reference.lnk'
        }
        catch {
            Write-LoggedWarning "Could not create desktop shortcuts: $($_.Exception.Message)"
        }
        finally {
            if ($shell) {
                [void][Runtime.InteropServices.Marshal]::FinalReleaseComObject($shell)
            }
        }
    }

    exit $generatorExitCode
}
catch {
    Write-RunLog "ERROR: $($_.Exception.Message)"
    throw
}

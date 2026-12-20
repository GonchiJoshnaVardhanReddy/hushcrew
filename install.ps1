# Hushcrew Web by RahaSec. Run as your regular Windows account.
& {
    $ErrorActionPreference = 'Stop'
    $ProgressPreference = 'SilentlyContinue'
    $bundle = 'https://raw.githubusercontent.com/GonchiJoshnaVardhanReddy/hushcrew/21d597876d2cdafde62d4c1edbcfb862a84b8416/downloads/web/hushcrew-web.zip'
    $checksum = '8d12c50c7e25f4ea2083b4a3139c03c37148fa303fe851c4f7a77d858dace977'
    $arch = if ($env:PROCESSOR_ARCHITEW6432) { $env:PROCESSOR_ARCHITEW6432 } else { $env:PROCESSOR_ARCHITECTURE }
    switch ($arch) {
        'AMD64' { $platform = 'win-x64' }
        'ARM64' { $platform = 'win-arm64' }
        default { throw 'Use 64-bit Windows on Intel, AMD or ARM.' }
    }
    if (-not $env:LOCALAPPDATA) { throw 'Please use a regular Windows account.' }
    $work = Join-Path ([IO.Path]::GetTempPath()) ('hc-' + [Guid]::NewGuid().ToString('N'))
    $null = New-Item -ItemType Directory -Path $work
    function Get-HushcrewArchive([string]$Uri, [string]$Digest, [string]$Name) {
        if ($Uri -notmatch '^https://' -or $Digest -notmatch '^[a-f0-9]{64}$') { throw 'Invalid package information.' }
        $file = Join-Path $work ($Name + '.zip')
        Invoke-WebRequest -UseBasicParsing -Uri $Uri -OutFile $file -TimeoutSec 240
        if ((Get-FileHash -LiteralPath $file -Algorithm SHA256).Hash -ne $Digest) {
            throw "Download verification failed for $Name. Stopping."
        }
        Expand-Archive -LiteralPath $file -DestinationPath (Join-Path $work $Name)
    }
    $saved = @{}
    try {
        Write-Host 'Downloading and verifying Hushcrew Web...'
        Get-HushcrewArchive $bundle $checksum 'bundle'
        $spec = Get-Content -LiteralPath (Join-Path $work "bundle\tools\$platform.txt")
        Get-HushcrewArchive $spec[0] $spec[1] 'runtime'
        $files = @(Get-ChildItem -LiteralPath (Join-Path $work 'runtime') -File -Recurse -Filter 'uv.exe')
        if ($files.Count -ne 1) { throw 'Missing runtime manager.' }
        $uv = $files[0].FullName
        $setup = Join-Path $work 'bundle\setup_web.py'
        foreach ($item in (Get-ChildItem Env: | Where-Object { $_.Name -match '^(UV_|VIRTUAL_ENV$)' })) {
            $saved[$item.Name] = $item.Value
            [Environment]::SetEnvironmentVariable($item.Name, $null, 'Process')
        }
        Write-Host 'Preparing Python and the private app environment...'
        & $uv run --no-config --no-project --no-env-file --managed-python --python 3.12 python -I -B $setup $uv
        if ($LASTEXITCODE -ne 0) { throw 'Hushcrew installation failed. Check the error above.' }
    } finally {
        foreach ($key in $saved.Keys) { [Environment]::SetEnvironmentVariable($key, $saved[$key], 'Process') }
        Remove-Item -Recurse -Force -LiteralPath $work -ErrorAction SilentlyContinue
    }
    $root = Join-Path $env:LOCALAPPDATA 'Programs\HushcrewWeb'
    $entry = Join-Path $root 'Hushcrew Web.cmd'
    if (-not (Test-Path -PathType Leaf -LiteralPath $entry)) { throw 'App launcher missing.' }
    try {
        $menu = [Environment]::GetFolderPath('Programs')
        $name = Join-Path $menu 'Hushcrew Web.lnk'
        $link = (New-Object -ComObject WScript.Shell).CreateShortcut($name)
        if ((Test-Path -LiteralPath $name) -and ($link.TargetPath -ne $entry)) {
            throw 'A different shortcut already exists.'
        }
        $link.TargetPath = $entry
        $link.WorkingDirectory = $root
        $link.Description = 'Hushcrew Web by RahaSec'
        $link.Save()
        Write-Host 'Launch again from the Start menu with Hushcrew Web.'
    } catch {
        Write-Warning "Could not add a shortcut. Reopen with $entry"
    }
    if ($env:HUSHCREW_INSTALL_ONLY -ne '1') {
        Start-Process -FilePath $entry -WorkingDirectory $root
    }
}

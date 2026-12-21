# Tests install.ps1 and `lychee upgrade` against a fake release served from a temporary
# directory by a local HTTP server (python -m http.server). Nothing outside the temporary
# directory is touched: the install goes to a temporary folder and the PATH change goes to
# the registry key HKCU:\Software\LycheeInstallTest, which is removed at the end.
#
#   powershell -NoProfile -ExecutionPolicy Bypass -File tests\install\test_install.ps1 [target\release\lychee.exe]

param([string]$Exe = 'target\release\lychee.exe')
$ErrorActionPreference = 'Stop'
$root = Split-Path -Parent (Split-Path -Parent $PSScriptRoot)
$Exe = (Resolve-Path -LiteralPath $Exe).Path
$work = Join-Path ([IO.Path]::GetTempPath()) ('lychee-install-test-' + [Guid]::NewGuid().ToString('N'))
$release = Join-Path $work 'release'
$pack = Join-Path $work 'pack'
$dir = Join-Path $work 'installed'
$testKey = 'HKCU:\Software\LycheeInstallTest'
$key = "$testKey\Environment"
$installed = Join-Path $dir 'lychee.exe'
$failures = 0
$server = $null
$saved = @{}
foreach ($name in 'LYCHEE_RELEASE_URL', 'LYCHEE_INSTALL_DIR', 'LYCHEE_PATH_KEY') { $saved[$name] = [Environment]::GetEnvironmentVariable($name, 'Process') }

function Check($ok, $what) {
	if ($ok) { Write-Host "ok   $what" } else { Write-Host "FAIL $what"; $script:failures++ }
}

function Hash($path) { (Get-FileHash -Algorithm SHA256 -LiteralPath $path).Hash.ToLower() }

# A release whose lychee.exe is the given compiler with `$tag` appended, so that each
# release is a different file that still runs.
function Write-Release($version, $tag) {
	Remove-Item -LiteralPath $pack -Recurse -Force -ErrorAction SilentlyContinue
	New-Item -ItemType Directory -Force -Path $pack, $release | Out-Null
	$bytes = [IO.File]::ReadAllBytes($Exe) + [Text.Encoding]::ASCII.GetBytes($tag)
	[IO.File]::WriteAllBytes((Join-Path $pack 'lychee.exe'), $bytes)
	Copy-Item -LiteralPath (Join-Path $root 'LICENSE') -Destination $pack
	Set-Content -LiteralPath (Join-Path $pack 'README.txt') -Value "Lychee $version"
	$zip = Join-Path $release 'lychee-windows-x86_64.zip'
	Remove-Item -LiteralPath $zip -Force -ErrorAction SilentlyContinue
	Compress-Archive -Path (Join-Path $pack '*') -DestinationPath $zip
	[IO.File]::WriteAllText((Join-Path $release 'VERSION'), "$version`n")
	Write-Sums (Hash $zip)
	return Hash (Join-Path $pack 'lychee.exe')
}

function Write-Sums($sum) {
	[IO.File]::WriteAllText((Join-Path $release 'SHA256SUMS'), "$sum  lychee-windows-x86_64.zip`n0000000000000000000000000000000000000000000000000000000000000000  lychee-linux-x86_64.tar.gz`n")
}

function Install {
	$p = Start-Process -FilePath 'powershell.exe' -ArgumentList '-NoProfile', '-ExecutionPolicy', 'Bypass', '-File', (Join-Path $root 'install.ps1') -NoNewWindow -Wait -PassThru
	return $p.ExitCode
}

function Upgrade([string[]]$more = @()) {
	$p = Start-Process -FilePath $installed -ArgumentList (@('upgrade') + @($more | Where-Object { $_ })) -NoNewWindow -Wait -PassThru
	return $p.ExitCode
}

try {
	New-Item -ItemType Directory -Force -Path $release | Out-Null
	$listener = [Net.Sockets.TcpListener]::new([Net.IPAddress]::Loopback, 0)
	$listener.Start()
	$port = $listener.LocalEndpoint.Port
	$listener.Stop()
	$python = (Get-Command python -ErrorAction SilentlyContinue)
	if (-not $python) { $python = Get-Command python3 }
	$server = Start-Process -FilePath $python.Source -ArgumentList '-m', 'http.server', $port, '--bind', '127.0.0.1', '--directory', $release -WindowStyle Hidden -PassThru
	$url = "http://127.0.0.1:$port"
	for ($i = 0; $i -lt 50; $i++) {
		try { Invoke-WebRequest -UseBasicParsing -Uri "$url/" -TimeoutSec 2 | Out-Null; break } catch { Start-Sleep -Milliseconds 200 }
	}
	$env:LYCHEE_RELEASE_URL = $url
	$env:LYCHEE_INSTALL_DIR = $dir
	$env:LYCHEE_PATH_KEY = $key

	# The test key starts with a Path that holds an unexpanded variable.
	New-Item -Path $key -Force | Out-Null
	Set-ItemProperty -LiteralPath $key -Name 'Path' -Value '%USERPROFILE%\bin;C:\tools' -Type ExpandString

	$first = Write-Release '0.10.0' 'first'
	Check ((Install) -eq 0) 'install exits with 0'
	Check ((Test-Path -LiteralPath $installed) -and (Hash $installed) -eq $first) 'lychee.exe is the released file'
	Check ((Test-Path -LiteralPath (Join-Path $dir 'LICENSE')) -and (Test-Path -LiteralPath (Join-Path $dir 'README.txt'))) 'LICENSE and README.txt are installed'
	Check ((& $installed version) -like 'lychee *') 'the installed lychee runs'
	$item = Get-Item -LiteralPath $key
	$path = $item.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
	Check ($path -eq "%USERPROFILE%\bin;C:\tools;$dir") "the directory is added to Path: $path"
	Check ($item.GetValueKind('Path') -eq 'ExpandString') 'Path keeps its kind and its variables'

	$second = Write-Release '0.10.0' 'second'
	Check ((Install) -eq 0) 'a second install exits with 0'
	Check ((Hash $installed) -eq $second) 'the second install replaces lychee.exe'
	Check (Test-Path -LiteralPath (Join-Path $dir 'lychee.old.exe')) 'the previous lychee.exe is moved aside'
	$path = (Get-Item -LiteralPath $key).GetValue('Path', '', 'DoNotExpandEnvironmentNames')
	Check ($path -eq "%USERPROFILE%\bin;C:\tools;$dir") 'the directory is not added twice'

	Write-Release '0.10.0' 'third' | Out-Null
	Write-Sums ('ab' * 32)
	Check ((Install) -ne 0) 'install refuses an archive whose SHA-256 does not match'
	Check ((Hash $installed) -eq $second) 'and leaves the installed lychee.exe alone'

	# `lychee upgrade`, run from the installed copy, which reports the version of this build.
	$current = ((& $installed version) -replace '^lychee ', '').Trim()
	Write-Release $current 'same' | Out-Null
	Check ((Upgrade) -eq 0 -and (Hash $installed) -eq $second) 'upgrade does nothing when the release is the same version'

	$newer = Write-Release '99.0.0' 'newer'
	Write-Sums ('cd' * 32)
	Check ((Upgrade) -ne 0 -and (Hash $installed) -eq $second) 'upgrade refuses an archive whose SHA-256 does not match'

	$newer = Write-Release '99.0.0' 'newer'
	Check ((Upgrade) -eq 0) 'upgrade to a newer release exits with 0'
	Check ((Hash $installed) -eq $newer) 'upgrade replaces the running lychee.exe'
	Check ((& $installed version) -like 'lychee *') 'the upgraded lychee runs'

	$newest = Write-Release '0.1.0' 'forced'
	Check ((Upgrade '--force') -eq 0 -and (Hash $installed) -eq $newest) 'upgrade --force installs even an older release'
} finally {
	if ($server) { Stop-Process -Id $server.Id -Force -ErrorAction SilentlyContinue }
	foreach ($name in $saved.Keys) { [Environment]::SetEnvironmentVariable($name, $saved[$name], 'Process') }
	Remove-Item -LiteralPath $testKey -Recurse -Force -ErrorAction SilentlyContinue
	Start-Sleep -Milliseconds 300
	Remove-Item -LiteralPath $work -Recurse -Force -ErrorAction SilentlyContinue
}

if ($failures -gt 0) { Write-Host "$failures failed"; exit 1 }
Write-Host 'all passed'

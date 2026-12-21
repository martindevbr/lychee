# Installs the latest Lychee release for the current user, on Windows x86-64, without
# administrator rights:
#   irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex
# The compiler goes to %LOCALAPPDATA%\Programs\lychee, which is added to the user PATH.
# LYCHEE_INSTALL_DIR chooses another directory. LYCHEE_RELEASE_URL downloads from another
# address that has the same files. LYCHEE_PATH_KEY names the registry key whose Path value
# is changed (default HKCU:\Environment); the tests point it elsewhere.

function Install-Lychee {
	$ErrorActionPreference = 'Stop'
	$ProgressPreference = 'SilentlyContinue'
	[Net.ServicePointManager]::SecurityProtocol = [Net.ServicePointManager]::SecurityProtocol -bor 3072

	$base = 'https://github.com/martindevbr/lychee/releases/latest/download'
	if ($env:LYCHEE_RELEASE_URL) { $base = $env:LYCHEE_RELEASE_URL.TrimEnd('/') }
	$dir = Join-Path $env:LOCALAPPDATA 'Programs\lychee'
	if ($env:LYCHEE_INSTALL_DIR) { $dir = $env:LYCHEE_INSTALL_DIR }
	$key = 'HKCU:\Environment'
	if ($env:LYCHEE_PATH_KEY) { $key = $env:LYCHEE_PATH_KEY }
	$asset = 'lychee-windows-x86_64.zip'

	$tmp = Join-Path ([IO.Path]::GetTempPath()) ('lychee-install-' + [Guid]::NewGuid().ToString('N'))
	New-Item -ItemType Directory -Path $tmp | Out-Null
	try {
		Invoke-WebRequest -UseBasicParsing -Uri "$base/SHA256SUMS" -OutFile "$tmp\SHA256SUMS"
		$want = $null
		foreach ($line in Get-Content "$tmp\SHA256SUMS") {
			$parts = $line.Trim() -split '\s+'
			if ($parts.Count -ge 2 -and ($parts[1] -replace '^\*', '') -eq $asset) { $want = $parts[0].ToLower(); break }
		}
		if (-not $want) { throw "SHA256SUMS has no line for $asset" }
		Invoke-WebRequest -UseBasicParsing -Uri "$base/$asset" -OutFile "$tmp\$asset"
		$got = (Get-FileHash -Algorithm SHA256 -LiteralPath "$tmp\$asset").Hash.ToLower()
		if ($got -ne $want) { throw "$asset has SHA-256 $got, but the release lists $want" }
		Expand-Archive -LiteralPath "$tmp\$asset" -DestinationPath "$tmp\unpacked" -Force

		New-Item -ItemType Directory -Force -Path $dir | Out-Null
		$exe = Join-Path $dir 'lychee.exe'
		$old = Join-Path $dir 'lychee.old.exe'
		if (Test-Path -LiteralPath $old) { Remove-Item -LiteralPath $old -Force -ErrorAction SilentlyContinue }
		# A running lychee.exe cannot be overwritten, but it can be renamed.
		if (Test-Path -LiteralPath $exe) { Move-Item -LiteralPath $exe -Destination $old -Force }
		Copy-Item -LiteralPath "$tmp\unpacked\lychee.exe" -Destination $exe
		Copy-Item -LiteralPath "$tmp\unpacked\LICENSE", "$tmp\unpacked\README.txt" -Destination $dir -Force
	} finally {
		Remove-Item -LiteralPath $tmp -Recurse -Force -ErrorAction SilentlyContinue
	}

	# The Path value is read without expanding %VARIABLES% and written back with its kind, so
	# entries such as %USERPROFILE%\bin stay as they are.
	if (-not (Test-Path -LiteralPath $key)) { New-Item -Path $key -Force | Out-Null }
	$item = Get-Item -LiteralPath $key
	$path = $item.GetValue('Path', '', 'DoNotExpandEnvironmentNames')
	$entries = @($path -split ';' | Where-Object { $_ -ne '' })
	if ($entries -notcontains $dir) {
		$kind = 'ExpandString'
		if ($item.GetValueNames() -contains 'Path') { $kind = $item.GetValueKind('Path') }
		Set-ItemProperty -LiteralPath $key -Name 'Path' -Value (($entries + $dir) -join ';') -Type $kind
		if ($key -eq 'HKCU:\Environment') {
			# Setting any user variable this way tells running programs that the environment changed.
			[Environment]::SetEnvironmentVariable('LYCHEE_INSTALL', '1', 'User')
			[Environment]::SetEnvironmentVariable('LYCHEE_INSTALL', $null, 'User')
		}
		Write-Host "added $dir to the user PATH; open a new terminal to use it there"
	}
	if (($env:Path -split ';') -notcontains $dir) { $env:Path = "$env:Path;$dir" }
	Write-Host "installed $(& $exe version) in $exe"
}

Install-Lychee

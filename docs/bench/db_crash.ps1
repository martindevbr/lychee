# Windows version of db_crash.sh: TerminateProcess on the writer at random moments.
# Usage: lychee build docs/bench/db_crash.lych -o db_crash.exe
#        powershell -File docs/bench/db_crash.ps1 .\db_crash.exe $env:TEMP\crash.db 200
param([string]$exe, [string]$db, [int]$rounds)
Remove-Item -ErrorAction SilentlyContinue $db, "$db-wal"
for ($i = 0; $i -lt $rounds; $i++) {
	$p = Start-Process -FilePath $exe -ArgumentList "write", $db -PassThru -NoNewWindow
	Start-Sleep -Milliseconds (Get-Random -Minimum 100 -Maximum 1000)
	Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
	$p.WaitForExit()
	$out = & $exe check $db 2>&1 | Out-String
	if (-not $out.StartsWith("ok")) { Write-Output $out; Write-Output "FAILED after round $i"; exit 1 }
	if ($i % 50 -eq 49) { Write-Output $out.Trim() }
}
Write-Output "all $rounds rounds passed"

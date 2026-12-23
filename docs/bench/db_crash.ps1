# Windows version of db_crash.sh: TerminateProcess on the writer at random moments.
# Usage: lychee build docs/bench/db_crash.lych -o db_crash.exe
#        powershell -File docs/bench/db_crash.ps1 .\db_crash.exe $env:TEMP\crash.db 200 [threads]
param([string]$exe, [string]$db, [int]$rounds, [int]$threads = 0)
Remove-Item -ErrorAction SilentlyContinue $db, "$db-wal"
for ($i = 0; $i -lt $rounds; $i++) {
	$words = @("write", $db)
	if ($threads -gt 0) { $words += "$threads" }
	$p = Start-Process -FilePath $exe -ArgumentList $words -PassThru -NoNewWindow
	# Without this the exit code is not kept.
	$null = $p.Handle
	Start-Sleep -Milliseconds (Get-Random -Minimum 100 -Maximum 1000)
	# An error that the writer found itself, before it was stopped.
	if ($p.HasExited) { Write-Output "the writer ended with $($p.ExitCode) in round $i"; exit 1 }
	Stop-Process -Id $p.Id -Force -ErrorAction SilentlyContinue
	$p.WaitForExit()
	$out = & $exe check $db 2>&1 | Out-String
	if (-not $out.StartsWith("ok")) { Write-Output $out; Write-Output "FAILED after round $i"; exit 1 }
	if ($i % 50 -eq 49) { Write-Output $out.Trim() }
}
Write-Output "all $rounds rounds passed"

$ErrorActionPreference = "Stop"
$forward = @($args)
if (!$forward.Count -or $forward[0] -like "-*") { $forward = @("install") + $forward }
foreach ($exe in @($env:HAGEMDEX_PYTHON,"py","python","python3")) {
    if (!$exe -or !(Get-Command $exe -ErrorAction SilentlyContinue)) { continue }
    $flags = @()
    if ($exe -eq "py") { $flags = @("-3") }
    & $exe @flags -c "import sys;sys.exit(sys.version_info < (3,11))"
    if ($LASTEXITCODE -eq 0) {
        & $exe @flags -B (Join-Path $PSScriptRoot "install.py") @forward
        exit $LASTEXITCODE
    }
}
[Console]::Error.WriteLine("Install Python 3.11+ or set HAGEMDEX_PYTHON.")
exit 2

# Zamanlanmis gorev "CADBIM Cikti Dashboard" bunu 30 dakikada bir calistirir.
# Sayilari yeniden hesaplar, degisiklik varsa commit eder ve (remote tanimliysa) GitHub'a gonderir.
# GitHub Pages docs/ klasorunu otomatik yayinlar. Cikti: publish.log
$ErrorActionPreference = "Continue"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = "C:\Users\k.erengin\AppData\Local\Python\pythoncore-3.14-64\python.exe"
$git = "C:\Program Files\Microsoft Visual Studio\2022\Professional\Common7\IDE\CommonExtensions\Microsoft\TeamFoundation\Team Explorer\Git\cmd\git.exe"
$log = Join-Path $here "publish.log"

function Write-Log($msg) { "$(Get-Date -Format 'yyyy-MM-dd HH:mm:ss')  $msg" | Out-File -Append -Encoding utf8 $log }

Set-Location $here
$env:PYTHONIOENCODING = "utf-8"
$out = & $py collect.py 2>&1
if ($LASTEXITCODE -ne 0) { Write-Log "HATA collect.py: $out"; exit 1 }

& $git add -A
& $git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Log "Degisiklik yok."; exit 0 }
& $git commit -q -m ("Veri guncellemesi " + (Get-Date -Format "yyyy-MM-dd HH:mm"))

$remote = & $git remote
if (-not $remote) { Write-Log "Commit edildi; remote tanimli degil, push atlandi."; exit 0 }
$pushOut = & $git push -q 2>&1
if ($LASTEXITCODE -ne 0) { Write-Log "HATA push: $pushOut"; exit 1 }
Write-Log "Commit ve push tamam."

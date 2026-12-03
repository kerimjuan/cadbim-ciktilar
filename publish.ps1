# Sayilari yeniden hesaplar ve degisiklik varsa GitHub'a gonderir (GitHub Pages otomatik yayinlar).
$ErrorActionPreference = "Stop"
$here = Split-Path -Parent $MyInvocation.MyCommand.Path
$py = "C:\Users\k.erengin\AppData\Local\Python\pythoncore-3.14-64\python.exe"
$git = "C:\Program Files\Microsoft Visual Studio\2022\Professional\Common7\IDE\CommonExtensions\Microsoft\TeamFoundation\Team Explorer\Git\cmd\git.exe"

Set-Location $here
& $py collect.py
if ($LASTEXITCODE -ne 0) { throw "collect.py basarisiz" }

& $git add -A
& $git diff --cached --quiet
if ($LASTEXITCODE -eq 0) { Write-Output "Degisiklik yok."; exit 0 }
& $git commit -m ("Veri guncellemesi " + (Get-Date -Format "yyyy-MM-dd HH:mm"))
& $git push

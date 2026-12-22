# Скрипт запуска полного стека: PostgreSQL 16 + pgweb + FastAPI (АО «Прибой»)
$ErrorActionPreference = "Stop"
$proj = Split-Path -Parent $MyInvocation.MyCommand.Path
$pgBin = Join-Path $proj "tools\pgsql\bin"
$pgData = Join-Path $proj "pgdata"
$pgLog = Join-Path $proj "pg.log"

# 1. Запуск PostgreSQL 16, если не запущен
& "$pgBin\pg_ctl.exe" -D $pgData status | Out-Null
if ($LASTEXITCODE -ne 0) {
    Write-Host "Запуск PostgreSQL 16..."
    & "$pgBin\pg_ctl.exe" -D $pgData -l $pgLog start
}

# 2. Запуск веб-интерфейса pgweb в отдельном окне (http://127.0.0.1:8081)
$pgwebExe = Get-ChildItem (Join-Path $proj "tools\pgweb") -Filter "pgweb*.exe" | Select-Object -First 1
if ($pgwebExe) {
    Start-Process -FilePath $pgwebExe.FullName -ArgumentList "--url=postgres://postgres:postgres@127.0.0.1:5432/production_tasks_db?sslmode=disable --bind=127.0.0.1 --listen=8081"
    Write-Host "pgweb доступен на http://127.0.0.1:8081"
}

# 3. Запуск FastAPI (http://127.0.0.1:8000)
Write-Host "Запуск FastAPI на http://127.0.0.1:8000 (Swagger: http://127.0.0.1:8000/docs)"
Set-Location $proj
& "$proj\.venv\Scripts\uvicorn.exe" app.main:app --host 127.0.0.1 --port 8000 --reload

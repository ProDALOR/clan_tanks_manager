@echo off
setlocal
cd /d "%~dp0"
if exist "server\clan-cards.exe" cd server
if exist "clan-cards.exe" (
  "clan-cards.exe"
) else (
  "target\release\clan-cards.exe"
)
if errorlevel 1 pause

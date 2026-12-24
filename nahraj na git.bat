@echo off
chcp 65001 >nul
REM Nahraje Časovou osu na GitHub z Windows. "nahraj na git.bat release" vytvoří i tag a release.
cd /d "%~dp0"
set REPO=krovak1/casovaosa
for /f "delims=" %%v in ('powershell -NoProfile -Command "(Select-String -Path casova_osa_app\config.py -Pattern 'VERSION = \"(.+)\"').Matches[0].Groups[1].Value"') do set VER=%%v
if not exist .git (
  git init -b main
  git config core.autocrlf input
)
git remote get-url origin >nul 2>&1 || (
  where gh >nul 2>&1 && (gh repo create %REPO% --public --source . --remote origin) || git remote add origin https://github.com/%REPO%.git
)
git rev-parse -q --verify HEAD >nul 2>&1 || (git fetch -q origin main 2>nul && git update-ref refs/heads/main FETCH_HEAD)
git add -A
git commit -m "Časová osa %VER%"
git push -u origin main
if /i "%1"=="release" (
  git tag -f v%VER%
  git push -f origin v%VER%
  echo Tag v%VER% odeslan - GitHub Actions sestavi balicky.
)
echo Hotovo: https://github.com/%REPO%
pause

#!/bin/bash
# Nahraje Časovou osu na GitHub (krovak1/casovaosa). S parametrem "release" vytvoří i tag → GitHub Actions sestaví balíčky.
set -e
cd "$(dirname "$0")"
REPO="krovak1/casovaosa"
VER=$(python3 -c "import re;print(re.search(r'VERSION = \"([^\"]+)\"', open('casova_osa_app/config.py').read()).group(1))")
TAG="v$VER"
[ -d .git ] || { git init -b main; git config core.autocrlf input; }
if ! git remote get-url origin >/dev/null 2>&1; then
  if command -v gh >/dev/null && ! gh repo view "$REPO" >/dev/null 2>&1; then
    gh repo create "$REPO" --public --source . --remote origin
  else
    git remote add origin "https://github.com/$REPO.git"
  fi
fi
MSG="Časová osa $VER"; [ -n "${1:-}" ] && [ "$1" != release ] && MSG="$1"
# složka rozbalená ze zipu naváže na historii z GitHubu, soubory zůstanou, jak jsou
if ! git rev-parse -q --verify HEAD >/dev/null && git fetch -q origin main 2>/dev/null; then git update-ref refs/heads/main FETCH_HEAD; fi
git add -A
git commit -m "$MSG" || echo "Žádné změny k uložení."
if git ls-remote --exit-code --heads origin main >/dev/null 2>&1; then
  git fetch -q origin main
  git merge-base --is-ancestor origin/main HEAD 2>/dev/null || { echo "Na GitHubu je novější verze. Nejdřív: git pull --rebase origin main"; exit 1; }
fi
git push -u origin main
if [ "${1:-}" = "release" ] || [ "${2:-}" = "release" ]; then
  git tag -f "$TAG"
  git push -f origin "$TAG"
  echo "✔ Tag $TAG odeslán – GitHub Actions sestaví RPM, DEB a Arch balíček do Releases."
fi
echo "✔ Hotovo: https://github.com/$REPO"

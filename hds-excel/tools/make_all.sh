#!/usr/bin/env bash
# 장부 두 개, 매크로, 예시 파일까지 다시 만든다. LibreOffice(soffice)가 있어야 예시 파일 계산·매크로 시험을 한다.
#   bash tools/make_all.sh
set -euo pipefail
cd "$(dirname "$0")/.."
python3 build.py
rm -rf dist/예시 && mkdir -p dist/예시
python3 tools/make_demo.py dist/예시
# 사업장 예시 파일에 계산값을 저장(매크로는 저장된 값을 읽는다)
tmp=$(mktemp -d)
soffice --headless --calc --convert-to xlsx --outdir "$tmp" dist/예시/사업장\ 파일/*.xlsx >/dev/null 2>&1
mv "$tmp"/*.xlsx "dist/예시/사업장 파일/"
rmdir "$tmp"
# 본사 예시: 실제 매크로를 LibreOffice로 돌려 채운다
python3 tools/lo_run_macro.py dist/예시/HDS_안전장부_본사취합_예시.xlsx dist/본사취합_매크로.bas dist/예시/HDS_안전장부_본사취합_예시.xlsx
python3 tools/check_import.py dist/예시/HDS_안전장부_본사취합_예시.xlsx "dist/예시/사업장 파일"
# 사용 안내 PDF(Node Playwright가 있을 때)와 전달용 zip
if command -v node >/dev/null && NODE_PATH=$(npm root -g 2>/dev/null) node -e "require('playwright')" 2>/dev/null; then
  NODE_PATH=$(npm root -g) node tools/make_guide.js
fi
python3 tools/make_zip.py

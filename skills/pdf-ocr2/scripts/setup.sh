#!/usr/bin/env bash
# pdf-ocr2 준비: Tesseract(한국어·영어) · OCRmyPDF · PyMuPDF · 한글 TTF
# 이미 있으면 건너뛴다. 몇 번을 돌려도 같은 결과(idempotent).
set -u
SUDO=""; [ "$(id -u)" -ne 0 ] && command -v sudo >/dev/null && SUDO="sudo"
ok(){ echo "  [OK] $*"; }; ng(){ echo "  [없음] $*"; MISSING=1; }

need_apt=0
command -v tesseract >/dev/null || need_apt=1
tesseract --list-langs 2>/dev/null | grep -qx kor || need_apt=1
command -v gs >/dev/null || need_apt=1
fc-list :lang=ko 2>/dev/null | grep -qi '\.ttf' || need_apt=1

if [ $need_apt -eq 1 ]; then
  if command -v apt-get >/dev/null; then
    echo "▶ apt: tesseract-ocr(kor,eng) · ghostscript · fonts-nanum 설치"
    $SUDO apt-get update -qq || true
    DEBIAN_FRONTEND=noninteractive $SUDO apt-get install -y -qq \
      tesseract-ocr tesseract-ocr-kor tesseract-ocr-eng ghostscript fonts-nanum >/dev/null || true
  elif command -v brew >/dev/null; then
    echo "▶ brew: tesseract · tesseract-lang · ghostscript 설치"
    brew install tesseract tesseract-lang ghostscript || true
  else
    echo "▶ apt/brew가 없어 시스템 패키지는 직접 설치해야 한다 (tesseract + kor 언어팩, ghostscript)."
  fi
fi

python3 -c "import fitz, PIL, numpy, ocrmypdf" 2>/dev/null || {
  echo "▶ pip: pymupdf pillow numpy ocrmypdf 설치"
  pip install -q --break-system-packages pymupdf pillow numpy ocrmypdf 2>/dev/null \
    || pip install -q pymupdf pillow numpy ocrmypdf || true
}

echo "▶ 점검"; MISSING=0
command -v tesseract >/dev/null && ok "tesseract $(tesseract --version 2>&1 | head -1 | awk '{print $2}')" || ng tesseract
tesseract --list-langs 2>/dev/null | grep -qx kor && ok "kor 언어팩" || ng "kor 언어팩"
command -v ocrmypdf >/dev/null && ok "ocrmypdf $(ocrmypdf --version 2>/dev/null)" || ng ocrmypdf
python3 -W ignore -c "import fitz" 2>/dev/null && ok "pymupdf" || ng pymupdf
fc-list :lang=ko 2>/dev/null | grep -qi '\.ttf' && ok "한글 TTF" || ng "한글 TTF (make_kr_ttf.py로 변환 가능)"
[ $MISSING -eq 0 ] && echo "준비 완료" || { echo "빠진 항목이 있다"; exit 1; }

#!/usr/bin/env bash
# PR-15 stage A — rebuild every producer fixture and the eye sheets.
#
#   ./build_all.sh [OUT]        (default /tmp/pr15-lo)
#
# The pypdf producer is installed in its own venv under OUT: pypdf is not a
# project dependency. The LibreOffice producer uses a THROWAWAY profile and a
# Basic macro; the owner's LibreOffice profile is never touched.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../../../../.." && pwd)"
OUT="${1:-/tmp/pr15-lo}"
HERE="$REPO/docs/checker-v0/measurements/pr15"
PY="$REPO/.venv/bin/python"
mkdir -p "$OUT"

echo "== PDFium: Arabic and Latin =="
"$PY" "$HERE/scripts/fill_pdfium.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/A-rebuilt.pdf" --values "$HERE/values.json"
"$PY" "$HERE/scripts/fill_pdfium.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/latin-rebuilt.pdf" --values "$HERE/values-latin.json"

echo "== Preview (PDFKit) =="
swift "$HERE/scripts/fill_preview.swift" "$HERE/fixtures/form-empty.pdf" \
  "$OUT/preview-rebuilt.pdf" "$HERE/values.json"

echo "== pypdf 7.2.0 (isolated venv) =="
PYPdf="${PYPDF_VENV:-$OUT/pypdf-venv}"
if [ ! -x "$PYPdf/bin/python" ]; then
  python3 -m venv "$PYPdf"
  "$PYPdf/bin/pip" install -q "pypdf==7.2.0" arabic-reshaper python-bidi
fi
"$PYPdf/bin/python" "$HERE/scripts/fill_pypdf.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/pypdf-true-rebuilt.pdf" --values "$HERE/values.json" --auto-regenerate
"$PYPdf/bin/python" "$HERE/scripts/fill_pypdf.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/pypdf-false-rebuilt.pdf" --values "$HERE/values.json"

echo "== LibreOffice (throwaway profile + Basic macro) =="
python3 "$HERE/scripts/fill_libreoffice.py" --out "$OUT/lo-rebuilt.pdf" --values "$HERE/values.json"

echo "== the same broken AP with /NeedAppearances true =="
"$PY" "$HERE/scripts/make_needtrue.py" --in "$HERE/fixtures/A-chrome-filled.pdf" \
  --out "$OUT/A-needtrue.pdf"

echo "== eye sheets (300 dpi, PDFium / MuPDF / poppler) =="
env -u PYTHONPATH "$PY" "$HERE/scripts/eye_check.py" --out-dir "$OUT/eye" --fixtures "$HERE/fixtures"

echo "done: $OUT"

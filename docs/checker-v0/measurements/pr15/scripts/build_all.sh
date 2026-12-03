#!/usr/bin/env bash
# PR-15 stage A — rebuild every producer fixture, the eye sheets, the labelled
# fields.json and the human-review page.
#
#   ./build_all.sh [OUT]                 build into OUT (default /tmp/pr15-lo)
#   ./build_all.sh --install             build, then install the evidence
#   ./build_all.sh --install-only --accept-eye
#                                        install an already-read OUT; no rebuild
#
# The pypdf producer is installed in its own venv under OUT: pypdf is not a
# project dependency. The LibreOffice producer uses a THROWAWAY profile and a
# Basic macro; the owner's LibreOffice profile is never touched.
#
# The population sweep is NOT part of this script: it needs the owner corpus
# outside the repository (`OWNER_CORPUS_DIR`); see the README.
set -euo pipefail
REPO="$(cd "$(dirname "$0")/../../../../.." && pwd)"
HERE="$REPO/docs/checker-v0/measurements/pr15"
PY="$REPO/.venv/bin/python"
OUT="/tmp/pr15-lo"
INSTALL=0
INSTALL_ONLY=0
ACCEPT=0
for arg in "$@"; do
  case "$arg" in
    --install) INSTALL=1 ;;
    --install-only) INSTALL=1; INSTALL_ONLY=1 ;;
    --accept-eye) ACCEPT=1 ;;
    -*) echo "REFUSED — unknown option: $arg" >&2; exit 2 ;;
    *) OUT="$arg" ;;
  esac
done
mkdir -p "$OUT"
if [ "$INSTALL_ONLY" = "1" ] && [ ! -f "$OUT/fields.json" ]; then
  echo "REFUSED — --install-only needs $OUT/fields.json from a completed build" >&2
  exit 1
fi
if [ "$INSTALL_ONLY" = "0" ]; then
for tool in swift soffice mutool pdftoppm; do
  command -v "$tool" >/dev/null || { echo "REFUSED — missing tool: $tool" >&2; exit 1; }
done

echo "== PDFium: Arabic and Latin =="
"$PY" "$HERE/scripts/fill_pdfium.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/A-rebuilt.pdf" --values "$HERE/values.json"
"$PY" "$HERE/scripts/fill_pdfium.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/latin-rebuilt.pdf" --values "$HERE/values-latin.json"

echo "== Preview (PDFKit) =="
swift "$HERE/scripts/fill_preview.swift" "$HERE/fixtures/form-empty.pdf" \
  "$OUT/preview-rebuilt.pdf" "$HERE/values.json"

echo "== pypdf 7.2.0 (isolated venv, helpers pinned) =="
PYPdf="${PYPDF_VENV:-$OUT/pypdf-venv}"
if [ ! -x "$PYPdf/bin/python" ]; then
  python3 -m venv "$PYPdf"
fi
"$PYPdf/bin/pip" install -q "pypdf==7.2.0" "arabic-reshaper==3.1.0" "python-bidi==0.6.12"
"$PYPdf/bin/python" "$HERE/scripts/fill_pypdf.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/pypdf-true-rebuilt.pdf" --values "$HERE/values.json" --auto-regenerate
"$PYPdf/bin/python" "$HERE/scripts/fill_pypdf.py" --in "$HERE/fixtures/form-empty.pdf" \
  --out "$OUT/pypdf-false-rebuilt.pdf" --values "$HERE/values.json"

echo "== LibreOffice (throwaway profile + Basic macro) =="
python3 "$HERE/scripts/fill_libreoffice.py" --out "$OUT/lo-rebuilt.pdf" --values "$HERE/values.json"

echo "== the same broken AP with /NeedAppearances true =="
"$PY" "$HERE/scripts/make_needtrue.py" --in "$HERE/fixtures/A-chrome-filled.pdf" \
  --out "$OUT/A-needtrue.pdf"

echo "== collect the build under the committed names =="
mkdir -p "$OUT/fixtures"
cp "$HERE/fixtures/A-chrome-filled.pdf" "$HERE/fixtures/form-empty.pdf" \
   "$HERE/fixtures/C-ours-flat.pdf" "$OUT/fixtures/"
cp "$OUT/A-rebuilt.pdf" "$OUT/fixtures/A-rebuilt.pdf"
cp "$OUT/A-needtrue.pdf" "$OUT/fixtures/A-needtrue.pdf"
cp "$OUT/latin-rebuilt.pdf" "$OUT/fixtures/latin-filled.pdf"
cp "$OUT/preview-rebuilt.pdf" "$OUT/fixtures/preview-filled.pdf"
cp "$OUT/pypdf-true-rebuilt.pdf" "$OUT/fixtures/pypdf-true.pdf"
cp "$OUT/pypdf-false-rebuilt.pdf" "$OUT/fixtures/pypdf-false.pdf"
cp "$OUT/lo-rebuilt.pdf" "$OUT/fixtures/lo-form.pdf"

echo "== eye sheets (300 dpi, PDFium / MuPDF / poppler) =="
rm -rf "$OUT/eye"
env -u PYTHONPATH "$PY" "$HERE/scripts/eye_check.py" \
  --built-dir "$OUT" --fixtures "$OUT/fixtures" --out-dir "$OUT/eye"

echo "== fields.json from the labelled fixtures =="
env -u PYTHONPATH "$PY" "$REPO/scripts/pr15_collect.py" \
  --fixtures "$OUT/fixtures" --out "$OUT/fields.json"

echo "== human-review page =="
env -u PYTHONPATH "$PY" "$REPO/scripts/human_review.py" \
  --fields "$OUT/fields.json" --eye "$HERE/eye-verdicts.json" \
  --population "$HERE/population.json" --base "$OUT" \
  --out "$OUT/human-review.html" --allow-stale

echo "== versions =="
{
  echo "PR-15 stage A build — $(date -u +%Y-%m-%dT%H:%M:%SZ)"
  "$PY" - "$PYPdf" <<'PY'
import subprocess, sys
import pypdfium2
from importlib.metadata import version

def sub(venv, code):
    return subprocess.run([venv + "/bin/python", "-c", code],
                          capture_output=True, text=True).stdout.strip()

print("python", sys.version.split()[0])
print("pypdfium2", pypdfium2.PDFIUM_INFO.version)
print("pypdf", sub(sys.argv[1], "import pypdf; print(pypdf.__version__)"))
print("arabic-reshaper", sub(sys.argv[1], "import arabic_reshaper; print(arabic_reshaper.__version__)"))
print("python-bidi", sub(sys.argv[1], "from importlib.metadata import version; print(version('python-bidi'))"))
PY
  mutool -v 2>&1 | head -1
  pdftoppm -v 2>&1 | head -1
  soffice --version 2>&1 | head -1
  swift --version 2>&1 | head -1
} > "$OUT/versions.txt"
cat "$OUT/versions.txt"
fi

if [ "$INSTALL" = "1" ]; then
  echo "== install: refresh the committed evidence =="
  ACCEPT_ARG=""
  if [ "$ACCEPT" = "1" ]; then ACCEPT_ARG="--accept-eye"; fi
  STAGED="$OUT/eye-verdicts.json"
  env -u PYTHONPATH "$PY" "$REPO/scripts/pr15_verdicts.py" \
    --verdicts "$HERE/eye-verdicts.json" --fields "$OUT/fields.json" \
    --out "$STAGED" $ACCEPT_ARG
  env -u PYTHONPATH "$PY" "$REPO/scripts/human_review.py" \
    --fields "$OUT/fields.json" --eye "$STAGED" \
    --population "$HERE/population.json" --base "$OUT" \
    --out "$OUT/human-review.html"
  cp "$OUT/fixtures/"*.pdf "$HERE/fixtures/"
  cp "$OUT/fields.json" "$HERE/fields.json"
  cp "$OUT/human-review.html" "$HERE/human-review.html"
  cp "$OUT/versions.txt" "$HERE/versions.txt"
  rm -rf "$HERE/eye"
  mkdir -p "$HERE/eye"
  cp -R "$OUT/eye/." "$HERE/eye/"
  # The verdicts are written last: a failed check/copy leaves the committed
  # verdicts pinned to the committed fixtures, never to a half-applied set.
  cp "$STAGED" "$HERE/eye-verdicts.json"
fi

echo "done: $OUT"

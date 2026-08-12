#!/usr/bin/env bash
# Execute once while online. The application itself makes no Internet requests.
set -euo pipefail
ROOT="$(cd "$(dirname "${BASH_SOURCE[0]}")/.." && pwd)"
DEST="$ROOT/app/static/vendor/pdfjs"
VERSION="4.10.38"
TMP="$(mktemp -d)"
trap 'rm -rf "$TMP"' EXIT
mkdir -p "$DEST"
curl --fail --location "https://github.com/mozilla/pdf.js/releases/download/v${VERSION}/pdfjs-${VERSION}-dist.zip" -o "$TMP/pdfjs.zip"
unzip -q "$TMP/pdfjs.zip" -d "$TMP/unpacked"
cp -R "$TMP/unpacked/build" "$DEST/"
echo "PDF.js ${VERSION} instalado em $DEST"

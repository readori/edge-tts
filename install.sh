#!/usr/bin/env bash
set -euo pipefail

REPO="${READORI_EDGE_TTS_REPO:-readori/edge-tts}"
REF="${READORI_EDGE_TTS_REF:-main}"
TMP_DIR="$(mktemp -d /tmp/readori-edge-tts-bootstrap.XXXXXX)"

cleanup() {
  rm -rf "$TMP_DIR"
}
trap cleanup EXIT

if [[ ${EUID} -ne 0 ]]; then
  echo "Please run through sudo, for example:"
  echo "  curl -fsSL https://raw.githubusercontent.com/readori/edge-tts/main/install.sh | sudo bash"
  exit 1
fi

echo "=== Readori Edge TTS bootstrap ==="
echo "Repository: $REPO"
echo "Ref:        $REF"

apt-get update || echo "WARNING: apt-get update reported an error; continuing with current package indexes."
apt-get install -y ca-certificates curl tar

ARCHIVE_URL="https://codeload.github.com/${REPO}/tar.gz/${REF}"
curl -fL --retry 3 --retry-delay 2 --connect-timeout 20 \
  "$ARCHIVE_URL" -o "$TMP_DIR/source.tar.gz"

mkdir -p "$TMP_DIR/source"
tar -xzf "$TMP_DIR/source.tar.gz" -C "$TMP_DIR/source" --strip-components=1

test -f "$TMP_DIR/source/install-ubuntu.sh" || {
  echo "ERROR: install-ubuntu.sh is missing from $REPO@$REF"
  exit 1
}

cd "$TMP_DIR/source"
bash ./install-ubuntu.sh

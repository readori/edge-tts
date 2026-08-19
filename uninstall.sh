#!/usr/bin/env bash
set -euo pipefail

PURGE=false
[[ "${1:-}" == "--purge" ]] && PURGE=true

if [[ ${EUID} -ne 0 ]]; then
  echo "Run with sudo/root."
  exit 1
fi

systemctl disable --now readori-edge-tts 2>/dev/null || true
rm -f /etc/systemd/system/readori-edge-tts.service
systemctl daemon-reload
rm -rf /opt/readori-edge-tts

if $PURGE; then
  rm -f /etc/readori-edge-tts.env /root/readori-edge-tts-token
  userdel readori-tts 2>/dev/null || true
  echo "Readori Edge TTS removed, including configuration/token."
else
  echo "Readori Edge TTS removed."
  echo "Preserved:"
  echo "  /etc/readori-edge-tts.env"
  echo "  /root/readori-edge-tts-token"
  echo "Use: sudo bash uninstall.sh --purge  to remove those too."
fi

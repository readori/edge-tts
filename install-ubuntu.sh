#!/usr/bin/env bash
set -euo pipefail

INSTALL_DIR="/opt/readori-edge-tts"
ENV_FILE="/etc/readori-edge-tts.env"
SERVICE_FILE="/etc/systemd/system/readori-edge-tts.service"
TOKEN_FILE="/root/readori-edge-tts-token"
PACK_GENERATOR_BIN="/usr/local/bin/generate-readori-pack.py"
SCRIPT_DIR="$(cd "$(dirname "${BASH_SOURCE[0]}")" && pwd)"
SERVICE_USER="readori-tts"

if [[ ${EUID} -ne 0 ]]; then
  echo "Run with sudo/root: sudo bash install-ubuntu.sh"
  exit 1
fi

echo "=== Readori Edge TTS v2.1 installer ==="
apt-get update || echo "WARNING: apt-get update reported an error; continuing with installed package indexes."
apt-get install -y python3 python3-venv ca-certificates curl openssl

if ! id -u "$SERVICE_USER" >/dev/null 2>&1; then
  useradd --system --home "$INSTALL_DIR" --shell /usr/sbin/nologin "$SERVICE_USER"
fi

mkdir -p "$INSTALL_DIR"

safe_install() {
  local mode="$1" src="$2" dst="$3"
  if [[ "$(readlink -f "$src")" == "$(readlink -f "$dst" 2>/dev/null || true)" ]]; then
    chmod "$mode" "$dst"
    return 0
  fi
  install -m "$mode" "$src" "$dst"
}

safe_install 0644 "$SCRIPT_DIR/server.py" "$INSTALL_DIR/server.py"
safe_install 0644 "$SCRIPT_DIR/requirements.txt" "$INSTALL_DIR/requirements.txt"
safe_install 0644 "$SCRIPT_DIR/README.md" "$INSTALL_DIR/README.md"

mkdir -p "$INSTALL_DIR/scripts" "$INSTALL_DIR/language-packs"
if [[ -f "$SCRIPT_DIR/scripts/generate-readori-pack.py" ]]; then
  safe_install 0755 "$SCRIPT_DIR/scripts/generate-readori-pack.py" "$INSTALL_DIR/scripts/generate-readori-pack.py"
fi
if [[ -d "$SCRIPT_DIR/language-packs" ]]; then
  for src in "$SCRIPT_DIR"/language-packs/*.json; do
    [[ -f "$src" ]] || continue
    safe_install 0644 "$src" "$INSTALL_DIR/language-packs/$(basename "$src")"
  done
fi

python3 -m venv "$INSTALL_DIR/.venv"
"$INSTALL_DIR/.venv/bin/python" -m pip install --upgrade pip
"$INSTALL_DIR/.venv/bin/python" -m pip install -r "$INSTALL_DIR/requirements.txt"

# Install a stable system-wide wrapper for the Readori language-pack generator.
# The wrapper always uses this project's virtualenv, so users can simply run:
#   generate-readori-pack.py --help
# without depending on the system Python environment or knowing /opt paths.
if [[ -f "$INSTALL_DIR/scripts/generate-readori-pack.py" ]]; then
  cat > "$PACK_GENERATOR_BIN" <<'WRAPPER'
#!/usr/bin/env bash
set -euo pipefail
exec /opt/readori-edge-tts/.venv/bin/python \
  /opt/readori-edge-tts/scripts/generate-readori-pack.py "$@"
WRAPPER
  chmod 0755 "$PACK_GENERATOR_BIN"
  "$PACK_GENERATOR_BIN" --help >/dev/null
fi

if [[ ! -f "$ENV_FILE" ]]; then
  install -m 0640 "$SCRIPT_DIR/readori-edge-tts.env.example" "$ENV_FILE"
fi

umask 077
CURRENT_TOKEN="$(sed -n 's/^ORACLE_EDGE_TTS_TOKEN=//p' "$ENV_FILE" | head -n1 | tr -d '\r')"
if [[ -z "$CURRENT_TOKEN" ]]; then
  openssl rand -hex 32 > "$TOKEN_FILE"
  CURRENT_TOKEN="$(cat "$TOKEN_FILE")"
  if grep -q '^ORACLE_EDGE_TTS_TOKEN=' "$ENV_FILE"; then
    sed -i "s|^ORACLE_EDGE_TTS_TOKEN=.*|ORACLE_EDGE_TTS_TOKEN=${CURRENT_TOKEN}|" "$ENV_FILE"
  else
    printf '\nORACLE_EDGE_TTS_TOKEN=%s\n' "$CURRENT_TOKEN" >> "$ENV_FILE"
  fi
else
  printf '%s\n' "$CURRENT_TOKEN" > "$TOKEN_FILE"
fi
unset CURRENT_TOKEN

# Preserve existing production values, but enforce localhost-only binding.
set_kv() {
  local key="$1" value="$2"
  if grep -q "^${key}=" "$ENV_FILE"; then
    sed -i "s|^${key}=.*|${key}=${value}|" "$ENV_FILE"
  else
    printf '%s=%s\n' "$key" "$value" >> "$ENV_FILE"
  fi
}
set_kv EDGE_TTS_BIND 127.0.0.1
set_kv EDGE_TTS_PORT 8788

chown root:"$SERVICE_USER" "$ENV_FILE"
chmod 0640 "$ENV_FILE"
chmod 0600 "$TOKEN_FILE"
chown -R root:root "$INSTALL_DIR"
chmod -R a+rX "$INSTALL_DIR"

safe_install 0644 "$SCRIPT_DIR/readori-edge-tts.service" "$SERVICE_FILE"
systemctl daemon-reload
systemctl enable readori-edge-tts
systemctl restart readori-edge-tts
sleep 2

systemctl --no-pager --full status readori-edge-tts || {
  journalctl -u readori-edge-tts -n 100 --no-pager || true
  exit 1
}

curl -fsS http://127.0.0.1:8788/health >/tmp/readori-edge-tts-health.json
cat /tmp/readori-edge-tts-health.json
echo

echo "Installed successfully."
echo "Token saved at: $TOKEN_FILE"
echo "Service: http://127.0.0.1:8788"
if [[ -x "$PACK_GENERATOR_BIN" ]]; then
  echo "Pack generator: generate-readori-pack.py"
fi
echo "Do NOT expose TCP 8788 publicly; use Cloudflare Tunnel/HTTPS."

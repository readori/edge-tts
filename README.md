# Readori Edge TTS

A lightweight self-hosted HTTP gateway around the open-source [`edge-tts`](https://github.com/rany2/edge-tts) Python package.

面向 Readori、自建阅读器、Legado/阅读风格 HTTP TTS 和其他需要 MP3 TTS API 的客户端。

> This project is an independent gateway. `edge-tts` communicates with Microsoft Edge's online read-aloud service; this repository does not host a neural speech model locally.

## Features

- Ubuntu one-line installation
- systemd auto-start
- localhost-only default (`127.0.0.1:8788`)
- Bearer-token authentication
- `POST /v1/tts`
- Readori/Legado-compatible `GET /api/synthesis`
- privacy-preferred `POST /api/synthesis`
- runtime voice discovery with `GET /v1/voices`
- explicit `voiceName`
- rate control
- Chinese / Cantonese / Taiwan Chinese / English / Japanese / Korean / French / Spanish / German / Italian / Portuguese / Russian / Hindi / Arabic defaults
- Readori JSON language-pack generator
- Cloudflare Tunnel deployment guide
- upgrade preserves existing token/config

## One-line install

Ubuntu 22.04 / 24.04:

```bash
curl -fsSL https://raw.githubusercontent.com/readori/edge-tts/main/install.sh | sudo bash
```

For reproducible production deployments, pin a tag:

```bash
curl -fsSL https://raw.githubusercontent.com/readori/edge-tts/main/install.sh \
  | sudo READORI_EDGE_TTS_REF=v2.1.0 bash
```

The installer creates:

```text
/opt/readori-edge-tts
/etc/readori-edge-tts.env
/etc/systemd/system/readori-edge-tts.service
/root/readori-edge-tts-token
```

and binds only:

```text
127.0.0.1:8788
```

Do **not** expose TCP 8788 directly to the Internet.

## Verify

```bash
sudo systemctl status readori-edge-tts --no-pager -l
curl -i http://127.0.0.1:8788/health
```

## Local synthesis test

```bash
TOKEN="$(sudo cat /root/readori-edge-tts-token)"

curl -fS \
  -o /tmp/readori-edge-test.mp3 \
  -X POST http://127.0.0.1:8788/v1/tts \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: audio/mpeg" \
  --data '{"text":"你好，这是 Edge TTS 测试。","locale":"zh-CN","speed":1.0}'

unset TOKEN
file /tmp/readori-edge-test.mp3
```

## APIs

### Health

```http
GET /health
```

No authentication.

### Stable JSON API

```http
POST /v1/tts
Authorization: Bearer <TOKEN>
Content-Type: application/json
```

```json
{
  "text": "Hello",
  "locale": "en-US",
  "voiceName": "en-US-AvaMultilingualNeural",
  "speed": 1.0
}
```

`voiceName` is optional.

### Readori / Legado compatibility

```http
GET /api/synthesis?voiceName=zh-CN-XiaoxiaoNeural&format=audio-24khz-48kbitrate-mono-mp3&rate=0.5&text=你好
Authorization: Bearer <TOKEN>
```

For privacy, prefer POST:

```http
POST /api/synthesis
Authorization: Bearer <TOKEN>
Content-Type: application/x-www-form-urlencoded
```

```text
voiceName=zh-CN-XiaoxiaoNeural&rate=0.5&text=你好
```

### Voice discovery

```bash
TOKEN="$(sudo cat /root/readori-edge-tts-token)"
curl -sS \
  -H "Authorization: Bearer $TOKEN" \
  'http://127.0.0.1:8788/v1/voices?locale=en-US'
unset TOKEN
```

The voice list is obtained at runtime from `edge-tts`, so the gateway is not limited to the curated voices included in the sample packs.

## Readori language packs

After publishing your own HTTPS hostname, generate a package:

The installer exposes `generate-readori-pack.py` in `/usr/local/bin` and the wrapper always uses the project virtualenv.

```bash
generate-readori-pack.py \
  --base-url https://tts.example.com \
  --mode post \
  --scope global \
  --output /tmp/readori-edge-tts.json
```

Options:

```text
--mode  post | get
--scope global | zh
```

The JSON deliberately contains only:

```text
Authorization: Bearer 
```

It does **not** contain the real server token. Enter your token in Readori's Custom TTS API Key field after import.

Prebuilt templates are under [`language-packs/`](language-packs/).

## Cloudflare Tunnel

Recommended production path:

```text
Client
  ↓ HTTPS
Cloudflare
  ↓ Tunnel
127.0.0.1:8788
  ↓
Readori Edge TTS
```

See [docs/DEPLOYMENT_CN.md](docs/DEPLOYMENT_CN.md).

升级后的完整验收、POST 接口测试、语言包生成与安全检查见 [docs/UPGRADE_POSTCHECK_CN.md](docs/UPGRADE_POSTCHECK_CN.md)。

## Upgrade

Run the same installer again:

```bash
curl -fsSL https://raw.githubusercontent.com/readori/edge-tts/main/install.sh | sudo bash
```

Existing `/etc/readori-edge-tts.env` and API token are preserved.

## Uninstall

Keep config/token:

```bash
git clone https://github.com/readori/edge-tts.git
cd edge-tts
sudo bash uninstall.sh
```

Purge everything:

```bash
sudo bash uninstall.sh --purge
```

## Security

- Keep the app bound to `127.0.0.1`.
- Use HTTPS/Tunnel for remote clients.
- Never commit the real token.
- Rotate the token immediately if exposed.
- POST is preferred over GET because query strings are more likely to appear in intermediary logs.
- The service intentionally disables application access logs and never logs synthesis text.

See [docs/SECURITY.md](docs/SECURITY.md).

## License

MIT. See [LICENSE](LICENSE).

`edge-tts` is a separate upstream project and is subject to its own license and upstream service behavior.

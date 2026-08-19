# Readori Edge TTS v2.1 — 一键升级后的完整验收与语言包生成流程

> 适用：已经安装旧版 Readori Edge TTS 的 Ubuntu / Oracle Cloud / VPS。
>
> 当前公开安装源：`https://github.com/readori/edge-tts`
>
> 本文所有 Token 都只从服务器本地文件读取，不需要把真实 Token 写进语言包 JSON、GitHub 或聊天记录。

---

## 1. 一键升级

已有服务器直接重复执行安装命令即可原地升级：

```bash
curl -fsSL https://raw.githubusercontent.com/readori/edge-tts/main/install.sh | sudo bash
```

升级器会保留：

- `/etc/readori-edge-tts.env`
- `/root/readori-edge-tts-token`
- 当前 Bearer Token
- Cloudflare Tunnel 配置

并继续强制服务仅监听：

```text
127.0.0.1:8788
```

不要为了公网访问把服务改成 `0.0.0.0:8788`。公网继续使用 Cloudflare Tunnel / HTTPS。

---

## 2. 检查 systemd 与 Health

```bash
sudo systemctl status readori-edge-tts --no-pager -l
curl -i http://127.0.0.1:8788/health
```

正常应包含：

```text
Active: active (running)
HTTP/1.1 200 OK
```

v2.1 Health JSON 应包含类似：

```json
{
  "ok": true,
  "provider": "edge-tts",
  "version": "2.1.0",
  "languagePackCompat": true
}
```

---

## 3. 检查动态 Voice API

以中国大陆普通话为例：

```bash
TOKEN="$(sudo cat /root/readori-edge-tts-token)"

curl -sS \
  -H "Authorization: Bearer $TOKEN" \
  "http://127.0.0.1:8788/v1/voices?locale=zh-CN" \
  | head -c 3000

unset TOKEN
```

应返回 JSON，并能看到当前 `edge-tts` 实际提供的 `zh-CN-*Neural` Voice。

其他语言示例：`en-US`、`ja-JP`、`ko-KR`、`fr-FR`、`de-DE`、`zh-HK`、`zh-TW`。

---

## 4. 本地 GET 兼容接口验收

这个接口用于兼容现有 Readori / Legado 风格 GET JSON：

```bash
TOKEN="$(sudo cat /root/readori-edge-tts-token)"

curl -fS \
  -o /tmp/readori-v21-get-test.mp3 \
  "http://127.0.0.1:8788/api/synthesis?voiceName=zh-CN-XiaoxiaoNeural&format=audio-24khz-48kbitrate-mono-mp3&rate=0.5&text=%E4%BD%A0%E5%A5%BD%EF%BC%8C%E8%BF%99%E6%98%AF%20Readori%20Edge%20TTS%20GET%20%E6%B5%8B%E8%AF%95%E3%80%82" \
  -H "Authorization: Bearer $TOKEN"

unset TOKEN

ls -lh /tmp/readori-v21-get-test.mp3
file /tmp/readori-v21-get-test.mp3
```

正常应识别为 MP3，例如：

```text
MPEG ADTS, layer III, 48 kbps, 24 kHz, Monaural
```

---

## 5. 公网 POST 兼容接口验收（推荐）

生产语言包推荐 POST，因为正文不会进入 URL Query。

把示例域名替换成自己的 HTTPS TTS 域名：

```bash
TOKEN="$(sudo cat /root/readori-edge-tts-token)"

curl -fS \
  -D /tmp/readori-post-v21.headers \
  -o /tmp/readori-post-v21.mp3 \
  -X POST \
  https://tts.example.com/api/synthesis \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/x-www-form-urlencoded" \
  -H "Accept: audio/mpeg" \
  --data-urlencode "voiceName=zh-CN-YunxiNeural" \
  --data-urlencode "format=audio-24khz-48kbitrate-mono-mp3" \
  --data-urlencode "rate=0.5" \
  --data-urlencode "text=你好，这是 Readori Edge TTS v2.1 POST 语言包接口测试。"

unset TOKEN

cat /tmp/readori-post-v21.headers
ls -lh /tmp/readori-post-v21.mp3
file /tmp/readori-post-v21.mp3
```

成功时关键响应头应类似：

```text
HTTP/2 200
content-type: audio/mpeg
x-readori-tts-gateway-version: 2.1.0
x-readori-tts-provider: oracle-edge
x-readori-tts-transport: post-form-compat
```

---

## 6. 检查系统级语言包生成命令

新版 `install-ubuntu.sh` 会自动安装：

```text
/usr/local/bin/generate-readori-pack.py
```

这个 wrapper 始终调用项目自己的 Python 虚拟环境：

```text
/opt/readori-edge-tts/.venv/bin/python
/opt/readori-edge-tts/scripts/generate-readori-pack.py
```

验证：

```bash
generate-readori-pack.py --help
```

如果旧版本升级前曾手工创建过同名 wrapper，重新执行最新版一键安装后会由安装器统一覆盖成仓库维护版本。

---

## 7. 生成 Readori 全球 POST 语言包

```bash
generate-readori-pack.py \
  --base-url https://tts.example.com \
  --mode post \
  --scope global \
  --output /tmp/readori-edge-tts-global.json
```

当前精选 Global Pack 正常应输出：

```text
Wrote 41 voices to /tmp/readori-edge-tts-global.json
```

检查 JSON：

```bash
python3 -m json.tool /tmp/readori-edge-tts-global.json >/dev/null \
  && echo "JSON VALID"

grep -c '"name"' /tmp/readori-edge-tts-global.json
ls -lh /tmp/readori-edge-tts-global.json
```

当前预期：

```text
JSON VALID
41
```

---

## 8. 生成中文 / 粤语 / 台湾专用 POST 包

```bash
generate-readori-pack.py \
  --base-url https://tts.example.com \
  --mode post \
  --scope zh \
  --output /tmp/readori-edge-tts-zh.json
```

检查：

```bash
python3 -m json.tool /tmp/readori-edge-tts-zh.json >/dev/null \
  && echo "JSON VALID"

grep -c '"name"' /tmp/readori-edge-tts-zh.json
```

---

## 9. JSON Secret 安全检查

正式导入或公开 JSON 前执行：

```bash
grep -iE 'token|secret|api.?key' /tmp/readori-edge-tts-global.json
```

**正常结果应没有任何输出。**

再检查 Header：

```bash
grep '"header"' /tmp/readori-edge-tts-global.json | head -5
```

应看到类似：

```text
"Authorization":"Bearer "
```

`Bearer ` 后必须为空，真实 Token 不得写入 JSON。

严格自动审计：

```bash
python3 - <<'PY_AUDIT'
import json

p = "/tmp/readori-edge-tts-global.json"
data = json.load(open(p, encoding="utf-8"))

assert len(data) == 41, f"Voice count error: {len(data)}"
for i, item in enumerate(data):
    h = json.loads(item.get("header", "{}"))
    assert h.get("Authorization") == "Bearer ", f"{i}: Authorization must be an empty Bearer template"
    assert item.get("contentType") == "audio/mpeg", f"{i}: invalid contentType"
    assert "/api/synthesis" in item.get("url", ""), f"{i}: invalid endpoint"
    assert '\"method\":\"POST\"' in item.get("url", ""), f"{i}: package is not POST mode"

print("SECURITY CHECK: PASS")
print("41 VOICES: PASS")
print("EMPTY BEARER TEMPLATE: PASS")
print("POST ENDPOINT: PASS")
print("CONTENT TYPE: PASS")
PY_AUDIT
```

---

## 10. Readori App 导入验收

将生成的 JSON 导入 Readori 自定义 TTS 后：

1. 在 App 的 Custom TTS API Key 字段单独填写服务器 Bearer Token；
2. JSON 文件本身不保存 Token；
3. 先测试普通话、粤语、英语、日语四种代表 Voice；
4. 检查试听；
5. 检查连续句子朗读；
6. 检查语速滑块是否实际改变声音速度。

推荐代表 Voice：

```text
zh-CN-XiaoxiaoNeural
zh-HK-HiuGaaiNeural
en-US-AvaMultilingualNeural
ja-JP-NanamiNeural
```

---

## 11. 升级后的最终验收清单

```text
systemd active                  ✅
GET /health                     ✅
POST /v1/tts                    ✅
GET /v1/voices                  ✅
GET /api/synthesis              ✅
POST /api/synthesis             ✅
Cloudflare Tunnel / HTTPS       ✅
Bearer Authentication           ✅
Explicit voiceName              ✅
Rate                            ✅
MP3 output                      ✅
generate-readori-pack.py        ✅
Global 41-Voice JSON            ✅
JSON contains no real Token     ✅
Readori import/playback          ⬜ 实机验收
```

---

## 12. 常用维护命令

```bash
sudo systemctl restart readori-edge-tts
sudo systemctl status readori-edge-tts --no-pager -l
sudo journalctl -u readori-edge-tts -n 100 --no-pager
sudo journalctl -u readori-edge-tts -f
```

查看当前本地 Token 时只在服务器自己的安全终端执行：

```bash
sudo cat /root/readori-edge-tts-token
```

不要把真实 Token 放入 GitHub、公开 README、语言包 JSON、截图或聊天记录。

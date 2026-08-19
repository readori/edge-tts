# Readori Edge TTS — Ubuntu 一键部署与 Cloudflare Tunnel

## 1. 一键安装

```bash
curl -fsSL https://raw.githubusercontent.com/readori/edge-tts/main/install.sh | sudo bash
```

安装器会：

1. 下载当前 `readori/edge-tts` 仓库；
2. 安装 Python / venv 等依赖；
3. 创建低权限 `readori-tts` system user；
4. 安装到 `/opt/readori-edge-tts`；
5. 自动生成 Bearer Token；
6. Token 保存到 `/root/readori-edge-tts-token`；
7. 配置 systemd；
8. 强制监听 `127.0.0.1:8788`；
9. 启动并检查 `/health`。

不要直接开放 8788。

## 2. 检查服务

```bash
sudo systemctl status readori-edge-tts --no-pager -l
sudo ss -lntp | grep 8788
curl -i http://127.0.0.1:8788/health
```

正确监听：

```text
127.0.0.1:8788
```

## 3. 本机实际合成

```bash
TOKEN="$(sudo cat /root/readori-edge-tts-token)"

curl -fS \
  -D /tmp/readori-edge-tts.headers \
  -o /tmp/readori-edge-test.mp3 \
  -X POST http://127.0.0.1:8788/v1/tts \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  -H "Accept: audio/mpeg" \
  --data '{"text":"你好，这是 Readori Edge TTS 测试。","locale":"zh-CN","speed":1.0}'

unset TOKEN

cat /tmp/readori-edge-tts.headers
file /tmp/readori-edge-test.mp3
```

## 4. Cloudflare Tunnel

推荐架构：

```text
https://tts.example.com
        ↓
Cloudflare Tunnel
        ↓
http://127.0.0.1:8788
```

在 Cloudflare Dashboard 创建 Tunnel，服务器执行 Dashboard 提供的：

```bash
sudo cloudflared service install <TUNNEL_TOKEN>
```

Tunnel Public Hostname：

```text
Hostname: tts.example.com
Service:  HTTP
URL:      http://127.0.0.1:8788
```

Tunnel Token 不要提交到 GitHub。

## 5. 公网测试

```bash
curl -i https://tts.example.com/health
```

然后：

```bash
TOKEN="$(sudo cat /root/readori-edge-tts-token)"

curl -fS \
  -o /tmp/public-test.mp3 \
  -X POST https://tts.example.com/v1/tts \
  -H "Authorization: Bearer $TOKEN" \
  -H "Content-Type: application/json" \
  --data '{"text":"公网 Edge TTS 测试","locale":"zh-CN","speed":1.0}'

unset TOKEN
file /tmp/public-test.mp3
```

## 6. 生成 Readori JSON 语言包

推荐 POST：

```bash
sudo /opt/readori-edge-tts/.venv/bin/python \
  /opt/readori-edge-tts/scripts/generate-readori-pack.py \
  --base-url https://tts.example.com \
  --mode post \
  --scope global \
  --output /tmp/readori-edge-tts.json
```

中文/粤语/台湾专用：

```bash
sudo /opt/readori-edge-tts/.venv/bin/python \
  /opt/readori-edge-tts/scripts/generate-readori-pack.py \
  --base-url https://tts.example.com \
  --mode post \
  --scope zh \
  --output /tmp/readori-edge-tts-zh.json
```

导入 Readori 后，在 API Key 字段填写服务器 Token。

## 7. 更新

重复执行一键安装命令即可。已有配置和 Token 保留。

## 8. 日志

```bash
sudo journalctl -u readori-edge-tts -n 100 --no-pager
```

实时：

```bash
sudo journalctl -u readori-edge-tts -f
```

服务不会主动记录书籍正文、Authorization Header 或上游响应正文。

## 9. Token 轮换

```bash
sudo bash -c '
set -e
TOKEN="$(openssl rand -hex 32)"
sed -i "s|^ORACLE_EDGE_TTS_TOKEN=.*|ORACLE_EDGE_TTS_TOKEN=${TOKEN}|" /etc/readori-edge-tts.env
printf "%s\n" "$TOKEN" > /root/readori-edge-tts-token
chmod 600 /root/readori-edge-tts-token
systemctl restart readori-edge-tts
unset TOKEN
'
```

之后同步更新所有调用方保存的 Secret。

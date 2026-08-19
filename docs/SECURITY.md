# Security

## Network boundary

Production default:

```text
EDGE_TTS_BIND=127.0.0.1
EDGE_TTS_PORT=8788
```

Do not change this to `0.0.0.0` merely to expose the service. Use an HTTPS reverse proxy or Cloudflare Tunnel.

## Authentication

All synthesis and voice-list endpoints require:

```http
Authorization: Bearer <TOKEN>
```

`/health` is intentionally public and contains no secret.

## Secrets

Never commit:

- `/etc/readori-edge-tts.env`
- `/root/readori-edge-tts-token`
- Cloudflare Tunnel token

Generated Readori packs contain an empty `Authorization: Bearer ` template only.

## Logging

Application access logging is disabled. The service does not intentionally log:

- book/source text
- Authorization headers
- upstream response bodies

Errors log only a stable exception class.

## GET compatibility route

`GET /api/synthesis` exists for compatibility with existing Readori/Legado packs. Query strings may be visible to intermediaries or infrastructure logs.

Prefer `POST /api/synthesis` for new deployments.

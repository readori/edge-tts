# API

## GET /health

Public health endpoint. It performs no synthesis.

## POST /v1/tts

Bearer auth required.

JSON body:

```json
{
  "text": "Text to synthesize",
  "locale": "en-US",
  "voiceName": "en-US-AvaMultilingualNeural",
  "speed": 1.0,
  "format": "audio-24khz-48kbitrate-mono-mp3"
}
```

- `text`: required
- `locale`: optional
- `voiceName`: optional; explicit voice wins over locale default
- `speed`: ratio `0.5...2.0`, `1.0` normal
- `format`: currently MP3 only

## GET /api/synthesis

Bearer auth required. Readori/Legado compatibility.

Query:

```text
voiceName
format
rate
text
```

`rate` uses the legacy `0...1` convention with `0.5` normal.

Known-working Readori templates may XML-escape `text`; the gateway decodes entities once before giving plain text to `edge-tts`.

## POST /api/synthesis

Bearer auth required.

Supports JSON or `application/x-www-form-urlencoded`.

The POST variant is preferred because source text is kept out of the URL query.

## GET /v1/voices

Bearer auth required.

Optional:

```text
?locale=en-US
```

Returns the current voice list obtained from `edge_tts.list_voices()`.

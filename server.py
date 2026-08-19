#!/usr/bin/env python3
"""Readori self-hosted Edge TTS gateway.

Stable APIs:
  GET  /health
  POST /v1/tts

Language-pack compatibility APIs:
  GET|POST /api/synthesis
  GET      /v1/voices

The service never logs book text, Authorization headers, or upstream response bodies.
"""

from __future__ import annotations

import asyncio
import hmac
import html
import json
import os
import re
import time
from typing import Any

import edge_tts
from aiohttp import web

SERVICE_NAME = "readori-oracle-edge-tts"
SERVICE_VERSION = "2.1.0"
DEFAULT_OUTPUT_FORMAT = "audio-24khz-48kbitrate-mono-mp3"
SUPPORTED_OUTPUT_FORMATS = {
    DEFAULT_OUTPUT_FORMAT,
    "audio/mpeg",
    "mp3",
}

VOICE_ID_RE = re.compile(r"^[A-Za-z0-9][A-Za-z0-9-]{2,95}$")
LOCALE_RE = re.compile(r"^[A-Za-z]{2,3}(?:-[A-Za-z0-9]{2,8}){0,2}$")

# Conservative, commonly available defaults. Users can override any locale in
# /etc/readori-edge-tts.env without changing code.
DEFAULT_VOICE_BY_LOCALE = {
    "zh-CN": "zh-CN-XiaoxiaoNeural",
    "zh-TW": "zh-TW-HsiaoChenNeural",
    "zh-HK": "zh-HK-HiuGaaiNeural",
    "en-US": "en-US-AvaMultilingualNeural",
    "en-GB": "en-GB-SoniaNeural",
    "ja-JP": "ja-JP-NanamiNeural",
    "ko-KR": "ko-KR-SunHiNeural",
    "fr-FR": "fr-FR-DeniseNeural",
    "es-ES": "es-ES-ElviraNeural",
    "es-MX": "es-MX-DaliaNeural",
    "de-DE": "de-DE-KatjaNeural",
    "it-IT": "it-IT-ElsaNeural",
    "pt-BR": "pt-BR-FranciscaNeural",
    "ru-RU": "ru-RU-SvetlanaNeural",
    "hi-IN": "hi-IN-SwaraNeural",
    "ar-SA": "ar-SA-ZariyahNeural",
}


def env_int(name: str, default: int, minimum: int, maximum: int) -> int:
    try:
        value = int(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


def env_float(name: str, default: float, minimum: float, maximum: float) -> float:
    try:
        value = float(os.getenv(name, str(default)))
    except ValueError:
        value = default
    return max(minimum, min(maximum, value))


BIND = os.getenv("EDGE_TTS_BIND", "127.0.0.1").strip() or "127.0.0.1"
PORT = env_int("EDGE_TTS_PORT", 8788, 1, 65535)
MAX_CONCURRENCY = env_int("EDGE_TTS_MAX_CONCURRENCY", 2, 1, 8)
MAX_TEXT_CHARS = env_int("EDGE_TTS_MAX_TEXT_CHARS", 5000, 100, 20000)
MAX_AUDIO_BYTES = env_int("EDGE_TTS_MAX_AUDIO_BYTES", 16 * 1024 * 1024, 1024 * 1024, 32 * 1024 * 1024)
SYNTH_TIMEOUT = env_float("EDGE_TTS_SYNTH_TIMEOUT_SECONDS", 12.0, 3.0, 30.0)
VOICE_CACHE_SECONDS = env_int("EDGE_TTS_VOICE_CACHE_SECONDS", 21600, 300, 86400)
API_TOKEN = os.getenv("ORACLE_EDGE_TTS_TOKEN", "").strip()

SEM = asyncio.Semaphore(MAX_CONCURRENCY)
_voice_cache: tuple[float, list[dict[str, Any]]] | None = None


def json_response(payload: dict[str, Any], status: int = 200) -> web.Response:
    return web.json_response(
        payload,
        status=status,
        headers={
            "Cache-Control": "no-store",
            "X-Content-Type-Options": "nosniff",
        },
    )


def bearer_token(request: web.Request) -> str:
    header = request.headers.get("Authorization", "")
    if not header.startswith("Bearer "):
        return ""
    return header.removeprefix("Bearer ").strip()


def authorized(request: web.Request) -> bool:
    if not API_TOKEN:
        return False
    supplied = bearer_token(request)
    return bool(supplied) and hmac.compare_digest(supplied, API_TOKEN)


def require_auth(request: web.Request) -> web.Response | None:
    if authorized(request):
        return None
    return json_response({"ok": False, "error": "unauthorized"}, 401)


def normalize_locale(value: Any) -> str:
    text = str(value or "").strip().replace("_", "-")
    if not text:
        return "zh-CN"
    if not LOCALE_RE.fullmatch(text):
        return "zh-CN"
    parts = text.split("-")
    language = parts[0].lower()
    if len(parts) >= 2:
        region = parts[1].upper()
        return f"{language}-{region}"
    # useful generic-language defaults
    return {
        "zh": "zh-CN",
        "en": "en-US",
        "ja": "ja-JP",
        "ko": "ko-KR",
        "fr": "fr-FR",
        "es": "es-ES",
        "de": "de-DE",
        "it": "it-IT",
        "pt": "pt-BR",
        "ru": "ru-RU",
        "hi": "hi-IN",
        "ar": "ar-SA",
    }.get(language, "en-US")


def locale_from_voice(voice: str) -> str | None:
    parts = voice.split("-")
    if len(parts) >= 3 and len(parts[0]) in (2, 3) and len(parts[1]) >= 2:
        return normalize_locale(f"{parts[0]}-{parts[1]}")
    return None


def env_voice_key(locale: str) -> str:
    return "EDGE_VOICE_" + locale.replace("-", "_").upper()


def voice_for_locale(locale: str) -> str:
    normalized = normalize_locale(locale)
    configured = os.getenv(env_voice_key(normalized), "").strip()
    if configured and VOICE_ID_RE.fullmatch(configured):
        return configured
    return DEFAULT_VOICE_BY_LOCALE.get(normalized, DEFAULT_VOICE_BY_LOCALE["en-US"])


def normalize_voice(value: Any, locale: str) -> str:
    voice = str(value or "").strip()
    if voice and VOICE_ID_RE.fullmatch(voice):
        return voice
    return voice_for_locale(locale)


def clamp_number(value: Any, minimum: float, maximum: float, fallback: float) -> float:
    try:
        number = float(value)
    except (TypeError, ValueError):
        return fallback
    if number != number:  # NaN
        return fallback
    return max(minimum, min(maximum, number))


def worker_speed_to_edge_rate(speed: Any) -> str:
    """Worker POST speed semantics: ratio 0.5...2.0, 1.0 = normal."""
    ratio = clamp_number(speed, 0.5, 2.0, 1.0)
    percent = int(round((ratio - 1.0) * 100.0))
    percent = max(-50, min(100, percent))
    return f"{percent:+d}%"


def legado_rate_to_edge_rate(rate: Any) -> str:
    """Legado/Readori template semantics: rate 0...1, 0.5 = normal.

    This mirrors Readori's historical EdgeTTSClient mapping where the standard
    speakSpeed 0...10 becomes rate=speakSpeed/10.
    """
    ratio = clamp_number(rate, 0.0, 1.0, 0.5)
    percent = int(round((ratio - 0.5) * 200.0))
    percent = max(-90, min(100, percent))
    return f"{percent:+d}%"


def validate_text(value: Any) -> str:
    text = str(value or "").strip()
    if not text:
        raise web.HTTPBadRequest(text="text is required")
    if len(text) > MAX_TEXT_CHARS:
        raise web.HTTPRequestEntityTooLarge(max_size=MAX_TEXT_CHARS, actual_size=len(text))
    return text


def validate_format(value: Any) -> str:
    output_format = str(value or DEFAULT_OUTPUT_FORMAT).strip().lower()
    if output_format not in SUPPORTED_OUTPUT_FORMATS:
        raise web.HTTPBadRequest(text="unsupported output format")
    return DEFAULT_OUTPUT_FORMAT


async def synthesize_mp3(text: str, voice: str, edge_rate: str) -> bytes:
    # edge-tts itself creates the Edge-compatible voice/prosody SSML.
    async with SEM:
        async def collect() -> bytes:
            audio = bytearray()
            communicate = edge_tts.Communicate(
                text=text,
                voice=voice,
                rate=edge_rate,
                volume="+0%",
                pitch="+0Hz",
            )
            async for chunk in communicate.stream():
                if chunk.get("type") != "audio":
                    continue
                data = chunk.get("data") or b""
                if len(audio) + len(data) > MAX_AUDIO_BYTES:
                    raise RuntimeError("audio_too_large")
                audio.extend(data)
            if not audio:
                raise RuntimeError("empty_audio")
            return bytes(audio)

        return await asyncio.wait_for(collect(), timeout=SYNTH_TIMEOUT)


def audio_response(data: bytes, *, transport: str, voice: str) -> web.Response:
    return web.Response(
        body=data,
        status=200,
        content_type="audio/mpeg",
        headers={
            "Cache-Control": "private, no-store, max-age=0",
            "X-Content-Type-Options": "nosniff",
            "X-Readori-TTS-Provider": "oracle-edge",
            "X-Readori-AI-Generated": "true",
            "X-Readori-TTS-Gateway-Version": SERVICE_VERSION,
            "X-Readori-TTS-Transport": transport,
            "X-Readori-TTS-Voice": voice,
        },
    )


async def health(_: web.Request) -> web.Response:
    return json_response({
        "ok": True,
        "service": SERVICE_NAME,
        "provider": "edge-tts",
        "version": SERVICE_VERSION,
        "experimental": True,
        "maxConcurrency": MAX_CONCURRENCY,
        "languagePackCompat": True,
    })


async def tts_v1(request: web.Request) -> web.Response:
    denied = require_auth(request)
    if denied:
        return denied
    try:
        body = await request.json()
    except Exception:
        return json_response({"ok": False, "error": "invalid_json"}, 400)

    try:
        text = validate_text(body.get("text"))
        locale = normalize_locale(body.get("locale") or body.get("language"))
        voice = normalize_voice(body.get("voiceName") or body.get("voice"), locale)
        edge_rate = worker_speed_to_edge_rate(body.get("speed", 1.0))
        validate_format(body.get("format"))
        audio = await synthesize_mp3(text, voice, edge_rate)
        return audio_response(audio, transport="post-json", voice=voice)
    except web.HTTPException as exc:
        return json_response({"ok": False, "error": exc.text or "invalid_request"}, exc.status)
    except asyncio.TimeoutError:
        return json_response({"ok": False, "error": "upstream_timeout"}, 504)
    except Exception as exc:
        # Do not include source text/upstream body in logs or responses.
        print(f"edge-tts synthesis failed: {exc.__class__.__name__}", flush=True)
        return json_response({"ok": False, "error": "synthesis_failed"}, 502)


async def synthesis_compat(request: web.Request) -> web.Response:
    denied = require_auth(request)
    if denied:
        return denied

    try:
        if request.method == "GET":
            values = request.query
            transport = "legacy-get"
        elif request.content_type == "application/json":
            values = await request.json()
            transport = "post-json-compat"
        else:
            values = await request.post()
            transport = "post-form-compat"

        # The widely used Readori/Legado GET packs XML-escape source text
        # (e.g. & -> &amp;) before placing it in the query string. edge-tts
        # expects plain text and performs its own escaping, so decode HTML/XML
        # entities exactly once on the compatibility route.
        raw_text = values.get("text")
        text = validate_text(html.unescape(str(raw_text or "")))
        explicit_voice = values.get("voiceName") or values.get("voice")
        guessed_locale = locale_from_voice(str(explicit_voice or "")) or normalize_locale(values.get("locale"))
        voice = normalize_voice(explicit_voice, guessed_locale)
        edge_rate = legado_rate_to_edge_rate(values.get("rate", 0.5))
        validate_format(values.get("format"))
        audio = await synthesize_mp3(text, voice, edge_rate)
        return audio_response(audio, transport=transport, voice=voice)
    except web.HTTPException as exc:
        return json_response({"ok": False, "error": exc.text or "invalid_request"}, exc.status)
    except asyncio.TimeoutError:
        return json_response({"ok": False, "error": "upstream_timeout"}, 504)
    except Exception as exc:
        print(f"edge-tts compatibility synthesis failed: {exc.__class__.__name__}", flush=True)
        return json_response({"ok": False, "error": "synthesis_failed"}, 502)


async def voices(request: web.Request) -> web.Response:
    denied = require_auth(request)
    if denied:
        return denied

    global _voice_cache
    now = time.monotonic()
    if _voice_cache and now - _voice_cache[0] < VOICE_CACHE_SECONDS:
        items = _voice_cache[1]
    else:
        try:
            raw = await asyncio.wait_for(edge_tts.list_voices(), timeout=SYNTH_TIMEOUT)
        except asyncio.TimeoutError:
            return json_response({"ok": False, "error": "upstream_timeout"}, 504)
        except Exception as exc:
            print(f"edge-tts voice listing failed: {exc.__class__.__name__}", flush=True)
            return json_response({"ok": False, "error": "voice_list_failed"}, 502)

        items = []
        for item in raw:
            short_name = str(item.get("ShortName") or item.get("Name") or "").strip()
            if not short_name:
                continue
            items.append({
                "name": short_name,
                "locale": str(item.get("Locale") or locale_from_voice(short_name) or ""),
                "gender": str(item.get("Gender") or ""),
                "friendlyName": str(item.get("FriendlyName") or ""),
                "contentCategories": item.get("VoiceTag", {}).get("ContentCategories", []),
                "voicePersonalities": item.get("VoiceTag", {}).get("VoicePersonalities", []),
            })
        items.sort(key=lambda x: (x["locale"], x["name"]))
        _voice_cache = (now, items)

    locale_filter = request.query.get("locale", "").strip().lower()
    if locale_filter:
        filtered = [x for x in items if x["locale"].lower().startswith(locale_filter)]
    else:
        filtered = items
    return json_response({"ok": True, "count": len(filtered), "voices": filtered})


def create_app() -> web.Application:
    app = web.Application(client_max_size=128 * 1024)
    app.router.add_get("/health", health)
    app.router.add_post("/v1/tts", tts_v1)
    app.router.add_get("/api/synthesis", synthesis_compat)
    app.router.add_post("/api/synthesis", synthesis_compat)
    app.router.add_get("/v1/voices", voices)
    return app


if __name__ == "__main__":
    if not API_TOKEN:
        raise SystemExit("ORACLE_EDGE_TTS_TOKEN is required")
    web.run_app(
        create_app(),
        host=BIND,
        port=PORT,
        access_log=None,
        print=None,
    )

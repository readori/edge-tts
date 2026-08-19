#!/usr/bin/env python3
"""Generate a Readori/Legado-compatible Edge TTS JSON language pack.

The generated JSON never embeds the real API token. Readori users enter their
server token in the Custom TTS API Key field; the JSON only contains
`Authorization: Bearer `.
"""

from __future__ import annotations

import argparse
import json
from pathlib import Path
from urllib.parse import urlsplit

ROOT = Path(__file__).resolve().parents[1]
MANIFEST = ROOT / "language-packs" / "voices-curated.json"
FORMAT = "audio-24khz-48kbitrate-mono-mp3"
HEADER_GET = json.dumps({"Authorization": "Bearer "}, separators=(",", ":"))
HEADER_POST = json.dumps({
    "Authorization": "Bearer ",
    "Content-Type": "application/x-www-form-urlencoded",
}, separators=(",", ":"))

GET_TEXT_TEMPLATE = (
    "{{String(speakText)"
    ".replace(/&/g, '&amp;')"
    ".replace(/\\\\\\\"/g, '&quot;')"
    ".replace(/'/g, '&apos;')"
    ".replace(/</g, '&lt;')"
    ".replace(/>/g, '&gt;')}}"
)


def normalize_base_url(value: str) -> str:
    value = value.strip().rstrip("/")
    parsed = urlsplit(value)
    if parsed.scheme != "https" or not parsed.hostname:
        raise SystemExit("--base-url must be an https:// URL")
    return value


def main() -> None:
    parser = argparse.ArgumentParser()
    parser.add_argument("--base-url", required=True, help="Example: https://tts.example.com")
    parser.add_argument("--mode", choices=("post", "get"), default="post")
    parser.add_argument("--scope", choices=("global", "zh"), default="global")
    parser.add_argument("--output", required=True)
    args = parser.parse_args()

    base = normalize_base_url(args.base_url)
    voices = json.loads(MANIFEST.read_text(encoding="utf-8"))
    if args.scope == "zh":
        voices = [v for v in voices if v["locale"].lower().startswith("zh-")]

    result = []
    for index, item in enumerate(voices):
        voice = item["voice"]
        name = item["name"]
        base_id = int(item["id"])
        if args.mode == "get":
            url = (
                f"{base}/api/synthesis?"
                f"voiceName={voice}&format={FORMAT}"
                f"&rate={{{{speakSpeed/10}}}}"
                f"&text={GET_TEXT_TEMPLATE}"
            )
            header = HEADER_GET
            item_id = base_id
        else:
            options = {
                "method": "POST",
                "body": (
                    f"voiceName={voice}&format={FORMAT}"
                    f"&rate={{{{speakSpeed/10}}}}"
                    f"&text={{{{encodeURIComponent(speakText)}}}}"
                ),
            }
            url = f"{base}/api/synthesis," + json.dumps(options, separators=(",", ":"))
            header = HEADER_POST
            item_id = base_id + 9000
            name = f"{name} · POST"

        result.append({
            "name": name,
            "url": url,
            "header": header,
            "contentType": "audio/mpeg",
            "id": item_id,
        })

    output = Path(args.output)
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(f"Wrote {len(result)} voices to {output}")


if __name__ == "__main__":
    main()

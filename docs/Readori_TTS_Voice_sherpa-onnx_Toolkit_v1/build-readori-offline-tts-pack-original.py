#!/usr/bin/env python3
"""
Build a Readori-compatible offline sherpa-onnx TTS ZIP from an extracted model
directory, .zip, .tar.gz, .tgz, .tar.bz2 or .tbz2 archive.

The output never contains API keys. It preserves the model's own LICENSE/README
files and adds readori-tts-model.json at the package root.

Examples:
  python3 build-readori-offline-tts-pack.py \
    --input vits-melo-tts-zh_en.tar.bz2 \
    --preset melo-zh-en \
    --output Readori-Melo-ZH-EN.zip

  python3 build-readori-offline-tts-pack.py \
    --input vits-icefall-zh-aishell3.tar.bz2 \
    --preset aishell3 \
    --output Readori-AISHELL3.zip

  python3 build-readori-offline-tts-pack.py \
    --input vits-cantonese-hf-xiaomaiiwn.tar.bz2 \
    --preset cantonese \
    --output Readori-Cantonese.zip
"""
from __future__ import annotations

import argparse
import hashlib
import json
import os
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

MANIFEST = "readori-tts-model.json"
KNOWN_RULE_ORDER = ["phone.fst", "date.fst", "number.fst", "rule.fst", "new_heteronym.fst"]
MELO_RULE_ORDER = ["date.fst", "phone.fst", "number.fst"]

PRESETS = {
    "melo-zh-en": {
        "display_name": "普通话 / English · MeloTTS",
        "language": "zh-CN",
        "speaker_count": 1,
        "default_speaker": 0,
        "type": "vits",
        "profile": "vits-melo-tts-zh_en",
        # Match sherpa-onnx's official iOS SwiftUI MeloTTS example. The
        # upstream tar contains dict/, but that example leaves dataDir/dictDir
        # empty and uses lexicon + date/phone/number FSTs.
        "ignore_dict_dir": True,
        "rule_order": MELO_RULE_ORDER,
    },
    "aishell3": {
        "display_name": "普通话 · AISHELL3 多音色",
        "language": "zh-CN",
        "speaker_count": 174,
        "default_speaker": 0,
        "type": "vits",
    },
    "cantonese": {
        "display_name": "粤语 · Cantonese VITS",
        "language": "yue",
        "speaker_count": 1,
        "default_speaker": 0,
        "type": "vits",
    },
    "piper-zh": {
        "display_name": "普通话 · Piper",
        "language": "zh-CN",
        "speaker_count": 1,
        "default_speaker": 0,
        "type": "vits",
    },
    "kokoroint8": {
        "display_name": "多语言 · Kokoro Int8",
        "language": "zh-en",
        "speaker_count": 1,
        "default_speaker": 0,
        "type": "kokoro",
    },
}

def fail(message: str) -> None:
    raise SystemExit(f"error: {message}")

def safe_member(name: str) -> bool:
    p = PurePosixPath(name.replace("\\", "/"))
    return (
        not p.is_absolute()
        and len(p.parts) > 0
        and all(part not in ("", ".", "..") and ":" not in part for part in p.parts)
    )

def extract_input(source: Path, destination: Path) -> Path:
    if source.is_dir():
        copied = destination / "payload"
        shutil.copytree(source, copied)
        return choose_payload_root(copied)

    lower = source.name.lower()
    if lower.endswith(".zip"):
        with zipfile.ZipFile(source, "r") as zf:
            for info in zf.infolist():
                if not safe_member(info.filename):
                    fail(f"unsafe ZIP member: {info.filename!r}")
            zf.extractall(destination)
        return choose_payload_root(destination)

    if lower.endswith((".tar.gz", ".tgz", ".tar.bz2", ".tbz2", ".tar")):
        with tarfile.open(source, "r:*") as tf:
            for member in tf.getmembers():
                if not safe_member(member.name):
                    fail(f"unsafe tar member: {member.name!r}")
                if member.issym() or member.islnk():
                    fail(f"links are not allowed in model archives: {member.name!r}")
            tf.extractall(destination)
        return choose_payload_root(destination)

    fail("input must be a model directory or .zip/.tar(.gz/.bz2) archive")

def choose_payload_root(root: Path) -> Path:
    # Ignore archive metadata folders and collapse one common top-level directory.
    children = [p for p in root.iterdir() if p.name not in ("__MACOSX", ".DS_Store")]
    dirs = [p for p in children if p.is_dir()]
    files = [p for p in children if p.is_file()]
    if len(dirs) == 1 and not files:
        return dirs[0]
    return root

def rel_files(root: Path):
    return sorted(
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and p.name != MANIFEST
    )

def first_by_basename(paths, predicate):
    for rel in paths:
        if predicate(Path(rel).name.lower()):
            return rel
    return None

def detect_model(paths):
    preferred = [
        "model.onnx",
        "vits.onnx",
        "model.int8.onnx",
    ]
    for wanted in preferred:
        hit = first_by_basename(paths, lambda name, w=wanted: name == w)
        if hit:
            return hit
    # Avoid obvious vocoder/encoder auxiliary ONNX files if a single primary ONNX exists.
    candidates = [
        p for p in paths
        if p.lower().endswith(".onnx")
        and not any(x in Path(p).name.lower() for x in ("vocoder", "encoder", "decoder", "speaker"))
    ]
    return candidates[0] if candidates else None

def detect_tokens(paths):
    return first_by_basename(paths, lambda n: n in ("tokens.txt", "tokens.json"))

def detect_voices(paths):
    return first_by_basename(paths, lambda n: n in ("voices.bin", "voices.npy"))

def detect_lexicon(paths):
    return first_by_basename(paths, lambda n: "lexicon" in n and n.endswith((".txt", ".lex")))

def detect_dir(paths, dirname):
    low = dirname.lower()
    for rel in paths:
        parts = rel.split("/")
        for i, part in enumerate(parts[:-1]):
            if part.lower() == low:
                return "/".join(parts[: i + 1])
    return None

def detect_license(paths):
    return first_by_basename(paths, lambda n: n == "license" or n.startswith("license."))

def sha256_file(path: Path) -> str:
    h = hashlib.sha256()
    with path.open("rb") as f:
        for chunk in iter(lambda: f.read(1024 * 1024), b""):
            h.update(chunk)
    return h.hexdigest()

def build_manifest(root: Path, args):
    paths = rel_files(root)
    model = detect_model(paths)
    tokens = detect_tokens(paths)
    if not model:
        fail("no primary .onnx model was detected")
    if not tokens:
        fail("tokens.txt/tokens.json was not detected")

    preset = PRESETS.get(args.preset, {}) if args.preset else {}
    model_type = args.model_type or preset.get("type") or ("kokoro" if detect_voices(paths) else "vits")
    display_name = args.display_name or preset.get("display_name") or root.name
    language = args.language if args.language is not None else preset.get("language")
    speaker_count = args.speaker_count if args.speaker_count is not None else preset.get("speaker_count", 1)
    default_speaker = args.default_speaker if args.default_speaker is not None else preset.get("default_speaker", 0)

    rule_fsts = []
    rule_order = preset.get("rule_order", KNOWN_RULE_ORDER)
    for wanted in rule_order:
        hit = first_by_basename(paths, lambda n, w=wanted: n == w)
        if hit and hit not in rule_fsts:
            rule_fsts.append(hit)
    rule_fars = [p for p in paths if p.lower().endswith(".far")]
    model_path = root / model

    manifest = {
        "type": model_type,
        "displayName": display_name,
        "model": model,
        "tokens": tokens,
        "dataDir": detect_dir(paths, "espeak-ng-data"),
        "lexicon": detect_lexicon(paths),
        "voices": detect_voices(paths),
        "language": language,
        "speakerCount": int(speaker_count),
        "defaultSpeaker": int(default_speaker),
        "ruleFsts": rule_fsts or None,
        "ruleFars": rule_fars or None,
        "dictDir": None if preset.get("ignore_dict_dir") else detect_dir(paths, "dict"),
        "licenseFile": detect_license(paths),
        "sourceURL": args.source_url,
        "profile": preset.get("profile"),
        "modelBytes": model_path.stat().st_size,
        "modelSHA256": sha256_file(model_path),
    }
    if manifest["type"] not in ("vits", "kokoro"):
        fail("--model-type must be vits or kokoro")
    if not (1 <= manifest["speakerCount"] <= 512):
        fail("--speaker-count must be between 1 and 512")
    if not (0 <= manifest["defaultSpeaker"] < manifest["speakerCount"]):
        fail("--default-speaker must be within the speaker range")
    return manifest

def create_zip(root: Path, output: Path, manifest):
    output.parent.mkdir(parents=True, exist_ok=True)
    manifest_path = root / MANIFEST
    manifest_path.write_text(
        json.dumps(manifest, ensure_ascii=False, indent=2) + "\n",
        encoding="utf-8"
    )
    with zipfile.ZipFile(output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6) as zf:
        for p in sorted(root.rglob("*")):
            if not p.is_file():
                continue
            arc = p.relative_to(root).as_posix()
            if not safe_member(arc):
                fail(f"unsafe output path: {arc!r}")
            zf.write(p, arc)
    return manifest_path

def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", required=True, type=Path)
    parser.add_argument("--output", required=True, type=Path)
    parser.add_argument("--preset", choices=sorted(PRESETS))
    parser.add_argument("--display-name")
    parser.add_argument("--language")
    parser.add_argument("--speaker-count", type=int)
    parser.add_argument("--default-speaker", type=int)
    parser.add_argument("--model-type", choices=("vits", "kokoro"))
    parser.add_argument("--source-url", help="Public source/model page; not a secret.")
    args = parser.parse_args()

    if not args.input.exists():
        fail(f"input does not exist: {args.input}")

    with tempfile.TemporaryDirectory(prefix="readori-tts-pack-") as tmp:
        root = extract_input(args.input, Path(tmp))
        manifest = build_manifest(root, args)
        create_zip(root, args.output, manifest)

    print(f"Wrote: {args.output}")
    print(f"Model: {manifest['displayName']}")
    print(f"Type: {manifest['type']}")
    print(f"Language: {manifest['language'] or 'unspecified'}")
    print(f"Speakers: {manifest['speakerCount']}")
    print(f"Model file: {manifest['model']}")
    print(f"Profile: {manifest['profile'] or 'generic'}")
    print(f"Model bytes: {manifest['modelBytes']}")
    print(f"Model SHA256: {manifest['modelSHA256']}")
    print(f"Rules: {', '.join(manifest['ruleFsts'] or []) or 'none'}")
    print(f"License file: {manifest['licenseFile'] or 'not detected - review before redistribution'}")
    print("No API key is written to the package.")

if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Build a Readori-compatible sherpa-onnx offline TTS package.

v13 generic catalog builder adds/keeps:
- AISHELL3 174-speaker metadata support via speakers.txt + optional voice catalog
- Kokoro v1.1 Int8 = 103 speakers, Chinese default sid 3
- Official Kokoro bilingual lexicon pair (US English + Chinese) when present
- Optional readori-voices.json catalog with speaker-count validation
- Backward-compatible legacy lexicon field plus lexicons[] for Readori v12+
- Model SHA256/size integrity metadata
- Generic catalog-driven speaker count/default inference when no preset is used
- Embedded readori-voices.json discovery and catalog SHA256
"""
from __future__ import annotations

import argparse
import hashlib
import json
import shutil
import tarfile
import tempfile
import zipfile
from pathlib import Path, PurePosixPath

MANIFEST = "readori-tts-model.json"
CATALOG = "readori-voices.json"
KNOWN_RULE_ORDER = ["phone.fst", "date.fst", "number.fst", "rule.fst", "new_heteronym.fst"]
MELO_RULE_ORDER = ["date.fst", "phone.fst", "number.fst"]

KOKORO_V11 = {
    "display_name": "中文 / English · Kokoro Int8",
    "language": "zh-CN,en-US",
    "speaker_count": 103,
    "default_speaker": 3,
    "type": "kokoro",
    "profile": "kokoro-int8-multi-lang-v1_1",
    "official_bilingual_lexicons": True,
}

PRESETS = {
    "melo-zh-en": {
        "display_name": "普通话 / English · MeloTTS",
        "language": "zh-CN",
        "speaker_count": 1,
        "default_speaker": 0,
        "type": "vits",
        "profile": "vits-melo-tts-zh_en",
        "ignore_dict_dir": True,
        "rule_order": MELO_RULE_ORDER,
    },
    "aishell3": {
        "display_name": "普通话 · AISHELL3 多音色",
        "language": "zh-CN",
        "speaker_count": 174,
        "default_speaker": 0,
        "type": "vits",
        "profile": "vits-icefall-zh-aishell3",
    },
    "cantonese": {
        "display_name": "粤语 · Cantonese VITS",
        "language": "yue",
        "speaker_count": 1,
        "default_speaker": 0,
        "type": "vits",
        "profile": "vits-cantonese-hf-xiaomaiiwn",
    },
    # Keep both names so older build commands continue to work.
    "kokoroint8": KOKORO_V11,
    "kokoro-zh-en-int8-v1_1": KOKORO_V11,
    "piper-zh": {
        "display_name": "普通话 · Piper",
        "language": "zh-CN",
        "speaker_count": 1,
        "default_speaker": 0,
        "type": "vits",
        "profile": "piper-zh",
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


def choose_payload_root(root: Path) -> Path:
    children = [p for p in root.iterdir() if p.name not in ("__MACOSX", ".DS_Store")]
    dirs = [p for p in children if p.is_dir()]
    files = [p for p in children if p.is_file()]
    return dirs[0] if len(dirs) == 1 and not files else root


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


def rel_files(root: Path):
    return sorted(
        p.relative_to(root).as_posix()
        for p in root.rglob("*")
        if p.is_file() and p.name not in (MANIFEST, CATALOG)
    )


def first_by_basename(paths, predicate):
    for rel in paths:
        if predicate(Path(rel).name.lower()):
            return rel
    return None


def detect_model(paths):
    for wanted in ("model.onnx", "vits.onnx", "model.int8.onnx"):
        hit = first_by_basename(paths, lambda name, w=wanted: name == w)
        if hit:
            return hit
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


def detect_speaker_file(paths):
    return first_by_basename(paths, lambda n: n in ("speakers.txt", "speaker.txt", "speaker_ids.txt"))


def all_lexicons(paths):
    return sorted(
        p for p in paths
        if "lexicon" in Path(p).name.lower() and Path(p).name.lower().endswith((".txt", ".lex"))
    )


def choose_lexicons(paths, preset):
    found = all_lexicons(paths)
    if not found:
        return []
    if preset.get("official_bilingual_lexicons"):
        us = first_by_basename(found, lambda n: n == "lexicon-us-en.txt")
        zh = first_by_basename(found, lambda n: n == "lexicon-zh.txt")
        if us and zh:
            return [us, zh]
    def key(rel):
        name = Path(rel).name.lower()
        if "us-en" in name: return (0, name)
        if "gb-en" in name: return (1, name)
        if "zh" in name: return (2, name)
        return (3, name)
    return sorted(found, key=key)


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


def load_catalog(path: Path | None):
    if path is None:
        return None
    if not path.exists():
        fail(f"voice catalog not found: {path}")
    try:
        catalog = json.loads(path.read_text(encoding="utf-8"))
    except Exception as exc:
        fail(f"invalid voice catalog JSON: {exc}")
    speakers = catalog.get("speakers")
    if not isinstance(speakers, list) or not speakers:
        fail("voice catalog must contain a non-empty speakers[] array")
    sids = []
    for item in speakers:
        if not isinstance(item, dict) or not isinstance(item.get("sid"), int):
            fail("every voice catalog speaker must contain an integer sid")
        sids.append(item["sid"])
    if len(set(sids)) != len(sids) or min(sids) < 0 or max(sids) > 511:
        fail("voice catalog sids must be unique integers in 0...511")
    return catalog


def validate_catalog_runtime(catalog, speaker_count: int, default_speaker: int):
    if catalog is None:
        return
    speakers = catalog["speakers"]
    sids = {int(item["sid"]) for item in speakers}
    if max(sids) >= speaker_count:
        fail(f"voice catalog contains sid outside speakerCount={speaker_count}")
    declared_count = catalog.get("speakerCount")
    if declared_count is not None and int(declared_count) != speaker_count:
        fail("voice catalog speakerCount does not match package")
    declared_default = catalog.get("defaultSpeaker")
    if declared_default is not None and int(declared_default) != default_speaker:
        fail("voice catalog defaultSpeaker does not match package")
    if default_speaker not in sids and len(sids) == speaker_count:
        fail("voice catalog does not contain defaultSpeaker")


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
    parser.add_argument("--profile", help="Stable upstream/model profile identifier.")
    parser.add_argument("--voice-catalog", type=Path, help="Optional readori-voices.json; embedded catalog is auto-detected.")
    args = parser.parse_args()

    if not args.input.exists():
        fail(f"input does not exist: {args.input}")

    with tempfile.TemporaryDirectory(prefix="readori-tts-pack-v3-") as tmp:
        root = extract_input(args.input, Path(tmp))
        paths = rel_files(root)
        model = detect_model(paths)
        tokens = detect_tokens(paths)
        if not model or not tokens:
            fail("model/tokens missing")

        preset = PRESETS.get(args.preset, {}) if args.preset else {}
        model_type = args.model_type or preset.get("type") or ("kokoro" if detect_voices(paths) else "vits")
        if model_type not in ("vits", "kokoro"):
            fail("invalid model type")

        speaker_file = detect_speaker_file(paths)
        speaker_file_count = None
        if speaker_file:
            speaker_file_count = len([x for x in (root / speaker_file).read_text(encoding="utf-8").splitlines() if x.strip()])

        embedded_catalog_path = root / CATALOG
        catalog_path = args.voice_catalog if args.voice_catalog is not None else (embedded_catalog_path if embedded_catalog_path.exists() else None)
        catalog = load_catalog(catalog_path)
        catalog_count = None if catalog is None else int(catalog.get("speakerCount", max(item["sid"] for item in catalog["speakers"]) + 1))
        catalog_default = None if catalog is None else catalog.get("defaultSpeaker")

        raw_count = args.speaker_count
        if raw_count is None: raw_count = preset.get("speaker_count")
        if raw_count is None: raw_count = catalog_count
        if raw_count is None: raw_count = speaker_file_count
        if raw_count is None: raw_count = 1
        speaker_count = int(raw_count)

        raw_default = args.default_speaker
        if raw_default is None: raw_default = preset.get("default_speaker")
        if raw_default is None: raw_default = catalog_default
        if raw_default is None: raw_default = 0
        default_speaker = int(raw_default)

        if not (1 <= speaker_count <= 512):
            fail("--speaker-count must be between 1 and 512")
        if not (0 <= default_speaker < speaker_count):
            fail("--default-speaker must be within the speaker range")
        if speaker_file_count is not None and speaker_file_count != speaker_count:
            fail(f"speaker count mismatch: manifest={speaker_count}, {speaker_file}={speaker_file_count}")
        validate_catalog_runtime(catalog, speaker_count, default_speaker)

        if catalog is not None:
            (root / CATALOG).write_text(json.dumps(catalog, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")

        lexicons = choose_lexicons(paths, preset)
        rule_fsts = []
        for wanted in preset.get("rule_order", KNOWN_RULE_ORDER):
            hit = first_by_basename(paths, lambda n, w=wanted: n == w)
            if hit and hit not in rule_fsts:
                rule_fsts.append(hit)
        rule_fars = [p for p in paths if p.lower().endswith(".far")]
        model_path = root / model

        manifest = {
            "type": model_type,
            "displayName": args.display_name or preset.get("display_name") or root.name,
            "model": model,
            "tokens": tokens,
            "dataDir": detect_dir(paths, "espeak-ng-data"),
            "lexicon": lexicons[0] if lexicons else None,
            "lexicons": lexicons or None,
            "voices": detect_voices(paths),
            "language": args.language if args.language is not None else preset.get("language"),
            "speakerCount": speaker_count,
            "defaultSpeaker": default_speaker,
            "ruleFsts": rule_fsts or None,
            "ruleFars": rule_fars or None,
            "dictDir": None if preset.get("ignore_dict_dir") else detect_dir(paths, "dict"),
            "licenseFile": detect_license(paths),
            "sourceURL": args.source_url,
            "profile": args.profile or preset.get("profile"),
            "modelBytes": model_path.stat().st_size,
            "modelSHA256": sha256_file(model_path),
        }
        if speaker_file:
            manifest["speakerFile"] = speaker_file
        if catalog is not None:
            manifest["voiceCatalog"] = CATALOG
            manifest["voiceCatalogVersion"] = int(catalog.get("schemaVersion", 1))
            manifest["voiceCatalogSHA256"] = sha256_file(root / CATALOG)

        (root / MANIFEST).write_text(json.dumps(manifest, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        args.output.parent.mkdir(parents=True, exist_ok=True)
        with zipfile.ZipFile(args.output, "w", compression=zipfile.ZIP_DEFLATED, compresslevel=6, allowZip64=True) as zf:
            for p in sorted(root.rglob("*")):
                if not p.is_file():
                    continue
                arc = p.relative_to(root).as_posix()
                if not safe_member(arc):
                    fail(f"unsafe output path: {arc!r}")
                zf.write(p, arc)

    print(f"Wrote: {args.output}")
    print(f"Model: {manifest['displayName']}")
    print(f"Type: {manifest['type']}")
    print(f"Speakers: {manifest['speakerCount']}")
    print(f"Default speaker: {manifest['defaultSpeaker']}")
    print(f"Lexicons: {', '.join(manifest['lexicons'] or []) or 'none'}")
    print(f"Voice catalog: {manifest.get('voiceCatalog', 'none')}")
    print(f"Model SHA256: {manifest['modelSHA256']}")


if __name__ == "__main__":
    main()

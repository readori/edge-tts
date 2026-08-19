#!/usr/bin/env python3
"""Create a generic Readori readori-voices.json for any sherpa-onnx model.

The generated catalog intentionally contains only facts supplied by the caller.
Gender/accent/style are never inferred. Add those fields later from authoritative
model metadata or from Readori's separate acoustic audit pipeline.
"""
from __future__ import annotations
import argparse, json
from pathlib import Path


def parse_languages(raw: str | None):
    if not raw:
        return []
    return [x.strip() for x in raw.split(',') if x.strip()]


def main():
    p=argparse.ArgumentParser()
    p.add_argument('--speaker-count', type=int, required=True)
    p.add_argument('--default-speaker', type=int, default=0)
    p.add_argument('--catalog-id', required=True)
    p.add_argument('--profile')
    p.add_argument('--language', help='Comma-separated BCP-47 tags, e.g. zh-CN,en-US')
    p.add_argument('--speaker-file', type=Path, help='Optional newline-delimited upstream speaker names in sid order')
    p.add_argument('--output', type=Path, default=Path('readori-voices.json'))
    args=p.parse_args()
    if not 1 <= args.speaker_count <= 512:
        p.error('--speaker-count must be 1...512')
    if not 0 <= args.default_speaker < args.speaker_count:
        p.error('--default-speaker must be within speaker range')
    names=[]
    if args.speaker_file:
        names=[x.strip() for x in args.speaker_file.read_text(encoding='utf-8').splitlines() if x.strip()]
        if len(names) != args.speaker_count:
            p.error(f'speaker file contains {len(names)} names, expected {args.speaker_count}')
    langs=parse_languages(args.language)
    speakers=[]
    for sid in range(args.speaker_count):
        item={'sid':sid,'analysisTags':[],'acoustics':None}
        if names: item['sourceSpeakerId']=names[sid]
        if len(langs)==1: item['language']=langs[0]
        elif langs: item['languages']=langs
        speakers.append(item)
    catalog={
        'schemaVersion':1,
        'catalogId':args.catalog_id,
        'modelProfile':args.profile,
        'language':args.language,
        'speakerCount':args.speaker_count,
        'defaultSpeaker':args.default_speaker,
        'speakers':speakers,
    }
    catalog={k:v for k,v in catalog.items() if v is not None}
    args.output.parent.mkdir(parents=True,exist_ok=True)
    args.output.write_text(json.dumps(catalog,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
    print(f'Wrote {args.output} ({len(speakers)} speakers)')

if __name__=='__main__':
    main()

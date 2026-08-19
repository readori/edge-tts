#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, tempfile, zipfile
from pathlib import Path, PurePosixPath

MANIFEST='readori-tts-model.json'; CATALOG='readori-voices.json'

def safe_member(name):
    p=PurePosixPath(name.replace('\\','/'))
    return (not p.is_absolute() and len(p.parts)>0 and all(x not in ('','.','..') and ':' not in x for x in p.parts))

def sha256(p):
    h=hashlib.sha256()
    with p.open('rb') as f:
        for b in iter(lambda:f.read(1024*1024), b''): h.update(b)
    return h.hexdigest()

def root_of(td):
    kids=[p for p in td.iterdir() if p.name not in ('__MACOSX','.DS_Store')]
    return kids[0] if len(kids)==1 and kids[0].is_dir() else td

def main():
    ap=argparse.ArgumentParser(); ap.add_argument('--input',required=True,type=Path); a=ap.parse_args()
    issues=[]
    if not a.input.exists(): raise SystemExit('ERROR: input not found')
    with tempfile.TemporaryDirectory(prefix='readori-validate-') as s:
        td=Path(s)
        try:
            with zipfile.ZipFile(a.input) as z:
                bad=[i.filename for i in z.infolist() if not safe_member(i.filename)]
                if bad: raise SystemExit('ERROR: unsafe ZIP paths: '+repr(bad[:3]))
                z.extractall(td)
        except zipfile.BadZipFile: raise SystemExit('ERROR: invalid ZIP')
        r=root_of(td); mp=r/MANIFEST
        if not mp.exists(): raise SystemExit('ERROR: readori-tts-model.json missing')
        try: m=json.loads(mp.read_text(encoding='utf-8'))
        except Exception as e: raise SystemExit('ERROR: invalid manifest JSON: '+str(e))
        for key in ('model','tokens'):
            v=m.get(key)
            if not v or not (r/v).is_file(): issues.append(f'{key}_missing:{v}')
        typ=m.get('type')
        if typ not in ('vits','kokoro'): issues.append(f'unsupported_type:{typ}')
        if typ=='kokoro':
            for key in ('voices','dataDir'):
                v=m.get(key)
                if not v or not (r/v).exists(): issues.append(f'{key}_missing:{v}')
        sc=m.get('speakerCount',1); ds=m.get('defaultSpeaker',0)
        try:
            sc=int(sc); ds=int(ds)
            if not 1<=sc<=512: issues.append('speakerCount_out_of_range')
            if not 0<=ds<sc: issues.append('defaultSpeaker_out_of_range')
        except: issues.append('speaker_fields_invalid')
        model=m.get('model')
        if model and (r/model).is_file():
            actual=(r/model).stat().st_size; digest=sha256(r/model)
            if m.get('modelBytes') is not None and int(m['modelBytes'])!=actual: issues.append('modelBytes_mismatch')
            if m.get('modelSHA256') and str(m['modelSHA256']).lower()!=digest: issues.append('modelSHA256_mismatch')
        cp=r/(m.get('voiceCatalog') or CATALOG)
        if cp.exists():
            try:
                cat=json.loads(cp.read_text(encoding='utf-8')); speakers=cat.get('speakers') or []
                sids=[int(x['sid']) for x in speakers]
                if len(sids)!=len(set(sids)): issues.append('catalog_duplicate_sid')
                if sids and (min(sids)<0 or max(sids)>=sc): issues.append('catalog_sid_out_of_range')
                if cat.get('speakerCount') is not None and int(cat['speakerCount'])!=sc: issues.append('catalog_speakerCount_mismatch')
                if m.get('voiceCatalogSHA256') and sha256(cp)!=str(m['voiceCatalogSHA256']).lower(): issues.append('voiceCatalogSHA256_mismatch')
            except Exception as e: issues.append('catalog_invalid:'+str(e))
        print('Package:', a.input)
        print('Display:', m.get('displayName'))
        print('Type:', typ)
        print('Model:', model)
        print('ModelBytes:', (r/model).stat().st_size if model and (r/model).is_file() else 'missing')
        print('Speakers:', sc, 'default=', ds)
        print('VoiceCatalog:', cp.name if cp.exists() else 'none')
        if issues:
            print('RESULT: FAIL')
            for x in issues: print(' -',x)
            raise SystemExit(2)
        print('RESULT: PASS')
if __name__=='__main__': main()

#!/usr/bin/env python3
from __future__ import annotations
import argparse, json, shutil, tempfile, zipfile
from pathlib import Path

MANIFEST='readori-tts-model.json'
CATALOG='readori-voices.json'

def die(m): raise SystemExit('error: '+m)
def read_json(p): return json.loads(Path(p).read_text(encoding='utf-8'))

def extract(src: Path, dst: Path) -> Path:
    if src.is_dir():
        out=dst/'payload'; shutil.copytree(src,out); return out
    if src.suffix.lower()=='.zip':
        with zipfile.ZipFile(src) as z: z.extractall(dst)
        kids=[p for p in dst.iterdir() if p.name not in ('__MACOSX','.DS_Store')]
        if len(kids)==1 and kids[0].is_dir(): return kids[0]
        return dst
    die('input must be a model directory or Readori ZIP')

def profile_from_manifest(m):
    p=(m.get('profile') or '').lower()
    name=(m.get('displayName') or '').lower()
    if 'aishell' in p or 'aishell' in name: return 'aishell3'
    if m.get('type')=='kokoro' and (m.get('speakerCount')==103 or 'kokoro' in name): return 'kokoro-v1_1'
    if 'melo' in p or 'melo' in name: return 'melo-zh-en'
    if 'canton' in p or '粤语' in name.lower(): return 'cantonese'
    return 'generic'

def build_single(m, profile):
    label={'melo-zh-en':'Melo ZH-EN','cantonese':'Cantonese','generic':m.get('displayName','Offline Voice')}[profile]
    return {'schemaVersion':1,'catalogId':f'readori.{profile}.v1','modelProfile':profile,
            'speakerCount':1,'defaultSpeaker':0,'speakers':[{
                'sid':0,'sourceSpeakerId':None,'displayName':{'zh':label,'en':label},
                'language':m.get('language'),'gender':None,'genderSource':'unknown',
                'acoustics':None,'analysisTags':[]} ]}

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',required=True,type=Path)
    ap.add_argument('--output',required=True,type=Path)
    ap.add_argument('--known-metadata-dir',type=Path,default=Path(__file__).resolve().parent/'known_metadata')
    args=ap.parse_args()
    with tempfile.TemporaryDirectory(prefix='readori-catalog-') as td:
        root=extract(args.input,Path(td))
        mp=root/MANIFEST
        if not mp.exists(): die(f'{MANIFEST} not found')
        m=read_json(mp); profile=profile_from_manifest(m)
        if profile=='aishell3':
            cat=read_json(args.known_metadata_dir/'aishell3-readori-voices.json')
            sp=root/'speakers.txt'
            if not sp.exists(): die('AISHELL3 package has no speakers.txt; refusing to guess sid order')
            order=[x.strip() for x in sp.read_text(encoding='utf-8').splitlines() if x.strip()]
            expected=[x['sourceSpeakerId'] for x in cat['speakers']]
            if order!=expected: die('AISHELL3 speakers.txt does not match audited catalog order')
        elif profile=='kokoro-v1_1':
            cat=read_json(args.known_metadata_dir/'kokoro-v1_1-readori-voices.json')
            if m.get('speakerCount') not in (None,1,103): die('unexpected Kokoro speakerCount')
            m['speakerCount']=103
            if m.get('defaultSpeaker') in (None,0): m['defaultSpeaker']=3
        elif profile in ('melo-zh-en','cantonese','generic'):
            cat=build_single(m,profile)
        else:
            die('unsupported profile')
        (root/CATALOG).write_text(json.dumps(cat,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        m['voiceCatalog']=CATALOG
        m['voiceCatalogVersion']=1
        if (root/'speakers.txt').exists(): m['speakerFile']='speakers.txt'
        mp.write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        args.output.parent.mkdir(parents=True,exist_ok=True)
        with zipfile.ZipFile(args.output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
            for p in sorted(root.rglob('*')):
                if p.is_file(): z.write(p,p.relative_to(root).as_posix())
        print('Wrote:',args.output)
        print('Profile:',profile)
        print('Speakers:',cat['speakerCount'])

if __name__=='__main__': main()

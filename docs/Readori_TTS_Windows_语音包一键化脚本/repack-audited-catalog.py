#!/usr/bin/env python3
from __future__ import annotations
import argparse, hashlib, json, shutil, tempfile, zipfile
from pathlib import Path, PurePosixPath
MANIFEST='readori-tts-model.json'; CATALOG='readori-voices.json'
def safe_member(n):
 p=PurePosixPath(n.replace('\\','/')); return not p.is_absolute() and len(p.parts)>0 and all(x not in ('','.','..') and ':' not in x for x in p.parts)
def sha(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''): h.update(b)
 return h.hexdigest()
def root_of(td):
 kids=[p for p in td.iterdir() if p.name not in ('__MACOSX','.DS_Store')]
 return kids[0] if len(kids)==1 and kids[0].is_dir() else td
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--input',required=True,type=Path); ap.add_argument('--catalog',required=True,type=Path); ap.add_argument('--output',required=True,type=Path); a=ap.parse_args()
 cat=json.loads(a.catalog.read_text(encoding='utf-8')); speakers=cat.get('speakers') or []
 if not speakers: raise SystemExit('ERROR: audited catalog has no speakers[]')
 with tempfile.TemporaryDirectory(prefix='readori-repack-') as s:
  td=Path(s)
  with zipfile.ZipFile(a.input) as z:
   for i in z.infolist():
    if not safe_member(i.filename): raise SystemExit('ERROR: unsafe ZIP member '+i.filename)
   z.extractall(td)
  r=root_of(td); mp=r/MANIFEST
  if not mp.exists(): raise SystemExit('ERROR: manifest missing')
  m=json.loads(mp.read_text(encoding='utf-8')); sc=int(m.get('speakerCount',1)); ds=int(m.get('defaultSpeaker',0))
  sids=[int(x['sid']) for x in speakers]
  if len(sids)!=len(set(sids)) or min(sids)<0 or max(sids)>=sc: raise SystemExit('ERROR: catalog SID set invalid for package speakerCount')
  if cat.get('speakerCount') is not None and int(cat['speakerCount'])!=sc: raise SystemExit('ERROR: catalog speakerCount mismatch')
  dest=r/CATALOG; shutil.copy2(a.catalog,dest)
  m['voiceCatalog']=CATALOG; m['voiceCatalogVersion']=int(cat.get('schemaVersion',1)); m['voiceCatalogSHA256']=sha(dest)
  model=r/m['model']; m['modelBytes']=model.stat().st_size; m['modelSHA256']=sha(model)
  mp.write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  a.output.parent.mkdir(parents=True,exist_ok=True)
  with zipfile.ZipFile(a.output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6,allowZip64=True) as z:
   for p in sorted(r.rglob('*')):
    if p.is_file():
     arc=p.relative_to(r).as_posix()
     if not safe_member(arc): raise SystemExit('ERROR: unsafe output path '+arc)
     z.write(p,arc)
 print('Wrote:',a.output)
 print('Catalog SHA256:',m['voiceCatalogSHA256'])
if __name__=='__main__': main()

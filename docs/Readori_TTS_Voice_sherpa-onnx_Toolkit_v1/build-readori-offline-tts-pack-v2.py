#!/usr/bin/env python3
"""Readori offline TTS pack builder v2.

Keeps the v1 package format compatible while adding optional voice-catalog metadata.
Important corrections vs the supplied v1 script:
- kokoroint8 = 103 speakers, default Chinese speaker = sid 3
- records speakers.txt as speakerFile when present
- records readori-voices.json as voiceCatalog when present
- validates speakers.txt line count against speakerCount
"""
from __future__ import annotations
import argparse, hashlib, json, shutil, tarfile, tempfile, zipfile
from pathlib import Path, PurePosixPath
MANIFEST='readori-tts-model.json'; CATALOG='readori-voices.json'
KNOWN_RULE_ORDER=['phone.fst','date.fst','number.fst','rule.fst','new_heteronym.fst']; MELO_RULE_ORDER=['date.fst','phone.fst','number.fst']
PRESETS={
 'melo-zh-en':{'display_name':'普通话 / English · MeloTTS','language':'zh-CN','speaker_count':1,'default_speaker':0,'type':'vits','profile':'vits-melo-tts-zh_en','ignore_dict_dir':True,'rule_order':MELO_RULE_ORDER},
 'aishell3':{'display_name':'普通话 · AISHELL3 多音色','language':'zh-CN','speaker_count':174,'default_speaker':0,'type':'vits','profile':'vits-icefall-zh-aishell3'},
 'cantonese':{'display_name':'粤语 · Cantonese VITS','language':'yue','speaker_count':1,'default_speaker':0,'type':'vits','profile':'vits-cantonese-hf-xiaomaiiwn'},
 'piper-zh':{'display_name':'普通话 · Piper','language':'zh-CN','speaker_count':1,'default_speaker':0,'type':'vits','profile':'piper-zh'},
 'kokoroint8':{'display_name':'多语言 · Kokoro Int8','language':'zh-en','speaker_count':103,'default_speaker':3,'type':'kokoro','profile':'kokoro-multi-lang-v1_1'},
}
def fail(m): raise SystemExit('error: '+m)
def safe_member(name):
 p=PurePosixPath(name.replace('\\','/')); return not p.is_absolute() and len(p.parts)>0 and all(x not in ('','.','..') and ':' not in x for x in p.parts)
def choose_payload_root(root):
 kids=[p for p in root.iterdir() if p.name not in ('__MACOSX','.DS_Store')]; dirs=[p for p in kids if p.is_dir()]; files=[p for p in kids if p.is_file()]
 return dirs[0] if len(dirs)==1 and not files else root
def extract_input(source,dst):
 if source.is_dir(): out=dst/'payload'; shutil.copytree(source,out); return choose_payload_root(out)
 low=source.name.lower()
 if low.endswith('.zip'):
  with zipfile.ZipFile(source) as z:
   for i in z.infolist():
    if not safe_member(i.filename): fail(f'unsafe ZIP member: {i.filename!r}')
   z.extractall(dst)
  return choose_payload_root(dst)
 if low.endswith(('.tar.gz','.tgz','.tar.bz2','.tbz2','.tar')):
  with tarfile.open(source,'r:*') as t:
   for m in t.getmembers():
    if not safe_member(m.name): fail(f'unsafe tar member: {m.name!r}')
    if m.issym() or m.islnk(): fail('links are not allowed in model archives')
   t.extractall(dst)
  return choose_payload_root(dst)
 fail('unsupported input')
def rel_files(root): return sorted(p.relative_to(root).as_posix() for p in root.rglob('*') if p.is_file() and p.name!=MANIFEST)
def first(paths,pred):
 for r in paths:
  if pred(Path(r).name.lower()): return r
 return None
def detect_model(paths):
 for w in ('model.onnx','vits.onnx','model.int8.onnx'):
  h=first(paths,lambda n,w=w:n==w)
  if h:return h
 c=[p for p in paths if p.lower().endswith('.onnx') and not any(x in Path(p).name.lower() for x in ('vocoder','encoder','decoder','speaker'))]
 return c[0] if c else None
def detect_tokens(paths): return first(paths,lambda n:n in ('tokens.txt','tokens.json'))
def detect_voices(paths): return first(paths,lambda n:n in ('voices.bin','voices.npy'))
def detect_speakers(paths): return first(paths,lambda n:n in ('speakers.txt','speaker.txt','speaker_ids.txt'))
def detect_lexicon(paths): return first(paths,lambda n:'lexicon' in n and n.endswith(('.txt','.lex')))
def detect_dir(paths,d):
 for r in paths:
  ps=r.split('/')
  for i,x in enumerate(ps[:-1]):
   if x.lower()==d.lower(): return '/'.join(ps[:i+1])
 return None
def detect_license(paths): return first(paths,lambda n:n=='license' or n.startswith('license.'))
def sha256(p):
 h=hashlib.sha256()
 with p.open('rb') as f:
  for b in iter(lambda:f.read(1024*1024),b''):h.update(b)
 return h.hexdigest()
def main():
 ap=argparse.ArgumentParser(); ap.add_argument('--input',required=True,type=Path); ap.add_argument('--output',required=True,type=Path); ap.add_argument('--preset',choices=sorted(PRESETS)); ap.add_argument('--display-name'); ap.add_argument('--language'); ap.add_argument('--speaker-count',type=int); ap.add_argument('--default-speaker',type=int); ap.add_argument('--model-type',choices=('vits','kokoro')); ap.add_argument('--source-url'); ap.add_argument('--voice-catalog',type=Path,help='Optional prebuilt readori-voices.json'); a=ap.parse_args()
 if not a.input.exists(): fail('input does not exist')
 with tempfile.TemporaryDirectory(prefix='readori-tts-pack-v2-') as td:
  root=extract_input(a.input,Path(td)); paths=rel_files(root); model=detect_model(paths); tokens=detect_tokens(paths)
  if not model or not tokens: fail('model/tokens missing')
  p=PRESETS.get(a.preset,{}) if a.preset else {}; count=a.speaker_count if a.speaker_count is not None else p.get('speaker_count',1); default=a.default_speaker if a.default_speaker is not None else p.get('default_speaker',0)
  speaker_file=detect_speakers(paths)
  if speaker_file:
   actual=len([x for x in (root/speaker_file).read_text(encoding='utf-8').splitlines() if x.strip()])
   if actual!=count: fail(f'speaker count mismatch: manifest={count}, {speaker_file}={actual}')
  if a.voice_catalog:
   if not a.voice_catalog.exists(): fail('voice catalog not found')
   shutil.copy2(a.voice_catalog,root/CATALOG)
  rules=[]
  for w in p.get('rule_order',KNOWN_RULE_ORDER):
   h=first(paths,lambda n,w=w:n==w)
   if h and h not in rules: rules.append(h)
  fars=[x for x in paths if x.lower().endswith('.far')]
  m={'type':a.model_type or p.get('type') or ('kokoro' if detect_voices(paths) else 'vits'),'displayName':a.display_name or p.get('display_name') or root.name,'model':model,'tokens':tokens,'dataDir':detect_dir(paths,'espeak-ng-data'),'lexicon':detect_lexicon(paths),'voices':detect_voices(paths),'language':a.language if a.language is not None else p.get('language'),'speakerCount':int(count),'defaultSpeaker':int(default),'ruleFsts':rules or None,'ruleFars':fars or None,'dictDir':None if p.get('ignore_dict_dir') else detect_dir(paths,'dict'),'licenseFile':detect_license(paths),'sourceURL':a.source_url,'profile':p.get('profile'),'modelBytes':(root/model).stat().st_size,'modelSHA256':sha256(root/model)}
  if speaker_file:m['speakerFile']=speaker_file
  if (root/CATALOG).exists():m['voiceCatalog']=CATALOG;m['voiceCatalogVersion']=1
  if m['type'] not in ('vits','kokoro') or not (1<=m['speakerCount']<=512) or not (0<=m['defaultSpeaker']<m['speakerCount']): fail('invalid manifest')
  (root/MANIFEST).write_text(json.dumps(m,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
  a.output.parent.mkdir(parents=True,exist_ok=True)
  with zipfile.ZipFile(a.output,'w',compression=zipfile.ZIP_DEFLATED,compresslevel=6) as z:
   for f in sorted(root.rglob('*')):
    if f.is_file():z.write(f,f.relative_to(root).as_posix())
 print('Wrote:',a.output); print('Speakers:',m['speakerCount']); print('Default speaker:',m['defaultSpeaker']); print('Catalog:',m.get('voiceCatalog','none'))
if __name__=='__main__':main()

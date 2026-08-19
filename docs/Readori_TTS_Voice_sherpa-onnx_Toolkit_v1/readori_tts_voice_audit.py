#!/usr/bin/env python3
"""Generate uniform samples for every speaker in a Readori sherpa-onnx pack and add objective acoustic metrics.

Dependencies on the machine doing inference:
  python3 -m pip install sherpa-onnx numpy soundfile
Optional for EBU-style integrated loudness:
  python3 -m pip install pyloudnorm
"""
from __future__ import annotations
import argparse, json, math, tempfile, zipfile, shutil
from pathlib import Path
import numpy as np

MANIFEST='readori-tts-model.json'; CATALOG='readori-voices.json'

def extract(src: Path, dst: Path):
    if src.is_dir(): return src
    with zipfile.ZipFile(src) as z: z.extractall(dst)
    kids=[p for p in dst.iterdir() if p.name not in ('__MACOSX','.DS_Store')]
    return kids[0] if len(kids)==1 and kids[0].is_dir() else dst

def resolve(root,p): return str((root/p).resolve()) if p else ''
def rms_db(x):
    v=float(np.sqrt(np.mean(np.square(x),dtype=np.float64))) if len(x) else 0.0
    return 20*math.log10(max(v,1e-12))
def peak_db(x): return 20*math.log10(max(float(np.max(np.abs(x))) if len(x) else 0.0,1e-12))
def spectral_centroid(x,sr):
    if len(x)<32: return None
    w=np.hanning(len(x)); mag=np.abs(np.fft.rfft(x*w)); den=float(mag.sum())
    if den<=0: return None
    return float((np.fft.rfftfreq(len(x),1/sr)*mag).sum()/den)
def estimate_f0(x,sr):
    # Dependency-light median autocorrelation F0. Good enough for coarse low/medium/high grouping,
    # not a replacement for a research-grade pitch tracker.
    frame=max(256,int(sr*0.04)); hop=max(128,int(sr*0.02)); vals=[]
    lo=max(1,int(sr/400)); hi=max(lo+1,int(sr/60))
    for i in range(0,max(0,len(x)-frame),hop):
        y=np.asarray(x[i:i+frame],dtype=np.float64); y-=y.mean()
        if np.sqrt(np.mean(y*y))<0.005: continue
        ac=np.correlate(y,y,mode='full')[frame-1:]
        h=min(hi,len(ac)-1)
        if h<=lo: continue
        lag=lo+int(np.argmax(ac[lo:h+1]))
        if ac[0]>0 and ac[lag]/ac[0]>0.25: vals.append(sr/lag)
    return float(np.median(vals)) if vals else None

def labels(metrics):
    tags=[]; f0=metrics.get('medianF0Hz'); rms=metrics.get('rmsDbfs'); cent=metrics.get('spectralCentroidHz')
    if rms is not None: tags.append('偏轻' if rms<-26 else '洪亮' if rms>-17 else '标准响度')
    if f0 is not None: tags.append('低音' if f0<145 else '高音' if f0>210 else '中音')
    if cent is not None: tags.append('偏温暖' if cent<1800 else '偏清亮' if cent>2600 else '自然')
    return tags

def main():
    ap=argparse.ArgumentParser()
    ap.add_argument('--input',required=True,type=Path)
    ap.add_argument('--output-dir',required=True,type=Path)
    ap.add_argument('--text',default='夜色渐深，风穿过树林。阅读让我们在文字中发现更大的世界。')
    ap.add_argument('--speed',type=float,default=1.0)
    ap.add_argument('--threads',type=int,default=1)
    ap.add_argument('--keep-wavs',action='store_true')
    args=ap.parse_args()
    try:
        import sherpa_onnx, soundfile as sf
    except Exception as e:
        raise SystemExit('Install dependencies first: python3 -m pip install sherpa-onnx numpy soundfile\n'+repr(e))
    args.output_dir.mkdir(parents=True,exist_ok=True)
    with tempfile.TemporaryDirectory(prefix='readori-audit-') as td:
        root=extract(args.input,Path(td)); m=json.loads((root/MANIFEST).read_text(encoding='utf-8'))
        cp=root/CATALOG
        if not cp.exists(): raise SystemExit('readori-voices.json missing; run generate-readori-voice-catalog.py first')
        cat=json.loads(cp.read_text(encoding='utf-8'))
        if m['type']=='vits':
            v=sherpa_onnx.OfflineTtsVitsModelConfig(model=resolve(root,m.get('model')),lexicon=resolve(root,m.get('lexicon')),tokens=resolve(root,m.get('tokens')),data_dir=resolve(root,m.get('dataDir')))
            mc=sherpa_onnx.OfflineTtsModelConfig(vits=v,num_threads=args.threads,debug=False,provider='cpu')
        elif m['type']=='kokoro':
            # Readori v1 manifest has one lexicon field. For Kokoro multilingual packs, prefer a comma-joined
            # lexicons field when present; otherwise use lexicon for backward compatibility.
            lex=m.get('lexicons') or ([m.get('lexicon')] if m.get('lexicon') else [])
            lexstr=','.join(resolve(root,x) for x in lex if x)
            k=sherpa_onnx.OfflineTtsKokoroModelConfig(model=resolve(root,m.get('model')),voices=resolve(root,m.get('voices')),tokens=resolve(root,m.get('tokens')),data_dir=resolve(root,m.get('dataDir')),lexicon=lexstr)
            mc=sherpa_onnx.OfflineTtsModelConfig(kokoro=k,num_threads=args.threads,debug=False,provider='cpu')
        else: raise SystemExit('unsupported model type')
        cfg=sherpa_onnx.OfflineTtsConfig(model=mc,rule_fsts=','.join(resolve(root,x) for x in (m.get('ruleFsts') or [])),rule_fars=','.join(resolve(root,x) for x in (m.get('ruleFars') or [])),max_num_sentences=1)
        if not cfg.validate(): raise SystemExit('sherpa-onnx config validation failed')
        tts=sherpa_onnx.OfflineTts(cfg)
        wavdir=args.output_dir/'wavs';
        if args.keep_wavs: wavdir.mkdir(exist_ok=True)
        try:
            import pyloudnorm as pyln
        except Exception: pyln=None
        for idx,sp in enumerate(cat['speakers']):
            sid=int(sp['sid']); audio=tts.generate(text=args.text,sid=sid,speed=args.speed)
            x=np.asarray(audio.samples,dtype=np.float32); sr=int(audio.sample_rate)
            duration=len(x)/sr if sr else 0
            met={'sampleRate':sr,'durationSec':round(duration,4),'rmsDbfs':round(rms_db(x),3),'peakDbfs':round(peak_db(x),3),'medianF0Hz':None,'spectralCentroidHz':None,'integratedLufs':None}
            f0=estimate_f0(x,sr); cent=spectral_centroid(x,sr)
            if f0: met['medianF0Hz']=round(f0,2)
            if cent: met['spectralCentroidHz']=round(cent,2)
            if pyln and duration>=0.4:
                try: met['integratedLufs']=round(float(pyln.Meter(sr).integrated_loudness(x.astype(np.float64))),3)
                except Exception: pass
            sp['acoustics']=met; sp['analysisTags']=labels(met); sp['acousticAnalysisSource']='Readori objective audit; labels are derived, not official dataset metadata'
            if args.keep_wavs: sf.write(wavdir/f'{sid:03d}.wav',x,sr)
            print(f'[{idx+1}/{len(cat["speakers"])}] sid={sid} {sp.get("sourceSpeakerId") or ""} {sp["analysisTags"]}')
        (args.output_dir/'readori-voices.audited.json').write_text(json.dumps(cat,ensure_ascii=False,indent=2)+'\n',encoding='utf-8')
        print('Wrote:',args.output_dir/'readori-voices.audited.json')
if __name__=='__main__': main()

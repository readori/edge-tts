# Readori Offline TTS Voice Catalog Toolkit v1

## 目的
把 `Speaker ID` 升级为 Readori 可筛选的 Voice Catalog，同时保持 sherpa-onnx 推理文件不变。

- AISHELL3：使用模型包 `speakers.txt` 的 174 行顺序作为 `sid 0...173`，并与 AISHELL-3 官方 `spk-info.txt` 合并，得到性别、年龄段、口音。
- Kokoro v1.1/int8：使用 sherpa-onnx 官方 103 speaker 映射；中文默认 `sid=3`。
- Melo ZH-EN / Cantonese：单 speaker，不伪造多音色；声学标签通过实际合成后生成。

## 1. 给现有 Readori ZIP 加 Voice Catalog

```bash
python3 generate-readori-voice-catalog.py \
  --input Readori-AISHELL3.zip \
  --output Readori-AISHELL3-VoiceCatalog.zip
```

## 2. 从上游模型重新打包

AISHELL3：

```bash
python3 build-readori-offline-tts-pack-v2.py \
  --input vits-icefall-zh-aishell3.tar.bz2 \
  --preset aishell3 \
  --voice-catalog known_metadata/aishell3-readori-voices.json \
  --output Readori-AISHELL3.zip
```

Kokoro int8 v1.1：

```bash
python3 build-readori-offline-tts-pack-v2.py \
  --input kokoro-int8-multi-lang-v1_1.tar.bz2 \
  --preset kokoroint8 \
  --voice-catalog known_metadata/kokoro-v1_1-readori-voices.json \
  --output Readori-Kokoro-Int8.zip
```

## 3. 批量生成试听并做客观声学分析

```bash
python -m pip install sherpa-onnx numpy soundfile pyloudnorm
python readori_tts_voice_audit.py \
  --input Readori-AISHELL3-VoiceCatalog.zip \
  --output-dir AISHELL3-audit
```
### 如果 zip 文件在Win系统 C:\Downloads\Sherpa-onnx\ 下
```bash
python readori_tts_voice_audit.py --input ..\Readori-Kokoroint8-VoiceCatalog.zip --output-dir AISHELL3-audit
```
输出 `readori-voices.audited.json`。`gender/age/accent` 等官方元数据不会被声学分析覆盖；`LUFS/RMS/F0/频谱中心` 与派生的“低音/高音、偏温暖/偏清亮、标准响度”等放在独立字段，并明确标识为 Readori 分析结果。

## 4. UI 原则

- 多 speaker：显示筛选（男/女、口音、年龄；有声学结果后再显示响度/音高/音色）。
- 单 speaker：不显示 Speaker ID 选择器，只显示一个“声音特征”卡片。
- 不把声学算法估算的 gender 当成官方 gender。

# Readori v13 — 通用 Sherpa-ONNX Voice Catalog

本版本基于 v12 `TTSRuntimeStability` 完整源码升级。

核心变化：

- UI 不再识别 AISHELL3/Kokoro 的模型名或固定 SID 区间。
- 新增通用 `readori-voices.json` schema；未来 Sherpa-ONNX 模型无需修改 App 即可提供音色名称和元数据。
- 动态筛选：性别、语言、口音、年龄、声音类型，以及 catalog `attributes` 中的任意扩展维度。
- 每个音色支持独立试听；最终 inference 仍只传递原始整数 `sid`。
- 无 catalog 时按 `speakerCount` 安全生成通用音色列表；只有 `speakers.txt`/catalog 的无 manifest 模型也可自动推导 speaker 数量。
- importer 校验 catalog 路径、大小、SID 唯一性/范围、speakerCount/defaultSpeaker 一致性和可选 SHA256。
- AISHELL3 / Kokoro / Melo-ZH-EN / Cantonese 已生成 v13 catalog 模型包。
- 声学标签接口已接入 `acoustics` + `analysisTags`；未实际测量的数据不会伪造“低沉/清亮/洪亮”等标签。
- 包含 `readori_tts_voice_audit.py`，可在安装 sherpa-onnx 的 Mac/CI 上逐 SID 合成并写回 RMS、Peak、LUFS、F0、Spectral Centroid 与派生标签。

详细 schema 与扩展规则见：

`Readori/Docs/TTS_VOICE_CATALOG_ARCHITECTURE_V13_CN.md`

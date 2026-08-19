# Readori TTS Voice Catalog — Windows 一键自动化 v1

适用于 Windows 10/11 x64。此包已经包含你提供的 v13 DevKit，目标是让 Windows 用户不需要手动拼 Python 命令。

## 最简单用法（已有 Readori 模型 ZIP）

1. 解压整个 `Readori_TTS_Windows_OneClick_v1.zip`，不要只运行 ZIP 里面的 BAT。
2. 双击 `00_START_HERE.bat`。
3. 第一次选 `[1]`。脚本会检查 Python 3.12；没有时会优先尝试 winget 安装，并创建 `.venv`。
4. 选 `[2]`，把一个 `Readori-*.zip` 直接拖进 PowerShell 窗口，按 Enter。
5. 工具自动执行：模型包校验 → 每个 SID 统一文本合成 → RMS/Peak/LUFS/F0/Spectral Centroid → 生成 `readori-voices.audited.json` → 回写 ZIP → 更新 catalog SHA256/model SHA256 → 再校验。
6. 最终包位于 `Output\<原文件名>-Audited.zip`。

## 一次处理四个模型

把这些包复制到 `Input`：

- Readori-AISHELL3-*.zip
- Readori-Kokoroint8-*.zip
- Readori-Melo-ZH-EN-*.zip
- Readori-Cantonese-*.zip

双击 BAT → 选 `[3]`。工具会顺序处理，固定 `threads=1`，避免 Windows CPU 同时跑多个模型。

> 不勾选 keep WAV 时不会保留数百个试听 WAV，只保存最终 JSON 和新 ZIP，节省磁盘。

## 菜单说明

- `[1]` 环境安装/修复。
- `[2]` 对一个已经是 Readori 格式的模型包执行完整声学审计并重新打包。
- `[3]` 对 `Input` 中所有 ZIP 批处理。
- `[4]` 只校验 ZIP/manifest/model/token/catalog/hash，不执行推理。
- `[5]` 把 Sherpa-ONNX 上游模型 `.zip/.tar/.tar.bz2` 打成 Readori ZIP。已知模型可选择 preset。
- `[6]` 为未来多 speaker 模型生成基础 `readori-voices.json`。只写你提供的事实，不猜性别/口音。
- `[7]` 只做声学审计，输出 JSON；可以选择保留每个 SID 的 WAV。
- `[8]` 把已有 `readori-voices.audited.json` 安全回写原模型包。

## 已知 preset

- `aishell3`: 174 speakers，默认 0
- `kokoroint8`: 103 speakers，中文默认 3
- `melo-zh-en`: 1 speaker
- `cantonese`: 1 speaker
- `piper-zh`: 1 speaker

## 未来未知 Sherpa-ONNX 模型

如果模型不是 preset：

1. 菜单 `[6]` 先生成 catalog（例如 speakerCount 300）。
2. 菜单 `[5]` 打包时 preset 留空/auto，并把 catalog 路径填进去；或者直接使用 DevKit builder：

```powershell
.\.venv\Scripts\python.exe .\DevKit\build-readori-offline-tts-pack-v13.py `
  --input D:\Models\my-model.zip `
  --output .\Output\Readori-MyModel.zip `
  --model-type vits `
  --speaker-count 300 `
  --default-speaker 0 `
  --voice-catalog .\Output\my-model-readori-voices.json
```

如果模型有 `speakers.txt` 或 catalog，builder 可以据此推导 speaker 数量；但未知模型仍建议显式填写 `--model-type`、speakerCount 和语言，减少误识别。

## 声学标签含义

DevKit 当前自动测量：

- `rmsDbfs`: 平均声音能量
- `peakDbfs`: 峰值
- `integratedLufs`: EBU 风格综合响度（pyloudnorm 可用时）
- `medianF0Hz`: 粗略基频中位数
- `spectralCentroidHz`: 粗略亮度指标
- `durationSec`: 统一测试文本的生成时长

派生 `analysisTags` 当前规则来自 DevKit：响度（偏轻/标准/洪亮）、音高（低/中/高）、亮度（偏温暖/自然/偏清亮）。这些是 Readori 的客观分析标签，不是官方 speaker 身份 metadata。

## Windows 注意事项

- 建议 Windows 10/11 x64 + Python 3.12 x64。
- `.venv` 和模型路径尽量放在普通本地 NTFS 目录，例如 `D:\ReadoriTTS`；避免 OneDrive“仅云端”占位文件。
- 模型可能 100–200MB，完整分析需要额外临时磁盘空间；如果保留 WAV，174/103 speakers 会明显增加占用。
- 不建议把 `--threads` 改到 4/8。该工具的目标是生成可比较的声学结果，固定 1 thread 更稳定，也避免整机长时间高负载。
- 如果 Windows Defender 第一次扫描大量 ONNX/WAV，速度会比后续运行慢。

## 常见故障

### Python 3.12 找不到
如果 winget 自动安装失败，安装 Python 3.12 x64 并勾选 Python Launcher，然后重新双击 BAT。

### `No module named sherpa_onnx`
菜单选 `[1]` 重新修复环境。不要用系统 Python 手工装一半依赖。

### `sherpa-onnx config validation failed`
说明不是 Windows 环境问题，而是模型包 manifest/model/token/lexicon/voices 等组合不符合该 Sherpa 模型。先菜单 `[4]` 校验；再检查模型类型和 lexicon。

### `DLL load failed`
先删除 `.venv`，重新选 `[1]`。确保 Windows 是 x64、Python 是 3.12 x64，并避免系统 PATH 中其他 ONNX Runtime DLL 抢先加载。

## DevKit 原始脚本

`DevKit` 文件夹保持用户上传版本不变。Windows 包新增的 BAT/PowerShell/validator/repacker 是包装层，不改原 DevKit 的算法。

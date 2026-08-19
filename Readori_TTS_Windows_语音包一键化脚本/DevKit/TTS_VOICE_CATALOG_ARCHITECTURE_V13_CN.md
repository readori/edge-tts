# Readori TTS Voice Catalog Architecture v13

## 目标

v13 将 Sherpa-ONNX 音色 UI 从模型名硬编码改为模型包驱动。任何未来 VITS/Kokoro/兼容 Sherpa-ONNX 模型只要提供 `readori-tts-model.json`，即可运行；提供可选 `readori-voices.json` 后自动获得名称、性别、语言、口音、年龄、声音类型、动态筛选和逐音色试听。

## Manifest v13 可选字段

```json
{
  "speakerCount": 174,
  "defaultSpeaker": 0,
  "voiceCatalog": "readori-voices.json",
  "voiceCatalogVersion": 1,
  "voiceCatalogSHA256": "optional sha256",
  "speakerFile": "optional upstream speaker order file"
}
```

这些字段全部可选，旧模型包保持兼容。声明 `voiceCatalog` 时 importer 会验证安全相对路径、8 MiB 上限、JSON schema、SID 唯一性与范围、speakerCount/defaultSpeaker 一致性，并可验证 SHA256。

## Catalog v1

```json
{
  "schemaVersion": 1,
  "catalogId": "vendor.model.version",
  "modelProfile": "upstream-model-id",
  "speakerCount": 2,
  "defaultSpeaker": 0,
  "speakers": [
    {
      "sid": 0,
      "sourceSpeakerId": "speaker_a",
      "displayName": {"zh":"女声 001", "en":"Female 001"},
      "language": "zh-CN",
      "gender": "female",
      "accent": "north",
      "accentLabel": {"zh":"北方", "en":"Northern"},
      "ageGroup": {"zh":"青年", "en":"Young"},
      "analysisTags": ["温暖", "自然"],
      "attributes": {
        "style": ["storyteller"],
        "region": ["CN"]
      },
      "acoustics": {
        "integratedLufs": -20.1,
        "medianF0Hz": 182.3,
        "spectralCentroidHz": 2140.0,
        "rmsDbfs": -21.4,
        "peakDbfs": -2.0
      }
    }
  ]
}
```

`attributes` 是通用扩展点。未来模型可以添加任意字符串维度，App 会自动形成动态筛选；无需在 Reader UI 添加模型判断。

## 降级规则

1. 有合法 catalog：使用 catalog 的 SID、名称和元数据。
2. 无 catalog：根据 manifest `speakerCount` 自动生成 `0..<N` 通用 Voice 列表。
3. 单 speaker：仍使用同一数据模型；UI 不伪造多音色。
4. 旧 Kokoro v1.1：兼容迁移层仍可把历史错误的 `speakerCount=1/default=0` 规范化为 `103/default=3`，但正常新包不依赖该规则。
5. 所有实际 inference 仍只使用 `sid`，Voice Catalog 不参与 ONNX 运算。

## 当前四模型

- AISHELL3：174 speaker；catalog 提供官方 speaker ID、男/女、年龄组、南北口音。
- Kokoro v1.1 int8：103 speaker；catalog 提供官方 voice name、语言、男/女。
- Melo ZH-EN：1 speaker；catalog 可标注官方 README 可确认的 female 与中英双语属性。
- Cantonese：1 speaker；包内缺少可信 gender metadata 时保持 unknown，不猜测。

## UI

Voice Catalog Picker 根据 catalog 内容动态生成：搜索、性别、语言、口音、年龄、声音类型，以及 `attributes` 的额外筛选。每一项可独立试听，选择后仍保存原有 `customEngineVoice` SID，因此与 v12 配置/播放逻辑兼容。

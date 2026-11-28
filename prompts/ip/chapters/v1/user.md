# ip.chapters.v1 · user message template

> 变量由调用方填充。`{{...}}` 之外的字面文本原样发送。

```
节目：《{{episode_title}}》
类型：{{episode_kind}}        （talk = 访谈 / lecture = 讲座）
本批覆盖：第 {{batch_index}} 批（共 {{batch_total}} 批），
时间 {{batch_start_hms}} – {{batch_end_hms}}，时长约 {{batch_minutes}} 分钟
本批 seq 范围：{{batch_start_seq}} – {{batch_end_seq}}

转写稿切片（已脱敏，每行格式：[seq] 起止时间 说话人: 文本）：
{{transcript_blocks}}

请按系统提示词输出 JSON：chapters 覆盖 {{batch_start_seq}} – {{batch_end_seq}}
的全部 seq，相邻章首尾相接不重叠；普通访谈每章 5–12 分钟，讲座每章 8–12 分钟。
只输出 JSON，不要代码围栏。
```

## 变量说明

| 变量 | 类型 | 说明 |
| --- | --- | --- |
| `episode_title` | string | 节目名，仅作上下文，不要求出现在输出里 |
| `episode_kind` | `talk` \| `lecture` | 决定每章时长区间 |
| `batch_index` / `batch_total` | int | 20 分钟滑窗的序号，从 1 开始 |
| `batch_start_hms` / `batch_end_hms` | `HH:MM:SS` | 本批时间范围 |
| `batch_minutes` | number | 本批时长，用于估算章数 |
| `batch_start_seq` / `batch_end_seq` | int | 本批首末 seq，输出必须覆盖这段 |
| `transcript_blocks` | string | 逐行 `[seq] start-end speaker: text`，已过脱敏入口 |

## 渲染约定

- `transcript_blocks` 每行一个 segment，行内不留换行；说话人前缀保留。
- 已脱敏的位置显示为 `[手机号]` / `[邮箱]` / `[证件号]`，这些标记可以出现在摘要里，
  但不要试图还原。
- 单批超过模型上下文时不要截断：改由 `app/windows.py` 调小 `window_ms` 重切，
  提示词本身不承担分批逻辑。

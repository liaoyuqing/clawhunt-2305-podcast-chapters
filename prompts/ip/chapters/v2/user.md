# ip.chapters.v2 · user message template

> 与 v1 相同的一套变量，只多一个可选的 `existing_titles`（用于跨批去重提示）。

```
节目：《{{episode_title}}》
类型：{{episode_kind}}
本批：第 {{batch_index}} 批 / 共 {{batch_total}} 批，{{batch_start_hms}} – {{batch_end_hms}}，约 {{batch_minutes}} 分钟
本批 seq：{{batch_start_seq}} – {{batch_end_seq}}
已用标题（避免重复，可留空）：{{existing_titles}}

转写稿切片：
{{transcript_blocks}}

按要求输出 JSON，覆盖 {{batch_start_seq}} – {{batch_end_seq}} 全部 seq。
```

# 创始人播客章节生成：提示词、调用与合并管线

会员空间平台【S5-IP-013】的交付仓库。输入是一份脱敏转写稿（带 `seq` 与时间戳），输出是一份通过 JSON Schema 校验的 `chapters[]`，每章五个字段：`start_seq`、`end_seq`、`title`、`summary`、`keywords`。

这是一个**可判定的生成管线**，不是一段提示词加一段脚本：分批、重试、合并、覆盖断言、溯源检查、入队，每一步都有硬断言，任何一步不满足就报错而不是降级。

## 一个必须先说清楚的事实

仓库里有两条生成器实现，跑验收用的是第二条：

* `app/generator/prompted.py` 的 `PromptedChapterGenerator` 是**真模型路径**——它用交付的 `prompts/ip/chapters/v{n}` 渲染 system/user 消息，经 `app/generator/http_model.py` 的 `HttpModelTransport`（OpenAI 兼容的 chat completions 请求体）发出去，把回复解析成 payload。重试时它会在消息尾部追加一轮修复指令，把上一次的 Schema 错误逐条交给模型。
* `app/generator/stub.py` 的确定性桩按"时长下限 → 话题信号 → 时长上限"三条线索切章，同样的输入永远产出同样的章节。

**5 期验收之所以用桩**：验收要的是可复现的判据，不是一个会随供应商版本漂移的模型输出。桩让 Schema、覆盖、档位、溯源、重试五条链路可以被真跑真断言，每次跑出来的日志逐字节相同；换成真模型，同一份转写稿两次跑出的章数可能不同，`docs/checks/*.log` 就无法作为回归基线。真模型路径由 `tests/test_prompted.py` 与 `tests/test_http_model.py` 覆盖：断言消息对确实来自提示词文件、transport 收到的 role 序列正确、修复轮带上了错误、乱码回复两次后转人工。

因此，"5 期转写稿 100% 通过 Schema 校验"这条验收是在**真实管线 + 真实 Schema + 真实溯源检查**上跑出来的，生成器那一段是桩。`docs/checks/*.log` 里的每个数字都由 `python -m scripts.checks` 现场算出，不是手写的；`tests/test_checks.py` 会在日志与一次新运行不一致时失败。

## 目录

```
app/
  models.py        Segment / Transcript / Batch / Chapter / PipelineResult
  windows.py       20 分钟滑窗分批（按时间戳切，不按字符数）
  generator/
    base.py        ChapterGenerator 协议 —— 生成器的接入点
    prompted.py    真模型生成器：用交付的提示词渲染消息
    http_model.py  OpenAI 兼容的 HTTP transport（无第三方依赖）
    stub.py        确定性桩生成器（5 期验收用）
  render.py        从章内文本组装 title / summary / keywords（受控词表）
  validate.py      JSON Schema 校验 + 失败重试一次 + ChaptersStepFailed
  merge.py         批间缝合并与裁剪，覆盖断言
  band.py          章节时长档位修复（移边界 / 折叠）
  surface.py       把标题/摘要拉回原文（as_is / trimmed / replaced）
  grounding.py     数字与企业名的溯源检查（整 token 比较）
  redact.py        统一脱敏入口（手机号 / 邮箱 / 证件号）
  queue.py         复核队列，唯一出口，L1_DRAFT
  pipeline.py      把上面全部串起来，顺序写死
  cli.py           命令行入口
prompts/ip/chapters/v1/   system.md / user.md / few_shots.json / meta.yaml
prompts/ip/chapters/v2/   同结构，多一个 existing_titles 变量
schemas/chapters.v1.json  JSON Schema（draft 2020-12）
data/transcripts/         5 份虚构转写稿，40–60 分钟，seq 连续
data/expected/            5 份对应的章节输出，作为回归基线
data/entities.json        虚构企业白名单（溯源检查用）
docs/checks/              四条验收标准的证据日志
scripts/checks.py         生成上面四个日志
scripts/gen_fictional_data.py  重新生成 5 份虚构转写稿
tests/                    113 条用例
```

## 环境

Python 3.11。运行时依赖 `jsonschema`、`PyYAML`，测试依赖 `pytest`：

```bash
pip install jsonschema==4.26.0 PyYAML==6.0.4 pytest==9.2.0
```

仓库里没有数据库、没有网络调用、没有定时任务，全部是纯函数加文件读写。

## 跑起来

```bash
python -m app.cli --transcripts data/transcripts --out data/expected
```

每一期打印一行，五期加一行汇总：

```
ep01 kind=talk chapters=6 batches=3 attempts=3 schema=PASS covered_all=True gaps=0 overlaps=0 grounding_violations=0 needs_human=False
ep02 kind=talk chapters=7 batches=3 attempts=3 schema=PASS covered_all=True gaps=0 overlaps=0 grounding_violations=0 needs_human=False
ep03 kind=talk chapters=7 batches=3 attempts=3 schema=PASS covered_all=True gaps=0 overlaps=0 grounding_violations=0 needs_human=False
ep04 kind=talk chapters=5 batches=3 attempts=3 schema=PASS covered_all=True gaps=0 overlaps=0 grounding_violations=0 needs_human=False
ep05 kind=lecture chapters=6 batches=3 attempts=3 schema=PASS covered_all=True gaps=0 overlaps=0 grounding_violations=0 needs_human=False
episodes=5 needs_human=0 queue_depth=5
```

`batches=3` 是 20 分钟滑窗切出来的批数（40–60 分钟节目切 3 批，含窗口之间的 2 分钟重叠）；`attempts=3` 表示每批一次过，没有触发重试。

只想看提示词渲染结果、不跑生成器：

```bash
python -m app.cli --transcripts data/transcripts/ep01.json --dry-run
```

重新生成四条验收证据：

```bash
python -m scripts.checks          # 重写 docs/checks/*.log
python -m scripts.checks --check  # 只比对，不写文件
```

跑测试：

```bash
python -m pytest -q
# 113 passed
```

## 提示词版本规范

提示词按 `prompts/ip/chapters/v{n}/` 分目录，`meta.yaml` 里写 `prompt_id`、`version`、`schema_id`、`rules`。当前有 v1 与 v2：

* `v1`：首版，10 个调用方变量。
* `v2`：在 v1 基础上多一个 `existing_titles`（把已生成章节的标题回传给模型，减少跨批重名），11 个变量；few-shots 直接复用 `../v1/few_shots.json`。

新增版本的方式是复制目录、把 `version` 加一、把 `prompt_id` 改成 `ip.chapters.v{n}`，**版本号单调递增、不回退、不复用**。`meta.yaml` 里的 `variables` 是硬契约：模板里出现而 `variables` 没声明的变量、或 `variables` 声明了却没被模板用到的变量，`app/prompts.py` 都会抛 `PromptError`，避免模板与代码悄悄漂移。

加载器会核对目录名与 `version` 是否一致——把 v2 的 `meta.yaml` 放进 `v1/` 目录会直接报错。

## 接入真实模型

实现 `app/generator/base.py` 里的协议即可：

```python
class ChapterGenerator(Protocol):
    name: str
    def generate(self, batch, transcript, attempt: int = 1, errors=None) -> dict: ...
```

`generate` 收到当前批次的 `Batch`（带 `start_seq` / `end_seq` / `segments`）、脱敏后的 `Transcript`、当前尝试次数，以及上一次 Schema 校验的错误列表。返回值是原始 payload `{"chapters": [...]}`，校验与重试由 `app/validate.py` 负责，实现者不需要自己校验。

仓库已经带了现成实现，不需要自己写：

```python
from app.generator.http_model import HttpModelTransport
from app.generator.prompted import PromptedChapterGenerator

transport = HttpModelTransport(endpoint="https://example.invalid/v1/chat/completions",
                               api_key=key, model="your-model")
generator = PromptedChapterGenerator(transport, version=1)
```

`PromptedChapterGenerator` 负责用交付的提示词渲染消息、解析模型回复（裸 JSON 或围栏包着的 JSON 都认）、在重试轮追加修复指令；`HttpModelTransport` 负责发请求、取 `choices[0].message.content`、把超时与非 JSON 回复转成 `ModelResponseError`。管线其余部分（合批、重试、合并、覆盖、溯源、入队）完全复用。

`endpoint` 换成真实地址、`model` 换成真实模型名即可；构造时缺 endpoint、缺 key、或协议不是 http/https 会直接抛 `ModelConfigError`，`repr(transport)` 不会带出 key。

## 验收怎么落

| 验收标准 | 落点 | 证据 |
| --- | --- | --- |
| 1. 5 期全部通过 Schema | `tests/test_pipeline.py`、`tests/test_checks.py` | `docs/checks/ac1-schema.log`（5 行 + `ALL_PASS=5/5`） |
| 2. 章数在范围、覆盖全长、不重叠 | `tests/test_coverage.py` | `docs/checks/ac2-coverage.log`（每期 `n=… minutes=[…] covered=1..N gaps=0 overlaps=0 bound=PASS`） |
| 3. 数字与企业名可溯源 | `tests/test_grounding.py` | `docs/checks/ac3-grounding.log`（每期计数 + 反向对照 `injected=1 detected=1`） |
| 4. 提示词带版本号与 3 条虚构 few-shot | `tests/test_prompts.py` | `docs/checks/ac4-prompts.log`（`prompt_id=ip.chapters.v1 version=1 few_shots=3 each_schema=PASS`） |

第 2 条的"不重叠"不是靠肉眼：`coverage_report()` 统计所有章节区间并集与重数，`gap_count` 必须为 0、`overlaps` 必须为 0、`sum_spans` 必须等于总段数。第 3 条带反向对照——把编造的数字塞进真实章节，检查器必须报一条 violation，否则"零违规"什么也不证明。

## 口径与边界

* **脱敏先行**：`pipeline.run()` 第一步就是 `redact_transcript()`，手机号、邮箱、证件号替换为 `[手机号]` / `[邮箱]` / `[证件号]`，下游任何环节拿到的都是替换后的文本。
* **L1 草稿**：每章带 `review_state="L1_DRAFT"`，`queue.push()` 是唯一出口，`app/queue.py` 内没有任何发送、发布、推送调用（`tests/test_queue.py` 用 AST 检查断言这一点）。输出不能直接对外发送。
* **不计算金额**：管线里没有金额字段，也没有任何金额加减。
* **事实边界**：title / summary 一律从章内文本组装，不引入转写稿没有的数字或企业名；溯源检查会把违规逐条列出。
* **数据虚构**：5 份转写稿、企业名、人名、数字全部编造，`scripts/gen_fictional_data.py` 可重现。

## 已知未覆盖

* `HttpModelTransport` 只做了超时，没做限流退避与网络层重试：管线里的"重试一次"针对的是 Schema 校验失败，不是 5xx 或连接中断，那一段需要在 transport 外面自己包一层。
* 5 期验收跑的是确定性桩，不是真模型：判据可复现，但不证明某个具体模型能写出通顺标题。
* 章节标题的"可读性"只能断言字数与结尾标点，无法自动判断是否通顺，仍依赖人工复核。
* 20 分钟窗口是按节目时长固定的，没有按 token 数自适应；转写稿语速差异极大时可能需要调窗口。
* 跨批重名的处理是回传给模型（v2 的 `existing_titles`），模型不遵守时由 `pipeline._distinct_titles` 兜底重渲染，兜底结果可能比模型自己起的标题更平淡。
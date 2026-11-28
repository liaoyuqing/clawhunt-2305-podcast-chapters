"""Deterministic generator for the five fictional transcripts in data/transcripts/.

Every company, person, number and event below is invented for testing only.
Nothing here describes a real organisation, and no personal data is used.
Run:  python scripts/gen_fictional_data.py
"""

from __future__ import annotations

import json
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "data" / "transcripts"

# Turning points a host would actually say out loud. The stub generator treats
# these as topic boundaries; they are deliberately not the only cue it uses.
SIGNALS = [
    "好，那我们聊第二个话题。",
    "接下来说第三个部分。",
    "再往下是第四个问题。",
    "这一段说说第五块。",
    "换个角度，讲第六条。",
    "第七个点，我想多花点时间。",
    "最后一个话题，收个尾。",
]

CONNECTORS = [
    "这个判断我们内部讨论过很久。",
    "说白了就是先跑通再放大。",
    "当时团队里也有不同意见。",
    "这件事回头看其实很关键。",
    "我们没有一步到位，是分了三步走。",
    "过程中的反复比结果更值得讲。",
]

TEMPLATES = [
    "{entity}去年把{thing}铺到了{num}，节奏比同行快一些。",
    "我们在{thing}上踩过的坑，主要是{thing2}没跟上。",
    "现在回头看，{thing}这件事最大的变量是{thing2}。",
    "{entity}当时只有{num}，人手也不够，只能先做减法。",
    "客户真正在意的不是价格，是{thing2}能不能按时交付。",
    "我们把{thing}拆成了两段，先解决{thing2}，再谈规模。",
    "那一年{entity}的{thing}只覆盖了{num}，但口碑起来了。",
    "如果{thing2}不解决，{thing}做得再漂亮也留不住客户。",
    "所以我常跟团队讲，{thing}是慢变量，急不得。",
    "真正拉开差距的是{thing2}，不是表面上看到的{thing}。",
]

THINGS = {
    "channel": ("渠道网络", "区域服务能力", "交付半径"),
    "org": ("组织分工", "中层培养", "考核口径"),
    "product": ("产品线", "标准化模块", "交付工具"),
    "capital": ("融资节奏", "现金流管理", "股东结构"),
    "global": ("海外仓", "本地合规", "跨境结算"),
    "client": ("会员服务体系", "客户成功团队", "续约流程"),
    "supply": ("供应链协同", "库存周转", "供应商分级"),
    "brand": ("品牌叙事", "内容矩阵", "创始人 IP"),
    "talent": ("人才梯队", "招聘标准", "轮岗机制"),
    "digital": ("数据中台", "流程线上化", "指标口径"),
}

EPISODES = [
    {
        "id": "ep01",
        "kind": "talk",
        "title": "制造业数字化：从一条产线到一个平台",
        "speakers": ["主持人 林澈", "嘉宾 沈知远"],
        "guest": "云栖智造",
        "blocks": [
            ("digital", 6, ["3 条产线", "18 个月"]),
            ("channel", 6, ["12 个城市", "3800 万"]),
            ("org", 6, ["47 人", "两层汇报"]),
            ("product", 6, ["6 个模块", "2 周"]),
            ("client", 6, ["93%", "11 家"]),
            ("supply", 6, ["四条线", "2600 万"]),
            ("brand", 7, ["每年 40 场", "6 年"]),
        ],
    },
    {
        "id": "ep02",
        "kind": "talk",
        "title": "产业投资视角：什么项目值得等三年",
        "speakers": ["主持人 林澈", "嘉宾 罗清"],
        "guest": "敏行资本",
        "blocks": [
            ("capital", 7, ["7 个项目", "24 个月"]),
            ("supply", 7, ["35%", "9 家"]),
            ("global", 8, ["4 个区域", "1.2 亿"]),
            ("org", 8, ["21 人", "三个小组"]),
            ("brand", 7, ["每年 40 场", "6 年"]),
            ("digital", 7, ["19 个指标", "1 张看板"]),
            ("client", 8, ["86%", "14 家"]),
        ],
    },
    {
        "id": "ep03",
        "kind": "talk",
        "title": "会员空间怎么从场地生意变成连接生意",
        "speakers": ["主持人 苏禾", "嘉宾 韦澜"],
        "guest": "合川商务",
        "blocks": [
            ("client", 7, ["100 家会员企业", "68%"]),
            ("channel", 7, ["5 个园区", "1200 平"]),
            ("org", 7, ["16 人", "三个岗位"]),
            ("brand", 6, ["每月 6 场", "2 年"]),
            ("digital", 7, ["4 套系统", "15 分钟"]),
            ("supply", 6, ["23 家", "两次"]),
            ("talent", 7, ["9 个人", "半年"]),
        ],
        "contact_placeholders": True,
    },
    {
        "id": "ep04",
        "kind": "talk",
        "title": "出海第一年：把合规当成产品的一部分",
        "speakers": ["主持人 苏禾", "嘉宾 邵一鸣"],
        "guest": "岚舟科技",
        "blocks": [
            ("global", 6, ["3 个国家", "11 个月"]),
            ("supply", 6, ["两条线", "2600 万"]),
            ("product", 6, ["4 个版本", "6 周"]),
            ("talent", 6, ["13 人", "两次轮岗"]),
            ("capital", 6, ["5000 万", "18 个月"]),
            ("channel", 6, ["8 个城市", "47 家"]),
            ("client", 6, ["78%", "6 个月"]),
        ],
    },
    {
        "id": "ep05",
        "kind": "lecture",
        "title": "组织能力建设：把经验变成可复用的动作",
        "speakers": ["讲者 唐启明"],
        "guest": "青禾能源",
        "blocks": [
            ("org", 11, ["三层结构", "9 个岗位"]),
            ("talent", 11, ["4 个梯队", "每年 30 人"]),
            ("digital", 11, ["17 个指标", "1 张看板"]),
            ("client", 11, ["82%", "5 类客户"]),
            ("brand", 11, ["3 条内容线", "24 个月"]),
        ],
    },
]


def _sentences(key: str, entity: str, nums: list[str], index: int) -> list[str]:
    thing, thing2, thing3 = THINGS[key]
    out: list[str] = []
    out.append(f"这一段我们围绕{thing}来讲，{thing2}是绕不开的。")
    for i, num in enumerate(nums):
        tpl = TEMPLATES[(index * 3 + i) % len(TEMPLATES)]
        out.append(tpl.format(entity=entity, thing=thing, thing2=thing2, num=num))
        if i % 2 == 1:
            out.append(CONNECTORS[(index + i) % len(CONNECTORS)])
    for i in range(4):
        tpl = TEMPLATES[(index * 5 + i + 2) % len(TEMPLATES)]
        out.append(tpl.format(entity=entity, thing=thing2, thing2=thing3, num=nums[i % len(nums)]))
    out.append(CONNECTORS[(index * 2 + 1) % len(CONNECTORS)])
    out.append(f"回到{thing3}，{entity}的做法是先小范围试。")
    return out


def build_episode(spec: dict) -> dict:
    segments: list[dict] = []
    seq = 0
    clock = 0
    for bi, (key, minutes, nums) in enumerate(spec["blocks"]):
        sentences = _sentences(key, spec["guest"], nums, bi)
        if bi > 0:
            sentences.insert(0, SIGNALS[(bi - 1) % len(SIGNALS)])
        total_ms = minutes * 60_000
        step = total_ms // len(sentences)
        for si, text in enumerate(sentences):
            seq += 1
            start = clock
            end = clock + step if si < len(sentences) - 1 else clock + (total_ms - step * si)
            segments.append(
                {
                    "seq": seq,
                    "start_ms": start,
                    "end_ms": end,
                    "speaker": spec["speakers"][si % len(spec["speakers"])],
                    "text": text,
                }
            )
            clock = end
    if spec.get("contact_placeholders"):
        last = segments[-1]
        last["text"] += "会后对接可以打 13800138000，或者发邮件到 weilan@example-fictional.cn。"
    return {
        "id": spec["id"],
        "kind": spec["kind"],
        "title": spec["title"],
        "speakers": spec["speakers"],
        "total_ms": clock,
        "segments": segments,
    }


def main() -> None:
    OUT.mkdir(parents=True, exist_ok=True)
    for spec in EPISODES:
        ep = build_episode(spec)
        path = OUT / (ep["id"] + ".json")
        path.write_text(json.dumps(ep, ensure_ascii=False, indent=2) + chr(10), encoding="utf-8")
        minutes = ep["total_ms"] / 60_000
        print(path.name, "kind=" + ep["kind"], "segments=" + str(len(ep["segments"])),
              "minutes=" + format(minutes, ".1f"))


if __name__ == "__main__":
    main()

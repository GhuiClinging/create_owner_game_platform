"""仅从已校验的正式版内存快照打包，下载不信任用户传入的路径。"""

import hashlib
import json
from io import BytesIO
from zipfile import ZIP_DEFLATED, ZipFile


def archive(files):
    out = BytesIO()
    with ZipFile(out, "w", compression=ZIP_DEFLATED) as bundle:
        for name, data in sorted(files.items()):
            bundle.writestr(name, data)
    return out.getvalue()


def package(folder, state, files, site, *, destination=None):
    from pi_factory import project_storage as objects

    attempt = state["attempts"][-1]
    plan = state["plan"]
    design = ["# 游戏设计", state["spec"]["brief"], plan["intent"], plan["design"]]
    design.append("工程模板 · " + {"phaser":"Phaser 3.90.0","three":"Three.js 0.180.0"}.get(state.get("engine"),"Canvas / DOM"))
    for label, key in [
        ("明确需求", "commitments"),
        ("明确排除", "exclusions"),
        ("建议 · 未纳入本稿", "suggestions"),
        ("保留项", "invariants"),
        ("补充选择", "assumptions"),
        ("正式版要求", "backlog"),
        ("内容与进阶", "progression"),
        ("规则边界", "ruleRisks"),
        ("验收项", "checks"),
    ]:
        if plan.get(key):
            design.extend(["## " + label, *plan[key]])
    if plan.get("artDirection"):
        design.extend(["## 美术与交互方向", plan["artDirection"]])
    if plan.get("mediaPlan"):
        design.append("## 素材计划")
        design.extend(f"- {item['use']} · {item['source']} · {item['reason']}" for item in plan["mediaPlan"])
    report = [
        "# 试玩报告",
        "独立 Linux 编译与规则测试已通过。以下记录仅覆盖自动执行的动作。其余需求请对照设计复核。",
    ]
    suite = state.get("acceptance")
    if attempt.get("reusedSoundPlan"):
        report.append("本次沿用已保存的声音设计和玩法检查点，接入或修复声音后重新验证。")
    if previous := attempt.get("reusedBuild"):
        report.append(f"复用本稿第 {previous} 次的独立构建与规则测试" +
                      ("、试玩记录与截图。" if attempt.get("reusedPlayback") else "，重新试玩。"))
    if attempt.get("sharedModules"):
        report.append("规则测试和各轮试玩共同加载的模块 · " + "、".join(attempt["sharedModules"]))
    if suite:
        report.append("## 独立验收")
        if audit := attempt.get("comparison"):
            report.append(f"改稿对照 · 上版源码 {audit['baseline'][:12]} · 同屏对照 {len(audit['pairs'])} 组")
            report.append(audit["feedback"])
            for key, cases in audit["paths"].items():
                report.append(f"- {key} · 本次修改已核对 · {', '.join(cases)}")
            for row in attempt["tests"]:
                if timing := row.get("scenePerformance"):
                    report.append(f"- {row['case']} · {row['view']} · 独立采样 {timing['elapsedMs']} ms，最大帧间隔 {timing['maxGapMs']} ms")
        report.extend(f"- {key} · {text}" for key, text in suite["requirements"].items())
        for i, case in enumerate(suite["cases"], 1):
            report.append(f"- qa-{i} · {case['name']} · {', '.join(case['covers'])}")
            if entry := case.get("entry"):
                outcome = "失败重试" if entry["outcome"] == "retry" else "推进或结算"
                report.append(f"  - 从第 {entry['level']} 关存档进入 · {outcome} · 模拟推进 {entry.get('advanceMs',0)} ms，非全程通关")
        for rule in suite.get("ruleChecks", []):
            report.append(f"- 独立规则 · {rule['name']} · {rule['fn']} · {len(rule['samples'])} 组样本通过")
        for item in suite["manual"]:
            report.append(f"- 待人工复核 · {', '.join(item['covers'])} · {item['reason']}")
        for path in suite.get("priorPaths", []):
            report.append(f"- 待对照上版 · {path['case']} · {path['name']}（上版 {', '.join(path['changed'])} 已改写或移除，未自动沿用整条路径）")
        visual = attempt.get("visual") or {}
        report.append("## 视觉抽查")
        if visual.get("severity") == "manual":
            report.append("截图证据不足，待人工复核。")
        elif visual.get("severity") == "polish":
            report.append("仍有可打磨的细节，见下方建议。")
        report.append(visual.get("feedback", "未执行，待人工复核"))
        report.extend("- screenshots/" + name for name in visual.get("evidence", []))
    else:
        report.append("本版未执行独立玩法测试与视觉审查。")
    for test in attempt["tests"]:
        report.append("## " + test.get("case", "开发自测") + " · " + test["view"])
        if test.get("continuousRounds"):
            report.append(f"另在新页面连续复玩 {test['continuousRounds']} 轮，操作之间不插入常规留证截图。")
        for image, notes in test.get("layout", {}).items():
            for item in notes:
                report.append(f"- 布局抽查（待看图核实） · screenshots/{image} · {item['control']} "
                              f"{item['rect']} · {'、'.join(item['issues'])}")
        if sample := test.get("performance"):
            report.append(
                f"观察 {sample['elapsedMs']} ms，帧间隔共 {sample['intervals']} 次，"
                f"其中达到 50 ms 的有 {sample['slow']} 次，"
                f"页面元素数 {sample['initialElements']} → {sample['finalElements']}。"
                "包含自动化与截图开销，仅供定位卡顿或重开残留，不能代表真机帧率或证明内存泄漏。"
            )
        for step in test["steps"]:
            report.append(f"- {step['action']}　{step['before']} → {step['after']}")
            if "responseMs" in step:
                report.append(f"  第 {step.get('round', 1)} 轮，输入结束至断言命中 {step['responseMs']} ms"
                              + (f"，区域变化 {step['changedPixels']} 像素" if "changedPixels" in step else ""))
            if "releaseGapMs" in step:
                report.append(f"  距上次释放，按下 {step['gapMs']} ms，释放 {step['releaseGapMs']} ms。")
    report.extend(
        [
            "## 各轮运行记录",
            json.dumps(
                [{"metrics": a["metrics"], "usage": a.get("usage")} for a in state["attempts"]],
                ensure_ascii=False,
            ),
        ]
    )
    readme = """# 创游 Web 游戏工程

使用 Node.js 24 和 npm。首次运行 npm ci --ignore-scripts，然后 npm run build、npm test、npm start。
访问 http://127.0.0.1:4173/ 试玩。将 dist 内的文件原样发布到独立静态站点。模块脚本需要 HTTP 服务。
请在隔离环境中运行并在发布前复核源码、素材授权和游戏规则。
"""
    if sound := state.get("soundPlan"):
        design.extend(["## 声音设计", sound["music"], *sound["effects"]])
        report.extend(["## 声音人工复核项（待试听）", *sound["checks"]])
    if audio := attempt.get("audioReview"):
        report.extend(["## 声音验收", f"首个视口记录声音事件 {audio['events']} 次。只覆盖试玩路径，采样未覆盖的部分需人工检查。"])
        if stats := audio.get("metrics"):
            report.append(f"样本 {stats['duration']} 秒 · 峰值 {stats['peak']} dBFS · RMS {stats['rms']} dBFS · 削波 {stats['clipping']:.2%}")
        report.extend(audio[k] for k in ("warning","listening","feedback","skipped") if k in audio)
    docs = {
        "README.md": readme.encode(),
        "GAME_DESIGN.md": "\n\n".join(design).encode(),
    }
    if media := attempt.get("media"):
        report.append("## 媒体核对")
        for item in media.get("plan",[]):
            report.append(f"- {item['use']} · {item['status']}")
        docs["media-review.json"] = json.dumps(media, ensure_ascii=False, indent=2).encode()
        report.extend(f"- 试玩观察 · {name}" for name in media.get("techniques", []))
        report.extend(f"- {k} · {v}" for k,v in media["tools"].items())
        report.extend(f"- {r['file']} · {r['origin']} · {r['status']}" for r in media["files"])
        report.append("仅代表抽样路径。加载不代表可见，播放事件不代表听感。")
    if cases := attempt.get("repairCases"):
        docs["repair-cases.json"] = json.dumps(cases, ensure_ascii=False, indent=2).encode()
    for previous in state["attempts"]:
        for check in previous.get("feedbackReviews", []):
            report.append(f"操作反馈复核 · 第 {check['position']} 步 · {check['reason']}")
            report.append(json.dumps({"original":check["original"],"revised":check["revised"]},ensure_ascii=False))
        for review in previous.get("transitionReviews", []):
            if review.get("applied") and review.get("reason"):
                report.append(f"独立复核 · qa-{review['case']} · {review['reason']}")
            for decision in review.get("decisions", []):
                report.append(f"独立复核 · qa-{review['case']} 第 {decision['position']} 步 · {decision['reason']}")
        if defect := previous.get("defect"):
            report.append(f"## 第 {previous['number']} 次 · {defect['owner']} · {defect['reason']}")
            report.append(f"原源码 {defect['source']}，本次源码 {state['source']['sha256']}")
            if defect.get("actions"):
                report.append(json.dumps(defect["actions"], ensure_ascii=False))
            report.extend(f"- 原验收证据 · 第 {previous['number']} 次 · {s}" for s in defect["screenshots"])
    docs["TEST_REPORT.md"] = "\n\n".join(report).encode()
    if (folder / "audio-replay.mp4").is_file():
        docs["audio-replay.mp4"] = (folder / "audio-replay.mp4").read_bytes()
    if suite:
        docs["acceptance.json"] = json.dumps(suite, ensure_ascii=False, indent=2).encode()
    for png in folder.glob("*.png"):
        docs["screenshots/" + png.name] = png.read_bytes()
    provenance = {a["path"]: a["origin"] for a in state["spec"].get("assets", [])}
    for path, content in site.items():
        if path.startswith("assets/") and path not in provenance:
            model = state.get("generated", {}).get(hashlib.sha256(content).hexdigest())
            if model:
                if model.startswith("library/"):
                    provenance[path] = "素材库 · " + model.split("/",1)[1]
                    continue
                provenance[path] = "本地程序合成" if model == "local/sfx" else "AI 生成 · " + model
    docs["assets-manifest.json"] = json.dumps(
        [
            {
                "file": k,
                "sha256": hashlib.sha256(v).hexdigest(),
                "origin": provenance.get(k, "工程内生成"),
                "review": "发布前核对来源",
            }
            for k, v in site.items()
            if k.startswith("assets/")
        ],
        ensure_ascii=False,
        indent=2,
    ).encode()
    state["downloads"] = {}
    for kind, contents in (("source", {**files, **docs}), ("web", site)):
        data = archive(contents)
        objects.put(objects.slot(destination or folder,"packages",kind + ".zip"),data)
        state["downloads"][kind] = hashlib.sha256(data).hexdigest()


def download(task, state, kind):
    if (
        kind not in ("source", "web")
        or state.get("kind") != "project"
        or state["status"] != "preview_ready"
    ):
        raise ValueError
    path = task / str(int(state["candidate"]["number"])) / (kind + ".zip")
    if path.parent.is_symlink() or path.is_symlink():
        raise ValueError
    from pi_factory import project_storage as objects
    data = objects.get(objects.slot(path.parent,"packages",path.name))
    if data is None:
        data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != state["downloads"][kind]:
        raise ValueError("交付包摘要不符")
    return data

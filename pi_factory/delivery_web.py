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


def package(folder, state, files, site):
    attempt = state["attempts"][-1]
    plan = state["plan"]
    design = ["# 游戏设计", state["spec"]["brief"], plan["intent"], plan["design"]]
    for label, key in [
        ("保留项", "invariants"),
        ("补充选择", "assumptions"),
        ("正式版要求", "backlog"),
        ("验收项", "checks"),
    ]:
        if plan.get(key):
            design.extend(["## " + label, *plan[key]])
    report = [
        "# 试玩报告",
        "独立 Linux 编译与规则测试已通过。以下记录仅覆盖自动执行的动作。其余需求请对照设计复核。",
    ]
    suite = state.get("acceptance")
    if suite:
        report.append("## 独立验收")
        report.extend(f"- {key} · {text}" for key, text in suite["requirements"].items())
        for i, case in enumerate(suite["cases"], 1):
            report.append(f"- qa-{i} · {case['name']} · {', '.join(case['covers'])}")
        for item in suite["manual"]:
            report.append(f"- 待人工复核 · {', '.join(item['covers'])} · {item['reason']}")
        visual = attempt.get("visual") or {}
        report.append("## 视觉抽查")
        report.append(visual.get("feedback", "未执行，待人工复核"))
        report.extend("- screenshots/" + name for name in visual.get("evidence", []))
    else:
        report.append("本版未执行独立玩法测试与视觉审查。")
    for test in attempt["tests"]:
        report.append("## " + test.get("case", "开发自测") + " · " + test["view"])
        for step in test["steps"]:
            report.append(f"- {step['action']}　{step['before']} → {step['after']}")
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
    docs = {
        "README.md": readme.encode(),
        "GAME_DESIGN.md": "\n\n".join(design).encode(),
        "TEST_REPORT.md": "\n\n".join(report).encode(),
    }
    if suite:
        docs["acceptance.json"] = json.dumps(suite, ensure_ascii=False, indent=2).encode()
    for png in folder.glob("*.png"):
        docs["screenshots/" + png.name] = png.read_bytes()
    provenance = {a["path"]: a["origin"] for a in state["spec"].get("assets", [])}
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
        (folder / (kind + ".zip")).write_bytes(data)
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
    data = path.read_bytes()
    if hashlib.sha256(data).hexdigest() != state["downloads"][kind]:
        raise ValueError("交付包摘要不符")
    return data

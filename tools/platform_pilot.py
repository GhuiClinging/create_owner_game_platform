"""创游平台试点。只构建随仓库审核的竖屏样本，不在宿主执行用户上传的脚本。"""
from __future__ import annotations

import argparse
import base64
import hashlib
import json
import math
import os
from pathlib import Path
import plistlib
import shutil
import struct
import subprocess
import tempfile
from uuid import UUID
import wave

PILOT = Path(__file__).resolve().parents[1] / "pi_factory/platform_pilot"
TARGETS = ("web-mobile", "wechatgame", "bytedance-mini-game")
ENTRY = "db://assets/Entry.scene"
COMPONENT = "b32a6836-3d75-447d-991c-af0d533163b1"
SCENE = "51d1b88a-dcbe-4f12-b49b-ff9287c5d04f"


def dump(path, data):
    path.parent.mkdir(exist_ok=True, parents=True)
    path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n")


def script_id(key):
    # Creator 序列化的脚本类型，UUID 前 5 位保留，余下 108 位按 6 位分组。
    raw = UUID(key).hex
    return raw[:5] + base64.b64encode(bytes.fromhex(raw[5:]+"000")).decode()[:18]


def project(editor, dest):
    resources = editor / "Contents/Resources"
    engine = resources / "resources/3d/engine"
    template = resources / "templates/empty-2d"
    with (editor / "Contents/Info.plist").open("rb") as stream:
        if plistlib.load(stream)["CFBundleShortVersionString"] != "3.8.8":
            raise ValueError("此试点已验证 Creator 3.8.8，请选择对应版本的 .app")
    dest.mkdir(parents=True, exist_ok=False)
    assets = dest / "assets"
    assets.mkdir()
    dump(dest / "package.json", dict(name="garden", uuid="3b63e415-2d25-4e8b-8244-b298824ae540",
                                     creator={"version":"3.8.8"}))
    shutil.copy(template / "tsconfig.json",dest)
    packages = dest / "settings/v2/packages"
    config = json.loads((template / "settings/v2/packages/engine.json").read_bytes())
    modules = config["modules"]["configs"]["defaultConfig"]
    keep = {"base","gfx-webgl","gfx-webgl2","audio","2d","ui","graphics","custom-pipeline"}
    modules["includeModules"] = sorted(keep)
    for key,value in modules["cache"].items():
        if "_value" in value and key not in keep:
            value["_value"] = False
    dump(packages / "engine.json",config)
    dump(packages / "project.json",{"__version__":"1.0.6","general":{
        "designResolution":{"width":390,"height":780,"fitWidth":True,"fitHeight":True}}})
    scene = json.loads((engine / "editor/assets/default_file_content/scene/scene-2d.scene").read_bytes())
    canvas = next(i for i,node in enumerate(scene) if node.get("_name")=="Canvas")
    scene[0]["_name"] = scene[1]["_name"] = "Entry"
    scene[1]["_id"] = SCENE
    scene[canvas]["_components"].append({"__id__":len(scene)})
    scene.append({"__type__":script_id(COMPONENT), "node":{"__id__":canvas},"_enabled":True})
    dump(assets / "Entry.scene",scene)
    dump(assets / "Entry.scene.meta",dict(ver="1.1.50", importer="scene", uuid=SCENE,
                                         imported=True, files=[".json"], subMetas={}, userData={}))
    for name in ("Garden.ts","rules.ts","session.ts","device.ts"):
        shutil.copyfile(PILOT / name, assets / name)
    dump(assets / "Garden.ts.meta",dict(ver="4.0.23", importer="typescript", uuid=COMPONENT,
                                       imported=True, files=[], subMetas={}, userData={}))
    # 默认静音。按玩家选择测试单次点击音效，不联网。
    (assets / "resources").mkdir()
    with wave.open(str(assets / "resources/tap.wav"), "wb") as sound:
        sound.setparams((1,2,22050,0,"NONE",""))
        sound.writeframes(b"".join(struct.pack("<h",round(
            12800 * math.sin(i*.19) * math.exp(-i/420) * min(i/70,1))) for i in range(2646)))
    with tempfile.TemporaryDirectory() as tmp:
        types = shutil.copy(engine / "bin/.declarations/cc.d.ts",tmp)
        subprocess.run(["node",engine / "node_modules/typescript/bin/tsc","--skipLibCheck","--strict",
                        "--experimentalDecorators","--target","es2020","--module","esnext","--noEmit",
                        types,*assets.glob("*.ts")],check=True)


def check(path):
    target = path.name
    settings = json.loads((path / "src/settings.json").read_bytes())
    if (target not in TARGETS or settings["engine"]["platform"]!=target
            or settings["CocosEngine"]!="3.8.8" or settings["launch"]["launchScene"]!=ENTRY):
        raise ValueError("引擎、平台或启动场景不符")
    if ENTRY not in json.loads((path / "assets/main/config.json").read_bytes())["scenes"]:
        raise ValueError("缺少场景")
    bundle = (path / "assets/main/index.js").read_bytes()
    if not all(key in bundle for key in (b"Garden.ts",b"rules.ts",b"session.ts",script_id(COMPONENT).encode())):
        raise ValueError("未找到试点脚本")
    resolution = settings["screen"]["designResolution"]
    if (resolution["width"],resolution["height"]) != (390,780):
        raise ValueError("设计尺寸不符")
    if not any((path / "assets/resources/native").glob("*/*.wav")):
        raise ValueError("缺少本地点击音效")
    if target == "web-mobile":
        if not (path / "index.html").is_file():
            raise ValueError("缺少网页入口")
    else:
        config = json.loads((path / "project.config.json").read_bytes())
        # 3.8.8 微信导出包含 compileType，抖音导出省略该字段。
        host = b"wx" if target == "wechatgame" else b"tt"
        adapter = (path / "web-adapter.js").read_bytes()
        if (not (path / "engine-adapter.js").stat().st_size
                or not all(host+b"."+api in adapter for api in (b"onTouchStart", b"getStorageSync", b"setStorageSync"))
                or b"engine-adapter" not in (path / "game.js").read_bytes()
                or config.get("compileType", "game" if host == b"tt" else None)!="game"
                or json.loads((path / "game.json").read_bytes()).get("deviceOrientation")!="portrait"):
            raise ValueError("请核对小游戏入口、类型与屏幕方向")
    return {"bytes":sum(f.stat().st_size for f in path.rglob("*") if f.is_file()),
            "gameSha256": hashlib.sha256(bundle).hexdigest(),
            "scene":ENTRY,"screen":resolution,"deviceVerified":False}


def build(editor, root, target):
    dest = root / "garden"
    with (root / (target+".log")).open("w") as log:
        env = {k:v for k,v in os.environ.items() if k in ("HOME","PATH","TMPDIR","USER","LANG","LOGNAME")}
        result = subprocess.run([editor / "Contents/MacOS/CocosCreator","--project",dest,
                                 "--build","platform="+target],env=env,stdout=log,stderr=subprocess.STDOUT)
    if result.returncode != 36:
        raise RuntimeError(f"{target} 构建返回 {result.returncode}，请查看 {log.name}")
    output = dest / "build" / target
    if target != "web-mobile":
        # Creator 会写入示例 AppID。本地导出不绑定任何开发者账号。
        path = output / "project.config.json"
        config = json.loads(path.read_bytes())
        config["appid"] = ""
        dump(path,config)
    report = check(output)
    if target != "web-mobile":
        subprocess.run(["node", Path(__file__).with_name("check_mini_adapter.mjs"), output], check=True)
        report["offlineAdapter"] = "passed"
    return report


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--creator",type=Path,required=True,help="CocosCreator.app 的路径")
    parser.add_argument("--output",type=Path,required=True,help="新建本机试点目录，拒绝覆盖")
    parser.add_argument("--target",choices=TARGETS,action="append",help="可重复，默认构建三个目标")
    args = parser.parse_args()
    root,editor = args.output.resolve(),args.creator.resolve()
    root.mkdir(parents=True,exist_ok=False)
    dest=root / "garden"
    project(editor,dest)
    report = {"rulesSha256":hashlib.sha256((dest / "assets/rules.ts").read_bytes()).hexdigest(),
              "targets":{}}
    for target in dict.fromkeys(args.target or TARGETS):
        print("正在构建",target,root,flush=True)
        report["targets"][target] = build(editor,root,target)
        if len({v["gameSha256"] for v in report["targets"].values()}) != 1:
            raise ValueError("各平台使用的玩法脚本不一致")
        dump(root / "report.json",report)
        print("已核对导出文件",dest / "build" / target,flush=True)


if __name__ == "__main__":
    main()

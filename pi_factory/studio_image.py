"""正式工程媒体写入端。只处理素材字节，不接收提示词、供应商地址或凭据。"""

import base64
import hashlib
import io
import json
import re
import sys
import wave
from pathlib import Path

from PIL import Image, ImageOps

if __name__ == "__main__":
    sys.path.insert(0, str(Path(__file__).resolve().parents[1]))

from pi_factory import game_preview, worker

# 路径由宿主生成，容器不能指定写入宿主的位置，也不覆盖已有工程素材。
WRITE = """
const fs=require('node:fs')
fs.mkdirSync('assets',{recursive:true})
if (!fs.lstatSync('assets').isDirectory()) throw Error('assets')
fs.writeFileSync(process.argv[1],fs.readFileSync(0),{flag:'wx'})
"""


def boxes(data):
    while data:
        size = int.from_bytes(data[:4], "big")
        header = 16 if size == 1 else 8
        if size == 1:
            size = int.from_bytes(data[8:16], "big")
        if not header <= size <= len(data):
            raise ValueError("无效 MP4 数据")
        yield bytes(data[4:8]), data[header:size]
        data = data[size:]


def check_video(raw, *, allow_sound=False):
    if raw[4:8] != b"ftyp":
        raise ValueError("需要 MP4 文件")
    tracks = []
    payload = False
    for kind, data in boxes(memoryview(raw)):
        if kind == b"mdat" and data:
            payload = True
        if kind != b"moov":
            continue
        for name, track in boxes(data):
            if name == b"trak":
                media = dict(boxes(track)).get(b"mdia", b"")
                handler = dict(boxes(media)).get(b"hdlr", b"")
                tracks.append(bytes(handler[8:12]))
    if allow_sound and payload and sorted(tracks)==[b"soun",b"vide"]:
        return
    if not payload or tracks != [b"vide"]:
        raise ValueError("只接收单视频轨道的无声短片")


def check_audio(raw, extension, seconds):
    if extension == "wav":
        with wave.open(io.BytesIO(raw)) as audio:
            frames = audio.getnframes()
            if (audio.getnchannels(), audio.getsampwidth(), audio.getframerate()) != (1, 2, 44100):
                raise ValueError("无效音效格式")
            duration = frames / 44100
            samples = audio.readframes(frames)
            if len(samples) != frames * 2 or not any(samples):
                raise ValueError("音效损坏或无声")
    else:
        if not (raw.startswith(b"ID3") or (len(raw) > 2 and raw[0] == 255 and raw[1] & 224 == 224)):
            raise ValueError("需要 MP3 配乐")
        # 在独立空白页解码，不执行游戏代码，也不播放音频。
        from playwright.sync_api import sync_playwright

        with sync_playwright() as pw:
            browser = pw.chromium.launch(executable_path=game_preview.browser_path(), chromium_sandbox=True)
            page = browser.new_page(offline=True)
            duration = page.evaluate(
                """async b64=>{
                const bytes=Uint8Array.from(atob(b64), c=>c.charCodeAt(0))
                const audio=await new OfflineAudioContext(2,1,48000).decodeAudioData(bytes.buffer)
                for(let i=0;i<audio.numberOfChannels;i++){
                    if(audio.getChannelData(i).some(x=>Math.abs(x)>0.001))return audio.duration
                }
                return 0
            }""",
                base64.b64encode(raw).decode(),
            )
            browser.close()
    if not 0 < duration <= seconds + (0.1 if extension == "mp3" else 0):
        raise ValueError("音频无声或超出时长限制")
    return round(duration, 3)


def store(container, raw, max_pixels, requested, limit=worker.LIMIT):
    if not re.fullmatch("[a-f0-9]{64}", container) or len(raw) > limit:
        raise ValueError("无效工作区或素材过大")
    if requested in ("wav", "mp3"):
        duration = check_audio(raw, requested, max_pixels)
        return dict(put_asset(container, raw, requested, limit), seconds=duration)
    if requested == "mp4":
        check_video(raw)
        return put_asset(container, raw, "mp4", limit)
    with Image.open(io.BytesIO(raw), formats=("JPEG", "PNG", "WEBP")) as src:
        if getattr(src, "is_animated", False) or src.width * src.height > min(25600000, max_pixels):
            raise ValueError("需要单张、符合尺寸限制的静态位图")
        image = ImageOps.exif_transpose(src).convert("RGBA")
    if "x" in requested:
        if requested != f"{image.width}x{image.height}":
            raise ValueError("实际像素尺寸与请求不一致")
    else:
        w, h = map(float, requested.split(":"))
        # 档位模式允许供应商按像素网格取整，拒绝明显错误构图或意外降档。
        if (
            abs(image.width * h / image.height / w - 1) > 0.05
            or image.width * image.height < max_pixels * 0.35
        ):
            raise ValueError("实际构图或清晰度不符合请求")
    image.info.clear()
    out = io.BytesIO()
    image.save(out, "WEBP", quality=92)
    asset = put_asset(container, out.getvalue(), "webp", limit)
    return dict(asset, width=image.width, height=image.height)


def put_asset(container, data, extension, limit):
    digest = hashlib.sha256(data).hexdigest()
    path = f"assets/ai-{digest[:20]}.{extension}"
    target = worker.Worker(limit=limit)
    target.id = container
    files = target.files()
    worker.validate({**files, path: data}, limit)
    if files.get(path) != data:
        worker.docker("exec", "-i", container, "node", "-e", WRITE, path, data=data)
    return {"path": path, "sha256": digest}


if __name__ == "__main__":
    cap = int(sys.argv[4])
    if not worker.MIB <= cap <= worker.LIMIT:
        raise ValueError("无效工程容量")
    print(
        json.dumps(store(sys.argv[1], sys.stdin.buffer.read(cap + 1), int(sys.argv[2]), sys.argv[3], cap))
    )

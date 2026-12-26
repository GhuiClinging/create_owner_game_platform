"""本地素材音频处理。命令、滤镜与输出格式由平台固定，只接受数值和库内编号。"""

import array
import math
import os
import subprocess
import tempfile
from pathlib import Path

from imageio_ffmpeg import get_ffmpeg_exe
from pydantic import BaseModel, ConfigDict, Field

AUDIO = {"music", "effect"}
RATE = 16000


class Edit(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid", allow_inf_nan=False)
    start: float = Field(default=0, ge=0, le=300)
    end: float | None = Field(default=None, gt=0, le=301)
    gain: float = Field(default=0, ge=-48, le=12)
    speed: float = Field(default=1, ge=0.5, le=2)
    pitch: float = Field(default=0, ge=-12, le=12)
    fade_in: float = Field(default=0, ge=0, le=30)
    fade_out: float = Field(default=0, ge=0, le=30)
    loop: float = Field(default=0, ge=0, le=5)
    mix: str | None = Field(default=None, pattern="^[a-f0-9]{32}$")
    mix_gain: float = Field(default=-6, ge=-48, le=6)
    offset: float = Field(default=0, ge=0, le=300)


def ffmpeg(*args, data=None, timeout=40):
    try:
        return subprocess.run(
            [
                get_ffmpeg_exe(),
                "-nostdin",
                "-hide_banner",
                "-loglevel",
                "error",
                "-threads",
                "2",
                "-filter_complex_threads",
                "2",
                *args,
            ],
            env={k: os.environ[k] for k in ("PATH", "TMPDIR", "LANG") if k in os.environ},
            input=data,
            stdout=subprocess.PIPE,
            stderr=subprocess.PIPE,
            timeout=timeout,
            check=True,
        ).stdout
    except (OSError, subprocess.SubprocessError, RuntimeError) as exc:
        raise ValueError("媒体处理失败，请检查格式、片段和时长") from exc


def analyze(data, fmt):
    if fmt not in ("wav", "mp3", "ogg", "m4a"):
        raise ValueError("只接受 WAV、MP3、OGG 和 M4A 音频")
    pcm = array.array("h")
    # MP3 需要可定位输入才能准确排除末尾编码填充。
    with tempfile.TemporaryDirectory() as tmp:
        source = Path(tmp) / ("sample." + fmt)
        source.write_bytes(data)
        pcm.frombytes(
            ffmpeg(
                "-protocol_whitelist",
                "file",
                "-f",
                "mov" if fmt == "m4a" else fmt,
                "-i",
                str(source),
                "-vn",
                "-t",
                "301",
                "-ac",
                "1",
                "-ar",
                str(RATE),
                "-f",
                "s16le",
                "pipe:1",
            )
        )
    if not pcm or len(pcm) > RATE * 300.2:
        raise ValueError("声音为空或超过 300 秒")
    hi = max(max(pcm), -min(pcm))
    rms = math.sqrt(sum(x * x for x in pcm) / len(pcm))
    clipped = sum(abs(x) >= 32760 for x in pcm) / len(pcm)

    def level(v):
        return round(20 * math.log10(max(v, 0.001) / 32768), 1)

    wave = []
    for i in range(240):
        span = pcm[i * len(pcm) // 240 : (i + 1) * len(pcm) // 240]
        wave.append(round(max(max(span, default=0), -min(span, default=0)) / 32768, 3))
    return dict(
        duration=round(len(pcm) / RATE, 4),
        peak=level(hi),
        rms=level(rms),
        wave=wave,
        silent=hi < 32,
        clipping=round(clipped, 5),
        seam=round(abs(pcm[0] - pcm[-1]) / 32768, 4),
    )


def render(source, duration, edit, second=None):
    end = duration if edit.end is None else min(edit.end, duration)
    seconds = (end - edit.start) / edit.speed
    if not 0.02 <= seconds <= 300 or (edit.end or 0) > duration + 0.1:
        raise ValueError("请选择源文件内的有效区间，处理后在 0.02–300 秒之间")
    if (
        edit.fade_in + edit.fade_out > seconds
        or edit.loop * 2 >= seconds
        or edit.loop
        and (edit.fade_in or edit.fade_out)
    ):
        raise ValueError("交叠须短于半段且不与淡入淡出并用，淡化总时长不可超过片段")
    ratio = 2 ** (edit.pitch / 12)
    tempo = math.sqrt(edit.speed / ratio)
    stretch = "" if tempo == 1 else f"atempo={tempo},atempo={tempo},"
    chain = (
        f"[0:a]atrim=start={edit.start}:end={end},asetpts=PTS-STARTPTS,aresample=44100,"
        f"asetrate={round(44100 * ratio)},aresample=44100,{stretch}"
        f"volume={edit.gain}dB"
    )
    files = [source]
    if second:
        if edit.offset >= seconds:
            raise ValueError("混音起点超过主片段")
        files.append(second)
        chain += (
            f"[lead];[1:a]volume={edit.mix_gain}dB,adelay={round(edit.offset * 1000)}:all=1[bed];"
            "[lead][bed]amix=inputs=2:duration=first:normalize=0"
        )
    if edit.loop:
        # 尾部与开头交叉淡化，再接回原片段中间。新首尾在原时间线上相邻。
        d = edit.loop
        chain += (
            f",apad=whole_dur={seconds},atrim=end={seconds},asplit=3[h][m][t];[h]atrim=end={d},asetpts=PTS-STARTPTS,afade=t=in:d={d}[head];"
            f"[m]atrim=start={d}:end={seconds - d},asetpts=PTS-STARTPTS[mid];"
            f"[t]atrim=start={seconds - d},asetpts=PTS-STARTPTS,afade=t=out:d={d}[tail];"
            "[tail][head]amix=inputs=2:normalize=0[join];[join][mid]concat=n=2:v=0:a=1"
        )
    if edit.fade_in:
        chain += f",afade=t=in:d={edit.fade_in}"
    if edit.fade_out:
        chain += f",afade=t=out:st={seconds - edit.fade_out}:d={edit.fade_out}"
    args = []
    for path in files:
        args.extend(["-protocol_whitelist", "file", "-f", "mov" if path.suffix==".m4a" else path.suffix[1:], "-i", str(path)])
    # 通过普通文件输出，编码器写入时长和延时信息。
    with tempfile.TemporaryDirectory() as tmp:
        out = Path(tmp) / "mix.mp3"
        ffmpeg(
            *args,
            "-filter_complex",
            chain + ",alimiter=limit=0.96:level=false:latency=1[out]",
            "-map",
            "[out]",
            "-map_metadata",
            "-1",
            "-t",
            "300",
            "-ac",
            "2",
            "-ar",
            "44100",
            "-c:a",
            "libmp3lame",
            "-b:a",
            "160k",
            str(out),
        )
        return out.read_bytes()

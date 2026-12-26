"""任务成本记账：provider 实际费用、实时摘要与历史任务回填。

记账原则：

* 新任务只累计事件中由 provider 明确返回的费用；缺失费用只标记缺口，不猜测；
* 历史任务可通过显式 ``backfill --commit`` 使用版本化快照估算旧生图费用，且始终标 ``estimated``；
* 金额在内存与落盘中使用十进制，避免二进制浮点累计误差；
* ``cost-summary.json`` 是由 ``pi-events.jsonl`` 派生的系统摘要，不含提示词、响应正文或凭据。
"""

from __future__ import annotations

import argparse
import json
import os
import re
from dataclasses import dataclass, field
from datetime import datetime, timezone
from decimal import Decimal, InvalidOperation
from pathlib import Path
from typing import Any, Callable, Iterable, Mapping, Sequence

from pi_factory import config

COST_SUMMARY_NAME = "cost-summary.json"
COST_SCHEMA_VERSION = 1
CURRENCY = "USD"
MAX_SINGLE_VALUE_USD = Decimal("1000000000")
MAX_EVENT_LINE_BYTES = 64 * 1024 * 1024
NON_FATAL_OVERSIZED_EVENT_TYPES = frozenset({"agent_end"})
_OVERSIZED_HEAD_BYTES = 512
_EVENT_TYPE_HEAD_RE = re.compile(rb'^\s*\{\s*"type"\s*:\s*"([A-Za-z0-9_.-]+)"')
_STREAM_READ_CHUNK = 65536

COMPONENTS = ("llm", "image", "other")
QUALITY_ACTUAL = "actual"
QUALITY_LOWER_BOUND = "lower_bound"
QUALITY_ESTIMATED = "estimated"
QUALITY_MIXED_INCOMPLETE = "mixed_incomplete"

RUNTIME_STARTING = "starting"
RUNTIME_RUNNING = "running"
RUNTIME_COOLDOWN = "cooldown"
RUNTIME_SETTLED = "settled"
RUNTIME_BACKFILLED = "backfilled"

DAY_DIR_RE = re.compile(r"^\d{2}-\d{2}-\d{2}$")
TASK_ID_RE = re.compile(r"^[a-z0-9]+$")

# 历史任务专用估算快照。它不参与新任务实时记账；未知参数宁可留下费用缺口。
LEGACY_ESTIMATE_VERSION = 1
LEGACY_ESTIMATE_AS_OF = "2026-10-16"
LEGACY_IMAGE_MODEL = "openrouter/openai/gpt-5.4-image-2"
LEGACY_IMAGE_USD_BY_SIZE: dict[str, Decimal] = {
    "1024x1024": Decimal("0.00604"),
    "1536x1024": Decimal("0.00490"),
    "1024x1536": Decimal("0.00490"),
}


def utc_now() -> str:
    return datetime.now(timezone.utc).isoformat().replace("+00:00", "Z")


def _decimal(value: object) -> Decimal | None:
    """把外部数值收敛为有限非负 ``Decimal``；bool/NaN/负数均拒绝。"""
    if isinstance(value, bool) or not isinstance(value, (int, float, str, Decimal)):
        return None
    text = str(value)
    if len(text) > 100:
        return None
    try:
        parsed = Decimal(text)
    except (InvalidOperation, ValueError):
        return None
    if not parsed.is_finite() or parsed < 0 or parsed > MAX_SINGLE_VALUE_USD:
        return None
    return parsed


def decimal_text(value: Decimal) -> str:
    """稳定 JSON 表示：普通十进制、不使用指数、去掉无意义尾零。"""
    if not value:
        return "0"
    text = format(value, "f")
    if "." in text:
        text = text.rstrip("0").rstrip(".")
    return text or "0"


def _non_negative_int(value: object) -> int | None:
    if isinstance(value, bool) or not isinstance(value, int) or value < 0:
        return None
    return value


@dataclass(frozen=True)
class CostEvent:
    """从一条 pi 事件中提取出的单笔已结算费用或已知费用缺口。"""

    component: str
    amount: Decimal | None
    source: str
    model: str = ""
    byok: bool = False


def _is_unbilled_rejection(billing: object) -> bool:
    """仅接受显式 schemaVersion=1 / USD / cost==0 / isByok=False / source=unbilled_rejection。"""
    if not isinstance(billing, Mapping):
        return False
    if (
        billing.get("schemaVersion") != 1
        or billing.get("currency") != CURRENCY
        or billing.get("source") != "unbilled_rejection"
        or billing.get("isByok") is not False
    ):
        return False
    amount = _decimal(billing.get("cost"))
    return amount is not None and amount == Decimal("0")


def _image_billing_event(billing: object, model: str) -> CostEvent:
    if isinstance(billing, Mapping):
        currency = billing.get("currency")
        provider_reported = (
            billing.get("schemaVersion") == 1
            and billing.get("source") == "provider_reported"
        )
        amount = _decimal(billing.get("cost")) if currency == CURRENCY and provider_reported else None
        byok = billing.get("isByok") is True
        # BYOK 的 OpenRouter cost 不是上游总账；保留已知平台费用，同时明确覆盖缺口。
        return CostEvent(
            "image",
            amount,
            "tool_billing",
            model=model,
            byok=byok,
        )
    return CostEvent("image", None, "tool_billing", model=model)


def extract_cost_events(record: Mapping[str, Any]) -> list[CostEvent]:
    """识别 LLM ``message_end`` 与单张/批量生图工具 ``details.billing(s)``，绝不累计流式快照。"""
    kind = record.get("type")
    if kind == "message_end":
        message = record.get("message")
        if not isinstance(message, Mapping):
            return [CostEvent("llm", None, "pi_message_usage")]
        role = message.get("role")
        if role in ("system", "user", "toolResult"):
            return []
        if role != "assistant":
            return [CostEvent("llm", None, "pi_message_usage")]
        usage = message.get("usage")
        model = str(message.get("model") or "")
        if not isinstance(usage, Mapping):
            # error/aborted 也可能已产生部分计费；没有 provider usage 就只能报告实际下限。
            return [CostEvent("llm", None, "pi_message_usage", model=model)]
        raw_cost = usage.get("cost")
        total = _decimal(raw_cost.get("total")) if isinstance(raw_cost, Mapping) else None
        return [CostEvent("llm", total, "pi_message_usage", model=model)]

    if kind != "tool_execution_end":
        return []
    tool_name = str(record.get("toolName") or "")
    result = record.get("result")
    details = result.get("details") if isinstance(result, Mapping) else None
    model = str(details.get("model") or "") if isinstance(details, Mapping) else ""
    if tool_name == "project_image":
        return [cost for _, cost in image_attempts(record) if cost is not None]
    if tool_name == "image_generate":
        billing = details.get("billing") if isinstance(details, Mapping) else None
        if record.get("isError") is True and _is_unbilled_rejection(billing):
            return []
        return [_image_billing_event(billing, model)]
    if tool_name == "image_generate_batch":
        if not isinstance(details, Mapping):
            return [CostEvent("image", None, "tool_billing", model=model)]
        raw_billings = details.get("billings")
        billings = raw_billings if isinstance(raw_billings, list) else []
        failed = _non_negative_int(details.get("failed")) or 0
        unbilled_count = 0
        events: list[CostEvent] = []
        for item in billings:
            if _is_unbilled_rejection(item) and unbilled_count < failed:
                unbilled_count += 1
                continue
            events.append(_image_billing_event(item, model))
        total = _non_negative_int(details.get("total"))
        accounted = len(events) + unbilled_count
        if total is None:
            if not accounted or "total" in details:
                events.append(CostEvent("image", None, "tool_billing", model=model))
        elif accounted < total:
            events.extend(
                CostEvent("image", None, "tool_billing", model=model)
                for _ in range(total - accounted)
            )
        return events
    return []


def image_attempts(record):
    details = (record.get("result") or {}).get("details") or {}
    if isinstance(details, Mapping) and isinstance(details.get("attempts"), list):
        for item in details["attempts"]:
            if not isinstance(item, Mapping):
                continue
            billing = item.get("billing")
            cost = None if _is_unbilled_rejection(billing) else _image_billing_event(billing, str(item.get("model") or ""))
            yield item, cost


def extract_cost_event(record: Mapping[str, Any]) -> CostEvent | None:
    """兼容封装：返回单条事件中的首笔费用（多笔场景请使用 ``extract_cost_events``）。"""
    events = extract_cost_events(record)
    return events[0] if events else None


def _amounts() -> dict[str, Decimal]:
    return {component: Decimal("0") for component in COMPONENTS}


def _counts() -> dict[str, int]:
    return {
        "llm_priced": 0,
        "llm_unpriced": 0,
        "image_priced": 0,
        "image_unpriced": 0,
        "image_estimated": 0,
        "other_priced": 0,
        "other_unpriced": 0,
        "byok": 0,
    }


@dataclass
class CostAccumulator:
    """可累计、可序列化的任务/attempt 成本。"""

    actual: dict[str, Decimal] = field(default_factory=_amounts)
    estimated: dict[str, Decimal] = field(default_factory=_amounts)
    counts: dict[str, int] = field(default_factory=_counts)
    provenance: dict[str, Any] = field(default_factory=dict)

    def apply(self, event: CostEvent | None) -> bool:
        if event is None or event.component not in COMPONENTS:
            return False
        priced_key = f"{event.component}_priced"
        unpriced_key = f"{event.component}_unpriced"
        if event.amount is None:
            self.counts[unpriced_key] += 1
        else:
            self.actual[event.component] += event.amount
            self.counts[priced_key] += 1
        if event.byok:
            self.counts["byok"] += 1
            if event.amount is not None:
                self.counts[unpriced_key] += 1
        return True

    def observe(self, record: Mapping[str, Any]) -> CostEvent | None:
        events = extract_cost_events(record)
        for event in events:
            self.apply(event)
        return events[0] if events else None

    def add_legacy_image_estimate(self, amount: Decimal) -> None:
        self.estimated["image"] += amount
        self.counts["image_estimated"] += 1
        if self.counts["image_unpriced"] > 0:
            self.counts["image_unpriced"] -= 1

    def reset_event_derived(self) -> None:
        """事件文件被替换/截断时清空全部派生金额，防旧文件估算污染新文件。"""
        self.actual = _amounts()
        self.estimated = _amounts()
        self.counts = _counts()
        self.provenance = {}

    @property
    def actual_total(self) -> Decimal:
        return sum(self.actual.values(), Decimal("0"))

    @property
    def estimated_total(self) -> Decimal:
        return sum(self.estimated.values(), Decimal("0"))

    @property
    def display_total(self) -> Decimal:
        return self.actual_total + self.estimated_total

    @property
    def unpriced_total(self) -> int:
        return sum(self.counts.get(f"{component}_unpriced", 0) for component in COMPONENTS)

    @property
    def quality(self) -> str:
        estimated = self.estimated_total > 0 or self.counts.get("image_estimated", 0) > 0
        missing = self.unpriced_total > 0
        if estimated and missing:
            return QUALITY_MIXED_INCOMPLETE
        if estimated:
            return QUALITY_ESTIMATED
        if missing:
            return QUALITY_LOWER_BOUND
        return QUALITY_ACTUAL

    def to_payload(self) -> dict[str, Any]:
        def values(source: Mapping[str, Decimal]) -> dict[str, str]:
            result = {component: decimal_text(source.get(component, Decimal("0"))) for component in COMPONENTS}
            result["total"] = decimal_text(sum(source.values(), Decimal("0")))
            return result

        payload: dict[str, Any] = {
            "version": COST_SCHEMA_VERSION,
            "currency": CURRENCY,
            "actual_usd": values(self.actual),
            "estimated_usd": values(self.estimated),
            "display_total_usd": decimal_text(self.display_total),
            "counts": dict(self.counts),
            "quality": self.quality,
        }
        if self.provenance:
            payload["provenance"] = dict(self.provenance)
        return payload

    @classmethod
    def from_payload(cls, payload: Mapping[str, Any]) -> "CostAccumulator":
        if payload.get("version") != COST_SCHEMA_VERSION or payload.get("currency") != CURRENCY:
            raise ValueError("unsupported cost summary version or currency")
        result = cls()
        for field_name, target in (("actual_usd", result.actual), ("estimated_usd", result.estimated)):
            raw = payload.get(field_name)
            if not isinstance(raw, Mapping):
                raise ValueError(f"cost summary lacks {field_name}")
            for component in COMPONENTS:
                value = _decimal(raw.get(component))
                if value is None:
                    raise ValueError(f"invalid {field_name}.{component}")
                target[component] = value
        counts = payload.get("counts")
        if not isinstance(counts, Mapping):
            raise ValueError("cost summary lacks counts")
        for key in result.counts:
            value = _non_negative_int(counts.get(key, 0))
            if value is None:
                raise ValueError(f"invalid counts.{key}")
            result.counts[key] = value
        provenance = payload.get("provenance")
        if isinstance(provenance, Mapping):
            result.provenance = dict(provenance)
        return result


@dataclass(frozen=True)
class CostView:
    actual: Mapping[str, Decimal]
    estimated: Mapping[str, Decimal]
    counts: Mapping[str, int]
    quality: str
    runtime_state: str

    @property
    def actual_total(self) -> Decimal:
        return sum(self.actual.values(), Decimal("0"))

    @property
    def estimated_total(self) -> Decimal:
        return sum(self.estimated.values(), Decimal("0"))

    @property
    def display_total(self) -> Decimal:
        return self.actual_total + self.estimated_total

    @property
    def unpriced_total(self) -> int:
        return sum(int(self.counts.get(f"{component}_unpriced", 0)) for component in COMPONENTS)


def view_from_payload(payload: Mapping[str, Any]) -> CostView:
    accumulator = CostAccumulator.from_payload(payload)
    state = payload.get("runtime_state")
    return CostView(
        actual=dict(accumulator.actual),
        estimated=dict(accumulator.estimated),
        counts=dict(accumulator.counts),
        quality=accumulator.quality,
        runtime_state=str(state) if isinstance(state, str) else "",
    )


def aggregate_cost_payloads(payloads: Iterable[Mapping[str, Any] | None]) -> dict[str, Any] | None:
    """聚合多个 attempt 的成本块；缺块视为未知历史 attempt，结果降级为下限。"""
    merged = CostAccumulator()
    seen = 0
    missing = 0
    for payload in payloads:
        if not isinstance(payload, Mapping):
            missing += 1
            continue
        try:
            item = CostAccumulator.from_payload(payload)
        except ValueError:
            missing += 1
            continue
        seen += 1
        for component in COMPONENTS:
            merged.actual[component] += item.actual[component]
            merged.estimated[component] += item.estimated[component]
        for key in merged.counts:
            merged.counts[key] += item.counts.get(key, 0)
    if seen == 0:
        return None
    if missing:
        merged.counts["other_unpriced"] += missing
        merged.provenance = {"missing_attempt_cost_blocks": missing}
    return merged.to_payload()


def read_cost_summary(path: Path | str, *, task_id: str | None = None) -> dict[str, Any] | None:
    try:
        loaded = json.loads(Path(path).read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, ValueError, UnicodeDecodeError):
        return {"invalid": True}
    if not isinstance(loaded, Mapping):
        return {"invalid": True}
    if task_id is not None and loaded.get("task_id") != task_id:
        return {"invalid": True}
    offset = _non_negative_int(loaded.get("accounted_events_offset"))
    source = loaded.get("source")
    source_size = _non_negative_int(source.get("file_size")) if isinstance(source, Mapping) else None
    if (
        offset is None
        or not isinstance(source, Mapping)
        or source.get("file") != "pi-events.jsonl"
        or source_size is None
        or offset > source_size
    ):
        return {"invalid": True}
    try:
        view_from_payload(loaded)
    except (ValueError, InvalidOperation):
        return {"invalid": True}
    return dict(loaded)


def _write_json_atomic(path: Path, payload: Mapping[str, Any]) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.tmp-{os.getpid()}")
    try:
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o644)
        os.replace(temporary, path)
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _write_json_new_atomic(path: Path, payload: Mapping[str, Any]) -> bool:
    """原子新增 JSON；目标已存在则保持原样并返回 ``False``。"""
    path.parent.mkdir(parents=True, exist_ok=True)
    temporary = path.with_name(f".{path.name}.new-{os.getpid()}")
    try:
        with temporary.open("w", encoding="utf-8") as handle:
            handle.write(json.dumps(payload, ensure_ascii=False, indent=2, sort_keys=True) + "\n")
            handle.flush()
            os.fsync(handle.fileno())
        os.chmod(temporary, 0o644)
        try:
            os.link(temporary, path)
        except FileExistsError:
            return False
        return True
    finally:
        try:
            temporary.unlink()
        except FileNotFoundError:
            pass


def _event_file_identity(path: Path) -> tuple[int | None, int | None, int]:
    try:
        stat = path.stat()
    except OSError:
        return None, None, 0
    return stat.st_dev, stat.st_ino, stat.st_size


def event_type_from_head(head: bytes) -> str | None:
    """从 JSONL 行首前 512 字节提取顶层 event type；不合法则返回 None。"""
    match = _EVENT_TYPE_HEAD_RE.match(head[:_OVERSIZED_HEAD_BYTES])
    if not match:
        return None
    try:
        return match.group(1).decode("ascii")
    except UnicodeDecodeError:
        return None


def cost_relevant_event_line(raw: bytes) -> bool:
    """廉价预筛：该 JSONL 行可能携带一笔已结算费用。"""
    if event_type_from_head(raw) in NON_FATAL_OVERSIZED_EVENT_TYPES:
        return False
    return b"message_end" in raw or (
        b"tool_execution_end" in raw
        and (b"image_generate" in raw or b'"billing"' in raw or b'"billings"' in raw)
    )


def _iter_bounded_event_lines(
    handle: Any,
    *,
    stop: int | None = None,
    max_line_bytes: int | None = None,
) -> Iterable[tuple[bytes | None, str | None, int, bool]]:
    """有界读取 JSONL 行，避免百兆级 agent_end 整行加载进内存。

    返回 ``(raw_or_none, oversized_type, line_end_offset, complete_line)``：
    正常行 ``raw_or_none`` 为字节串；超限行 ``raw_or_none`` 为 ``None`` 且给出行首识别出的事件类型。
    """
    limit = MAX_EVENT_LINE_BYTES if max_line_bytes is None else max_line_bytes
    pos = handle.tell()
    buf = bytearray()
    skipping = False
    oversized_head = b""
    while True:
        if stop is not None and pos >= stop:
            break
        to_read = _STREAM_READ_CHUNK if stop is None else min(_STREAM_READ_CHUNK, stop - pos)
        chunk = handle.read(to_read)
        if not chunk:
            break
        data = memoryview(chunk)
        idx = 0
        total = len(chunk)
        while idx < total:
            nl = chunk.find(b"\n", idx)
            if skipping:
                if nl < 0:
                    pos += total - idx
                    idx = total
                else:
                    pos += (nl - idx) + 1
                    idx = nl + 1
                    yield None, event_type_from_head(oversized_head), pos, True
                    skipping = False
                    oversized_head = b""
                continue
            if nl >= 0:
                seg_len = (nl - idx) + 1
                if limit > 0 and (len(buf) + seg_len) > limit:
                    head = bytes(buf[:_OVERSIZED_HEAD_BYTES])
                    if len(head) < _OVERSIZED_HEAD_BYTES:
                        head += bytes(data[idx : idx + (_OVERSIZED_HEAD_BYTES - len(head))])
                    pos += seg_len
                    buf.clear()
                    idx = nl + 1
                    yield None, event_type_from_head(head), pos, True
                else:
                    buf.extend(data[idx : nl + 1])
                    pos += seg_len
                    raw = bytes(buf)
                    buf.clear()
                    idx = nl + 1
                    yield raw, None, pos, True
            else:
                rem_len = total - idx
                if limit > 0 and (len(buf) + rem_len) > limit:
                    oversized_head = bytes(buf[:_OVERSIZED_HEAD_BYTES])
                    if len(oversized_head) < _OVERSIZED_HEAD_BYTES:
                        oversized_head += bytes(data[idx : idx + (_OVERSIZED_HEAD_BYTES - len(oversized_head))])
                    buf.clear()
                    skipping = True
                else:
                    buf.extend(data[idx:])
                pos += rem_len
                idx = total
    if skipping:
        yield None, event_type_from_head(oversized_head), pos, False
    elif buf:
        yield bytes(buf), None, pos, False


def iter_event_records(
    path: Path,
    *,
    start: int = 0,
    stop: int | None = None,
) -> Iterable[tuple[Mapping[str, Any] | None, int]]:
    """从字节偏移扫描相关事件；返回 ``(record, line_end_offset)``。

    所有字节都会被越过，但只有可能携带费用的行才做 JSON 解码，避免旧任务回填时解析数十万条
    ``message_update``。若 ``stop`` 落在追加中的半行，最后半行留给下一次恢复。
    """
    try:
        handle = path.open("rb")
    except FileNotFoundError:
        return
    with handle:
        handle.seek(max(0, start))
        for raw, oversized_type, line_end, complete_line in _iter_bounded_event_lines(handle, stop=stop):
            if raw is None:
                if not complete_line and stop is not None and line_end >= stop:
                    break
                if oversized_type in NON_FATAL_OVERSIZED_EVENT_TYPES:
                    continue
                yield None, line_end
                continue
            if not cost_relevant_event_line(raw):
                continue
            try:
                decoded = json.loads(raw.decode("utf-8"), parse_float=Decimal)
            except (ValueError, UnicodeDecodeError):
                if not complete_line and stop is not None and line_end >= stop:
                    break  # 追加中的半行留给下一次恢复，不制造永久缺口。
                # 只对已经通过费用关键词预筛的行暴露缺口；调用方会记为 unpriced，绝不误报精确总额。
                yield None, line_end
                continue
            if isinstance(decoded, Mapping):
                yield decoded, line_end
            else:
                yield None, line_end


class CostRecorder:
    """任务级实时成本摘要，写失败只记警告，不中断任务。"""

    def __init__(
        self,
        *,
        task_id: str,
        summary_path: Path | str,
        events_path: Path | str,
        now: Callable[[], str] = utc_now,
    ) -> None:
        self.task_id = task_id
        self.summary_path = Path(summary_path)
        self.events_path = Path(events_path)
        self.now = now
        self.accumulator = CostAccumulator()
        self.accounted_offset = 0
        self.source_device: int | None = None
        self.source_inode: int | None = None
        self.runtime_state = RUNTIME_STARTING
        self.errors: list[str] = []
        self.write_failures = 0
        self._load()

    def _load(self) -> None:
        payload = read_cost_summary(self.summary_path)
        if payload is None:
            return
        if payload.get("invalid"):
            self.errors.append("existing cost summary invalid; rebuilding actual costs from events")
            return
        if payload.get("task_id") != self.task_id:
            self.errors.append("existing cost summary task id mismatch; rebuilding actual costs from events")
            return
        try:
            self.accumulator = CostAccumulator.from_payload(payload)
        except ValueError:
            self.errors.append("existing cost summary invalid; rebuilding actual costs from events")
            return
        offset = _non_negative_int(payload.get("accounted_events_offset"))
        if offset is None:
            self.errors.append("existing cost summary lacks a valid event offset; rebuilding from events")
            self.accumulator = CostAccumulator()
            return
        self.accounted_offset = offset
        if self.accounted_offset == 0 and (
            self.accumulator.display_total > 0 or any(self.accumulator.counts.values())
        ):
            self.errors.append("existing cost summary has values without an event offset; rebuilding from events")
            self.accumulator = CostAccumulator()
        source = payload.get("source")
        if isinstance(source, Mapping):
            device = source.get("device")
            inode = source.get("inode")
            self.source_device = device if isinstance(device, int) and not isinstance(device, bool) else None
            self.source_inode = inode if isinstance(inode, int) and not isinstance(inode, bool) else None
        if self.accounted_offset > 0 and (self.source_device is None or self.source_inode is None):
            self.errors.append("existing cost summary lacks event identity; rebuilding from events")
            self.accumulator = CostAccumulator()
            self.accounted_offset = 0

    def prepare(self) -> None:
        device, inode, size = _event_file_identity(self.events_path)
        replaced = (
            self.accounted_offset > size
            or (self.source_device is not None and device is not None and self.source_device != device)
            or (self.source_inode is not None and inode is not None and self.source_inode != inode)
        )
        if replaced:
            self.errors.append("pi-events file changed; rebuilt actual costs from offset 0")
            self.accumulator.reset_event_derived()
            self.accounted_offset = 0
        snapshot_size = size
        for record, line_end in iter_event_records(
            self.events_path, start=self.accounted_offset, stop=snapshot_size
        ):
            if record is None:
                self.accumulator.counts["other_unpriced"] += 1
                self.errors.append("malformed cost-relevant event; total is a lower bound")
            else:
                for cost_event in extract_cost_events(record):
                    self.accumulator.apply(cost_event)
            self.accounted_offset = line_end
        # 即使尾部没有费用事件，也检查点到完整行后的 snapshot；避免每次启动重扫无关事件。
        if snapshot_size:
            try:
                with self.events_path.open("rb") as handle:
                    handle.seek(snapshot_size - 1)
                    if handle.read(1) == b"\n":
                        self.accounted_offset = snapshot_size
            except OSError:
                pass
        self.source_device, self.source_inode, _ = _event_file_identity(self.events_path)
        self.checkpoint(RUNTIME_STARTING)

    def observe(
        self,
        event: CostEvent | Sequence[CostEvent] | None,
        *,
        event_end_offset: int,
    ) -> None:
        if event is None:
            return
        events = [event] if isinstance(event, CostEvent) else [item for item in event if item is not None]
        if not events:
            return
        for item in events:
            self.accumulator.apply(item)
        self.accounted_offset = max(self.accounted_offset, event_end_offset)
        self.checkpoint(self.runtime_state)

    def advance_offset(self, *, event_end_offset: int) -> None:
        """对确认无费用的超大白名单行静默推进偏移，不制造费用缺口。"""
        self.accounted_offset = max(self.accounted_offset, event_end_offset)

    def observe_gap(self, *, event_end_offset: int, warning: str) -> None:
        """记录无法解析的疑似费用事件；只降级精度，不猜金额。"""
        self.accumulator.counts["other_unpriced"] += 1
        self.accounted_offset = max(self.accounted_offset, event_end_offset)
        self.errors.append(warning)
        self.checkpoint(self.runtime_state)

    def checkpoint(self, runtime_state: str, *, accounted_offset: int | None = None) -> bool:
        self.runtime_state = runtime_state
        if accounted_offset is not None:
            self.accounted_offset = max(self.accounted_offset, accounted_offset)
        device, inode, size = _event_file_identity(self.events_path)
        if device is not None:
            self.source_device = device
        if inode is not None:
            self.source_inode = inode
        try:
            payload = self.accumulator.to_payload()
            payload.update(
                {
                    "task_id": self.task_id,
                    "updated_at": self.now(),
                    "runtime_state": runtime_state,
                    "accounted_events_offset": self.accounted_offset,
                    "source": {
                        "file": "pi-events.jsonl",
                        "device": self.source_device,
                        "inode": self.source_inode,
                        "file_size": size,
                    },
                }
            )
            if self.errors:
                payload["warnings"] = list(dict.fromkeys(self.errors))[-20:]
            _write_json_atomic(self.summary_path, payload)
        except Exception as exc:  # noqa: BLE001 - 成本遥测失败不得打断 pi 事件读线程
            self.write_failures += 1
            self.errors.append(f"cost summary write failed: {type(exc).__name__}")
            return False
        return True

    def checkpoint_event_end(self, runtime_state: str) -> bool:
        """在 attempt 边界把恢复偏移推进到当前事件文件末尾。"""
        _, _, size = _event_file_identity(self.events_path)
        return self.checkpoint(runtime_state, accounted_offset=size)


def _legacy_image_estimate(args: Mapping[str, Any], details: Mapping[str, Any]) -> Decimal | None:
    model = details.get("model")
    if model != LEGACY_IMAGE_MODEL:
        return None
    if args.get("has_image"):
        return None  # 参考图输入 token 无历史 usage，拒绝伪造
    quality = args.get("quality")
    if quality not in (None, "auto"):
        return None
    size = args.get("size") or "1024x1024"
    per_image = LEGACY_IMAGE_USD_BY_SIZE.get(str(size))
    if per_image is None:
        return None
    n = args.get("n", 1)
    if isinstance(n, bool) or not isinstance(n, int) or n < 1 or n > 10:
        return None
    return per_image * n


def backfill_task(task_dir: Path | str) -> tuple[dict[str, Any], list[str]]:
    """重建一个历史任务：LLM/新 billing 取实际值，旧生图按受限快照估算。"""
    task = Path(task_dir)
    events_path = task / "evidence" / "pi-events.jsonl"
    accumulator = CostAccumulator()
    starts: dict[str, Mapping[str, Any]] = {}
    estimated_ids: set[str] = set()
    warnings: list[str] = []
    last_offset = 0
    _, _, snapshot_size = _event_file_identity(events_path)
    try:
        handle = events_path.open("rb")
    except OSError as exc:
        raise OSError(f"pi-events unavailable: {type(exc).__name__}") from None
    with handle:
        for raw, oversized_type, line_end, complete_line in _iter_bounded_event_lines(handle, stop=snapshot_size):
            if raw is None:
                if not complete_line and line_end >= snapshot_size:
                    break
                if oversized_type in NON_FATAL_OVERSIZED_EVENT_TYPES:
                    if complete_line:
                        last_offset = line_end
                    continue
                accumulator.counts["other_unpriced"] += 1
                warnings.append(f"oversized cost-relevant event ending at byte {line_end}")
                last_offset = line_end
                continue
            if event_type_from_head(raw) in NON_FATAL_OVERSIZED_EVENT_TYPES or not (
                b"message_end" in raw
                or b"image_generate" in raw
                or (b"tool_execution_end" in raw and (b'"billing"' in raw or b'"billings"' in raw))
            ):
                if complete_line:
                    last_offset = line_end
                continue
            try:
                record = json.loads(raw.decode("utf-8"), parse_float=Decimal)
            except (ValueError, UnicodeDecodeError):
                if not complete_line and line_end >= snapshot_size:
                    break  # 活跃写入或崩溃留下的半行从 line_start 补扫。
                accumulator.counts["other_unpriced"] += 1
                warnings.append(f"malformed cost-relevant event ending at byte {line_end}")
                last_offset = line_end
                continue
            if not isinstance(record, Mapping):
                accumulator.counts["other_unpriced"] += 1
                warnings.append(f"non-object cost-relevant event ending at byte {line_end}")
                last_offset = line_end
                continue
            last_offset = line_end
            if record.get("type") == "tool_execution_start" and record.get("toolName") == "image_generate":
                call_id = record.get("toolCallId")
                args = record.get("args")
                if isinstance(call_id, str) and isinstance(args, Mapping):
                    # 只保留估价所需的非敏感参数；提示词、URL 与原始响应不进入账本状态。
                    starts[call_id] = {
                        "size": args.get("size"),
                        "quality": args.get("quality"),
                        "n": args.get("n", 1),
                        "has_image": bool(args.get("image")),
                    }
                continue
            events = extract_cost_events(record)
            for item in events:
                accumulator.apply(item)
            event = events[0] if events else None
            if record.get("type") == "tool_execution_end" and record.get("toolName") == "image_generate":
                call_id = record.get("toolCallId")
                args = starts.pop(str(call_id), None)
            else:
                call_id = None
                args = None
            if (
                record.get("type") == "tool_execution_end"
                and record.get("toolName") == "image_generate"
                and not bool(record.get("isError"))
                and isinstance(event, CostEvent)
                and event.amount is None
            ):
                result = record.get("result")
                details = result.get("details") if isinstance(result, Mapping) else None
                if isinstance(args, Mapping) and isinstance(details, Mapping):
                    if "billing" not in details:
                        estimate = _legacy_image_estimate(args, details)
                        if estimate is not None:
                            accumulator.add_legacy_image_estimate(estimate)
                            estimated_ids.add(str(call_id))
                        else:
                            warnings.append(f"unestimated legacy image call: {call_id}")
                else:
                    warnings.append(f"unestimated legacy image call: {call_id}")

    accumulator.provenance = {
        "mode": "legacy_backfill",
        "actual": "provider-reported event usage",
        "estimate": {
            "version": LEGACY_ESTIMATE_VERSION,
            "as_of": LEGACY_ESTIMATE_AS_OF,
            "model": LEGACY_IMAGE_MODEL,
            "method": "fixed observed default-quality USD price by requested size",
            "usd_by_size": {key: decimal_text(value) for key, value in LEGACY_IMAGE_USD_BY_SIZE.items()},
            "estimated_calls": len(estimated_ids),
        },
    }
    device, inode, size = _event_file_identity(events_path)
    payload = accumulator.to_payload()
    payload.update(
        {
            "task_id": task.name,
            "updated_at": utc_now(),
            "runtime_state": RUNTIME_BACKFILLED,
            "accounted_events_offset": last_offset,
            "source": {
                "file": "pi-events.jsonl",
                "device": device,
                "inode": inode,
                "file_size": size,
            },
        }
    )
    if warnings:
        payload["warnings"] = warnings[-20:]
    return payload, warnings


def discover_tasks(output_root: Path | str) -> list[Path]:
    root = Path(output_root)
    if not root.is_dir():
        return []
    tasks: list[Path] = []
    for day in sorted(root.iterdir()):
        if not day.is_dir() or not DAY_DIR_RE.fullmatch(day.name):
            continue
        for task in sorted(day.iterdir()):
            if task.is_dir() and TASK_ID_RE.fullmatch(task.name):
                tasks.append(task)
    return tasks


def backfill(output_root: Path | str, *, commit: bool = False) -> dict[str, Any]:
    records: list[dict[str, Any]] = []
    for task in discover_tasks(output_root):
        summary_path = task / "evidence" / COST_SUMMARY_NAME
        if summary_path.exists():
            records.append({"task_id": task.name, "status": "skipped", "reason": "summary-exists"})
            continue
        try:
            payload, warnings = backfill_task(task)
        except OSError as exc:
            records.append({"task_id": task.name, "status": "skipped", "reason": str(exc)})
            continue
        try:
            written = _write_json_new_atomic(summary_path, payload) if commit else False
        except OSError as exc:
            records.append(
                {"task_id": task.name, "status": "skipped", "reason": f"write-failed: {exc}"}
            )
            continue
        records.append(
            {
                "task_id": task.name,
                "status": "written" if written else ("skipped" if commit else "preview"),
                **({"reason": "summary-exists"} if commit and not written else {}),
                "quality": payload["quality"],
                "display_total_usd": payload["display_total_usd"],
                "warnings": len(warnings),
            }
        )
    return {
        "ok": True,
        "command": "backfill",
        "mode": "commit" if commit else "dry-run",
        "output_root": str(output_root),
        "tasks": records,
    }


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="python3 -m pi_factory.costs", description="任务成本摘要与历史回填")
    sub = parser.add_subparsers(dest="command", required=True)
    fill = sub.add_parser("backfill", help="扫描旧事件，实际回填 LLM、估算兼容的旧生图调用")
    fill.add_argument("--output-dir", type=Path, default=None, help="历史费用证据根目录的绝对路径")
    fill.add_argument("--config", type=Path, default=None, help="可选的历史费用目录配置文件")
    mode = fill.add_mutually_exclusive_group()
    mode.add_argument("--dry-run", action="store_true", help="只预览，不写文件（缺省行为）")
    mode.add_argument("--commit", action="store_true", help="实际写入；已有摘要保持不变")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command == "backfill":
        try:
            environment = config.load_environment(args.config)
            output_root = config.resolve_output_root(environment, args.output_dir)
            payload = backfill(output_root, commit=args.commit)
        except (OSError, ValueError) as exc:
            print(json.dumps({"ok": False, "error": f"{type(exc).__name__}: {exc}"}, ensure_ascii=False))
            return 1
        print(json.dumps(payload, ensure_ascii=False, indent=2))
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())

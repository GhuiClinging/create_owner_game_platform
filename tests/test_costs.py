from __future__ import annotations

import io
import json
import tempfile
import unittest
from contextlib import redirect_stdout
from decimal import Decimal
from pathlib import Path
from unittest import mock

from pi_factory import costs


def llm_event(cost: object = 0.25, *, reason: str = "toolUse") -> dict:
    usage = {"cost": {"total": cost}, "totalTokens": 10}
    return {
        "type": "message_end",
        "message": {
            "role": "assistant",
            "model": "demo/model",
            "stopReason": reason,
            "usage": usage,
        },
    }


def image_end(cost: object | None = 0.01, *, call_id: str = "call-1", error: bool = False) -> dict:
    details: dict = {"model": costs.LEGACY_IMAGE_MODEL, "images": [{"path": "/safe/a.png"}]}
    if cost is not None:
        details["billing"] = {
            "schemaVersion": 1,
            "currency": "USD",
            "cost": cost,
            "source": "provider_reported",
            "isByok": False,
        }
    return {
        "type": "tool_execution_end",
        "toolCallId": call_id,
        "toolName": "image_generate",
        "result": {"details": details},
        "isError": error,
    }


def image_batch_end(
    billings: list[dict | None],
    *,
    total: int | None = None,
    call_id: str = "batch-1",
    error: bool = False,
) -> dict:
    resolved_total = len(billings) if total is None else total
    return {
        "type": "tool_execution_end",
        "toolCallId": call_id,
        "toolName": "image_generate_batch",
        "result": {
            "details": {
                "total": resolved_total,
                "succeeded": sum(1 for b in billings if b is not None),
                "failed": max(0, resolved_total - sum(1 for b in billings if b is not None)),
                "model": costs.LEGACY_IMAGE_MODEL,
                "results": [],
                "billings": [b for b in billings if b is not None],
            }
        },
        "isError": error,
    }


def _billing(cost: object, *, currency: str = "USD", source: str = "provider_reported", byok: bool = False) -> dict:
    return {
        "schemaVersion": 1,
        "currency": currency,
        "cost": cost,
        "source": source,
        "isByok": byok,
    }


class CostExtractionTest(unittest.TestCase):
    def test_accumulates_settled_llm_and_image_only(self) -> None:
        acc = costs.CostAccumulator()
        acc.observe({"type": "message_update", "usage": {"cost": {"total": 999}}})
        acc.observe(llm_event("0.123456"))
        acc.observe(image_end("0.00604"))
        self.assertEqual(acc.actual["llm"], Decimal("0.123456"))
        self.assertEqual(acc.actual["image"], Decimal("0.00604"))
        self.assertEqual(acc.actual_total, Decimal("0.129496"))
        self.assertEqual(acc.quality, costs.QUALITY_ACTUAL)
        self.assertEqual(acc.counts["llm_priced"], 1)
        self.assertEqual(acc.counts["image_priced"], 1)

    def test_missing_cost_is_lower_bound_for_success_and_failure(self) -> None:
        acc = costs.CostAccumulator()
        acc.observe(image_end(None, call_id="ok"))
        acc.observe(image_end(None, call_id="failed", error=True))
        self.assertEqual(acc.counts["image_unpriced"], 2)
        self.assertEqual(acc.quality, costs.QUALITY_LOWER_BOUND)

        missing_usage = llm_event()
        missing_usage["message"].pop("usage")
        missing_usage["message"]["stopReason"] = "error"
        acc.observe(missing_usage)
        self.assertEqual(acc.counts["llm_unpriced"], 1)
        acc.observe({"type": "message_end", "message": None})
        self.assertEqual(acc.counts["llm_unpriced"], 2)

    def test_byok_marks_coverage_gap(self) -> None:
        event = image_end(0)
        event["result"]["details"]["billing"]["isByok"] = True
        acc = costs.CostAccumulator()
        acc.observe(event)
        self.assertEqual(acc.counts["image_priced"], 1)
        self.assertEqual(acc.counts["image_unpriced"], 1)
        self.assertEqual(acc.counts["byok"], 1)
        self.assertEqual(acc.quality, costs.QUALITY_LOWER_BOUND)

    def test_billed_local_image_failure_is_still_counted(self) -> None:
        acc = costs.CostAccumulator()
        acc.observe(image_end("0.00604", error=True))
        self.assertEqual(acc.actual["image"], Decimal("0.00604"))
        self.assertEqual(acc.counts["image_priced"], 1)
        self.assertEqual(acc.quality, costs.QUALITY_ACTUAL)

    def test_non_image_tool_billing_is_out_of_scope(self) -> None:
        event = image_end("1")
        event["toolName"] = "web_search"
        acc = costs.CostAccumulator()
        acc.observe(event)
        self.assertEqual(acc.actual_total, Decimal("0"))
        self.assertEqual(acc.counts["other_priced"], 0)

    def test_rejects_negative_nan_and_wrong_currency(self) -> None:
        for raw in (-1, float("nan"), float("inf")):
            with self.subTest(raw=raw):
                event = costs.extract_cost_event(llm_event(raw))
                self.assertIsNotNone(event)
                self.assertIsNone(event.amount)
        wrong = image_end(1)
        wrong["result"]["details"]["billing"]["currency"] = "CNY"
        self.assertIsNone(costs.extract_cost_event(wrong).amount)
        untrusted = image_end(1)
        untrusted["result"]["details"]["billing"]["source"] = "estimate"
        acc = costs.CostAccumulator()
        acc.observe(untrusted)
        self.assertEqual(acc.counts["image_unpriced"], 1)
        self.assertEqual(acc.counts["byok"], 0)
        wrong_schema = image_end(1)
        wrong_schema["result"]["details"]["billing"]["schemaVersion"] = 2
        self.assertIsNone(costs.extract_cost_event(wrong_schema).amount)

    def test_payload_round_trip_uses_decimal_strings(self) -> None:
        acc = costs.CostAccumulator()
        acc.observe(llm_event(0.1))
        payload = acc.to_payload()
        self.assertEqual(payload["actual_usd"]["llm"], "0.1")
        restored = costs.CostAccumulator.from_payload(payload)
        self.assertEqual(restored.actual["llm"], Decimal("0.1"))

    def test_aggregate_missing_attempt_becomes_lower_bound(self) -> None:
        acc = costs.CostAccumulator()
        acc.observe(llm_event("0.5"))
        merged = costs.aggregate_cost_payloads([acc.to_payload(), None])
        self.assertIsNotNone(merged)
        self.assertEqual(merged["quality"], costs.QUALITY_LOWER_BOUND)
        self.assertEqual(merged["actual_usd"]["total"], "0.5")

    def test_image_generate_batch_all_succeeded_matches_single_sum(self) -> None:
        batch = image_batch_end([_billing("0.00604")] * 4, total=4)
        batch_acc = costs.CostAccumulator()
        batch_acc.observe(batch)

        single_acc = costs.CostAccumulator()
        for idx in range(4):
            single_acc.observe(image_end("0.00604", call_id=f"s-{idx}"))

        self.assertEqual(batch_acc.actual["image"], Decimal("0.02416"))
        self.assertEqual(batch_acc.actual["image"], single_acc.actual["image"])
        self.assertEqual(batch_acc.counts["image_priced"], 4)
        self.assertEqual(batch_acc.counts["image_unpriced"], 0)
        self.assertEqual(batch_acc.quality, costs.QUALITY_ACTUAL)

    def test_image_generate_batch_three_ok_one_billed_failure_counts_all_four(self) -> None:
        # 3 张成功 + 1 张本地落盘失败但 provider 已扣费（billingForError 保留）
        batch = image_batch_end(
            [_billing("0.00604"), _billing("0.00604"), _billing("0.00604"), _billing("0.00490")],
            total=4,
            error=False,
        )
        acc = costs.CostAccumulator()
        acc.observe(batch)
        self.assertEqual(acc.actual["image"], Decimal("0.02302"))
        self.assertEqual(acc.counts["image_priced"], 4)
        self.assertEqual(acc.counts["image_unpriced"], 0)
        self.assertEqual(acc.quality, costs.QUALITY_ACTUAL)

    def test_image_generate_batch_missing_billings_records_unpriced_gap(self) -> None:
        # total=4 但只回来 2 条 billing，缺失的 2 条必须补记 image_unpriced 降级为 lower_bound
        batch = image_batch_end([_billing("0.00604"), _billing("0.00604")], total=4)
        acc = costs.CostAccumulator()
        acc.observe(batch)
        self.assertEqual(acc.actual["image"], Decimal("0.01208"))
        self.assertEqual(acc.counts["image_priced"], 2)
        self.assertEqual(acc.counts["image_unpriced"], 2)
        self.assertEqual(acc.quality, costs.QUALITY_LOWER_BOUND)

        # details.billings 缺失或无效时也要标记缺口
        missing_details = {
            "type": "tool_execution_end",
            "toolCallId": "batch-missing",
            "toolName": "image_generate_batch",
            "result": {"details": {}},
            "isError": True,
        }
        acc2 = costs.CostAccumulator()
        acc2.observe(missing_details)
        self.assertEqual(acc2.counts["image_unpriced"], 1)
        self.assertEqual(acc2.quality, costs.QUALITY_LOWER_BOUND)

    def test_image_generate_batch_live_recorder_prepare_and_backfill(self) -> None:
        batch = image_batch_end([_billing("0.005"), _billing("0.007"), _billing("0.003")], total=3)
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "task1"
            (root / "evidence").mkdir(parents=True)
            events_path = root / "evidence/pi-events.jsonl"
            summary_path = root / "evidence/cost-summary.json"
            raw_line = json.dumps(batch).encode("utf-8") + b"\n"
            events_path.write_bytes(raw_line)

            # 1) CostRecorder.prepare 增量恢复路径
            rec = costs.CostRecorder(task_id="task1", summary_path=summary_path, events_path=events_path)
            rec.prepare()
            self.assertEqual(rec.accumulator.actual["image"], Decimal("0.015"))
            self.assertEqual(rec.accumulator.counts["image_priced"], 3)
            self.assertEqual(rec.accumulator.quality, costs.QUALITY_ACTUAL)

            # 2) CostRecorder.observe 实时事件路径（接收 list[CostEvent]）
            rec2 = costs.CostRecorder(
                task_id="task1",
                summary_path=root / "evidence/live-summary.json",
                events_path=events_path,
            )
            rec2.observe(costs.extract_cost_events(batch), event_end_offset=len(raw_line))
            self.assertEqual(rec2.accumulator.actual["image"], Decimal("0.015"))
            self.assertEqual(rec2.accumulator.counts["image_priced"], 3)

            # 3) backfill_task 历史重算路径
            payload, warnings = costs.backfill_task(root)
            self.assertEqual(Decimal(payload["actual_usd"]["image"]), Decimal("0.015"))
            self.assertEqual(payload["counts"]["image_priced"], 3)
            self.assertEqual(payload["quality"], costs.QUALITY_ACTUAL)
            self.assertEqual(warnings, [])


class CostRecorderTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.root = Path(tmp.name)
        self.events = self.root / "pi-events.jsonl"
        self.summary = self.root / "cost-summary.json"

    def _append(self, *records: dict) -> None:
        with self.events.open("ab") as handle:
            for record in records:
                handle.write(json.dumps(record).encode() + b"\n")

    def test_prepare_recovers_tail_once(self) -> None:
        self._append(llm_event("0.2"))
        first = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        first.prepare()
        self.assertEqual(first.accumulator.actual_total, Decimal("0.2"))
        first.checkpoint(costs.RUNTIME_SETTLED, accounted_offset=self.events.stat().st_size)

        self._append(image_end("0.01"))  # 模拟事件已落盘、摘要未来得及更新即崩溃
        second = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        second.prepare()
        self.assertEqual(second.accumulator.actual_total, Decimal("0.21"))
        third = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        third.prepare()
        self.assertEqual(third.accumulator.actual_total, Decimal("0.21"))  # offset 防重复

    def test_replaced_event_file_rebuilds_actual(self) -> None:
        self._append(llm_event("0.2"))
        recorder = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        recorder.prepare()
        replacement = self.root / "new.jsonl"
        replacement.write_text(json.dumps(llm_event("0.4")) + "\n", encoding="utf-8")
        replacement.replace(self.events)
        rebuilt = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        rebuilt.prepare()
        self.assertEqual(rebuilt.accumulator.actual_total, Decimal("0.4"))
        self.assertTrue(any("changed" in item for item in rebuilt.errors))

    def test_partial_cost_line_is_left_for_next_recovery(self) -> None:
        encoded = json.dumps(llm_event("0.2")).encode()
        split = len(encoded) // 2
        self.events.write_bytes(encoded[:split])
        first = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        first.prepare()
        self.assertEqual(first.accounted_offset, 0)
        self.assertEqual(first.accumulator.unpriced_total, 0)

        with self.events.open("ab") as handle:
            handle.write(encoded[split:] + b"\n")
        second = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        second.prepare()
        self.assertEqual(second.accumulator.actual_total, Decimal("0.2"))
        self.assertEqual(second.accumulator.unpriced_total, 0)

    def test_malformed_complete_cost_line_marks_lower_bound_once(self) -> None:
        self.events.write_bytes(b'{"type":"message_end",broken}\n')
        first = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        first.prepare()
        self.assertEqual(first.accumulator.quality, costs.QUALITY_LOWER_BOUND)
        self.assertEqual(first.accumulator.counts["other_unpriced"], 1)
        second = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        second.prepare()
        self.assertEqual(second.accumulator.counts["other_unpriced"], 1)

    def test_summary_without_offset_rebuilds_instead_of_double_counting(self) -> None:
        self._append(llm_event("0.2"))
        stale = costs.CostAccumulator()
        stale.actual["llm"] = Decimal("9")
        payload = stale.to_payload()
        payload["task_id"] = "demo000000000"
        self.summary.write_text(json.dumps(payload), encoding="utf-8")
        recorder = costs.CostRecorder(
            task_id="demo000000000", summary_path=self.summary, events_path=self.events
        )
        recorder.prepare()
        self.assertEqual(recorder.accumulator.actual_total, Decimal("0.2"))
        self.assertTrue(any("invalid" in warning or "offset" in warning for warning in recorder.errors))

    def test_write_failure_is_nonfatal(self) -> None:
        recorder = costs.CostRecorder(task_id="demo000000000", summary_path=self.summary, events_path=self.events)
        for error in (OSError("disk"), TypeError("serialization")):
            with self.subTest(error=type(error).__name__):
                with mock.patch.object(costs, "_write_json_atomic", side_effect=error):
                    self.assertFalse(recorder.checkpoint(costs.RUNTIME_RUNNING))
        self.assertEqual(recorder.write_failures, 2)


class LegacyBackfillTest(unittest.TestCase):
    def setUp(self) -> None:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.output = Path(tmp.name) / "output"
        self.task = self.output / "26-10-15" / "demogame000000"
        (self.task / "evidence").mkdir(parents=True)

    def _write_events(self, *, quality: str | None = None) -> None:
        args = {
            "prompt": "a" * 80,
            "size": "1024x1024",
            "filename": "demo",
        }
        if quality is not None:
            args["quality"] = quality
        records = [
            llm_event("1.25"),
            {
                "type": "tool_execution_start",
                "toolCallId": "img-1",
                "toolName": "image_generate",
                "args": args,
            },
            image_end(None, call_id="img-1"),
        ]
        (self.task / "evidence" / "pi-events.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in records), encoding="utf-8"
        )

    def test_backfill_actual_llm_plus_estimated_image(self) -> None:
        self._write_events()
        payload, warnings = costs.backfill_task(self.task)
        expected = costs.LEGACY_IMAGE_USD_BY_SIZE["1024x1024"]
        self.assertEqual(Decimal(payload["actual_usd"]["llm"]), Decimal("1.25"))
        self.assertEqual(Decimal(payload["estimated_usd"]["image"]), expected)
        self.assertEqual(payload["quality"], costs.QUALITY_ESTIMATED)
        self.assertEqual(warnings, [])
        self.assertNotIn("a" * 40, json.dumps(payload))

    def test_backfill_does_not_estimate_rejected_billing(self) -> None:
        args = {"prompt": "a" * 80, "size": "1024x1024", "filename": "demo"}
        rejected = image_end(1, call_id="img-1")
        rejected["result"]["details"]["billing"]["currency"] = "CNY"
        records = [
            llm_event("1.25"),
            {
                "type": "tool_execution_start",
                "toolCallId": "img-1",
                "toolName": "image_generate",
                "args": args,
            },
            rejected,
        ]
        (self.task / "evidence" / "pi-events.jsonl").write_text(
            "".join(json.dumps(item) + "\n" for item in records), encoding="utf-8"
        )
        payload, warnings = costs.backfill_task(self.task)
        self.assertEqual(payload["quality"], costs.QUALITY_LOWER_BOUND)
        self.assertEqual(payload["estimated_usd"]["total"], "0")
        self.assertEqual(payload["counts"]["image_unpriced"], 1)
        self.assertEqual(payload["provenance"]["estimate"]["estimated_calls"], 0)
        self.assertEqual(warnings, [])

    def test_observed_price_snapshot_is_fixed_by_size(self) -> None:
        details = {"model": costs.LEGACY_IMAGE_MODEL}
        self.assertEqual(
            costs._legacy_image_estimate(
                {"size": "1024x1024", "quality": "auto", "n": 1, "has_image": False}, details
            ),
            Decimal("0.00604"),
        )
        self.assertEqual(
            costs._legacy_image_estimate(
                {"size": "1536x1024", "quality": "auto", "n": 2, "has_image": False}, details
            ),
            Decimal("0.00980"),
        )

    def test_unknown_quality_stays_lower_bound(self) -> None:
        self._write_events(quality="high")
        payload, warnings = costs.backfill_task(self.task)
        self.assertEqual(payload["quality"], costs.QUALITY_LOWER_BOUND)
        self.assertEqual(payload["estimated_usd"]["total"], "0")
        self.assertEqual(len(warnings), 1)

    def test_backfill_defers_trailing_partial_cost_event(self) -> None:
        event = json.dumps(llm_event("0.5")).encode()
        path = self.task / "evidence" / "pi-events.jsonl"
        path.write_bytes(event[: len(event) // 2])
        payload, warnings = costs.backfill_task(self.task)
        self.assertEqual(payload["accounted_events_offset"], 0)
        self.assertEqual(payload["actual_usd"]["total"], "0")
        self.assertEqual(warnings, [])

    def test_commit_is_idempotent(self) -> None:
        self._write_events()
        first = costs.backfill(self.output, commit=True)
        self.assertEqual(first["tasks"][0]["status"], "written")
        path = self.task / "evidence" / costs.COST_SUMMARY_NAME
        before = path.read_bytes()
        second = costs.backfill(self.output, commit=True)
        self.assertEqual(second["tasks"][0]["status"], "skipped")
        self.assertEqual(path.read_bytes(), before)

    def test_commit_write_failure_skips_task_and_continues(self) -> None:
        self._write_events()
        second = self.output / "26-10-15" / "demogame000001"
        (second / "evidence").mkdir(parents=True)
        (second / "evidence" / "pi-events.jsonl").write_bytes(
            (self.task / "evidence" / "pi-events.jsonl").read_bytes()
        )
        with mock.patch.object(
            costs, "_write_json_new_atomic", side_effect=[OSError("disk full"), True]
        ):
            report = costs.backfill(self.output, commit=True)
        self.assertEqual([record["status"] for record in report["tasks"]], ["skipped", "written"])
        self.assertIn("write-failed", report["tasks"][0]["reason"])
        self.assertNotIn("reason", report["tasks"][1])

    def test_dry_run_never_writes(self) -> None:
        self._write_events()
        preview = costs.backfill(self.output, commit=False)
        self.assertEqual(preview["tasks"][0]["status"], "preview")
        self.assertFalse((self.task / "evidence" / costs.COST_SUMMARY_NAME).exists())

    def test_cli_accepts_explicit_dry_run(self) -> None:
        self._write_events()
        config_path = self.output.parent / "environment.json"
        config_path.write_text(json.dumps({"workspace": {"output": str(self.output)}}), encoding="utf-8")
        stdout = io.StringIO()
        with redirect_stdout(stdout):
            code = costs.main(["backfill", "--dry-run", "--config", str(config_path)])
        self.assertEqual(code, 0)
        self.assertEqual(json.loads(stdout.getvalue())["mode"], "dry-run")
        self.assertFalse((self.task / "evidence" / costs.COST_SUMMARY_NAME).exists())


if __name__ == "__main__":
    unittest.main()

"""火险等级复评领域服务。

复评入口以「复评气象报表里的观测编号」选择证据：
- 发起复评时受理一份气象报表（report_no），候选证据只能来自该报表的固定清单；
- 已受理（accepted/待确认）的复评，可按原观测编号发现重测更正及原用途；
- 复评确认后，可凭复评编号/报表编号取回采用读数与观测时间；
- 读数更正保留原值（baseline_readings 与更正台账），已使用的原值仍可追溯。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.journal_store import journal_store
from app.services.weather_report import weather_report_service

REVIEW_TABLE = "fire_risk_reviews"
OBS_TABLE = "weather_observations"
CORRECTION_TABLE = "observation_corrections"
REPORT_TABLE = "report_sessions"

REVIEW_STATUSES = ("accepted", "evidence_submitted", "confirmed")
STATUS_LABELS = {
    "accepted": "已受理",
    "evidence_submitted": "证据已提交",
    "confirmed": "已确认",
}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class FireRiskReviewService:
    # ---- 发起复评（受理报表） ----------------------------------------
    def start_review(
        self,
        *,
        report_no: str,
        fire_risk_id: int | None = None,
        review_no: str | None = None,
        remark: str | None = None,
    ) -> tuple[dict[str, Any] | None, str]:
        report = weather_report_service.get_report(report_no)
        if report is None:
            return None, f"报表编号 {report_no} 不存在，无法发起火险复评"
        candidates = weather_report_service.get_report_payload(report_no)[1]
        if not candidates:
            return None, "该报表没有可用的气象观测证据"
        with journal_store.edit(REVIEW_TABLE) as rows:
            if review_no and any(row["review_no"] == review_no for row in rows):
                return None, f"复评编号 {review_no} 已存在"
            if not review_no:
                review_no = self._next_review_no(rows)
            record = {
                "review_no": review_no,
                "fire_risk_id": fire_risk_id,
                "report_no": report_no,
                "station": report["station"],
                "status": "accepted",
                "selected_obs_no": None,
                "evidence_readings": None,
                "baseline_readings": None,
                "observed_at": None,
                "submitted_at": None,
                "confirmed_at": None,
                "created_at": _now(),
                "updated_at": _now(),
                "remark": remark or "",
                "candidate_obs_nos": list(report["snapshot_obs_nos"]),
            }
            rows.append(record)
        self._mark_review_purpose(report_no)
        return record, "火险复评已受理，请按观测编号选择证据"

    # ---- 提交证据选择 -------------------------------------------------
    def submit_evidence(
        self, review_no: str, obs_no: str
    ) -> tuple[dict[str, Any] | None, str]:
        obs_no = (obs_no or "").strip()
        with journal_store.edit(REVIEW_TABLE) as rows:
            record = next((row for row in rows if row["review_no"] == review_no), None)
            if record is None:
                return None, f"复评编号 {review_no} 不存在"
            if record["status"] == "confirmed":
                return None, "复评已确认，证据不可再变更"
            report = weather_report_service.get_report(record["report_no"])
            if report is None or obs_no not in report["snapshot_obs_nos"]:
                return None, "观测编号不属于本次复评受理的气象报表，不能作为证据"
            obs = weather_report_service.get_observation(obs_no)
            if obs is None or obs["station"] != record["station"]:
                return None, "观测证据与复评站点不一致"
            record["selected_obs_no"] = obs_no
            # 采用当前读数；原值另存，后续更正也不覆盖这里的基线。
            record["evidence_readings"] = dict(obs["readings"])
            record["baseline_readings"] = dict(obs.get("baseline_readings", obs["readings"]))
            record["observed_at"] = obs["observed_at"]
            record["status"] = "evidence_submitted"
            record["submitted_at"] = _now()
            record["updated_at"] = _now()
        return record, "证据选择已提交，等待复评确认"

    # ---- 复评确认 -----------------------------------------------------
    def confirm_review(self, review_no: str) -> tuple[dict[str, Any] | None, str]:
        with journal_store.edit(REVIEW_TABLE) as rows:
            record = next((row for row in rows if row["review_no"] == review_no), None)
            if record is None:
                return None, f"复评编号 {review_no} 不存在"
            if record["status"] == "accepted":
                return None, "尚未提交证据选择，无法确认所用测报"
            if record["status"] == "confirmed":
                return record, "复评已确认"
            record["status"] = "confirmed"
            record["confirmed_at"] = _now()
            record["updated_at"] = _now()
        return record, "复评确认完成，采用读数与观测时间已固定"

    # ---- 维护员更正读数（重测更正） -----------------------------------
    def correct_reading(
        self,
        *,
        obs_no: str,
        field: str,
        new_value: str,
        corrected_by: str = "维护员",
        reason: str = "",
    ) -> tuple[dict[str, Any] | None, str]:
        obs_no = (obs_no or "").strip()
        field = (field or "").strip()
        new_value = (new_value or "").strip()
        if not field or not new_value:
            return None, "更正字段与新读数不能为空"
        with journal_store.edit(OBS_TABLE) as obs_rows:
            obs = next((row for row in obs_rows if row["obs_no"] == obs_no), None)
            if obs is None:
                return None, f"观测编号 {obs_no} 不存在"
            if field not in obs["readings"]:
                return None, f"观测 {obs_no} 没有字段「{field}」"
            old_value = obs["readings"][field]
            if old_value == new_value:
                return None, "新读数与现值一致，无需更正"
            obs["readings"][field] = new_value
            if field not in obs.setdefault("corrected_fields", []):
                obs["corrected_fields"].append(field)
            obs["last_corrected_at"] = _now()
        correction_id = self._append_correction(
            obs_no=obs_no, field=field, old_value=old_value, new_value=new_value,
            corrected_by=corrected_by, reason=reason,
        )
        return self.get_observation_trace(obs_no), f"读数已更正（更正记录 {correction_id}），原值保留可追溯"

    # ---- 查询：按编号取回采用读数与观测时间 ---------------------------
    def get_review(self, review_no: str) -> dict[str, Any] | None:
        return journal_store.find(REVIEW_TABLE, "review_no", review_no.strip())

    def get_review_by_report(self, report_no: str) -> dict[str, Any] | None:
        return next(
            (row for row in journal_store.all_rows(REVIEW_TABLE)
             if row["report_no"] == report_no.strip()),
            None,
        )

    def list_reviews(self, *, status: str | None = None) -> list[dict[str, Any]]:
        rows = journal_store.all_rows(REVIEW_TABLE)
        if status:
            rows = [row for row in rows if row["status"] == status.strip()]
        return sorted(rows, key=lambda row: row["created_at"])

    # ---- 查询：观测凭据全量追溯 --------------------------------------
    def get_observation_trace(self, obs_no: str) -> dict[str, Any] | None:
        """按观测编号汇总：当前读数、原始读数、更正台账、原用途、关联复评。"""
        obs_no = obs_no.strip()
        obs = weather_report_service.get_observation(obs_no)
        if obs is None:
            return None
        corrections = [
            row for row in journal_store.all_rows(CORRECTION_TABLE)
            if row["obs_no"] == obs_no
        ]
        reviews = [
            {
                "review_no": row["review_no"],
                "status": row["status"],
                "status_label": STATUS_LABELS.get(row["status"], row["status"]),
                "report_no": row["report_no"],
                "selected": row.get("selected_obs_no") == obs_no,
                "evidence_readings": row.get("evidence_readings"),
                "baseline_readings": row.get("baseline_readings"),
                "observed_at": row.get("observed_at"),
            }
            for row in journal_store.all_rows(REVIEW_TABLE)
            if row.get("selected_obs_no") == obs_no or obs_no in row.get("candidate_obs_nos", [])
        ]
        reports = [
            row for row in journal_store.all_rows(REPORT_TABLE)
            if obs_no in row.get("snapshot_obs_nos", [])
        ]
        return {
            "obs_no": obs["obs_no"],
            "station": obs["station"],
            "observed_at": obs["observed_at"],
            "readings": obs["readings"],
            "baseline_readings": obs.get("baseline_readings", obs["readings"]),
            "corrected_fields": obs.get("corrected_fields", []),
            "last_corrected_at": obs.get("last_corrected_at"),
            "purposes": obs.get("purposes", []),
            "source_report_no": obs.get("source_report_no"),
            "corrections": corrections,
            "reviews": reviews,
            "reports": [
                {"report_no": row["report_no"], "station": row["station"],
                 "purpose": row["purpose"], "status": row["status"]}
                for row in reports
            ],
        }

    # ---- 内部辅助 -----------------------------------------------------
    def _append_correction(self, **record: Any) -> int:
        with journal_store.edit(CORRECTION_TABLE) as rows:
            new_id = max((int(row.get("id", 0)) for row in rows), default=0) + 1
            payload = {"id": new_id, "corrected_at": _now(), **record}
            rows.append(payload)
            return new_id

    def _mark_review_purpose(self, report_no: str) -> None:
        report = weather_report_service.get_report(report_no)
        if report is None:
            return
        with journal_store.edit(OBS_TABLE) as rows:
            for obs in rows:
                if obs["obs_no"] in report["snapshot_obs_nos"]:
                    purposes = obs.setdefault("purposes", [])
                    if "fire_risk_review" not in purposes:
                        purposes.append("fire_risk_review")

    @staticmethod
    def _next_review_no(rows: list[dict[str, Any]]) -> str:
        prefix = "FRV-" + datetime.now().strftime("%Y%m%d") + "-"
        serial = sum(1 for row in rows if row["review_no"].startswith(prefix)) + 1
        return f"{prefix}{serial:02d}"


fire_risk_review_service = FireRiskReviewService()

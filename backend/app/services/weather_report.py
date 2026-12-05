"""气象报表下载领域服务。

一次报表下载对应一个 report_no：
- 下载未完成时为 suspended（挂起），完成后为 completed；
- 挂起后按 report_no 回接，回接取到的仍是同一份候选观测（snapshot_obs_nos），
  按站点隔离，不会混入别站记录；
- 同一份报表可同时服务火险复评与出表，用途记录在 purpose / 观测的 purposes 上。
"""
from __future__ import annotations

from datetime import datetime
from typing import Any

from app.journal_store import journal_store
from app.services.station_condition import normalize_station_condition

REPORT_TABLE = "report_sessions"
OBS_TABLE = "weather_observations"
PURPOSES = ("fire_risk_review", "report_export")
PURPOSE_LABELS = {"fire_risk_review": "火险复评", "report_export": "出表"}


def _now() -> str:
    return datetime.now().strftime("%Y-%m-%d %H:%M:%S")


class WeatherReportService:
    # ---- 观测备查材料 -------------------------------------------------
    def list_observations(
        self, *, station: str | None = None, obs_no: str | None = None
    ) -> list[dict[str, Any]]:
        rows = journal_store.all_rows(OBS_TABLE)
        station = normalize_station_condition(station)
        if station:
            rows = [
                row for row in rows
                if station.casefold() in str(row.get("station", "")).casefold()
            ]
        if obs_no:
            rows = [row for row in rows if row.get("obs_no") == obs_no.strip()]
        return sorted(rows, key=lambda row: (row["station"], row["observed_at"], row["obs_no"]))

    def get_observation(self, obs_no: str) -> dict[str, Any] | None:
        return journal_store.find(OBS_TABLE, "obs_no", obs_no.strip())

    # ---- 报表下载 -----------------------------------------------------
    def start_download(
        self, *, station: str, purpose: str, report_no: str | None = None
    ) -> tuple[dict[str, Any] | None, str]:
        station = normalize_station_condition(station)
        if not station:
            return None, "缺少站点条件，无法发起气象报表下载"
        if purpose not in PURPOSES:
            return None, f"报表用途「{purpose}」不支持"
        candidates = self.list_observations(station=station)
        if not candidates:
            return None, f"气象站「{station}」没有可下载的观测备查材料"
        with journal_store.edit(REPORT_TABLE) as rows:
            if report_no:
                existed = next((row for row in rows if row["report_no"] == report_no), None)
                if existed is not None:
                    return None, f"报表编号 {report_no} 已存在"
            else:
                report_no = self._next_report_no(rows, station)
            obs_nos = [row["obs_no"] for row in candidates]
            record = {
                "report_no": report_no,
                "station": station,
                "purpose": purpose,
                "status": "suspended",
                "obs_nos": list(obs_nos),
                # 候选观测在首次下载时固定，回接只按这份清单核对，不混入别站。
                "snapshot_obs_nos": list(obs_nos),
                "created_at": _now(),
                "completed_at": None,
                "last_resumed_at": None,
                "resume_count": 0,
            }
            rows.append(record)
        for obs in candidates:
            self._mark_purpose(obs["obs_no"], purpose, record["report_no"])
        return record, "气象报表下载已发起，完整回包挂起"

    def resume_download(self, report_no: str) -> tuple[dict[str, Any] | None, str, list[dict[str, Any]]]:
        """回接挂起的报表：按首次固定的候选清单取回同一份观测。"""
        with journal_store.edit(REPORT_TABLE) as rows:
            record = next((row for row in rows if row["report_no"] == report_no), None)
            if record is None:
                return None, f"报表编号 {report_no} 不存在或已归档", []
            if record["status"] == "completed":
                payload = self._payload(record)
                return record, "报表此前已下载完成，回包可直接复用", payload
            record["resume_count"] += 1
            record["last_resumed_at"] = _now()
            record["status"] = "completed"
            record["completed_at"] = _now()
            payload = self._payload(record)
        return record, "报表回接完成，候选观测与首次下载一致", payload

    def get_report(self, report_no: str) -> dict[str, Any] | None:
        record = journal_store.find(REPORT_TABLE, "report_no", report_no.strip())
        return record

    def get_report_payload(self, report_no: str) -> tuple[dict[str, Any] | None, list[dict[str, Any]]]:
        record = self.get_report(report_no)
        if record is None:
            return None, []
        return record, self._payload(record)

    def list_reports(self, *, station: str | None = None) -> list[dict[str, Any]]:
        rows = journal_store.all_rows(REPORT_TABLE)
        station = normalize_station_condition(station)
        if station:
            rows = [
                row for row in rows
                if station.casefold() in str(row.get("station", "")).casefold()
            ]
        return sorted(rows, key=lambda row: row["created_at"])

    def _payload(self, record: dict[str, Any]) -> list[dict[str, Any]]:
        """按报表首次固定的候选清单组装回包，并校验站点隔离。"""
        payload: list[dict[str, Any]] = []
        for obs_no in record["snapshot_obs_nos"]:
            obs = self.get_observation(obs_no)
            if obs is None:
                continue
            if obs["station"] != record["station"]:
                # 同一次下载中断后再次取得的报表不能混入别站。
                continue
            payload.append(obs)
        return payload

    def _mark_purpose(self, obs_no: str, purpose: str, report_no: str) -> None:
        with journal_store.edit(OBS_TABLE) as rows:
            obs = next((row for row in rows if row["obs_no"] == obs_no), None)
            if obs is None:
                return
            purposes = obs.setdefault("purposes", [])
            if purpose not in purposes:
                purposes.append(purpose)
            obs["source_report_no"] = report_no

    @staticmethod
    def _next_report_no(rows: list[dict[str, Any]], station: str) -> str:
        prefix = "RPT-" + datetime.now().strftime("%Y%m%d") + "-"
        serial = sum(1 for row in rows if row["report_no"].startswith(prefix)) + 1
        return f"{prefix}{serial:02d}"


weather_report_service = WeatherReportService()

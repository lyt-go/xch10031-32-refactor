"""气象站监测领域服务：字段、状态和动作来自业务配置，数据处理骨架由基类复用。

站点条件（按「监测站点」检索）的解释收拢在 station_condition 模块，
气象站列表与气象出表共用同一份口径，避免两处各写一遍。
"""
from __future__ import annotations

from typing import Any

from app.services.base import BaseModuleService
from app.services.station_condition import (
    STATION_FIELD,
    apply_station_condition,
    normalize_station_condition,
)


class WeatherStationService(BaseModuleService):
    MODULE = "weather_station"
    ENTITY = "气象数据"
    OPERATION_TERM = "采集数据"
    ACTION_HOLD = None
    LIST_FIELDS = ["监测站点", "气温", "风速", "风向", "相对湿度", "降水量", "监测时间", "备注说明"]
    REQUIRED_FIELDS = ["监测站点", "气温", "风速"]
    STATUS_ORDER = ["已采集", "数据正常", "传感器故障", "已修复"]
    ACTION_RULES = {"采集数据": "数据正常", "记录正常": "传感器故障", "故障报修": "已修复", "修复确认": "已采集"}
    NEGATIVE_ACTIONS = []

    def list_entries(
        self,
        *,
        filters: dict[str, str] | None = None,
        keyword: str | None = None,
        status: str | None = None,
        page: int = 1,
        size: int = 20,
    ) -> tuple[list[dict[str, Any]], int]:
        rows = list(self._sorted_rows())
        station_condition = ""
        for field, expected in (filters or {}).items():
            if field == STATION_FIELD:
                # 站点条件走统一口径（去前后空格、包含匹配），列表与出表一致。
                station_condition = normalize_station_condition(expected)
                continue
            if field in self.LIST_FIELDS:
                rows = [
                    row for row in rows
                    if expected.casefold() in str(row.get(field, "")).casefold()
                ]
        if station_condition:
            rows = apply_station_condition(rows, station_condition)
        if keyword and self.LIST_FIELDS:
            field = self.LIST_FIELDS[0]
            rows = [row for row in rows if keyword.casefold() in str(row.get(field, "")).casefold()]
        if status:
            rows = [row for row in rows if row.get("status") == status]
        total = len(rows)
        start = (page - 1) * size
        return rows[start:start + size], total

    def _sorted_rows(self) -> list[dict[str, Any]]:
        """气象台账原页顺序：按记录 id 升序，保持既有页面不变。"""
        return sorted(self.store_rows(), key=lambda row: int(row.get("id", 0)))

    def store_rows(self) -> list[dict[str, Any]]:
        from app.store import store
        return store.rows(self.MODULE)

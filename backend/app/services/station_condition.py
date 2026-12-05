"""站点条件的唯一口径。

气象站列表检索与气象出表（CSV 导出）共用同一份站点条件解释，
避免两处各写一遍筛选逻辑。沿用旧检索行为：
- 条件值先去前后空格（带前后空格的输入与旧版检索结果一致）；
- 在「监测站点」字段上做大小写不敏感的包含匹配；
- 空条件不过滤。
"""
from __future__ import annotations

from typing import Any

STATION_FIELD = "监测站点"


def normalize_station_condition(condition: str | None) -> str:
    """规范化站点条件：仅去除首尾空格，保留内部空格，大小写不敏感在匹配时处理。"""
    if condition is None:
        return ""
    return condition.strip()


def match_station(row: dict[str, Any], condition: str | None) -> bool:
    """判断一条气象记录是否满足站点条件。空条件视为全部命中。"""
    expected = normalize_station_condition(condition)
    if not expected:
        return True
    return expected.casefold() in str(row.get(STATION_FIELD, "")).casefold()


def apply_station_condition(
    rows: list[dict[str, Any]], condition: str | None
) -> list[dict[str, Any]]:
    """按站点条件过滤气象记录，列表与出表共用。"""
    return [row for row in rows if match_station(row, condition)]

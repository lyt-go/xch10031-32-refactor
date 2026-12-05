"""业务路由汇总：所有模块共用一套资源路由，由领域服务完成分派。"""
from __future__ import annotations

from app.routers import dashboard, resource, weather_review

# weather_review 的固定路径必须排在 resource 的 /api/{module} 动态路由之前，
# 否则 /api/weather/... 会被当成模块路径抢先匹配。
ROUTERS = [dashboard, weather_review, resource]

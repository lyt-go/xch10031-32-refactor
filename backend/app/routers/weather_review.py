"""气象报表下载与火险复评接口。

与通用资源路由分开注册，路径前缀固定，避免被 /api/{module} 动态路由抢占。
"""
from __future__ import annotations

from typing import Any

from fastapi import APIRouter, HTTPException
from pydantic import BaseModel, Field

from app.services.fire_risk_review import (
    STATUS_LABELS,
    fire_risk_review_service,
)
from app.services.weather_report import PURPOSE_LABELS, weather_report_service

router = APIRouter(prefix="/api/weather", tags=["气象报表与火险复评"])


class ReportStartPayload(BaseModel):
    station: str
    purpose: str = "fire_risk_review"
    report_no: str | None = None


class ResumePayload(BaseModel):
    report_no: str


class ReviewStartPayload(BaseModel):
    report_no: str
    fire_risk_id: int | None = None
    review_no: str | None = None
    remark: str | None = None


class EvidencePayload(BaseModel):
    obs_no: str


class CorrectionPayload(BaseModel):
    obs_no: str
    field: str
    new_value: str
    corrected_by: str = "维护员"
    reason: str = ""


def _ok(message: str, **extra: Any) -> dict[str, Any]:
    return {"ok": True, "message": message, **extra}


def _fail(message: str) -> None:
    raise HTTPException(status_code=400, detail=message)


# ---- 气象观测备查材料 -----------------------------------------------------
@router.get("/observations")
def list_observations(station: str | None = None, obs_no: str | None = None) -> dict[str, Any]:
    """气象备查材料：可按站点条件（沿用旧检索的去空格包含口径）或观测编号查询。"""
    items = weather_report_service.list_observations(station=station, obs_no=obs_no)
    return {"items": items, "total": len(items)}


@router.get("/observations/{obs_no}/trace")
def observation_trace(obs_no: str) -> dict[str, Any]:
    """按观测编号取回当前读数、原始读数、重测更正记录、原用途和关联复评。"""
    trace = fire_risk_review_service.get_observation_trace(obs_no)
    if trace is None:
        raise HTTPException(status_code=404, detail=f"观测编号 {obs_no} 不存在")
    return trace


# ---- 气象报表下载（挂起 / 回接） ------------------------------------------
@router.post("/reports")
def start_report(payload: ReportStartPayload) -> dict[str, Any]:
    record, message = weather_report_service.start_download(
        station=payload.station, purpose=payload.purpose, report_no=payload.report_no)
    if record is None:
        _fail(message)
    return _ok(message, report=record,
               purpose_label=PURPOSE_LABELS.get(record["purpose"], record["purpose"]))


@router.get("/reports")
def list_reports(station: str | None = None) -> dict[str, Any]:
    items = weather_report_service.list_reports(station=station)
    return {"items": items, "total": len(items)}


@router.get("/reports/{report_no}")
def get_report(report_no: str) -> dict[str, Any]:
    """回接原报表：返回报表状态与同一份候选观测（按站点隔离）。"""
    record, observations = weather_report_service.get_report_payload(report_no)
    if record is None:
        raise HTTPException(status_code=404, detail=f"报表编号 {report_no} 不存在")
    return {"report": record, "observations": observations, "total": len(observations)}


@router.post("/reports/resume")
def resume_report(payload: ResumePayload) -> dict[str, Any]:
    """下载中断后回接：再次取得的报表供复评核对同一份候选观测，不混入别站。"""
    record, message, observations = weather_report_service.resume_download(payload.report_no)
    if record is None:
        _fail(message)
    return _ok(message, report=record, observations=observations, total=len(observations))


# ---- 火险复评 -------------------------------------------------------------
@router.post("/fire-risk-reviews")
def start_review(payload: ReviewStartPayload) -> dict[str, Any]:
    record, message = fire_risk_review_service.start_review(
        report_no=payload.report_no,
        fire_risk_id=payload.fire_risk_id,
        review_no=payload.review_no,
        remark=payload.remark,
    )
    if record is None:
        _fail(message)
    return _ok(message, review=record)


@router.get("/fire-risk-reviews")
def list_reviews(status: str | None = None) -> dict[str, Any]:
    items = fire_risk_review_service.list_reviews(status=status)
    return {
        "items": [{**row, "status_label": STATUS_LABELS.get(row["status"], row["status"])}
                  for row in items],
        "total": len(items),
    }


@router.get("/fire-risk-reviews/by-report/{report_no}")
def review_by_report(report_no: str) -> dict[str, Any]:
    """已经受理的复评可按原报表编号找回。"""
    record = fire_risk_review_service.get_review_by_report(report_no)
    if record is None:
        raise HTTPException(status_code=404, detail=f"报表 {report_no} 没有关联的火险复评")
    return {**record, "status_label": STATUS_LABELS.get(record["status"], record["status"])}


@router.get("/fire-risk-reviews/{review_no}")
def get_review(review_no: str) -> dict[str, Any]:
    """按复评编号取回采用读数（evidence_readings）和观测时间（observed_at）。"""
    record = fire_risk_review_service.get_review(review_no)
    if record is None:
        raise HTTPException(status_code=404, detail=f"复评编号 {review_no} 不存在")
    return {**record, "status_label": STATUS_LABELS.get(record["status"], record["status"])}


@router.post("/fire-risk-reviews/{review_no}/evidence")
def submit_evidence(review_no: str, payload: EvidencePayload) -> dict[str, Any]:
    """复评入口用复评气象报表里的观测编号选证据。"""
    record, message = fire_risk_review_service.submit_evidence(review_no, payload.obs_no)
    if record is None:
        _fail(message)
    return _ok(message, review=record)


@router.post("/fire-risk-reviews/{review_no}/confirm")
def confirm_review(review_no: str) -> dict[str, Any]:
    record, message = fire_risk_review_service.confirm_review(review_no)
    if record is None:
        _fail(message)
    return _ok(message, review=record)


# ---- 维护员读数更正 -------------------------------------------------------
@router.post("/observations/corrections")
def correct_reading(payload: CorrectionPayload) -> dict[str, Any]:
    """重测更正：更新当前读数，原值进入更正台账，已受理/已确认复评仍可追溯原值。"""
    trace, message = fire_risk_review_service.correct_reading(
        obs_no=payload.obs_no,
        field=payload.field,
        new_value=payload.new_value,
        corrected_by=payload.corrected_by,
        reason=payload.reason,
    )
    if trace is None:
        _fail(message)
    return _ok(message, trace=trace)

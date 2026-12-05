/**
 * 气象报表下载与火险复评接口封装。
 * 与通用台账接口分开，固定走 /api/weather 前缀。
 */
import { fetchJson, request } from './client'

export type Observation = {
  obs_no: string
  station: string
  observed_at: string
  readings: Record<string, string>
  baseline_readings: Record<string, string>
  corrected_fields: string[]
  last_corrected_at: string | null
  purposes: string[]
  source_report_no: string | null
}

export type Correction = {
  id: number
  obs_no: string
  field: string
  old_value: string
  new_value: string
  reason: string
  corrected_by: string
  corrected_at: string
}

export type ReportSession = {
  report_no: string
  station: string
  purpose: string
  status: 'suspended' | 'completed'
  obs_nos: string[]
  snapshot_obs_nos: string[]
  created_at: string
  completed_at: string | null
  last_resumed_at: string | null
  resume_count: number
}

export type FireRiskReview = {
  review_no: string
  fire_risk_id: number | null
  report_no: string
  station: string
  status: 'accepted' | 'evidence_submitted' | 'confirmed'
  status_label: string
  selected_obs_no: string | null
  evidence_readings: Record<string, string> | null
  baseline_readings: Record<string, string> | null
  observed_at: string | null
  submitted_at: string | null
  confirmed_at: string | null
  created_at: string
  updated_at: string
  remark: string
  candidate_obs_nos?: string[]
}

export type ObservationTrace = Observation & {
  corrections: Correction[]
  reviews: {
    review_no: string
    status: string
    status_label: string
    report_no: string
    selected: boolean
    evidence_readings: Record<string, string> | null
    baseline_readings: Record<string, string> | null
    observed_at: string | null
  }[]
  reports: { report_no: string; station: string; purpose: string; status: string }[]
}

type ListEnvelope<T> = { items: T[]; total: number }
type Ack<T> = { ok: boolean; message: string } & T

async function postJson<T>(path: string, body: unknown): Promise<T> {
  const response = await request(path, { method: 'POST', body: JSON.stringify(body) })
  if (!response.ok) {
    const detail = (await response.json().catch(() => null))?.detail ?? '操作未成功'
    throw new Error(detail)
  }
  return (await response.json()) as T
}

// ---- 气象备查材料 -------------------------------------------------------
export function listObservations(params: { station?: string; obs_no?: string } = {}): Promise<ListEnvelope<Observation>> {
  const query = new URLSearchParams()
  if (params.station) query.set('station', params.station)
  if (params.obs_no) query.set('obs_no', params.obs_no)
  return fetchJson<ListEnvelope<Observation>>(`/api/weather/observations?${query.toString()}`)
}

export function getObservationTrace(obsNo: string): Promise<ObservationTrace> {
  return fetchJson<ObservationTrace>(`/api/weather/observations/${encodeURIComponent(obsNo)}/trace`)
}

export function correctReading(body: {
  obs_no: string
  field: string
  new_value: string
  corrected_by?: string
  reason?: string
}): Promise<Ack<{ trace: ObservationTrace }>> {
  return postJson('/api/weather/observations/corrections', body)
}

// ---- 气象报表（挂起 / 回接） --------------------------------------------
export function startReport(body: {
  station: string
  purpose: 'fire_risk_review' | 'report_export'
  report_no?: string
}): Promise<Ack<{ report: ReportSession; purpose_label: string }>> {
  return postJson('/api/weather/reports', body)
}

export function listReports(station?: string): Promise<ListEnvelope<ReportSession>> {
  const query = new URLSearchParams()
  if (station) query.set('station', station)
  return fetchJson<ListEnvelope<ReportSession>>(`/api/weather/reports?${query.toString()}`)
}

export function getReport(reportNo: string): Promise<{ report: ReportSession; observations: Observation[]; total: number }> {
  return fetchJson(`/api/weather/reports/${encodeURIComponent(reportNo)}`)
}

export function resumeReport(reportNo: string): Promise<Ack<{ report: ReportSession; observations: Observation[]; total: number }>> {
  return postJson('/api/weather/reports/resume', { report_no: reportNo })
}

// ---- 火险复评 -----------------------------------------------------------
export function startReview(body: {
  report_no: string
  fire_risk_id?: number
  review_no?: string
  remark?: string
}): Promise<Ack<{ review: FireRiskReview }>> {
  return postJson('/api/weather/fire-risk-reviews', body)
}

export function listReviews(status?: string): Promise<ListEnvelope<FireRiskReview>> {
  const suffix = status ? `?status=${encodeURIComponent(status)}` : ''
  return fetchJson<ListEnvelope<FireRiskReview>>(`/api/weather/fire-risk-reviews${suffix}`)
}

export function getReview(reviewNo: string): Promise<FireRiskReview> {
  return fetchJson<FireRiskReview>(`/api/weather/fire-risk-reviews/${encodeURIComponent(reviewNo)}`)
}

export function getReviewByReport(reportNo: string): Promise<FireRiskReview> {
  return fetchJson<FireRiskReview>(`/api/weather/fire-risk-reviews/by-report/${encodeURIComponent(reportNo)}`)
}

export function submitEvidence(reviewNo: string, obsNo: string): Promise<Ack<{ review: FireRiskReview }>> {
  return postJson(`/api/weather/fire-risk-reviews/${encodeURIComponent(reviewNo)}/evidence`, { obs_no: obsNo })
}

export function confirmReview(reviewNo: string): Promise<Ack<{ review: FireRiskReview }>> {
  return postJson(`/api/weather/fire-risk-reviews/${encodeURIComponent(reviewNo)}/confirm`, {})
}

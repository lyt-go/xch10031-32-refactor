<template>
  <section class="page" data-module="weather-review">
    <header class="page-head">
      <div>
        <h2>火险复评工作台</h2>
        <p class="page-desc">
          气象报表下载可挂起回接，火险复评按报表内观测编号选证据；读数更正保留原值，已用凭据全程可追溯。
        </p>
      </div>
      <div class="page-actions">
        <RouterLink class="btn" to="/weather_station">气象台账原页</RouterLink>
      </div>
    </header>

    <p v-if="message" class="page-message" :class="messageKind" role="status">{{ message }}</p>

    <!-- 1. 气象备查材料 -->
    <section class="panel">
      <h3 class="panel-title">① 气象备查材料（站点条件与台账检索、出表同一口径，自动去前后空格）</h3>
      <form class="filter-bar" @submit.prevent="loadObservations">
        <label class="filter-item">
          <span>站点条件</span>
          <input v-model="obsQuery.station" data-testid="obs-station" placeholder="如：北山自动站" />
        </label>
        <label class="filter-item">
          <span>观测编号</span>
          <input v-model="obsQuery.obs_no" data-testid="obs-no" placeholder="如：OBS-BS-20260902-0900" />
        </label>
        <button class="btn primary" data-testid="obs-search" type="submit">打开备查材料</button>
        <button class="btn ghost" type="button" @click="resetObsQuery">重置条件</button>
      </form>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>观测编号</th><th>监测站点</th><th>观测时间</th>
              <th>当前读数</th><th>原始读数</th><th>更正标记</th><th>原用途</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="obs in observations" :key="obs.obs_no" :data-testid="`obs-row-${obs.obs_no}`">
              <td>{{ obs.obs_no }}</td>
              <td>{{ obs.station }}</td>
              <td>{{ obs.observed_at }}</td>
              <td><ReadingsTag :readings="obs.readings" /></td>
              <td><ReadingsTag :readings="obs.baseline_readings" /></td>
              <td>
                <span v-if="obs.corrected_fields.length" class="badge warn">
                  已更正：{{ obs.corrected_fields.join('、') }}
                </span>
                <span v-else class="badge">无更正</span>
              </td>
              <td>{{ purposeText(obs.purposes) }}</td>
              <td class="row-actions">
                <button class="link" type="button" @click="openTrace(obs.obs_no)">凭据追溯</button>
              </td>
            </tr>
            <tr v-if="!observations.length">
              <td colspan="8" class="empty-state">暂无备查材料，请调整站点条件或观测编号</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 2. 气象报表下载 / 回接 -->
    <section class="panel">
      <h3 class="panel-title">② 气象报表下载（完整回包挂起，中断后按报表编号回接同一份候选观测）</h3>
      <form class="filter-bar" @submit.prevent="startDownload">
        <label class="filter-item">
          <span>站点条件</span>
          <input v-model="reportForm.station" data-testid="report-station" placeholder="如：北山自动站" required />
        </label>
        <label class="filter-item">
          <span>报表用途</span>
          <select v-model="reportForm.purpose" data-testid="report-purpose">
            <option value="fire_risk_review">火险复评</option>
            <option value="report_export">出表</option>
          </select>
        </label>
        <label class="filter-item">
          <span>指定报表编号（可空）</span>
          <input v-model="reportForm.report_no" data-testid="report-no" placeholder="留空自动生成" />
        </label>
        <button class="btn primary" data-testid="report-start" type="submit">发起下载（挂起）</button>
        <button class="btn" type="button" @click="loadReports">刷新报表列表</button>
      </form>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>报表编号</th><th>站点</th><th>用途</th><th>状态</th>
              <th>候选观测（固定清单）</th><th>回接次数</th><th>创建时间</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="report in reports" :key="report.report_no" :data-testid="`report-row-${report.report_no}`">
              <td>{{ report.report_no }}</td>
              <td>{{ report.station }}</td>
              <td>{{ purposeText([report.purpose]) }}</td>
              <td>
                <span class="badge" :class="report.status === 'suspended' ? 'warn' : 'ok'">
                  {{ report.status === 'suspended' ? '挂起中' : '已完成' }}
                </span>
              </td>
              <td>{{ report.snapshot_obs_nos.join('、') }}</td>
              <td>{{ report.resume_count }}</td>
              <td>{{ report.created_at }}</td>
              <td class="row-actions">
                <button class="link" type="button" :data-testid="`resume-${report.report_no}`" @click="resume(report.report_no)">
                  回接下载
                </button>
                <button class="link" type="button" @click="openReport(report.report_no)">核对候选</button>
                <button class="link" type="button" @click="useForExport(report)">交给出表</button>
                <button class="link" type="button" :data-testid="`start-review-${report.report_no}`" @click="startReview(report.report_no)">
                  发起复评
                </button>
              </td>
            </tr>
            <tr v-if="!reports.length">
              <td colspan="8" class="empty-state">暂无气象报表</td>
            </tr>
          </tbody>
        </table>
      </div>

      <div v-if="currentReport" class="sub-panel" data-testid="report-candidates">
        <h4>报表 {{ currentReport.report.report_no }} 的候选观测（站点：{{ currentReport.report.station }}）</h4>
        <p class="hint">回接取得的观测与首次下载的固定清单一致，并按站点隔离，不会混入别站。</p>
        <div class="table-scroll">
          <table class="data-table">
            <thead>
              <tr><th>观测编号</th><th>观测时间</th><th>当前读数</th><th>原始读数</th><th>更正</th></tr>
            </thead>
            <tbody>
              <tr v-for="obs in currentReport.observations" :key="obs.obs_no">
                <td>{{ obs.obs_no }}</td>
                <td>{{ obs.observed_at }}</td>
                <td><ReadingsTag :readings="obs.readings" /></td>
                <td><ReadingsTag :readings="obs.baseline_readings" /></td>
                <td>{{ obs.corrected_fields.length ? obs.corrected_fields.join('、') : '—' }}</td>
              </tr>
            </tbody>
          </table>
        </div>
      </div>
    </section>

    <!-- 3. 火险复评 -->
    <section class="panel">
      <h3 class="panel-title">③ 火险等级复评（用复评气象报表里的观测编号选证据）</h3>
      <form class="filter-bar" @submit.prevent="lookupReview">
        <label class="filter-item">
          <span>复评编号</span>
          <input v-model="reviewLookup.review_no" data-testid="review-lookup-no" placeholder="如：FRV-20260901-SL-01" />
        </label>
        <label class="filter-item">
          <span>报表编号</span>
          <input v-model="reviewLookup.report_no" data-testid="review-lookup-report" placeholder="已受理复评按原报表编号找回" />
        </label>
        <button class="btn primary" type="submit">取回复评</button>
        <button class="btn" type="button" @click="loadReviews">刷新复评列表</button>
      </form>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr>
              <th>复评编号</th><th>站点</th><th>状态</th><th>报表编号</th>
              <th>选中观测编号</th><th>采用读数</th><th>原始读数</th><th>观测时间</th><th>操作</th>
            </tr>
          </thead>
          <tbody>
            <tr v-for="review in reviews" :key="review.review_no" :data-testid="`review-row-${review.review_no}`">
              <td>{{ review.review_no }}</td>
              <td>{{ review.station }}</td>
              <td><span class="badge ok">{{ review.status_label }}</span></td>
              <td>{{ review.report_no }}</td>
              <td>{{ review.selected_obs_no ?? '—' }}</td>
              <td><ReadingsTag :readings="review.evidence_readings" /></td>
              <td><ReadingsTag :readings="review.baseline_readings" /></td>
              <td>{{ review.observed_at ?? '—' }}</td>
              <td class="row-actions">
                <template v-if="review.status !== 'confirmed'">
                  <select
                    :value="review.selected_obs_no ?? ''"
                    :data-testid="`evidence-select-${review.review_no}`"
                    @change="onEvidencePick(review, ($event.target as HTMLSelectElement).value)"
                  >
                    <option value="" disabled>按观测编号选证据</option>
                    <option v-for="obsNo in review.candidate_obs_nos ?? []" :key="obsNo" :value="obsNo">{{ obsNo }}</option>
                  </select>
                  <button
                    class="link"
                    type="button"
                    :data-testid="`submit-evidence-${review.review_no}`"
                    @click="submitEvidenceChoice(review)"
                  >提交证据</button>
                  <button
                    class="link"
                    type="button"
                    :data-testid="`confirm-review-${review.review_no}`"
                    @click="confirm(review.review_no)"
                  >确认所用测报</button>
                </template>
                <button class="link" type="button" @click="openTrace(review.selected_obs_no ?? '')">凭据追溯</button>
              </td>
            </tr>
            <tr v-if="!reviews.length">
              <td colspan="9" class="empty-state">暂无火险复评，可从上方报表发起</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>

    <!-- 4. 维护员读数更正 -->
    <section class="panel">
      <h3 class="panel-title">④ 维护员重测更正（更新当前读数，原值进入更正台账，已受理/已确认复评仍可追溯原值）</h3>
      <form class="filter-bar" @submit.prevent="correctReading">
        <label class="filter-item">
          <span>观测编号</span>
          <input v-model="correctionForm.obs_no" data-testid="correct-obs-no" placeholder="如：OBS-BS-20260902-0900" required />
        </label>
        <label class="filter-item">
          <span>更正字段</span>
          <select v-model="correctionForm.field" data-testid="correct-field">
            <option v-for="field in readingFields" :key="field" :value="field">{{ field }}</option>
          </select>
        </label>
        <label class="filter-item">
          <span>新读数</span>
          <input v-model="correctionForm.new_value" data-testid="correct-new-value" placeholder="如：35%" required />
        </label>
        <label class="filter-item">
          <span>更正原因</span>
          <input v-model="correctionForm.reason" data-testid="correct-reason" placeholder="如：09时读数复标更正" />
        </label>
        <button class="btn primary" data-testid="correct-submit" type="submit">提交更正</button>
      </form>
    </section>

    <!-- 5. 观测凭据追溯 -->
    <section v-if="trace" class="panel" data-testid="trace-panel">
      <h3 class="panel-title">⑤ 观测凭据追溯：{{ trace.obs_no }}</h3>
      <div class="trace-grid">
        <div><strong>监测站点：</strong>{{ trace.station }}</div>
        <div><strong>观测时间：</strong>{{ trace.observed_at }}</div>
        <div><strong>最近更正：</strong>{{ trace.last_corrected_at ?? '—' }}</div>
        <div><strong>原用途：</strong>{{ purposeText(trace.purposes) }}</div>
      </div>
      <div class="trace-grid">
        <div>
          <strong>当前读数</strong>
          <ReadingsTag :readings="trace.readings" block />
        </div>
        <div>
          <strong>原始读数（已使用的原值可追溯）</strong>
          <ReadingsTag :readings="trace.baseline_readings" block />
        </div>
      </div>
      <h4>重测更正台账</h4>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>#</th><th>字段</th><th>原值</th><th>新值</th><th>更正人</th><th>原因</th><th>更正时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in trace.corrections" :key="item.id">
              <td>{{ item.id }}</td>
              <td>{{ item.field }}</td>
              <td>{{ item.old_value }}</td>
              <td>{{ item.new_value }}</td>
              <td>{{ item.corrected_by }}</td>
              <td>{{ item.reason || '—' }}</td>
              <td>{{ item.corrected_at }}</td>
            </tr>
            <tr v-if="!trace.corrections.length">
              <td colspan="7" class="empty-state">该观测暂无更正记录</td>
            </tr>
          </tbody>
        </table>
      </div>
      <h4>关联复评（按原编号可发现重测更正及原用途）</h4>
      <div class="table-scroll">
        <table class="data-table">
          <thead>
            <tr><th>复评编号</th><th>状态</th><th>报表编号</th><th>是否选中</th><th>采用读数</th><th>原始读数</th><th>观测时间</th></tr>
          </thead>
          <tbody>
            <tr v-for="item in trace.reviews" :key="item.review_no">
              <td>{{ item.review_no }}</td>
              <td>{{ item.status_label }}</td>
              <td>{{ item.report_no }}</td>
              <td>{{ item.selected ? '已选为证据' : '候选' }}</td>
              <td><ReadingsTag :readings="item.evidence_readings" /></td>
              <td><ReadingsTag :readings="item.baseline_readings" /></td>
              <td>{{ item.observed_at ?? '—' }}</td>
            </tr>
            <tr v-if="!trace.reviews.length">
              <td colspan="7" class="empty-state">暂无关联复评</td>
            </tr>
          </tbody>
        </table>
      </div>
    </section>
  </section>
</template>

<script setup lang="ts">
import { h, onMounted, ref } from 'vue'

import {
  confirmReview,
  correctReading as correctReadingApi,
  getObservationTrace,
  getReport,
  getReview,
  getReviewByReport,
  listObservations,
  listReports,
  listReviews,
  resumeReport,
  startReport,
  startReview as startReviewApi,
  submitEvidence,
} from '@/api/weather-review'
import type {
  FireRiskReview,
  Observation,
  ObservationTrace,
  ReportSession,
} from '@/api/weather-review'

const readingFields = ['气温', '风速', '风向', '相对湿度', '降水量']
const PURPOSE_LABELS: Record<string, string> = {
  fire_risk_review: '火险复评',
  report_export: '出表',
}

const observations = ref<Observation[]>([])
const obsQuery = ref({ station: '北山自动站', obs_no: '' })
const reports = ref<ReportSession[]>([])
const reportForm = ref({ station: '北山自动站', purpose: 'fire_risk_review' as 'fire_risk_review' | 'report_export', report_no: '' })
const currentReport = ref<{ report: ReportSession; observations: Observation[]; total: number } | null>(null)
const reviews = ref<FireRiskReview[]>([])
const reviewLookup = ref({ review_no: '', report_no: '' })
const correctionForm = ref({ obs_no: '', field: '相对湿度', new_value: '', reason: '' })
const trace = ref<ObservationTrace | null>(null)
const message = ref('')
const messageKind = ref<'ok' | 'err'>('ok')

// 内联小组件：读数键值标签
const ReadingsTag = (props: { readings: Record<string, string> | null; block?: boolean }) =>
  props.readings
    ? h('div', { class: props.block ? 'readings-block' : 'readings' },
        Object.entries(props.readings).map(([key, value]) =>
          h('span', { class: 'reading-chip' }, `${key}：${value}`)))
    : h('span', { class: 'empty-state' }, '—')
ReadingsTag.props = ['readings', 'block']

function notify(text: string, kind: 'ok' | 'err' = 'ok') {
  message.value = text
  messageKind.value = kind
}

function purposeText(purposes: string[]): string {
  return purposes.map((item) => PURPOSE_LABELS[item] ?? item).join('、') || '—'
}

async function loadObservations() {
  try {
    const data = await listObservations({
      station: obsQuery.value.station.trim(),
      obs_no: obsQuery.value.obs_no.trim(),
    })
    observations.value = data.items
    notify(`已打开 ${data.total} 份气象备查材料`)
  } catch (error) {
    notify(error instanceof Error ? error.message : '备查材料读取失败', 'err')
  }
}

function resetObsQuery() {
  obsQuery.value = { station: '', obs_no: '' }
  void loadObservations()
}

async function loadReports() {
  try {
    reports.value = (await listReports()).items
  } catch (error) {
    notify(error instanceof Error ? error.message : '报表列表读取失败', 'err')
  }
}

async function startDownload() {
  try {
    const result = await startReport({
      station: reportForm.value.station,
      purpose: reportForm.value.purpose,
      report_no: reportForm.value.report_no.trim() || undefined,
    })
    notify(`${result.message}：${result.report.report_no}（${result.purpose_label}）`)
    reportForm.value.report_no = ''
    await loadReports()
  } catch (error) {
    notify(error instanceof Error ? error.message : '报表下载发起失败', 'err')
  }
}

async function resume(reportNo: string) {
  try {
    const result = await resumeReport(reportNo)
    notify(result.message)
    currentReport.value = { report: result.report, observations: result.observations, total: result.total }
    await loadReports()
  } catch (error) {
    notify(error instanceof Error ? error.message : '报表回接失败', 'err')
  }
}

async function openReport(reportNo: string) {
  try {
    currentReport.value = await getReport(reportNo)
    notify(`已核对报表 ${reportNo} 的 ${currentReport.value.total} 份候选观测`)
  } catch (error) {
    notify(error instanceof Error ? error.message : '候选观测读取失败', 'err')
  }
}

function useForExport(report: ReportSession) {
  // 出表沿用气象台账原页与原 CSV 列顺序，站点条件与列表检索共用同一口径。
  const query = new URLSearchParams({ 监测站点: report.station })
  window.open(`/api/weather_station/export?${query.toString()}`, '_blank')
  notify(`已把报表 ${report.report_no} 的相同站点选择（${report.station}）交给出表`)
}

async function startReview(reportNo: string) {
  try {
    const result = await startReviewApi({ report_no: reportNo })
    notify(result.message)
    await loadReviews()
  } catch (error) {
    notify(error instanceof Error ? error.message : '复评发起失败', 'err')
  }
}

async function loadReviews() {
  try {
    reviews.value = (await listReviews()).items
  } catch (error) {
    notify(error instanceof Error ? error.message : '复评列表读取失败', 'err')
  }
}

async function lookupReview() {
  try {
    const review = reviewLookup.value.review_no.trim()
      ? await getReview(reviewLookup.value.review_no.trim())
      : await getReviewByReport(reviewLookup.value.report_no.trim())
    reviews.value = [review, ...reviews.value.filter((item) => item.review_no !== review.review_no)]
    notify(`已按编号取回复评 ${review.review_no}，观测时间：${review.observed_at ?? '待提交'}`)
  } catch (error) {
    notify(error instanceof Error ? error.message : '复评取回失败', 'err')
  }
}

function onEvidencePick(review: FireRiskReview, obsNo: string) {
  review.selected_obs_no = obsNo
}

async function submitEvidenceChoice(review: FireRiskReview) {
  if (!review.selected_obs_no) {
    notify('请先按观测编号选择证据', 'err')
    return
  }
  try {
    const result = await submitEvidence(review.review_no, review.selected_obs_no)
    notify(result.message)
    await loadReviews()
  } catch (error) {
    notify(error instanceof Error ? error.message : '证据提交失败', 'err')
  }
}

async function confirm(reviewNo: string) {
  try {
    const result = await confirmReview(reviewNo)
    notify(result.message)
    await loadReviews()
  } catch (error) {
    notify(error instanceof Error ? error.message : '复评确认失败', 'err')
  }
}

async function correctReading() {
  try {
    const result = await correctReadingApi({
      obs_no: correctionForm.value.obs_no.trim(),
      field: correctionForm.value.field,
      new_value: correctionForm.value.new_value.trim(),
      reason: correctionForm.value.reason.trim(),
    })
    trace.value = result.trace
    notify(result.message)
    correctionForm.value.new_value = ''
    await Promise.all([loadObservations(), loadReports(), loadReviews()])
  } catch (error) {
    notify(error instanceof Error ? error.message : '读数更正失败', 'err')
  }
}

async function openTrace(obsNo: string) {
  if (!obsNo) return
  try {
    trace.value = await getObservationTrace(obsNo)
    notify(`已按观测编号 ${obsNo} 取回当前读数、原值、更正台账与原用途`)
  } catch (error) {
    notify(error instanceof Error ? error.message : '凭据追溯失败', 'err')
  }
}

onMounted(() => {
  void loadObservations()
  void loadReports()
  void loadReviews()
})
</script>

<style scoped>
.panel {
  background: #fff;
  border: 1px solid var(--border);
  border-radius: 10px;
  padding: 16px 18px;
  margin-bottom: 18px;
}
.panel-title { font-size: 15px; margin: 0 0 12px; color: #173c32; }
.sub-panel { margin-top: 14px; padding: 12px; background: #f5f8f4; border-radius: 8px; }
.sub-panel h4 { margin: 0 0 6px; }
.hint { font-size: 12px; color: var(--muted); margin: 0 0 8px; }
.badge {
  display: inline-block;
  padding: 2px 8px;
  border-radius: 10px;
  font-size: 12px;
  background: #eef2f0;
  color: var(--muted);
  white-space: nowrap;
}
.badge.warn { background: #fff3e0; color: #b25b00; }
.badge.ok { background: #e3f2e8; color: #1d6f3c; }
.readings { display: flex; flex-wrap: wrap; gap: 4px; }
.readings-block { display: flex; flex-direction: column; gap: 4px; margin-top: 6px; }
.reading-chip {
  font-size: 12px;
  background: #f1f5f3;
  border: 1px solid var(--border);
  border-radius: 6px;
  padding: 1px 7px;
  white-space: nowrap;
}
.page-message {
  padding: 9px 12px;
  border-radius: 8px;
  font-size: 13px;
  margin: 0 0 14px;
}
.page-message.ok { background: #e3f2e8; color: #1d6f3c; }
.page-message.err { background: #fde8e6; color: #b42318; }
.trace-grid {
  display: grid;
  grid-template-columns: repeat(auto-fit, minmax(260px, 1fr));
  gap: 10px;
  margin-bottom: 12px;
  font-size: 13px;
}
.filter-item select {
  font: inherit;
  border: 1px solid #9eafa4;
  border-radius: 6px;
  padding: 8px;
}
</style>

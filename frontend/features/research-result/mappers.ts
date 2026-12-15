import type { AgentResponse, Citation, TaskType, TraceStatus, TrustReport } from '@/lib/types'

const TASK_TYPE_LABELS: Record<TaskType, string> = {
  fact_qa: '事实问答',
  comparison: '对比分析',
  summary: '摘要总结',
  report: '报告生成',
}

const MODALITY_LABELS: Record<string, string> = {
  text: 'text',
  table: 'table',
  figure_caption: 'figure',
  figure_group: 'figure',
  image: 'image',
  equation: 'equation',
}

export interface ContextPlanSection {
  taskType: TaskType
  taskTypeLabel: string
  expectedOutputFormat: string
  entities: string[]
  subTasks: string[]
  retrievalFocus: string[]
}

export interface ContextCitationItem {
  id: string
  index: number
  sourceName: string
  locationLabel: string
  modality: string
  tableId: string | null
  figureId: string | null
  figureGroupId: string | null
  panelLabel: string | null
  panelId: string | null
  imagePath: string | null
}

export interface ContextCitationSection {
  summary: {
    total: number
    modalities: Array<{ modality: string; count: number }>
  }
  items: ContextCitationItem[]
}

export interface ContextTraceItem {
  id: string
  index: number
  name: string
  detail: string
  status: TraceStatus
}

export interface ContextTraceSection {
  summary: {
    total: number
    completed: number
    warning: number
    pending: number
  }
  items: ContextTraceItem[]
}

export interface ContextTrustSection {
  score: number
  percentage: number
  answerSupported: boolean
  uniqueSources: number
  recommendation: string
  judgeMode?: string
  claimVerdicts: NonNullable<TrustReport['claim_verdicts']>
}

export interface ContextSections {
  plan: ContextPlanSection | null
  citations: ContextCitationSection
  traces: ContextTraceSection
  trust: ContextTrustSection | null
}

function formatCitationLocation(citation: Citation): string {
  const section = citation.section?.trim()
  const page = citation.page != null && String(citation.page).trim().length > 0 ? `p.${citation.page}` : null
  const tableId = citation.table_id?.trim()
  const figureId = citation.figure_id?.trim()
  const figureGroupId = citation.figure_group_id?.trim()
  const panelId = citation.panel_id?.trim()
  const panelLabel = citation.panel_label?.trim()
  const imageName = citation.image_path?.trim().split('/').filter(Boolean).pop()

  const anchors = [
    section,
    page,
    tableId ? `table: ${tableId}` : null,
    figureId ? `figure: ${figureId}` : null,
    citation.visual_sample_id?.trim() ? `sample: ${citation.visual_sample_id.trim()}` : null,
    panelId ? `panel: ${panelId}` : panelLabel ? `panel: ${panelLabel}` : null,
    figureGroupId ? `figure_group: ${figureGroupId}` : null,
    citation.paper_id?.trim() ? `paper: ${citation.paper_id.trim()}` : null,
    citation.chunk_id?.trim() ? `chunk: ${citation.chunk_id.trim()}` : null,
    citation.evidence_id?.trim() ? `evidence: ${citation.evidence_id.trim()}` : null,
    citation.doi?.trim() ? `DOI: ${citation.doi.trim()}` : null,
    citation.aggregate_id ? '图谱派生统计' : null,
    citation.aggregate_n != null ? `${citation.aggregate_n} 条测量记录` : null,
    citation.aggregate_paper_count != null ? `${citation.aggregate_paper_count} 篇来源` : null,
    citation.aggregate_complete_source_snapshot_bound === false ? '查询结果自洽校验，未绑定完整图快照' : null,
    citation.data_origin === 'legacy_regex' ? '正则抽取候选' : null,
    citation.claim_support === 'not_assessed' ? '来源主张未审核' : null,
    citation.reading_confidence === 'low' ? '低置信度图像证据' : null,
    citation.visual_validation_status === 'unvalidated' ? '模型描述未人工验证' : null,
    citation.model_predicted_type?.trim() ? `模型图类型: ${citation.model_predicted_type.trim()}` : null,
    citation.numeric_use_allowed === false ? '不可作为实验数值' : null,
  ]
    .filter(Boolean)
    .join(' · ')

  if (anchors) return anchors
  if (imageName) return `image: ${imageName}`

  return '未标注位置'
}

function normalizeModality(modality?: string | null): string {
  if (!modality) return 'text'
  const normalized = modality.trim().toLowerCase()
  const mapped = MODALITY_LABELS[normalized] ?? normalized
  return mapped || 'text'
}

function resolveCitationSourceName(citation: Citation): string {
  const displayName = citation.display_name?.trim()
  if (displayName) return displayName

  const sourceTitle = citation.source_title?.trim()
  if (sourceTitle) return sourceTitle

  const sourceName = citation.source_name?.trim()
  if (sourceName) return sourceName

  const originalSourceName = citation.original_source_name?.trim()
  if (originalSourceName) return originalSourceName

  const imageName = citation.image_path?.trim().split('/').filter(Boolean).pop()
  if (imageName) return imageName

  return '未知来源'
}

function mapCitations(citations: AgentResponse['citations']): ContextCitationSection {
  const modalityCounter = new Map<string, number>()

  const items = citations.map((citation, index) => {
    const modality = normalizeModality(citation.modality)
    modalityCounter.set(modality, (modalityCounter.get(modality) ?? 0) + 1)

    return {
      id: `citation-${index + 1}`,
      index: index + 1,
      sourceName: resolveCitationSourceName(citation),
      locationLabel: formatCitationLocation(citation),
      modality,
      tableId: citation.table_id?.trim() || null,
      figureId: citation.figure_id?.trim() || null,
      figureGroupId: citation.figure_group_id?.trim() || null,
      panelLabel: citation.panel_label?.trim() || null,
      panelId: citation.panel_id?.trim() || null,
      imagePath: citation.image_path?.trim() || null,
    }
  })

  return {
    summary: {
      total: citations.length,
      modalities: [...modalityCounter.entries()].map(([modality, count]) => ({ modality, count })),
    },
    items,
  }
}

function mapTraces(traces: AgentResponse['traces']): ContextTraceSection {
  const summary = traces.reduce(
    (acc, trace) => {
      acc.total += 1
      acc[trace.status] += 1
      return acc
    },
    { total: 0, completed: 0, warning: 0, pending: 0 },
  )

  return {
    summary,
    items: traces.map((trace, index) => ({
      id: `trace-${index + 1}`,
      index: index + 1,
      name: trace.name,
      detail: trace.detail,
      status: trace.status,
    })),
  }
}

function mapTrust(trust: AgentResponse['trust_report']): ContextTrustSection | null {
  if (!trust) return null

  const score = Math.max(0, Math.min(1, trust.confidence ?? trust.evidence_overlap ?? 0))

  return {
    score,
    percentage: Math.round(score * 100),
    answerSupported: trust.answer_supported,
    uniqueSources: trust.unique_sources,
    recommendation: trust.recommendation,
    judgeMode: trust.judge_mode,
    claimVerdicts: trust.claim_verdicts ?? [],
  }
}

export function mapAgentResponseToContextSections(response: AgentResponse): ContextSections {
  return {
    plan: {
      taskType: response.task_type,
      taskTypeLabel: TASK_TYPE_LABELS[response.task_type],
      expectedOutputFormat: response.plan.expected_output_format,
      entities: [...response.plan.entities],
      subTasks: [...response.plan.sub_tasks],
      retrievalFocus: [...response.plan.retrieval_focus],
    },
    citations: mapCitations(response.citations),
    traces: mapTraces(response.traces),
    trust: mapTrust(response.trust_report),
  }
}

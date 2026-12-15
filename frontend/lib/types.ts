// ── 基础枚举 ─────────────────────────────────────────────────
export type TaskType = 'fact_qa' | 'comparison' | 'summary' | 'report'
export type TraceStatus = 'completed' | 'warning' | 'pending'

// ── 对话 ─────────────────────────────────────────────────────
export interface ConversationMessage {
  role: 'user' | 'assistant'
  content: string
}

export interface QueryPayload {
  query: string
  mode?: string | null
  history?: ConversationMessage[]
  session_id?: string        // 会话 ID → 触发 LangGraph Checkpointer 持久化
  user_id?: string           // 用户 ID → 触发跨会话长期记忆注入 + 保存
}

// ── Agent 执行轨迹 ────────────────────────────────────────────
export interface AgentTrace {
  name: string
  detail: string
  status: TraceStatus
}

// ── 引用 ─────────────────────────────────────────────────────
export interface Citation {
  source_name?: string | null
  display_name?: string | null
  source_title?: string | null
  original_source_name?: string | null
  page?: number | string | null
  section?: string | null
  modality?: string | null
  table_id?: string | null
  figure_id?: string | null
  figure_group_id?: string | null
  panel_label?: string | null
  panel_id?: string | null
  image_path?: string | null
  paper_id?: string | null
  doi?: string | null
  publication_id?: string | null
  measurement_id?: string | null
  material_mention?: string | null
  sample_key?: string | null
  measurement_identity?: string | null
  graph_schema?: string | null
  graph_version?: string | null
  source_input_sha256?: string | null
  source_line_number?: number | null
  source_record_sha256?: string | null
  claim_support?: string | null
  data_origin?: string | null
  training_eligible?: boolean | null
  grounding_status?: string | null
  aggregate_id?: string | null
  aggregate_schema?: string | null
  aggregate_snapshot_sha256?: string | null
  aggregate_members_sha256?: string | null
  aggregate_n?: number | null
  aggregate_paper_count?: number | null
  aggregate_binding_level?: string | null
  aggregate_complete_source_snapshot_bound?: boolean | null
  chunk_id?: string | null
  evidence_id?: string | null
  evidence_quote?: string | null
  image_sha256?: string | null
  model?: string | null
  prompt_version?: string | null
  reading_confidence?: string | null
  model_reading_confidence?: string | null
  visual_validation_status?: string | null
  image_integrity_status?: string | null
  visual_sample_id?: string | null
  model_predicted_type?: string | null
  measurement_eligible?: boolean | null
  numeric_use_allowed?: boolean | null
}

// ── 可信度报告 ────────────────────────────────────────────────
export interface ClaimVerdict {
  claim: string
  verdict: 'supported' | 'partially_supported' | 'not_supported'
  evidence_ids: number[]
  reasoning: string
}

export interface TrustReport {
  answer_supported: boolean
  evidence_overlap: number   // 0-1
  unique_sources: number
  recommendation: string
  confidence?: number        // V2: LLM-Judge 置信度
  judge_mode?: string        // V2: "keyword" | "llm_judge"
  claim_verdicts?: ClaimVerdict[]
}

// ── GraphRAG ──────────────────────────────────────────────────
export interface GraphRAGInfo {
  entities: string[]
  community_summaries: string[]
  graph_context: string
  evidence_documents?: Array<{ page_content: string; metadata: Record<string, unknown> }>
}

// ── CRAG ──────────────────────────────────────────────────────
export interface CRAGInfo {
  decision: 'correct' | 'ambiguous' | 'incorrect'
  refined_docs_count: number
}

// ── Self-RAG ──────────────────────────────────────────────────
export interface SelfRAGReflection {
  claim: string
  is_supported: boolean
  reasoning: string
  action: 'keep' | 'revise' | 'remove'
}

// ── LLM-as-Judge ──────────────────────────────────────────────
export interface LLMJudgeClaim {
  claim: string
  verdict: 'supported' | 'partially_supported' | 'not_supported'
  evidence_ids: number[]
  reasoning: string
}

// ── Agent 结果（判别联合） ────────────────────────────────────
export interface MaterialRecord {
  source?: string
  max_capacity_mAh_g?: number | null
  best_retention_pct?: number | null
  max_cycle_count?: number | null
}

export interface MaterialData {
  name: string
  records: MaterialRecord[]
}

export type AgentResult =
  | { answer: string }
  | { summary: string; materials?: MaterialData[]; comparison_points?: string[] }

// ── 完整 AgentResponse ────────────────────────────────────────
export interface AgentResponse {
  task_type: TaskType
  plan: {
    sub_tasks: string[]
    retrieval_focus: string[]
    expected_output_format: string
    entities: string[]
  }
  result: AgentResult
  citations: Citation[]
  trust_report?: TrustReport | null
  traces: AgentTrace[]
  // V2 增强字段
  graph_rag?: GraphRAGInfo | null
  crag?: CRAGInfo | null
  self_rag?: SelfRAGReflection[] | null
  llm_judge?: LLMJudgeClaim[] | null
}

// ── 知识图谱 ──────────────────────────────────────────────────
export interface GraphNode {
  id: string
  label: string
  type: string
  color: string
  degree: number
}

export interface GraphLink {
  source: string
  target: string
  relation: string
}

export interface GraphData {
  nodes: GraphNode[]
  links: GraphLink[]
}

// ── 图片搜索 ──────────────────────────────────────────────────
export interface ImageSearchResult {
  image_path: string | null
  caption: string
  source_name: string | null
  section_label: string | null
  figure_id: string | null
  ocr_text: string
  vlm_description: string
  figure_type: string
  vlm_key_values: { name: string; value: string; unit: string }[]
  retrieval_score: number | null
}

// ── 持久化记忆 ────────────────────────────────────────────────
export interface MemoryItem {
  id: number | null
  memory_type: string        // 'fact' | 'preference' | 'summary'
  content: string
  source_query: string
  importance: number
  created_at: string | null
}

export interface MemoryListResponse {
  user_id: string
  total: number
  memories: MemoryItem[]
}

export interface SaveMemoryPayload {
  user_id: string
  content: string
  source_query?: string
  memory_type?: string
  importance?: number
}

export interface MemorySessionStatus {
  enabled: boolean
  checkpointer: boolean
  message: string
}

// ── Eval（RAGAS） ────────────────────────────────────────────
export interface EvalRow {
  question: string
  answer: string
  ground_truth: string
  faithfulness: number
  answer_relevancy: number
  context_precision: number
  context_recall: number
  elapsed_s: number
}

export interface EvalReport {
  faithfulness: number
  answer_relevancy: number
  context_precision: number
  context_recall: number
  total_questions: number
  llm_used: boolean
  mode: string
  elapsed_total_s: number
  rows: EvalRow[]
}

export interface EvalRunPayload {
  mode: string | null
  use_llm: boolean | null
}

export interface EvalRunStartResponse {
  ok?: boolean
  message?: string
}

export interface EvalRunStatusResponse {
  status: 'idle' | 'running' | 'done' | 'error'
  error?: string
}

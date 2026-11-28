export type QualityAttribute =
  | 'Unambiguity'
  | 'Completeness'
  | 'Consistency'
  | 'Conformance'
  | 'Correctness'
  | 'Singularity'
  | 'Verifiability/Feasibility'

export type SeverityLevel = 'low' | 'medium' | 'high' | 'critical'

export type DefectStatus = 'justified' | 'discarded'

export type ValidationVerdict = 'validated' | 'rejected' | 'needs_human_attention'

export type HumanDecisionStatus =
  | 'pending_review'
  | 'accepted'
  | 'rejected'
  | 'edited_by_human'

export interface Requirement {
  req_id: string
  text: string
  req_type?: string
  category?: string | null
  section?: string | null
  original_id?: string | null
  source_page?: number | null
  source_type?: string | null
  implementation_phase?: string | null
  confidence?: number | null
  validation_status?: string | null
  sub_type?: string | null
}

export interface AmbiguousStatement {
  text: string
  reason: string
  source_section?: string | null
  source_page?: number | null
}

export interface ExtractionValidationSummary {
  total_functional: number
  total_non_functional: number
  total_other_categories?: number
  total_extracted: number
  total_candidates?: number
  total_rejected?: number
  total_ambiguous: number
  duplicates_removed: number
  unsupported_filtered: number
  pass2_additions: number
  reclassified_count: number
  missing_source_count?: number
  document_structure_type?: string
  extraction_strategy?: string
  extraction_mode: string
  completeness_status: string
  category_breakdown?: Record<string, number>
  phase_breakdown?: Record<string, number>
  confidence_note?: string
  ocr_status?: string
  ocr_pages?: number[]
  notes: string[]
  extraction_metadata?: Record<string, unknown> | null
}

export interface ExtractedRequirementRecord {
  requirement_id: string
  original_id?: string | null
  requirement_text: string
  requirement_type: 'Functional' | 'Non-Functional' | string
  category?: string
  sub_type?: string | null
  source_section: string
  source_page?: number | null
  source_type?: string
  implementation_phase?: string | null
  confidence: number
  validation_status?: string
  validation_notes?: string | null
  evidence_text?: string | null
}

export interface BatchParseResponse {
  document_title: string
  requirements: Requirement[]
  total_count: number
  extracted_requirements?: ExtractedRequirementRecord[]
  ambiguous_statements?: AmbiguousStatement[]
  validation_summary?: ExtractionValidationSummary | null
  document_structure?: Record<string, unknown> | null
  conventions?: Record<string, string>
  srs_context?: SRSContext | null
  extraction_metadata?: Record<string, unknown> | null
}

export interface SRSContext {
  document_title: string
  domain_summary: string
  surrounding_requirements: string[]
  glossary: Record<string, string>
  applicable_standards: string[]
}

export interface Shortcoming {
  defect_id: string
  attribute: QualityAttribute
  problematic_excerpt: string
  explanation: string
  severity: SeverityLevel
}

export interface AttributeScore {
  attribute: QualityAttribute
  score: number
  rationale: string
}

export interface Layer1Output {
  req_id: string
  attribute_scores: AttributeScore[]
  overall_quality_score: number
  shortcomings: Shortcoming[]
  document_understanding_summary: string
}

export interface DefectEvaluation {
  defect_id: string
  attribute: QualityAttribute
  original_problematic_excerpt: string
  status: DefectStatus
  context_reasoning: string
  confidence: number
}

export interface Layer2Output {
  req_id: string
  evaluations: DefectEvaluation[]
  retained_defects: Shortcoming[]
  discarded_defects: Shortcoming[]
  reasoning_summary: string
}

export interface Layer3Output {
  req_id: string
  original_text: string
  refined_text: string
  changes_made: string[]
  addressed_defect_ids: string[]
  functional_intent_preservation_rationale: string
}

export interface ValidationCheck {
  criterion: string
  passed: boolean
  observations: string
}

export interface Layer4Output {
  req_id: string
  is_valid: boolean
  verdict: ValidationVerdict
  checks: ValidationCheck[]
  unwarranted_assumptions_detected: string[]
  new_ambiguities_detected: string[]
  critique_and_feedback: string
}

export interface TextDiff {
  original: string
  refined: string
  diff_markup: string
  changed_words_count: number
}

export interface HumanDecision {
  status: HumanDecisionStatus
  final_text: string
  reviewer_comments?: string | null
  decision_timestamp?: string | null
}

export interface Layer5Output {
  req_id: string
  original_text: string
  refined_text?: string | null
  diff?: TextDiff | null
  quality_summary?: Record<string, number> | null
  initial_defects_count: number
  justified_defects_count: number
  validation_verdict?: ValidationVerdict | null
  validation_critique?: string | null
  solution_summary?: string | null
  human_decision: HumanDecision
}

export interface PipelineExecutionResult {
  requirement: Requirement
  layer1_result?: Layer1Output | null
  layer2_result?: Layer2Output | null
  layer3_result?: Layer3Output | null
  layer4_result?: Layer4Output | null
  layer5_result?: Layer5Output | null
  execution_time_seconds: number
  status: string
  error_message?: string | null
}

export interface AnalysisOptions {
  provider?: string
  model?: string
  temperature?: number
  judge?: 'llm' | 'laya'
  laya_threshold?: number
  laya_base_url?: string
  laya_api_key?: string
  auto_accept_validated?: boolean
}

export interface BatchJobStatus {
  job_id: string
  status: 'queued' | 'running' | 'completed' | 'failed' | 'cancelled'
  total_requirements: number
  processed_count: number
  progress_percentage: number
  current_req_id?: string | null
  results: PipelineExecutionResult[]
  error_message?: string | null
  duration_seconds?: number | null
  avg_time_per_req?: number | null
  pipeline_mode?: string | null
  judge?: string | null
  model_name?: string | null
  start_time?: number | null
  completed_at?: number | null
}

export interface ProviderStatus {
  id: string
  name: string
  is_configured: boolean
  requires_key: boolean
  description: string
}

export interface LayaHealthResult {
  ok: boolean
  mode: 'remote_env' | 'remote_custom' | 'local' | 'unavailable' | string
  url_masked?: string | null
  status_code?: number | null
  loaded: string[]
  device?: string | null
  latency_ms?: number | null
  message: string
}

export interface SettingsState {
  provider: string
  model: string
  temperature: number
  judge: string
  laya_threshold: number
  laya_available: boolean
  laya_mode?: 'remote_env' | 'remote_custom' | 'local' | 'unavailable' | string
  laya_url_masked?: string | null
  laya_base_url?: string
  laya_api_key?: string
  providers: ProviderStatus[]
}

export interface ProjectInfo {
  project_id: string
  name: string
  files: string[]
}

export interface BenchmarkInfo {
  filename: string
  title: string
  size_bytes: number
}

export interface AlignedPair {
  req_id_v1?: string | null
  req_id_v2?: string | null
  text_v1?: string | null
  text_v2?: string | null
  section_v1?: string | null
  section_v2?: string | null
  alignment_confidence: number
  alignment_type: string
}

export interface ChangeRecord {
  req_id: string
  change_category: string
  summary_of_change: string
  detailed_diff?: string | null
  is_quality_refinement: boolean
  confidence: number
}

export interface BenchmarkResult {
  req_id: string
  original_v_n_text: string
  layer1_defects_flagged: string[]
  layer3_refinement_text?: string | null
  v_next_actual_text?: string | null
  historical_change_category: string
  correspondence_rating: 'MATCHED' | 'PARTIALLY_MATCHED' | 'NOT_MATCHED'
  explanation: string
  is_true_positive_prediction: boolean
}

export interface EvolutionResponse {
  project_name?: string | null
  aligned_pairs: AlignedPair[]
  change_records: ChangeRecord[]
  benchmark_results: BenchmarkResult[]
  summary_report: Record<string, any>
}

export interface AggregateMetrics {
  total_requirements: number
  total_refinements_proposed: number
  total_refinements_presented: number
  uar: number
  rrr: number
  fsr: number
  ipr: number
  apl: number
  layer2_discard_rate: number
  historical_matches: number
  historical_partial_matches: number
  historical_not_matches: number
}

export interface ProjectBreakdownItem {
  project: string
  total: number
  matched: number
  partial: number
  not_matched: number
  intent_preserved?: number
}

export interface EvaluationDashboardData {
  source: string
  judge?: string
  provider?: string
  model?: string
  metrics: AggregateMetrics
  project_breakdown: ProjectBreakdownItem[]
  raw_items_count: number
  results_sample?: Array<{
    pair_id: string
    project_name: string
    v_n_text: string
    v_n1_text: string
    refined_text?: string | null
    correspondence: string
    notes: string
    is_intent_preserved: boolean
  }>
}

export type RequirementAnalysisStatus =
  | 'queued'
  | 'running'
  | 'completed'
  | 'failed'
  | 'rate_limited'
  | 'skipped'

export type DocumentHumanStatus =
  | 'pending_review'
  | 'accepted'
  | 'rejected'
  | 'modified'

export interface DocumentRequirement {
  id: string
  document_id: string
  sequence_order: number
  req_id: string
  text: string
  requirement_type: 'functional' | 'non_functional' | 'unknown' | string
  section?: string | null
  page?: number | null
  analysis_status: RequirementAnalysisStatus
  layer1_output?: Layer1Output | null
  layer2_output?: Layer2Output | null
  layer3_output?: Layer3Output | null
  layer4_output?: Layer4Output | null
  execution_result?: PipelineExecutionResult | null
  overall_score?: number | null
  recommendation?: 'ACCEPT' | 'ACCEPT_WITH_REVISION' | 'FLAG_FOR_REVIEW' | 'REJECT' | string | null
  human_status: DocumentHumanStatus
  human_decision?: (HumanDecision & { author?: string }) | null
  final_text: string
  error_message?: string | null
  attempt_count: number
  locked_at?: string | null
  created_at?: string | null
  updated_at?: string | null
}

export interface SRSDocument {
  id: string
  title: string
  source_filename: string
  content_hash: string
  srs_context?: SRSContext | Record<string, unknown> | null
  settings_snapshot?: Record<string, unknown> | null
  total_requirements: number
  analyzed_count: number
  accepted_count: number
  rejected_count: number
  flagged_count: number
  created_at?: string | null
  updated_at?: string | null
  requirements?: DocumentRequirement[]
  reopened?: boolean
}

export type DocumentAnalyzeResponse = DocumentRequirement & {
  cached?: boolean
  document?: SRSDocument | null
}

export type DocumentDecisionResponse = DocumentRequirement & {
  document?: SRSDocument | null
}

export interface DBHealthInfo {
  status: string
  connected: boolean
  dialect: string
  url?: string
  pool?: string
  error?: string | null
}

import {
  AnalysisOptions,
  BatchJobStatus,
  BatchParseResponse,
  BenchmarkInfo,
  DBHealthInfo,
  DocumentAnalyzeResponse,
  DocumentDecisionResponse,
  DocumentRequirement,
  EvaluationDashboardData,
  EvolutionResponse,
  HumanDecisionStatus,
  LayaHealthResult,
  PipelineExecutionResult,
  ProjectInfo,
  Requirement,
  SettingsState,
  SRSContext,
  SRSDocument,
} from './types'

const BASE_URL = '' // Proxy forwards /api to backend

export class ApiError extends Error {
  status: number
  data?: any

  constructor(message: string, status: number, data?: any) {
    super(message)
    this.name = 'ApiError'
    this.status = status
    this.data = data
  }
}

async function handleResponse<T>(res: Response): Promise<T> {
  if (!res.ok) {
    let errMsg = `Request failed with status ${res.status}`
    let errData: any = undefined
    try {
      errData = await res.json()
      if (errData && errData.detail) {
        errMsg = typeof errData.detail === 'string' ? errData.detail : JSON.stringify(errData.detail)
      }
    } catch {
      // Use fallback status text
    }
    throw new ApiError(errMsg, res.status, errData)
  }
  return res.json() as Promise<T>
}

export const api = {
  // Single Analysis
  async analyzeRequirement(
    requirement: Requirement,
    srsContext?: SRSContext,
    options?: AnalysisOptions
  ): Promise<PipelineExecutionResult> {
    const res = await fetch(`${BASE_URL}/api/analyze`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ requirement, srs_context: srsContext, options }),
    })
    return handleResponse<PipelineExecutionResult>(res)
  },

  // Submit L5 Decision
  async submitDecision(
    reqId: string,
    status: HumanDecisionStatus,
    customText?: string,
    reviewerComments?: string
  ): Promise<PipelineExecutionResult> {
    const res = await fetch(`${BASE_URL}/api/decision`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        req_id: reqId,
        status,
        custom_text: customText,
        reviewer_comments: reviewerComments,
      }),
    })
    return handleResponse<PipelineExecutionResult>(res)
  },

  // Submit Bulk L5 Decisions (Accept All or Reject All in one click)
  async submitBulkDecision(
    reqIds: string[],
    status: HumanDecisionStatus,
    reviewerComments?: string
  ): Promise<PipelineExecutionResult[]> {
    try {
      const res = await fetch(`${BASE_URL}/api/decision/bulk`, {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({
          req_ids: reqIds,
          status,
          reviewer_comments: reviewerComments,
        }),
      })
      if (res.ok) {
        return await handleResponse<PipelineExecutionResult[]>(res)
      }
    } catch {
      // Fallback below if endpoint fails
    }

    // Resilient fallback to individual calls
    return Promise.all(
      reqIds.map((id) => api.submitDecision(id, status, undefined, reviewerComments))
    )
  },

  // Saved Results
  async getResults(): Promise<PipelineExecutionResult[]> {
    const res = await fetch(`${BASE_URL}/api/results`)
    return handleResponse<PipelineExecutionResult[]>(res)
  },

  async getResult(reqId: string): Promise<PipelineExecutionResult> {
    const res = await fetch(`${BASE_URL}/api/results/${encodeURIComponent(reqId)}`)
    return handleResponse<PipelineExecutionResult>(res)
  },

  async deleteResult(reqId: string): Promise<{ status: string }> {
    const res = await fetch(`${BASE_URL}/api/results/${encodeURIComponent(reqId)}`, {
      method: 'DELETE',
    })
    return handleResponse<{ status: string }>(res)
  },

  async clearResults(): Promise<{ status: string }> {
    const res = await fetch(`${BASE_URL}/api/results`, { method: 'DELETE' })
    return handleResponse<{ status: string }>(res)
  },

  // Batch
  async parseSrsFile(file: File, options?: { provider?: string; model?: string }): Promise<BatchParseResponse> {
    const formData = new FormData()
    formData.append('file', file)
    if (options?.provider) formData.append('provider', options.provider)
    if (options?.model) formData.append('model', options.model)
    const res = await fetch(`${BASE_URL}/api/batch/parse`, {
      method: 'POST',
      body: formData,
    })
    return handleResponse<BatchParseResponse>(res)
  },

  async parseRawText(text: string, title?: string, options?: { provider?: string; model?: string }): Promise<BatchParseResponse> {
    const formData = new FormData()
    formData.append('text', text)
    if (title) formData.append('title', title)
    if (options?.provider) formData.append('provider', options.provider)
    if (options?.model) formData.append('model', options.model)
    const res = await fetch(`${BASE_URL}/api/batch/parse-text`, {
      method: 'POST',
      body: formData,
    })
    return handleResponse<BatchParseResponse>(res)
  },

  async startBatchAnalysis(
    requirements: Requirement[],
    srsContext?: SRSContext,
    options?: AnalysisOptions
  ): Promise<{ job_id: string; status: string }> {
    const res = await fetch(`${BASE_URL}/api/batch/start`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ requirements, srs_context: srsContext, options }),
    })
    return handleResponse<{ job_id: string; status: string }>(res)
  },

  async getBatchJobStatus(jobId: string): Promise<BatchJobStatus> {
    const res = await fetch(`${BASE_URL}/api/batch/jobs/${encodeURIComponent(jobId)}`)
    return handleResponse<BatchJobStatus>(res)
  },

  async cancelBatchJob(jobId: string): Promise<{ job_id: string; status: string }> {
    const res = await fetch(`${BASE_URL}/api/batch/jobs/${encodeURIComponent(jobId)}/cancel`, {
      method: 'POST',
    })
    return handleResponse<{ job_id: string; status: string }>(res)
  },

  async resetBatchState(): Promise<{ status: string; message: string }> {
    const res = await fetch(`${BASE_URL}/api/batch/reset`, {
      method: 'POST',
    })
    return handleResponse<{ status: string; message: string }>(res)
  },

  // Evolution
  async getAvailableProjects(): Promise<ProjectInfo[]> {
    const res = await fetch(`${BASE_URL}/api/evolution/projects`)
    return handleResponse<ProjectInfo[]>(res)
  },

  async getBenchmarks(): Promise<BenchmarkInfo[]> {
    const res = await fetch(`${BASE_URL}/api/evolution/benchmarks`)
    return handleResponse<BenchmarkInfo[]>(res)
  },

  async getBenchmarkContent(filename: string): Promise<any> {
    const res = await fetch(`${BASE_URL}/api/evolution/benchmarks/${encodeURIComponent(filename)}`)
    return handleResponse<any>(res)
  },

  async compareEvolution(params: {
    project_name?: string
    v_n_text?: string
    v_n1_text?: string
    similarity_threshold?: number
    options?: AnalysisOptions
  }): Promise<EvolutionResponse> {
    const res = await fetch(`${BASE_URL}/api/evolution/compare`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(params),
    })
    return handleResponse<EvolutionResponse>(res)
  },

  // Evaluation
  async getEvaluationMetrics(): Promise<EvaluationDashboardData | null> {
    const res = await fetch(`${BASE_URL}/api/evaluation/metrics`)
    return handleResponse<EvaluationDashboardData | null>(res)
  },

  async runEvaluation(benchmarkFile: string, options?: AnalysisOptions): Promise<EvaluationDashboardData> {
    const res = await fetch(`${BASE_URL}/api/evaluation/run`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ benchmark_file: benchmarkFile, options }),
    })
    return handleResponse<EvaluationDashboardData>(res)
  },

  // Settings
  async getSettings(): Promise<SettingsState> {
    const res = await fetch(`${BASE_URL}/api/settings`)
    return handleResponse<SettingsState>(res)
  },

  async updateSettings(update: Partial<SettingsState>): Promise<SettingsState> {
    const res = await fetch(`${BASE_URL}/api/settings`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(update),
    })
    return handleResponse<SettingsState>(res)
  },

  async getLayaHealth(): Promise<LayaHealthResult> {
    const res = await fetch(`${BASE_URL}/api/settings/laya/health`)
    return handleResponse<LayaHealthResult>(res)
  },

  async testLayaConnection(baseUrl?: string, apiKey?: string): Promise<LayaHealthResult> {
    const res = await fetch(`${BASE_URL}/api/settings/laya/test`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        laya_base_url: baseUrl || undefined,
        laya_api_key: apiKey || undefined,
      }),
    })
    return handleResponse<LayaHealthResult>(res)
  },

  // Export
  async exportJson(results?: PipelineExecutionResult[]): Promise<void> {
    const res = await fetch(`${BASE_URL}/api/export/json`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ results }),
    })
    if (!res.ok) throw new Error('Failed to export JSON')
    const blob = await res.blob()
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sqam_results.json'
    a.click()
    window.URL.revokeObjectURL(url)
  },

  async exportCsv(results?: PipelineExecutionResult[]): Promise<void> {
    const res = await fetch(`${BASE_URL}/api/export/csv`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({ results }),
    })
    if (!res.ok) throw new Error('Failed to export CSV')
    const blob = await res.blob()
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    a.download = 'sqam_results.csv'
    a.click()
    window.URL.revokeObjectURL(url)
  },

  async exportPdf(
    results?: PipelineExecutionResult[],
    documentTitle?: string,
    requirementsOrder?: Requirement[]
  ): Promise<void> {
    const res = await fetch(`${BASE_URL}/api/export/pdf`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify({
        results,
        document_title: documentTitle,
        requirements_order: requirementsOrder,
      }),
    })
    if (!res.ok) throw new Error('Failed to export PDF')
    const blob = await res.blob()
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const safeTitle = (documentTitle || 'Updated_SRS').replace(/[^a-zA-Z0-9_\-\.]/g, '_')
    a.download = `${safeTitle}_Updated_SRS.pdf`
    a.click()
    window.URL.revokeObjectURL(url)
  },

  // -------------------------------------------------------------------------
  // Persistent SRS Document Workspaces & Per-Requirement Execution
  // -------------------------------------------------------------------------

  async getDbHealth(): Promise<DBHealthInfo> {
    const res = await fetch(`${BASE_URL}/api/health/db`)
    return handleResponse<DBHealthInfo>(res)
  },

  async createDocumentFromFile(
    file: File,
    options?: { title?: string; provider?: string; model?: string; reopenExisting?: boolean }
  ): Promise<SRSDocument> {
    const formData = new FormData()
    formData.append('file', file)
    if (options?.title) formData.append('title', options.title)
    if (options?.provider) formData.append('provider', options.provider)
    if (options?.model) formData.append('model', options.model)
    if (options?.reopenExisting !== undefined) {
      formData.append('reopen_existing', String(options.reopenExisting))
    }
    const res = await fetch(`${BASE_URL}/api/documents`, {
      method: 'POST',
      body: formData,
    })
    return handleResponse<SRSDocument>(res)
  },

  async createDocumentFromText(
    text: string,
    options?: { title?: string; provider?: string; model?: string; reopenExisting?: boolean }
  ): Promise<SRSDocument> {
    const formData = new FormData()
    formData.append('text', text)
    if (options?.title) formData.append('title', options.title)
    if (options?.provider) formData.append('provider', options.provider)
    if (options?.model) formData.append('model', options.model)
    if (options?.reopenExisting !== undefined) {
      formData.append('reopen_existing', String(options.reopenExisting))
    }
    const res = await fetch(`${BASE_URL}/api/documents`, {
      method: 'POST',
      body: formData,
    })
    return handleResponse<SRSDocument>(res)
  },

  async createDocumentFromRequirements(payload: {
    title: string
    source_filename?: string
    requirements: Array<{
      req_id?: string
      text: string
      requirement_type?: string
      req_type?: string
      section?: string | null
      page?: number | null
      source_page?: number | null
    }>
    srs_context?: SRSContext | Record<string, unknown> | null
    settings_snapshot?: Record<string, unknown>
    reopen_existing?: boolean
  }): Promise<SRSDocument> {
    const res = await fetch(`${BASE_URL}/api/documents`, {
      method: 'POST',
      headers: { 'Content-Type': 'application/json' },
      body: JSON.stringify(payload),
    })
    return handleResponse<SRSDocument>(res)
  },

  async listDocuments(limit = 50): Promise<{ documents: SRSDocument[]; count: number }> {
    const res = await fetch(`${BASE_URL}/api/documents?limit=${limit}`)
    return handleResponse<{ documents: SRSDocument[]; count: number }>(res)
  },

  async getDocument(docId: string): Promise<SRSDocument> {
    const res = await fetch(`${BASE_URL}/api/documents/${encodeURIComponent(docId)}`)
    return handleResponse<SRSDocument>(res)
  },

  async deleteDocument(docId: string): Promise<{ deleted: boolean; document_id: string }> {
    const res = await fetch(`${BASE_URL}/api/documents/${encodeURIComponent(docId)}`, {
      method: 'DELETE',
    })
    return handleResponse<{ deleted: boolean; document_id: string }>(res)
  },

  async analyzeDocumentRequirement(
    docId: string,
    rid: string,
    payload?: { force?: boolean; options?: AnalysisOptions }
  ): Promise<DocumentAnalyzeResponse> {
    const res = await fetch(
      `${BASE_URL}/api/documents/${encodeURIComponent(docId)}/requirements/${encodeURIComponent(rid)}/analyze`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload || {}),
      }
    )
    return handleResponse<DocumentAnalyzeResponse>(res)
  },

  async submitDocumentDecision(
    docId: string,
    rid: string,
    payload: {
      status: string
      modified_text?: string
      comments?: string
      author?: string
    }
  ): Promise<DocumentDecisionResponse> {
    const res = await fetch(
      `${BASE_URL}/api/documents/${encodeURIComponent(docId)}/requirements/${encodeURIComponent(rid)}/decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    )
    return handleResponse<DocumentDecisionResponse>(res)
  },

  async submitDocumentBulkDecision(
    docId: string,
    payload: {
      requirement_ids?: string[]
      status: string
      comments?: string
      author?: string
    }
  ): Promise<{
    updated_count: number
    requirements: DocumentRequirement[]
    document: SRSDocument | null
  }> {
    const res = await fetch(
      `${BASE_URL}/api/documents/${encodeURIComponent(docId)}/requirements/bulk-decision`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify(payload),
      }
    )
    return handleResponse<{
      updated_count: number
      requirements: DocumentRequirement[]
      document: SRSDocument | null
    }>(res)
  },

  async resetDocumentRequirement(
    docId: string,
    rid: string,
    clearAnalysis = false
  ): Promise<DocumentDecisionResponse> {
    const res = await fetch(
      `${BASE_URL}/api/documents/${encodeURIComponent(docId)}/requirements/${encodeURIComponent(rid)}/reset`,
      {
        method: 'POST',
        headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ clear_analysis: clearAnalysis }),
      }
    )
    return handleResponse<DocumentDecisionResponse>(res)
  },

  async exportDocument(
    docId: string,
    format: 'json' | 'csv' | 'pdf',
    filter: 'all' | 'accepted_only' | 'completed_only' | 'reviewed_only' = 'all',
    documentTitle?: string
  ): Promise<void> {
    const res = await fetch(
      `${BASE_URL}/api/documents/${encodeURIComponent(docId)}/export?format=${format}&filter=${filter}`
    )
    if (!res.ok) throw new Error(`Failed to export ${format.toUpperCase()}`)
    const blob = await res.blob()
    const url = window.URL.createObjectURL(blob)
    const a = document.createElement('a')
    a.href = url
    const safeTitle = (documentTitle || 'sqam_document').replace(/[^a-zA-Z0-9_\-\.]/g, '_')
    a.download = format === 'pdf' ? `${safeTitle}_${filter}_SRS.pdf` : `${safeTitle}_${filter}.${format}`
    a.click()
    window.URL.revokeObjectURL(url)
  },
}

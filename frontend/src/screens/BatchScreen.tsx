import React, { useState, useEffect, useRef, useMemo } from 'react'
import {
  UploadCloud,
  FileText,
  Play,
  Download,
  Search,
  Filter,
  CheckCircle2,
  XCircle,
  Clock,
  ArrowUpDown,
  X,
  AlertCircle,
  FileCode,
  Layers,
  ChevronLeft,
  ChevronRight,
  Database,
  Square,
  RotateCcw,
  Timer,
  EyeOff,
  Zap,
  ThumbsUp,
  ThumbsDown,
  CheckCheck,
  Check,
  Edit3,
  FolderOpen,
  Trash2,
  FastForward,
  RefreshCw,
} from 'lucide-react'
import {
  AmbiguousStatement,
  DBHealthInfo,
  DocumentRequirement,
  ExtractionValidationSummary,
  HumanDecisionStatus,
  PipelineExecutionResult,
  Requirement,
  SettingsState,
  SRSContext,
  SRSDocument,
} from '../types'
import { LayerStepper } from '../components/LayerStepper'
import { api, ApiError } from '../api'

interface BatchScreenProps {
  settings: SettingsState | null
}

export interface ExecutionMetrics {
  durationSeconds: number
  avgTimePerReq: number
  totalRequirements: number
  pipelineMode: string
  judge: string
  model: string
  completedAt: string
}

export function formatDuration(sec: number): string {
  if (sec <= 0) return '0.00s'
  if (sec < 60) return `${sec.toFixed(2)}s`
  const mins = Math.floor(sec / 60)
  const rem = (sec % 60).toFixed(1)
  return `${mins}m ${rem}s`
}

const ACTIVE_DOC_STORAGE_KEY = 'sqam_active_doc_id'

function docRowToPipelineResult(row: DocumentRequirement): PipelineExecutionResult | null {
  const mappedStatus: HumanDecisionStatus =
    row.human_status === 'modified'
      ? 'edited_by_human'
      : ((row.human_status as HumanDecisionStatus) || 'pending_review')

  if (row.execution_result && row.execution_result.requirement) {
    const base = row.execution_result
    return {
      ...base,
      layer5_result: base.layer5_result
        ? {
            ...base.layer5_result,
            human_decision: {
              ...base.layer5_result.human_decision,
              status: mappedStatus,
              final_text:
                row.final_text ||
                base.layer5_result.human_decision?.final_text ||
                row.text,
              reviewer_comments:
                row.human_decision?.reviewer_comments ??
                base.layer5_result.human_decision?.reviewer_comments ??
                null,
              decision_timestamp:
                row.human_decision?.decision_timestamp ??
                base.layer5_result.human_decision?.decision_timestamp ??
                null,
            },
          }
        : null,
    }
  }

  if (!row.layer1_output) return null

  return {
    requirement: {
      req_id: row.req_id,
      text: row.text,
      req_type: row.requirement_type === 'non_functional' ? 'Non-Functional' : 'Functional',
      section: row.section,
      source_page: row.page,
    },
    layer1_result: row.layer1_output || null,
    layer2_result: row.layer2_output || null,
    layer3_result: row.layer3_output || null,
    layer4_result: row.layer4_output || null,
    layer5_result: {
      req_id: row.req_id,
      original_text: row.text,
      refined_text: row.layer3_output?.refined_text || null,
      validation_verdict: row.layer4_output?.verdict || null,
      validation_critique: row.layer4_output?.critique_and_feedback || null,
      initial_defects_count: row.layer1_output?.shortcomings?.length || 0,
      justified_defects_count: row.layer2_output?.retained_defects?.length || 0,
      human_decision: {
        status: mappedStatus,
        final_text: row.final_text || row.text,
        reviewer_comments: row.human_decision?.reviewer_comments || null,
        decision_timestamp: row.human_decision?.decision_timestamp || null,
      },
    },
    execution_time_seconds: 0,
    status: row.analysis_status,
    error_message: row.error_message || null,
  }
}

export const BatchScreen: React.FC<BatchScreenProps> = ({ settings }) => {
  // Persistent Document Workspace state
  const [activeDoc, setActiveDoc] = useState<SRSDocument | null>(null)
  const [docRequirements, setDocRequirements] = useState<DocumentRequirement[]>([])
  const [recentDocs, setRecentDocs] = useState<SRSDocument[]>([])
  const [showRecentDocs, setShowRecentDocs] = useState(false)
  const [dbHealth, setDbHealth] = useState<DBHealthInfo | null>(null)

  // Legacy fallback state (used when no DB workspace is active, e.g. /api/results fallback)
  const [legacyResults, setLegacyResults] = useState<PipelineExecutionResult[]>([])

  // Upload & Parsing state
  const [file, setFile] = useState<File | null>(null)
  const [docTitle, setDocTitle] = useState('')
  const [extractionSummary, setExtractionSummary] = useState<ExtractionValidationSummary | null>(null)
  const [ambiguousStatements, setAmbiguousStatements] = useState<AmbiguousStatement[]>([])
  const [showAmbiguous, setShowAmbiguous] = useState(false)
  const [isParsing, setIsParsing] = useState(false)
  const [parseError, setParseError] = useState<string | null>(null)

  // Client-Driven Queue Runner state
  const [isRunningQueue, setIsRunningQueue] = useState(false)
  const [runningRowIds, setRunningRowIds] = useState<Set<string>>(new Set())
  const [concurrency, setConcurrency] = useState<1 | 2 | 3>(1)
  const [queueTargetTotal, setQueueTargetTotal] = useState(0)
  const [queueCompletedInRun, setQueueCompletedInRun] = useState(0)
  const [currentReqLabel, setCurrentReqLabel] = useState<string | null>(null)
  const [jobError, setJobError] = useState<string | null>(null)
  const cancelQueueRef = useRef<boolean>(false)

  // Row selection checkboxes for Run Selected / Bulk Selected
  const [selectedRowIds, setSelectedRowIds] = useState<Set<string>>(new Set())

  // Execution Timing & Benchmarking
  const [showExecutionTime, setShowExecutionTime] = useState<boolean>(() => {
    try {
      return localStorage.getItem('sqam_show_execution_time') !== 'false'
    } catch {
      return true
    }
  })
  const [executionMetrics, setExecutionMetrics] = useState<ExecutionMetrics | null>(() => {
    try {
      const saved = localStorage.getItem('sqam_batch_execution_metrics')
      return saved ? JSON.parse(saved) : null
    } catch {
      return null
    }
  })
  const [liveElapsedSeconds, setLiveElapsedSeconds] = useState<number>(0)
  const jobStartTimeRef = useRef<number | null>(null)
  const liveTimerRef = useRef<ReturnType<typeof setInterval> | null>(null)

  // Table filtering & sorting
  const [searchQuery, setSearchQuery] = useState('')
  const [typeFilter, setTypeFilter] = useState<'all' | 'functional' | 'non-functional'>('all')
  const [statusFilter, setStatusFilter] = useState<'all' | 'queued' | 'running' | 'completed' | 'failed' | 'rate_limited'>('all')
  const [verdictFilter, setVerdictFilter] = useState<'all' | 'validated' | 'rejected' | 'pending'>('all')
  const [decisionFilter, setDecisionFilter] = useState<'all' | 'accepted' | 'rejected' | 'pending_review' | 'edited_by_human' | 'modified'>('all')
  const [sortField, setSortField] = useState<'sequence' | 'id' | 'score' | 'defects'>('sequence')
  const [sortAsc, setSortAsc] = useState(true)

  // Slide-over Drawer for 5-Layer Inspection (persistent row OR legacy result)
  const [selectedDocRowId, setSelectedDocRowId] = useState<string | null>(null)
  const [selectedLegacyResult, setSelectedLegacyResult] = useState<PipelineExecutionResult | null>(null)
  const [drawerLayerTab, setDrawerLayerTab] = useState<'all' | 1 | 2 | 3 | 4 | 5>('all')

  // Inline / Bulk Human Decision & Export state
  const [rowDecisionBusyId, setRowDecisionBusyId] = useState<string | null>(null)
  const [isBulkSubmitting, setIsBulkSubmitting] = useState(false)
  const [bulkActionType, setBulkActionType] = useState<'accepted' | 'rejected' | null>(null)
  const [bulkFeedbackMessage, setBulkFeedbackMessage] = useState<string | null>(null)
  const [exportFilter, setExportFilter] = useState<'all' | 'completed_only' | 'accepted_only' | 'reviewed_only'>('all')
  const [isExporting, setIsExporting] = useState(false)

  const toggleShowExecutionTime = () => {
    setShowExecutionTime((prev) => {
      const next = !prev
      try {
        localStorage.setItem('sqam_show_execution_time', String(next))
      } catch {}
      return next
    })
  }

  const refreshRecentDocuments = async () => {
    if (typeof api.listDocuments !== 'function') return
    try {
      const res = await api.listDocuments(30)
      if (res && Array.isArray(res.documents)) {
        setRecentDocs(res.documents)
      }
    } catch {
      // Ignore if backend unavailable
    }
  }

  const loadWorkspaceById = async (docId: string) => {
    if (typeof api.getDocument !== 'function') return
    try {
      const doc = await api.getDocument(docId)
      setActiveDoc(doc)
      setDocRequirements(doc.requirements || [])
      setDocTitle(doc.title)
      setSelectedRowIds(new Set())
      setJobError(null)
      try {
        localStorage.setItem(ACTIVE_DOC_STORAGE_KEY, doc.id)
      } catch {}
    } catch {
      // Workspace may have been deleted; clear stale pointer
      try {
        localStorage.removeItem(ACTIVE_DOC_STORAGE_KEY)
      } catch {}
    }
  }

  // Initial hydrate on mount: DB health, recent docs, saved workspace OR legacy /api/results fallback
  useEffect(() => {
    let cancelled = false

    const init = async () => {
      if (typeof api.getDbHealth === 'function') {
        api.getDbHealth().then((h) => {
          if (!cancelled) setDbHealth(h)
        }).catch(() => {})
      }

      if (typeof api.listDocuments === 'function') {
        refreshRecentDocuments()
      }

      let restoredWorkspace = false
      try {
        const savedDocId = localStorage.getItem(ACTIVE_DOC_STORAGE_KEY)
        if (savedDocId && typeof api.getDocument === 'function') {
          const doc = await api.getDocument(savedDocId)
          if (!cancelled && doc && doc.id) {
            setActiveDoc(doc)
            setDocRequirements(doc.requirements || [])
            setDocTitle(doc.title)
            restoredWorkspace = true
          }
        }
      } catch {
        try {
          localStorage.removeItem(ACTIVE_DOC_STORAGE_KEY)
        } catch {}
      }

      if (!restoredWorkspace && typeof api.getResults === 'function') {
        try {
          const resList = await api.getResults()
          if (!cancelled && resList && resList.length > 0) {
            setLegacyResults(resList)
          }
        } catch {
          // Ignore
        }
      }
    }

    init()

    return () => {
      cancelled = true
      cancelQueueRef.current = true
      if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    }
  }, [])

  // -------------------------------------------------------------------------
  // Ingestion Handlers (create persistent workspace immediately)
  // -------------------------------------------------------------------------

  const handleFileUpload = async (uploadedFile: File) => {
    setFile(uploadedFile)
    setIsParsing(true)
    setParseError(null)
    setShowAmbiguous(false)
    setJobError(null)
    setBulkFeedbackMessage(null)

    try {
      if (typeof api.createDocumentFromFile === 'function') {
        const doc = await api.createDocumentFromFile(uploadedFile, {
          provider: settings?.provider,
          model: settings?.model,
          reopenExisting: false,
        })
        setActiveDoc(doc)
        setDocRequirements(doc.requirements || [])
        setDocTitle(doc.title)
        setLegacyResults([])
        setSelectedRowIds(new Set())
        setExtractionSummary(null)
        setAmbiguousStatements([])
        try {
          localStorage.setItem(ACTIVE_DOC_STORAGE_KEY, doc.id)
        } catch {}
        await refreshRecentDocuments()
        setBulkFeedbackMessage(
          `Saved workspace "${doc.title}" with ${doc.total_requirements} queued requirements.`
        )
      } else {
        // Legacy fallback if createDocumentFromFile is mocked away
        const parsed = await api.parseSrsFile(uploadedFile, {
          provider: settings?.provider,
          model: settings?.model,
        })
        setDocTitle(parsed.document_title)
        setExtractionSummary(parsed.validation_summary || null)
        setAmbiguousStatements(parsed.ambiguous_statements || [])
      }
    } catch (err: any) {
      setParseError(err.message || 'Failed to parse and save document.')
    } finally {
      setIsParsing(false)
    }
  }

  const loadSampleBenchmark = async (benchmarkFilename: string) => {
    setIsParsing(true)
    setParseError(null)
    setJobError(null)
    setBulkFeedbackMessage(null)

    try {
      const data = await api.getBenchmarkContent(benchmarkFilename)
      const reqs: Requirement[] = (data || []).map((item: any, idx: number) => ({
        req_id: item.pair_id || `REQ-${idx + 1}`,
        text: item.v_n_text || item.text || '',
        req_type: 'Functional',
        section: item.section || 'Benchmark Specification',
      }))

      if (typeof api.createDocumentFromRequirements === 'function') {
        const doc = await api.createDocumentFromRequirements({
          title: benchmarkFilename,
          source_filename: benchmarkFilename,
          requirements: reqs,
          settings_snapshot: settings
            ? {
                provider: settings.provider,
                model: settings.model,
                temperature: settings.temperature,
                judge: settings.judge,
                laya_threshold: settings.laya_threshold,
              }
            : undefined,
        })
        setActiveDoc(doc)
        setDocRequirements(doc.requirements || [])
        setDocTitle(doc.title)
        setLegacyResults([])
        setSelectedRowIds(new Set())
        try {
          localStorage.setItem(ACTIVE_DOC_STORAGE_KEY, doc.id)
        } catch {}
        await refreshRecentDocuments()
      }
    } catch (err: any) {
      setParseError(err.message || 'Failed to load benchmark.')
    } finally {
      setIsParsing(false)
    }
  }

  // -------------------------------------------------------------------------
  // Client-Driven Per-Requirement Queue Runner (Vercel-Safe, Resumable)
  // -------------------------------------------------------------------------

  const runQueue = async (targetIds: string[], force = false) => {
    if (!activeDoc || targetIds.length === 0) return

    setJobError(null)
    setBulkFeedbackMessage(null)
    cancelQueueRef.current = false
    setIsRunningQueue(true)
    setQueueTargetTotal(targetIds.length)
    setQueueCompletedInRun(0)

    const startTimeMs = Date.now()
    jobStartTimeRef.current = startTimeMs
    setLiveElapsedSeconds(0)
    if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    liveTimerRef.current = setInterval(() => {
      if (jobStartTimeRef.current) {
        setLiveElapsedSeconds(Math.round((Date.now() - jobStartTimeRef.current) / 100) / 10)
      }
    }, 100)

    const judgeMode = (settings?.judge as 'llm' | 'laya') || 'llm'
    const modelName = settings?.model || 'default'
    const options = {
      provider: settings?.provider || 'mock',
      model: settings?.model,
      temperature: settings?.temperature ?? 0.0,
      judge: judgeMode,
      laya_threshold: settings?.laya_threshold ?? 0.25,
      ...(settings?.laya_base_url ? { laya_base_url: settings.laya_base_url } : {}),
      ...(settings?.laya_api_key ? { laya_api_key: settings.laya_api_key } : {}),
    }

    const queue = [...targetIds]
    let completedCount = 0
    let hitRateLimit = false

    const worker = async () => {
      while (queue.length > 0 && !cancelQueueRef.current) {
        const rid = queue.shift()
        if (!rid) break

        const currentRow = docRequirements.find((r) => r.id === rid)
        setCurrentReqLabel(currentRow?.req_id || rid)

        // Optimistically show running state on this specific row
        setRunningRowIds((prev) => {
          const next = new Set(prev)
          next.add(rid)
          return next
        })
        setDocRequirements((prev) =>
          prev.map((r) => (r.id === rid ? { ...r, analysis_status: 'running', error_message: null } : r))
        )

        try {
          const updated = await api.analyzeDocumentRequirement(activeDoc.id, rid, {
            force,
            options,
          })

          // Merge response carefully without clobbering any newer local state
          setDocRequirements((prev) =>
            prev.map((r) => {
              if (r.id !== rid) return r
              const { document: _doc, cached: _cached, ...rowFields } = updated
              return { ...r, ...rowFields, id: r.id }
            })
          )
          if (updated.document) {
            setActiveDoc((prev) => (prev ? { ...prev, ...updated.document } : updated.document || null))
          }
          completedCount += 1
          setQueueCompletedInRun(completedCount)
        } catch (err: any) {
          if (err instanceof ApiError && err.status === 429) {
            hitRateLimit = true
            cancelQueueRef.current = true
            const detailMsg = err.message || 'Provider rate limit reached (HTTP 429).'
            setDocRequirements((prev) =>
              prev.map((r) =>
                r.id === rid
                  ? { ...r, analysis_status: 'rate_limited', error_message: detailMsg }
                  : r
              )
            )
            setJobError(
              `Rate limit reached at ${currentRow?.req_id || rid}. Progress saved — wait a moment and click "Retry Failed / Rate-Limited".`
            )
          } else if (err instanceof ApiError && err.status === 409) {
            // Another worker currently holds lock; skip gracefully
          } else {
            const errMsg = err?.message || 'Requirement analysis failed.'
            setDocRequirements((prev) =>
              prev.map((r) =>
                r.id === rid ? { ...r, analysis_status: 'failed', error_message: errMsg } : r
              )
            )
          }
          completedCount += 1
          setQueueCompletedInRun(completedCount)
        } finally {
          setRunningRowIds((prev) => {
            const next = new Set(prev)
            next.delete(rid)
            return next
          })
        }
      }
    }

    const workerCount = Math.max(1, Math.min(concurrency, queue.length))
    await Promise.all(Array.from({ length: workerCount }, () => worker()))

    if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    setIsRunningQueue(false)
    setCurrentReqLabel(null)

    if (!cancelQueueRef.current && !hitRateLimit) {
      const finalDuration = Math.round(((Date.now() - startTimeMs) / 1000) * 100) / 100
      const count = targetIds.length || 1
      const metrics: ExecutionMetrics = {
        durationSeconds: finalDuration,
        avgTimePerReq: Math.round((finalDuration / count) * 100) / 100,
        totalRequirements: count,
        pipelineMode: judgeMode === 'laya' ? 'LAYA Integrated' : `Pure LLM (${modelName})`,
        judge: judgeMode,
        model: modelName,
        completedAt: new Date().toLocaleTimeString(),
      }
      setExecutionMetrics(metrics)
      try {
        localStorage.setItem('sqam_batch_execution_metrics', JSON.stringify(metrics))
      } catch {}
    }

    await refreshRecentDocuments()
  }

  const stopQueue = () => {
    cancelQueueRef.current = true
    if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    setIsRunningQueue(false)
    setCurrentReqLabel(null)
  }

  const runAllRemaining = () => {
    const remainingIds = docRequirements
      .filter((r) => r.analysis_status !== 'completed' && r.analysis_status !== 'running')
      .map((r) => r.id)
    if (remainingIds.length > 0) {
      runQueue(remainingIds, false)
    }
  }

  const runSelectedRows = () => {
    const selectedList = docRequirements.filter((r) => selectedRowIds.has(r.id))
    const incomplete = selectedList.filter((r) => r.analysis_status !== 'completed')
    if (incomplete.length > 0) {
      runQueue(
        incomplete.map((r) => r.id),
        false
      )
    } else if (selectedList.length > 0) {
      // Explicit re-analysis when user selected only completed rows
      runQueue(
        selectedList.map((r) => r.id),
        true
      )
    }
  }

  const retryFailedRows = () => {
    const failedIds = docRequirements
      .filter((r) => r.analysis_status === 'failed' || r.analysis_status === 'rate_limited')
      .map((r) => r.id)
    if (failedIds.length > 0) {
      runQueue(failedIds, false)
    }
  }

  const runSingleRow = (row: DocumentRequirement, force = false) => {
    runQueue([row.id], force)
  }

  const runFromRow = (row: DocumentRequirement) => {
    const sliceIds = docRequirements
      .filter(
        (r) =>
          r.sequence_order >= row.sequence_order &&
          r.analysis_status !== 'completed' &&
          r.analysis_status !== 'running'
      )
      .map((r) => r.id)
    if (sliceIds.length > 0) {
      runQueue(sliceIds, false)
    }
  }

  const resetRowStatus = async (row: DocumentRequirement) => {
    if (!activeDoc) return
    try {
      const updated = await api.resetDocumentRequirement(activeDoc.id, row.id, false)
      setDocRequirements((prev) =>
        prev.map((r) => {
          if (r.id !== row.id) return r
          const { document: _doc, ...fields } = updated
          return { ...r, ...fields }
        })
      )
      if (updated.document) {
        setActiveDoc((prev) => (prev ? { ...prev, ...updated.document } : updated.document || null))
      }
    } catch (err: any) {
      setJobError(err.message || 'Failed to reset requirement.')
    }
  }

  const resetBatch = async () => {
    stopQueue()
    setActiveDoc(null)
    setDocRequirements([])
    setLegacyResults([])
    setSelectedRowIds(new Set())
    setExtractionSummary(null)
    setAmbiguousStatements([])
    setShowAmbiguous(false)
    setTypeFilter('all')
    setStatusFilter('all')
    setVerdictFilter('all')
    setDecisionFilter('all')
    setFile(null)
    setDocTitle('')
    setJobError(null)
    setSelectedDocRowId(null)
    setSelectedLegacyResult(null)
    setExecutionMetrics(null)
    setLiveElapsedSeconds(0)
    jobStartTimeRef.current = null
    setBulkFeedbackMessage(null)
    try {
      localStorage.removeItem(ACTIVE_DOC_STORAGE_KEY)
      localStorage.removeItem('sqam_batch_execution_metrics')
    } catch {}
    if (typeof api.resetBatchState === 'function') {
      try {
        await api.resetBatchState()
      } catch {}
    }
  }

  // -------------------------------------------------------------------------
  // Human Decision Handlers (Works Even While Other Rows Run!)
  // -------------------------------------------------------------------------

  const isLegacyMode = !activeDoc && legacyResults.length > 0

  const handleRowDecision = async (
    row: DocumentRequirement,
    status: 'accepted' | 'rejected' | 'modified' | 'pending_review',
    modifiedText?: string,
    comments?: string
  ): Promise<DocumentRequirement | null> => {
    if (!activeDoc) return null
    setRowDecisionBusyId(row.id)
    setBulkFeedbackMessage(null)
    try {
      const updated = await api.submitDocumentDecision(activeDoc.id, row.id, {
        status,
        modified_text: modifiedText,
        comments,
      })
      const { document: docSummary, ...rowFields } = updated
      setDocRequirements((prev) =>
        prev.map((r) => (r.id === row.id ? { ...r, ...rowFields } : r))
      )
      if (docSummary) {
        setActiveDoc((prev) => (prev ? { ...prev, ...docSummary } : docSummary))
      }
      return rowFields as DocumentRequirement
    } catch (err: any) {
      setJobError(`Failed to save review decision: ${err.message}`)
      return null
    } finally {
      setRowDecisionBusyId(null)
    }
  }

  const handleBulkDecision = async (status: 'accepted' | 'rejected') => {
    setBulkFeedbackMessage(null)

    // Legacy fallback path (preserves existing BatchScreen.test.tsx contract)
    if (isLegacyMode) {
      const eligibleResults = legacyResults.filter((r) => r.layer5_result || r.status === 'completed')
      if (eligibleResults.length === 0) return

      const reqIds = eligibleResults.map((r) => r.requirement.req_id)
      setIsBulkSubmitting(true)
      setBulkActionType(status)

      try {
        const comment =
          status === 'accepted' ? 'Accepted all in one click' : 'Rejected all (retaining original)'
        const updatedList = await api.submitBulkDecision(reqIds, status, comment)
        const updatedMap = new Map<string, PipelineExecutionResult>()
        if (updatedList && updatedList.length > 0) {
          updatedList.forEach((u) => updatedMap.set(u.requirement.req_id, u))
        }

        setLegacyResults((prev) =>
          prev.map((r) => {
            if (!reqIds.includes(r.requirement.req_id)) return r
            const fromServer = updatedMap.get(r.requirement.req_id)
            if (fromServer) return fromServer
            if (r.layer5_result) {
              const final =
                status === 'accepted'
                  ? r.layer5_result.refined_text || r.requirement.text
                  : r.requirement.text
              return {
                ...r,
                layer5_result: {
                  ...r.layer5_result,
                  human_decision: {
                    ...r.layer5_result.human_decision,
                    status,
                    final_text: final,
                    reviewer_comments: comment,
                    decision_timestamp: new Date().toISOString(),
                  },
                },
              }
            }
            return r
          })
        )

        setBulkFeedbackMessage(
          status === 'accepted'
            ? `All ${reqIds.length} requirements accepted in one click. You can still review and edit individual requirements below.`
            : `All ${reqIds.length} requirements rejected in one click (original specifications retained). You can still review and edit individual requirements below.`
        )
      } catch (err: any) {
        setBulkFeedbackMessage(`Failed to apply bulk decision: ${err.message}`)
      } finally {
        setIsBulkSubmitting(false)
        setBulkActionType(null)
      }
      return
    }

    // Persistent DB Workspace path
    if (!activeDoc) return
    const completedRows = docRequirements.filter((r) => r.analysis_status === 'completed')
    const selectedCompleted = completedRows.filter((r) => selectedRowIds.has(r.id))
    const targetRows = selectedCompleted.length > 0 ? selectedCompleted : completedRows
    if (targetRows.length === 0) return

    setIsBulkSubmitting(true)
    setBulkActionType(status)
    try {
      const comment =
        status === 'accepted'
          ? `Accepted ${targetRows.length} requirement(s) in bulk`
          : `Rejected ${targetRows.length} requirement(s) in bulk (original text retained)`

      const resp = await api.submitDocumentBulkDecision(activeDoc.id, {
        requirement_ids: targetRows.map((r) => r.id),
        status,
        comments: comment,
      })

      const updatedById = new Map(resp.requirements.map((r) => [r.id, r]))
      setDocRequirements((prev) => prev.map((r) => updatedById.get(r.id) || r))
      if (resp.document) {
        setActiveDoc((prev) => (prev ? { ...prev, ...resp.document } : resp.document))
      }

      setBulkFeedbackMessage(
        status === 'accepted'
          ? `Accepted ${resp.updated_count} completed requirement(s). Other queued/running items remain independent.`
          : `Rejected ${resp.updated_count} completed requirement(s). Original wording retained.`
      )
    } catch (err: any) {
      setBulkFeedbackMessage(`Failed to apply bulk decision: ${err.message}`)
    } finally {
      setIsBulkSubmitting(false)
      setBulkActionType(null)
    }
  }

  // -------------------------------------------------------------------------
  // Export Handlers (DB-Backed with Partial Filter OR Legacy Fallback)
  // -------------------------------------------------------------------------

  const handleExport = async (format: 'json' | 'csv' | 'pdf') => {
    setIsExporting(true)
    try {
      if (activeDoc && typeof api.exportDocument === 'function') {
        await api.exportDocument(activeDoc.id, format, exportFilter, activeDoc.title)
        setBulkFeedbackMessage(
          `Exported ${format.toUpperCase()} (${exportFilter.replace(/_/g, ' ')}) directly from saved workspace.`
        )
      } else if (legacyResults.length > 0) {
        if (format === 'json') await api.exportJson(legacyResults)
        else if (format === 'csv') await api.exportCsv(legacyResults)
        else await api.exportPdf(legacyResults, docTitle || 'Software_Requirements_Specification', [])
        setBulkFeedbackMessage('Updated SRS exported successfully!')
      }
    } catch (err: any) {
      alert(`Failed to export ${format.toUpperCase()}: ${err.message}`)
    } finally {
      setIsExporting(false)
    }
  }

  // -------------------------------------------------------------------------
  // Derived Stats & Filtered/Sorted Table Rows
  // -------------------------------------------------------------------------

  const counts = useMemo(() => {
    if (isLegacyMode) {
      return {
        total: legacyResults.length,
        completed: legacyResults.length,
        queued: 0,
        running: 0,
        failed: 0,
        accepted: legacyResults.filter((r) => r.layer5_result?.human_decision?.status === 'accepted').length,
        rejected: legacyResults.filter((r) => r.layer5_result?.human_decision?.status === 'rejected').length,
        edited: legacyResults.filter((r) => r.layer5_result?.human_decision?.status === 'edited_by_human').length,
        pending: legacyResults.filter(
          (r) =>
            !r.layer5_result?.human_decision?.status ||
            r.layer5_result?.human_decision?.status === 'pending_review'
        ).length,
      }
    }
    const completed = docRequirements.filter((r) => r.analysis_status === 'completed')
    return {
      total: docRequirements.length,
      completed: completed.length,
      queued: docRequirements.filter((r) => r.analysis_status === 'queued').length,
      running: docRequirements.filter((r) => r.analysis_status === 'running' || runningRowIds.has(r.id)).length,
      failed: docRequirements.filter(
        (r) => r.analysis_status === 'failed' || r.analysis_status === 'rate_limited'
      ).length,
      accepted: docRequirements.filter((r) => r.human_status === 'accepted').length,
      rejected: docRequirements.filter((r) => r.human_status === 'rejected').length,
      edited: docRequirements.filter((r) => r.human_status === 'modified').length,
      pending: completed.filter((r) => r.human_status === 'pending_review').length,
    }
  }, [isLegacyMode, legacyResults, docRequirements, runningRowIds])

  const filteredDocRows = useMemo(() => {
    const list = docRequirements.filter((row) => {
      const q = searchQuery.toLowerCase()
      const matchesSearch =
        row.req_id.toLowerCase().includes(q) ||
        row.text.toLowerCase().includes(q) ||
        (row.section || '').toLowerCase().includes(q)
      if (!matchesSearch) return false

      if (typeFilter !== 'all') {
        const isNfr = row.requirement_type === 'non_functional'
        if (typeFilter === 'functional' && isNfr) return false
        if (typeFilter === 'non-functional' && !isNfr) return false
      }

      if (statusFilter !== 'all' && row.analysis_status !== statusFilter) return false

      if (verdictFilter !== 'all') {
        const verd = row.layer4_output?.verdict
        if (verdictFilter === 'pending' && verd) return false
        if (verdictFilter === 'validated' && verd !== 'validated') return false
        if (verdictFilter === 'rejected' && verd !== 'rejected') return false
      }

      if (decisionFilter !== 'all') {
        const target = decisionFilter === 'edited_by_human' ? 'modified' : decisionFilter
        if (row.human_status !== target) return false
      }

      return true
    })

    list.sort((a, b) => {
      let cmp = 0
      if (sortField === 'sequence') {
        cmp = a.sequence_order - b.sequence_order
      } else if (sortField === 'id') {
        cmp = a.req_id.localeCompare(b.req_id)
      } else if (sortField === 'score') {
        const sA = a.overall_score ?? -1
        const sB = b.overall_score ?? -1
        cmp = sA - sB
      } else if (sortField === 'defects') {
        const dA = a.layer1_output?.shortcomings?.length ?? -1
        const dB = b.layer1_output?.shortcomings?.length ?? -1
        cmp = dA - dB
      }
      return sortAsc ? cmp : -cmp
    })

    return list
  }, [docRequirements, searchQuery, typeFilter, statusFilter, verdictFilter, decisionFilter, sortField, sortAsc])

  const filteredLegacyRows = useMemo(() => {
    if (!isLegacyMode) return []
    const list = legacyResults.filter((res) => {
      const req = res.requirement
      const q = searchQuery.toLowerCase()
      const matchesSearch =
        req.req_id.toLowerCase().includes(q) ||
        req.text.toLowerCase().includes(q) ||
        (req.section || '').toLowerCase().includes(q)
      if (!matchesSearch) return false

      if (typeFilter !== 'all') {
        const isNfr = (req.req_type || 'Functional').toLowerCase().includes('non')
        if (typeFilter === 'functional' && isNfr) return false
        if (typeFilter === 'non-functional' && !isNfr) return false
      }
      if (verdictFilter !== 'all') {
        const verd = res.layer4_result?.verdict
        if (verdictFilter === 'pending' && verd) return false
        if (verdictFilter === 'validated' && verd !== 'validated') return false
        if (verdictFilter === 'rejected' && verd !== 'rejected') return false
      }
      if (decisionFilter !== 'all') {
        const dec = res.layer5_result?.human_decision.status
        const target = decisionFilter === 'modified' ? 'edited_by_human' : decisionFilter
        if (target !== dec) return false
      }
      return true
    })

    list.sort((a, b) => {
      let cmp = 0
      if (sortField === 'id' || sortField === 'sequence') {
        cmp = a.requirement.req_id.localeCompare(b.requirement.req_id)
      } else if (sortField === 'score') {
        cmp = (a.layer1_result?.overall_quality_score ?? -1) - (b.layer1_result?.overall_quality_score ?? -1)
      } else if (sortField === 'defects') {
        cmp = (a.layer1_result?.shortcomings?.length ?? -1) - (b.layer1_result?.shortcomings?.length ?? -1)
      }
      return sortAsc ? cmp : -cmp
    })
    return list
  }, [isLegacyMode, legacyResults, searchQuery, typeFilter, verdictFilter, decisionFilter, sortField, sortAsc])

  const activeSelectedDocRow = useMemo(
    () => (selectedDocRowId ? docRequirements.find((r) => r.id === selectedDocRowId) || null : null),
    [selectedDocRowId, docRequirements]
  )
  const drawerResult = useMemo(() => {
    if (activeSelectedDocRow) return docRowToPipelineResult(activeSelectedDocRow)
    return selectedLegacyResult
  }, [activeSelectedDocRow, selectedLegacyResult])

  const closeDrawer = () => {
    setSelectedDocRowId(null)
    setSelectedLegacyResult(null)
    setDrawerLayerTab('all')
  }

  const completedNavInfo = useMemo(() => {
    if (isLegacyMode) {
      const items = filteredLegacyRows
      const idx = selectedLegacyResult
        ? items.findIndex((r) => r.requirement.req_id === selectedLegacyResult.requirement.req_id)
        : -1
      return { total: items.length, index: idx, mode: 'legacy' as const, items }
    }
    const items = filteredDocRows.filter((r) => r.analysis_status === 'completed')
    const idx = selectedDocRowId ? items.findIndex((r) => r.id === selectedDocRowId) : -1
    return { total: items.length, index: idx, mode: 'doc' as const, items }
  }, [isLegacyMode, filteredLegacyRows, selectedLegacyResult, filteredDocRows, selectedDocRowId])

  const navigateDrawer = (delta: -1 | 1) => {
    const { index, items, mode } = completedNavInfo
    if (index < 0 || items.length <= 1) return
    const nextIdx = index + delta
    if (nextIdx < 0 || nextIdx >= items.length) return
    if (mode === 'legacy') {
      setSelectedLegacyResult((items as PipelineExecutionResult[])[nextIdx])
    } else {
      setSelectedDocRowId((items as DocumentRequirement[])[nextIdx].id)
    }
  }

  useEffect(() => {
    if (!drawerResult) return
    const onKeyDown = (e: KeyboardEvent) => {
      if (e.key === 'Escape') {
        closeDrawer()
      }
    }
    window.addEventListener('keydown', onKeyDown)
    return () => window.removeEventListener('keydown', onKeyDown)
  }, [drawerResult])

  const toggleSelectAllVisible = () => {
    const visibleIds = filteredDocRows.map((r) => r.id)
    const allSelected = visibleIds.length > 0 && visibleIds.every((id) => selectedRowIds.has(id))
    setSelectedRowIds((prev) => {
      const next = new Set(prev)
      if (allSelected) {
        visibleIds.forEach((id) => next.delete(id))
      } else {
        visibleIds.forEach((id) => next.add(id))
      }
      return next
    })
  }

  const toggleRowSelection = (id: string) => {
    setSelectedRowIds((prev) => {
      const next = new Set(prev)
      if (next.has(id)) next.delete(id)
      else next.add(id)
      return next
    })
  }

  const overallPercent =
    counts.total > 0 ? Math.round((counts.completed / counts.total) * 1000) / 10 : 0

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-6">
      {/* Page Header */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div className="space-y-1">
          <div className="flex flex-wrap items-center gap-2">
            <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border border-teal-200/70 dark:border-teal-800/60">
              <Layers className="w-3 h-3" />
              Persistent SRS Workspace &amp; Batch Engine
            </div>
            {dbHealth && (
              <span
                className={`inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-mono font-semibold border ${
                  dbHealth.connected
                    ? 'bg-emerald-50 text-emerald-700 border-emerald-200 dark:bg-emerald-950/50 dark:text-emerald-300 dark:border-emerald-800'
                    : 'bg-amber-50 text-amber-700 border-amber-200 dark:bg-amber-950/50 dark:text-amber-300 dark:border-amber-800'
                }`}
                title={`Database Pool: ${dbHealth.pool || 'default'}`}
              >
                <Database className="w-2.5 h-2.5" />
                {dbHealth.dialect === 'postgresql' ? 'Neon Postgres' : 'SQLite Local'}
              </span>
            )}
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
            {activeDoc ? activeDoc.title : 'Analyze a Full SRS Document'}
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400">
            Upload an SRS (.pdf, .docx, .md, .txt, .json) to save a resumable workspace. Start, pause, jump to any requirement, and review completed rows anytime.
          </p>
        </div>

        {/* Top Action Controls: Recent Docs, Export Scope, Speed Toggle, New SRS */}
        <div className="flex flex-wrap items-center gap-2">
          {recentDocs.length > 0 && (
            <button
              type="button"
              onClick={() => setShowRecentDocs((prev) => !prev)}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl border transition cursor-pointer ${
                showRecentDocs
                  ? 'bg-teal-600 text-white border-teal-600'
                  : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 border-slate-200 dark:border-slate-700 hover:bg-slate-50'
              }`}
            >
              <FolderOpen className="w-3.5 h-3.5" />
              Recent Workspaces ({recentDocs.length})
            </button>
          )}

          {(executionMetrics || counts.completed > 0 || isRunningQueue) && (
            <button
              type="button"
              onClick={toggleShowExecutionTime}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl border transition cursor-pointer ${
                showExecutionTime
                  ? 'bg-teal-50 text-teal-800 dark:bg-teal-950/70 dark:text-teal-300 border-teal-200 dark:border-teal-800'
                  : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700'
              }`}
            >
              {showExecutionTime ? <EyeOff className="w-3.5 h-3.5" /> : <Timer className="w-3.5 h-3.5" />}
              {showExecutionTime ? 'Hide Speed' : 'Show Speed'}
            </button>
          )}

          {(activeDoc || counts.completed > 0) && (
            <div className="inline-flex items-center gap-1.5 bg-white dark:bg-slate-800 border border-slate-200 dark:border-slate-700 rounded-xl p-1">
              {activeDoc && (
                <select
                  value={exportFilter}
                  onChange={(e) => setExportFilter(e.target.value as any)}
                  className="text-[11px] font-medium bg-transparent text-slate-600 dark:text-slate-300 px-2 py-1 focus:outline-none"
                  title="Choose which requirements to include in export"
                >
                  <option value="all">Export: All ({counts.total})</option>
                  <option value="completed_only">Completed ({counts.completed})</option>
                  <option value="accepted_only">Accepted/Edited ({counts.accepted + counts.edited})</option>
                  <option value="reviewed_only">All Reviewed ({counts.accepted + counts.edited + counts.rejected})</option>
                </select>
              )}
              <button
                type="button"
                disabled={isExporting}
                onClick={() => handleExport('json')}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 rounded-lg transition cursor-pointer"
              >
                <Download className="w-3 h-3" />
                JSON
              </button>
              <button
                type="button"
                disabled={isExporting}
                onClick={() => handleExport('csv')}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-slate-700 dark:text-slate-200 hover:bg-slate-100 dark:hover:bg-slate-700 rounded-lg transition cursor-pointer"
              >
                <Download className="w-3 h-3" />
                CSV
              </button>
              <button
                type="button"
                disabled={isExporting}
                onClick={() => handleExport('pdf')}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-xs font-semibold text-teal-800 dark:text-teal-200 bg-teal-50 dark:bg-teal-950/70 hover:bg-teal-100 rounded-lg transition cursor-pointer"
              >
                <FileText className="w-3 h-3 text-teal-600 dark:text-teal-400" />
                Export PDF
              </button>
            </div>
          )}

          {(activeDoc || counts.total > 0) && (
            <button
              type="button"
              onClick={resetBatch}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-rose-700 bg-rose-50 dark:bg-rose-950/60 dark:text-rose-300 border border-rose-200 dark:border-rose-800 rounded-xl hover:bg-rose-100 transition cursor-pointer"
              title="Leave current workspace view and start a new upload"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Start New SRS
            </button>
          )}
        </div>
      </div>

      {/* Recent Workspaces Drawer */}
      {showRecentDocs && recentDocs.length > 0 && (
        <div className="surface-card p-5 space-y-3 animate-fade-in">
          <div className="flex items-center justify-between">
            <h2 className="font-display text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <FolderOpen className="w-4 h-4 text-teal-600" />
              Saved SRS Document Workspaces
            </h2>
            <button
              type="button"
              onClick={() => setShowRecentDocs(false)}
              className="text-xs text-slate-400 hover:text-slate-600"
            >
              Close
            </button>
          </div>
          <div className="grid grid-cols-1 md:grid-cols-2 lg:grid-cols-3 gap-3">
            {recentDocs.map((d) => {
              const isCurrent = activeDoc?.id === d.id
              return (
                <div
                  key={d.id}
                  onClick={() => {
                    stopQueue()
                    loadWorkspaceById(d.id)
                    setShowRecentDocs(false)
                  }}
                  className={`p-3.5 rounded-xl border cursor-pointer transition flex items-start justify-between gap-2 ${
                    isCurrent
                      ? 'border-teal-500 bg-teal-50/50 dark:bg-teal-950/30'
                      : 'border-slate-200 dark:border-slate-800 hover:border-teal-400 bg-white dark:bg-slate-900/50'
                  }`}
                >
                  <div className="min-w-0 space-y-1">
                    <div className="font-semibold text-xs text-slate-900 dark:text-white truncate">
                      {d.title}
                    </div>
                    <div className="text-[11px] text-slate-500 dark:text-slate-400 truncate">
                      {d.source_filename}
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5 text-[10px] font-mono">
                      <span className="px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                        {d.analyzed_count}/{d.total_requirements} analyzed
                      </span>
                      {d.accepted_count > 0 && (
                        <span className="px-1.5 py-0.5 rounded bg-emerald-100 dark:bg-emerald-950/60 text-emerald-700 dark:text-emerald-300">
                          {d.accepted_count} accepted
                        </span>
                      )}
                    </div>
                  </div>
                  <button
                    type="button"
                    onClick={async (e) => {
                      e.stopPropagation()
                      await api.deleteDocument(d.id)
                      if (activeDoc?.id === d.id) {
                        await resetBatch()
                      }
                      await refreshRecentDocuments()
                    }}
                    className="p-1.5 rounded-lg text-slate-400 hover:text-rose-600 hover:bg-rose-50 dark:hover:bg-rose-950/40"
                    title="Delete saved workspace"
                  >
                    <Trash2 className="w-3.5 h-3.5" />
                  </button>
                </div>
              )
            })}
          </div>
        </div>
      )}

      {/* Upload & Workspace Control Deck */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Dropzone Card */}
        <div className="lg:col-span-2 rounded-2xl border-2 border-dashed border-slate-300/90 dark:border-slate-700/80 bg-white/70 dark:bg-slate-900/50 p-7 flex flex-col items-center justify-center text-center relative group hover:border-teal-500/80 transition-all duration-200">
          <input
            type="file"
            accept=".txt,.md,.pdf,.docx,.json"
            onChange={(e) => {
              if (e.target.files && e.target.files[0]) {
                handleFileUpload(e.target.files[0])
              }
            }}
            className="absolute inset-0 opacity-0 cursor-pointer w-full h-full z-10"
          />
          <div className="w-12 h-12 rounded-2xl bg-gradient-to-br from-teal-50 to-cyan-50 dark:from-teal-950/60 dark:to-cyan-950/40 text-teal-600 dark:text-teal-400 flex items-center justify-center mb-3 border border-teal-100 dark:border-teal-900/50">
            <UploadCloud className="w-6 h-6" />
          </div>
          <span className="font-display text-sm font-semibold text-slate-800 dark:text-slate-100">
            {file ? file.name : activeDoc ? `Active Workspace: ${activeDoc.source_filename}` : 'Drop your SRS file here, or click to browse'}
          </span>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1 max-w-md">
            Uploaded requirements are immediately saved to the database so you never lose progress on refresh or interruption.
          </p>
          {isParsing && (
            <div className="mt-3 flex items-center gap-2 text-xs font-semibold text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/50 px-3.5 py-1.5 rounded-full border border-teal-200/60">
              <div className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
              Extracting &amp; saving workspace requirements...
            </div>
          )}
        </div>

        {/* Queue Runner & Built-in Datasets Card */}
        <div className="surface-card p-5 flex flex-col justify-between space-y-4">
          <div>
            <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-400 block mb-2.5">
              Quick Datasets
            </span>
            <div className="space-y-2">
              <button
                type="button"
                disabled={isParsing || isRunningQueue}
                onClick={() => loadSampleBenchmark('sample_benchmark.json')}
                className="w-full text-left p-3 rounded-xl border border-slate-200/80 dark:border-slate-800 hover:border-teal-400 transition-all text-xs flex items-center justify-between group"
              >
                <div>
                  <span className="font-semibold text-slate-800 dark:text-slate-100 block group-hover:text-teal-600">
                    Sample Benchmark
                  </span>
                  <span className="text-[11px] text-slate-500">4 quick cross-domain examples</span>
                </div>
                <FileCode className="w-4 h-4 text-slate-400 group-hover:text-teal-600" />
              </button>

              <button
                type="button"
                disabled={isParsing || isRunningQueue}
                onClick={() => loadSampleBenchmark('benchmark_15_projects.json')}
                className="w-full text-left p-3 rounded-xl border border-slate-200/80 dark:border-slate-800 hover:border-teal-400 transition-all text-xs flex items-center justify-between group"
              >
                <div>
                  <span className="font-semibold text-slate-800 dark:text-slate-100 block group-hover:text-teal-600">
                    15-Project Industrial Dataset
                  </span>
                  <span className="text-[11px] text-slate-500">Real system specifications</span>
                </div>
                <FileCode className="w-4 h-4 text-slate-400 group-hover:text-teal-600" />
              </button>
            </div>
          </div>

          {activeDoc && (
            <div className="pt-3 border-t border-slate-100 dark:border-slate-800 space-y-2.5">
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-500 dark:text-slate-400">
                  Progress: <strong className="text-slate-800 dark:text-white">{counts.completed}/{counts.total}</strong>
                </span>
                <div className="flex items-center gap-1.5">
                  <span className="text-[11px] text-slate-400">Workers:</span>
                  <select
                    value={concurrency}
                    disabled={isRunningQueue}
                    onChange={(e) => setConcurrency(Number(e.target.value) as 1 | 2 | 3)}
                    className="text-[11px] font-mono font-bold px-1.5 py-0.5 rounded bg-slate-100 dark:bg-slate-800 border border-slate-200 dark:border-slate-700"
                  >
                    <option value={1}>1x</option>
                    <option value={2}>2x</option>
                    <option value={3}>3x</option>
                  </select>
                </div>
              </div>

              <div className="flex flex-wrap items-center gap-2">
                {isRunningQueue ? (
                  <button
                    type="button"
                    onClick={stopQueue}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 px-4 bg-rose-600 hover:bg-rose-500 text-white font-semibold rounded-xl text-xs shadow-md transition cursor-pointer"
                  >
                    <Square className="w-3.5 h-3.5 fill-white" />
                    Stop ({queueCompletedInRun}/{queueTargetTotal})
                  </button>
                ) : (
                  <button
                    type="button"
                    disabled={counts.queued + counts.failed === 0}
                    onClick={runAllRemaining}
                    className="flex-1 inline-flex items-center justify-center gap-1.5 py-2.5 px-4 bg-gradient-to-r from-teal-600 to-cyan-600 hover:from-teal-500 hover:to-cyan-500 text-white font-semibold rounded-xl text-xs shadow-md transition disabled:opacity-40 cursor-pointer"
                  >
                    <Play className="w-3.5 h-3.5 fill-white" />
                    {counts.completed > 0 ? `Run Remaining (${counts.queued + counts.failed})` : `Run All (${counts.total})`}
                  </button>
                )}

                {selectedRowIds.size > 0 && !isRunningQueue && (
                  <button
                    type="button"
                    onClick={runSelectedRows}
                    className="inline-flex items-center gap-1 py-2.5 px-3 bg-indigo-600 hover:bg-indigo-500 text-white font-semibold rounded-xl text-xs transition cursor-pointer"
                  >
                    <Play className="w-3 h-3 fill-white" />
                    Run Selected ({selectedRowIds.size})
                  </button>
                )}

                {counts.failed > 0 && !isRunningQueue && (
                  <button
                    type="button"
                    onClick={retryFailedRows}
                    className="inline-flex items-center gap-1 py-2.5 px-3 bg-amber-500 hover:bg-amber-400 text-white font-semibold rounded-xl text-xs transition cursor-pointer"
                  >
                    <RefreshCw className="w-3 h-3" />
                    Retry Failed ({counts.failed})
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {parseError && (
        <div className="p-4 bg-rose-50 dark:bg-rose-950/40 text-rose-800 dark:text-rose-200 rounded-2xl border border-rose-200 dark:border-rose-900/60 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
          {parseError}
        </div>
      )}

      {/* Extraction & Validation Summary Card (Legacy upload path) */}
      {extractionSummary && (
        <div className="surface-card p-5 space-y-3 animate-fade-in">
          <div className="flex flex-wrap items-center justify-between gap-3 text-xs">
            <div className="flex flex-wrap items-center gap-2">
              <span className="font-display font-bold text-slate-900 dark:text-white">
                Extraction Summary:
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-teal-50 dark:bg-teal-950/60 text-teal-800 dark:text-teal-300 font-semibold">
                Functional: {extractionSummary.total_functional}
              </span>
              <span className="px-2.5 py-1 rounded-lg bg-indigo-50 dark:bg-indigo-950/60 text-indigo-800 dark:text-indigo-300 font-semibold">
                Non-Functional: {extractionSummary.total_non_functional}
              </span>
              {ambiguousStatements.length > 0 && (
                <button
                  type="button"
                  onClick={() => setShowAmbiguous((prev) => !prev)}
                  className="px-2.5 py-1 rounded-lg bg-amber-50 text-amber-800 font-semibold"
                >
                  {ambiguousStatements.length} Ambiguous Flagged
                </button>
              )}
            </div>
          </div>
          {showAmbiguous && ambiguousStatements.length > 0 && (
            <div className="pt-2 space-y-1.5 text-xs">
              {ambiguousStatements.map((a, idx) => (
                <div key={idx} className="p-2 rounded bg-amber-50/70 text-slate-700">
                  {a.text} — <span className="text-amber-700">{a.reason}</span>
                </div>
              ))}
            </div>
          )}
        </div>
      )}

      {/* Live Queue Progress Banner */}
      {isRunningQueue && (
        <div className="rounded-2xl border border-teal-200/80 bg-teal-50/50 p-5 dark:border-teal-900/60 dark:bg-teal-950/30 space-y-3 animate-fade-in">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between text-xs font-semibold gap-2">
            <span className="flex items-center gap-2 text-teal-800 dark:text-teal-300">
              <div className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
              Analyzing {currentReqLabel || 'Requirements'}... ({runningRowIds.size} active, you can review completed rows below right now!)
            </span>
            <div className="flex items-center gap-3">
              {showExecutionTime && (
                <span className="font-mono text-teal-800 dark:text-teal-300 bg-teal-100/80 dark:bg-teal-900/80 px-2.5 py-0.5 rounded-md flex items-center gap-1 text-[11px]">
                  <Clock className="w-3 h-3" />
                  {liveElapsedSeconds.toFixed(1)}s
                </span>
              )}
              <span className="font-mono text-teal-700 dark:text-teal-400 font-bold">
                {overallPercent.toFixed(0)}%
              </span>
              <button
                type="button"
                onClick={stopQueue}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold rounded-lg bg-rose-100 hover:bg-rose-200 text-rose-800 cursor-pointer"
              >
                <Square className="w-3 h-3 fill-rose-700" />
                Stop
              </button>
            </div>
          </div>

          <div className="w-full h-2.5 rounded-full bg-teal-100 dark:bg-teal-900/60 overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-teal-600 to-cyan-500 transition-all duration-300 rounded-full"
              style={{ width: `${overallPercent}%` }}
            />
          </div>
        </div>
      )}

      {jobError && (
        <div className="p-4 bg-rose-50 dark:bg-rose-950/40 text-rose-800 dark:text-rose-200 rounded-2xl border border-rose-200 dark:border-rose-900/60 text-xs flex items-center justify-between gap-2">
          <div className="flex items-center gap-2">
            <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
            <span>{jobError}</span>
          </div>
          <button type="button" onClick={() => setJobError(null)} className="text-rose-500 hover:text-rose-700">
            <X className="w-4 h-4" />
          </button>
        </div>
      )}

      {/* Speed Summary */}
      {showExecutionTime && (executionMetrics || (isRunningQueue && liveElapsedSeconds > 0)) && (
        <div className="surface-card p-5 space-y-4 animate-fade-in">
          <div className="flex items-center justify-between pb-2 border-b border-slate-100 dark:border-slate-800">
            <div className="flex items-center gap-2">
              <Timer className="w-4 h-4 text-teal-600" />
              <h2 className="font-display text-sm font-bold text-slate-900 dark:text-white">
                Speed &amp; Run Summary
              </h2>
            </div>
            <button
              type="button"
              onClick={toggleShowExecutionTime}
              className="text-[11px] text-slate-500 hover:text-slate-700 flex items-center gap-1"
            >
              <EyeOff className="w-3.5 h-3.5" />
              Hide
            </button>
          </div>
          <div className="grid grid-cols-1 sm:grid-cols-3 gap-3 text-xs">
            <div className="p-3 rounded-xl bg-slate-50/80 dark:bg-slate-950/50 border border-slate-200/70 dark:border-slate-800">
              <div className="text-slate-500 text-[11px]">Run Duration</div>
              <div className="font-display text-lg font-bold text-slate-900 dark:text-white">
                {isRunningQueue ? `${liveElapsedSeconds.toFixed(1)}s` : formatDuration(executionMetrics?.durationSeconds ?? 0)}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50/80 dark:bg-slate-950/50 border border-slate-200/70 dark:border-slate-800">
              <div className="text-slate-500 text-[11px]">Avg. Time / Requirement</div>
              <div className="font-display text-lg font-bold text-slate-900 dark:text-white flex items-center gap-1">
                <Zap className="w-3.5 h-3.5 text-amber-500" />
                {isRunningQueue
                  ? `${(liveElapsedSeconds / Math.max(1, queueCompletedInRun)).toFixed(2)}s`
                  : `${(executionMetrics?.avgTimePerReq ?? 0).toFixed(2)}s`}
              </div>
            </div>
            <div className="p-3 rounded-xl bg-slate-50/80 dark:bg-slate-950/50 border border-slate-200/70 dark:border-slate-800">
              <div className="text-slate-500 text-[11px]">Engine Mode</div>
              <div className="font-semibold text-slate-900 dark:text-white truncate">
                {executionMetrics?.pipelineMode || (settings?.judge === 'laya' ? 'Hybrid LAYA' : 'Pure LLM')}
              </div>
            </div>
          </div>
        </div>
      )}

      {/* Bulk Human Review & Decision Sign-Off Banner — ALWAYS available when completed rows > 0 (even mid-batch!) */}
      {counts.completed > 0 && (
        <div className="rounded-2xl border border-teal-200/90 dark:border-teal-900/70 bg-gradient-to-r from-teal-50/70 via-cyan-50/40 to-white dark:from-teal-950/40 dark:via-cyan-950/20 dark:to-slate-900 p-5 shadow-2xs space-y-4 animate-fade-in">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-3 border-b border-teal-200/50 dark:border-teal-900/50">
            <div className="flex items-start sm:items-center gap-3">
              <div className="w-10 h-10 rounded-2xl bg-teal-600 text-white flex items-center justify-center shrink-0 shadow-sm">
                <CheckCheck className="w-5 h-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="font-display text-sm font-bold text-slate-900 dark:text-white">
                    Bulk Human Decision &amp; Sign-Off
                  </h2>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-teal-800 dark:bg-teal-950/80 dark:text-teal-300">
                    {counts.completed} Checked
                  </span>
                  {counts.pending === 0 && counts.completed > 0 && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-300">
                      <CheckCircle2 className="w-3 h-3" />
                      All Reviewed
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
                  Accept or reject completed rows anytime — even while remaining requirements are still analyzing.
                </p>
              </div>
            </div>

            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              <button
                type="button"
                disabled={isBulkSubmitting}
                onClick={() => handleBulkDecision('accepted')}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl shadow-md transition disabled:opacity-50 cursor-pointer"
              >
                <ThumbsUp className="w-4 h-4" />
                <span>
                  {isBulkSubmitting && bulkActionType === 'accepted'
                    ? 'Accepting...'
                    : selectedRowIds.size > 0
                    ? `Accept Selected (${selectedRowIds.size})`
                    : `Accept All Requirements (${counts.completed})`}
                </span>
              </button>

              <button
                type="button"
                disabled={isBulkSubmitting}
                onClick={() => handleBulkDecision('rejected')}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-xl shadow-md transition disabled:opacity-50 cursor-pointer"
              >
                <ThumbsDown className="w-4 h-4" />
                <span>
                  {isBulkSubmitting && bulkActionType === 'rejected'
                    ? 'Rejecting...'
                    : selectedRowIds.size > 0
                    ? `Reject Selected (${selectedRowIds.size})`
                    : `Reject All Requirements (${counts.completed})`}
                </span>
              </button>

              <button
                type="button"
                disabled={isExporting}
                onClick={() => handleExport('pdf')}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold text-teal-800 dark:text-teal-200 bg-white dark:bg-slate-800 border border-teal-300 dark:border-teal-700 hover:bg-teal-50 rounded-xl shadow-2xs transition disabled:opacity-50 cursor-pointer"
              >
                <FileText className="w-4 h-4 text-teal-600" />
                <span>Export Updated SRS (PDF)</span>
              </button>
            </div>
          </div>

          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs pt-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-50 text-emerald-700 border border-emerald-200/60">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600" />
                Accepted: {counts.accepted}
              </span>
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-rose-50 text-rose-700 border border-rose-200/60">
                <XCircle className="w-3.5 h-3.5 text-rose-600" />
                Rejected: {counts.rejected}
              </span>
              {counts.edited > 0 && (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-sky-50 text-sky-700 border border-sky-200/60">
                  <Edit3 className="w-3.5 h-3.5 text-sky-600" />
                  Edited: {counts.edited}
                </span>
              )}
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-100 text-slate-600 border border-slate-200">
                <Clock className="w-3.5 h-3.5 text-slate-400" />
                Pending Review: {counts.pending}
              </span>
            </div>

            {bulkFeedbackMessage && (
              <div className="flex items-center gap-2 text-xs font-medium text-teal-800 dark:text-teal-200 bg-teal-100/70 dark:bg-teal-900/50 px-3 py-1.5 rounded-lg border border-teal-300/60">
                <Check className="w-3.5 h-3.5 text-teal-600 shrink-0" />
                <span>{bulkFeedbackMessage}</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Filter & Search Bar */}
      <div className="flex flex-col md:flex-row items-center justify-between gap-3 p-4 surface-card text-xs">
        <div className="relative w-full md:w-72">
          <Search className="w-3.5 h-3.5 absolute left-3.5 top-3 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by ID, section, or text..."
            className="w-full pl-9 pr-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-950/50 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/30 text-xs"
          />
        </div>

        <div className="flex flex-wrap items-center gap-2 w-full md:w-auto">
          <span className="text-slate-500 dark:text-slate-400 flex items-center gap-1 font-medium">
            <Filter className="w-3.5 h-3.5" /> Filter:
          </span>
          <select
            value={typeFilter}
            onChange={(e) => setTypeFilter(e.target.value as any)}
            className="px-2.5 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium"
          >
            <option value="all">All Types</option>
            <option value="functional">Functional Only</option>
            <option value="non-functional">Non-Functional Only</option>
          </select>

          {!isLegacyMode && (
            <select
              value={statusFilter}
              onChange={(e) => setStatusFilter(e.target.value as any)}
              className="px-2.5 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium"
            >
              <option value="all">All Execution States</option>
              <option value="queued">Queued</option>
              <option value="running">Running</option>
              <option value="completed">Completed</option>
              <option value="failed">Failed</option>
              <option value="rate_limited">Rate Limited</option>
            </select>
          )}

          <select
            value={verdictFilter}
            onChange={(e) => setVerdictFilter(e.target.value as any)}
            className="px-2.5 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium"
          >
            <option value="all">All Safety Checks</option>
            <option value="validated">Passed Safety Check</option>
            <option value="rejected">Flagged by Safety Check</option>
            <option value="pending">Pending</option>
          </select>

          <select
            value={decisionFilter}
            onChange={(e) => setDecisionFilter(e.target.value as any)}
            className="px-2.5 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/70 dark:bg-slate-800 text-slate-700 dark:text-slate-300 font-medium"
          >
            <option value="all">All Review Decisions</option>
            <option value="accepted">Accepted</option>
            <option value="rejected">Rejected</option>
            <option value="modified">Edited</option>
            <option value="pending_review">Pending Review</option>
          </select>
        </div>
      </div>

      {/* Requirements Table */}
      <div className="surface-card overflow-hidden">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/90 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400 font-semibold border-b border-slate-200/80 dark:border-slate-800/80 select-none">
              <tr>
                {!isLegacyMode && (
                  <th className="p-3.5 w-8">
                    <input
                      type="checkbox"
                      checked={
                        filteredDocRows.length > 0 &&
                        filteredDocRows.every((r) => selectedRowIds.has(r.id))
                      }
                      onChange={toggleSelectAllVisible}
                      aria-label="Select all visible requirements"
                    />
                  </th>
                )}
                <th
                  className="p-3.5 cursor-pointer hover:text-slate-900 dark:hover:text-white transition"
                  onClick={() => {
                    setSortField(sortField === 'sequence' ? 'id' : 'sequence')
                    setSortAsc(!sortAsc)
                  }}
                >
                  <div className="flex items-center gap-1.5">
                    ID
                    <ArrowUpDown className="w-3 h-3 text-slate-400" />
                  </div>
                </th>
                <th className="p-3.5">Requirement Statement</th>
                <th
                  className="p-3.5 cursor-pointer hover:text-slate-900 dark:hover:text-white transition text-center"
                  onClick={() => {
                    setSortField('score')
                    setSortAsc(sortField === 'score' ? !sortAsc : false)
                  }}
                >
                  <div className="flex items-center justify-center gap-1.5">
                    Quality Score
                    <ArrowUpDown className="w-3 h-3 text-slate-400" />
                  </div>
                </th>
                <th
                  className="p-3.5 cursor-pointer hover:text-slate-900 dark:hover:text-white transition text-center"
                  onClick={() => {
                    setSortField('defects')
                    setSortAsc(sortField === 'defects' ? !sortAsc : false)
                  }}
                >
                  <div className="flex items-center justify-center gap-1.5">
                    Issues
                    <ArrowUpDown className="w-3 h-3 text-slate-400" />
                  </div>
                </th>
                <th className="p-3.5 text-center">State / Safety</th>
                <th className="p-3.5 text-center">Review Status</th>
                <th className="p-3.5 text-right">Actions</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {!isLegacyMode ? (
                filteredDocRows.length === 0 ? (
                  <tr>
                    <td colSpan={8} className="p-12 text-center text-slate-400">
                      No requirements loaded yet. Upload a document, open a recent workspace, or pick a quick dataset above.
                    </td>
                  </tr>
                ) : (
                  filteredDocRows.map((row) => {
                    const isRowRunning = row.analysis_status === 'running' || runningRowIds.has(row.id)
                    const isCompleted = row.analysis_status === 'completed'
                    const score = row.overall_score
                    const candDefects = row.layer1_output?.shortcomings?.length ?? 0
                    const retainedDefects = row.layer2_output?.retained_defects?.length ?? 0
                    const verdict = row.layer4_output?.verdict
                    const isBusyDecision = rowDecisionBusyId === row.id

                    return (
                      <tr
                        key={row.id}
                        className={`hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition ${
                          isCompleted ? 'cursor-pointer' : ''
                        }`}
                        onClick={() => {
                          if (isCompleted) setSelectedDocRowId(row.id)
                        }}
                      >
                        <td
                          className="p-3.5 align-top"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <input
                            type="checkbox"
                            checked={selectedRowIds.has(row.id)}
                            onChange={() => toggleRowSelection(row.id)}
                            aria-label={`Select ${row.req_id}`}
                          />
                        </td>
                        <td className="p-3.5 font-mono whitespace-nowrap align-top">
                          <div className="flex items-center gap-1.5">
                            <span className="text-[10px] text-slate-400">#{row.sequence_order + 1}</span>
                            <span className="font-bold text-teal-700 dark:text-teal-400">{row.req_id}</span>
                            <span
                              className={`text-[9px] font-sans font-bold uppercase px-1.5 py-0.5 rounded ${
                                row.requirement_type === 'non_functional'
                                  ? 'bg-indigo-100 text-indigo-800 dark:bg-indigo-950/70 dark:text-indigo-300'
                                  : 'bg-teal-100 text-teal-800 dark:bg-teal-950/70 dark:text-teal-300'
                              }`}
                            >
                              {row.requirement_type === 'non_functional' ? 'NFR' : 'FR'}
                            </span>
                          </div>
                          {(row.section || row.page) && (
                            <div className="text-[10px] text-slate-400 mt-0.5 font-sans max-w-[170px] truncate">
                              {row.section || ''}
                              {row.page ? ` · p.${row.page}` : ''}
                            </div>
                          )}
                        </td>

                        <td className="p-3.5 max-w-md text-xs text-slate-700 dark:text-slate-200 leading-relaxed">
                          <p className="line-clamp-2">
                            {row.human_status === 'modified' ? row.final_text : row.text}
                          </p>
                          {row.error_message && (
                            <div className="text-[10px] text-rose-600 dark:text-rose-400 mt-1 truncate max-w-md" title={row.error_message}>
                              {row.error_message}
                            </div>
                          )}
                        </td>

                        <td className="p-3.5 text-center whitespace-nowrap">
                          {score !== null && score !== undefined ? (
                            <span
                              className={`font-mono px-2.5 py-0.5 rounded-md font-bold text-[11px] ${
                                score >= 8
                                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300'
                                  : score >= 5.5
                                  ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300'
                                  : 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300'
                              }`}
                            >
                              {score.toFixed(1)} / 10
                            </span>
                          ) : (
                            <span className="text-slate-400">--</span>
                          )}
                        </td>

                        <td className="p-3.5 text-center whitespace-nowrap">
                          {isCompleted ? (
                            <span className="text-slate-700 dark:text-slate-300 font-medium text-xs">
                              {retainedDefects} real <span className="text-[10px] text-slate-400">({candDefects})</span>
                            </span>
                          ) : (
                            <span className="text-slate-400">--</span>
                          )}
                        </td>

                        <td className="p-3.5 text-center whitespace-nowrap">
                          {isRowRunning ? (
                            <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-teal-100 text-teal-800 dark:bg-teal-950/70 dark:text-teal-300 animate-pulse">
                              <div className="w-2.5 h-2.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
                              Running
                            </span>
                          ) : row.analysis_status === 'rate_limited' ? (
                            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-amber-100 text-amber-800">
                              Rate Limited
                            </span>
                          ) : row.analysis_status === 'failed' ? (
                            <span className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-rose-100 text-rose-800">
                              Failed
                            </span>
                          ) : verdict ? (
                            <span
                              className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                                verdict === 'validated'
                                  ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300'
                                  : 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300'
                              }`}
                            >
                              {verdict}
                            </span>
                          ) : (
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-medium bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400 uppercase">
                              {row.analysis_status}
                            </span>
                          )}
                        </td>

                        <td className="p-3.5 text-center whitespace-nowrap">
                          <span
                            className={`px-2.5 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                              row.human_status === 'accepted'
                                ? 'bg-emerald-50 text-emerald-700 border border-emerald-200'
                                : row.human_status === 'rejected'
                                ? 'bg-rose-50 text-rose-700 border border-rose-200'
                                : row.human_status === 'modified'
                                ? 'bg-sky-50 text-sky-700 border border-sky-200'
                                : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                            }`}
                          >
                            {row.human_status.replace(/_/g, ' ')}
                          </span>
                        </td>

                        {/* Inline Per-Row Execution & Review Actions */}
                        <td
                          className="p-3.5 text-right whitespace-nowrap"
                          onClick={(e) => e.stopPropagation()}
                        >
                          <div className="inline-flex items-center justify-end gap-1.5">
                            {isCompleted ? (
                              <>
                                <button
                                  type="button"
                                  disabled={isBusyDecision}
                                  onClick={() => handleRowDecision(row, 'accepted', undefined, 'Accepted inline')}
                                  className={`p-1.5 rounded-lg border transition cursor-pointer ${
                                    row.human_status === 'accepted'
                                      ? 'bg-emerald-600 text-white border-emerald-600'
                                      : 'bg-white dark:bg-slate-800 text-emerald-700 border-emerald-200 hover:bg-emerald-50'
                                  }`}
                                  title="Accept AI refinement"
                                  aria-label={`Accept ${row.req_id}`}
                                >
                                  <ThumbsUp className="w-3.5 h-3.5" />
                                </button>
                                <button
                                  type="button"
                                  disabled={isBusyDecision}
                                  onClick={() => handleRowDecision(row, 'rejected', undefined, 'Rejected inline')}
                                  className={`p-1.5 rounded-lg border transition cursor-pointer ${
                                    row.human_status === 'rejected'
                                      ? 'bg-rose-600 text-white border-rose-600'
                                      : 'bg-white dark:bg-slate-800 text-rose-700 border-rose-200 hover:bg-rose-50'
                                  }`}
                                  title="Reject AI refinement (keep original)"
                                  aria-label={`Reject ${row.req_id}`}
                                >
                                  <ThumbsDown className="w-3.5 h-3.5" />
                                </button>
                                <button
                                  type="button"
                                  onClick={() => setSelectedDocRowId(row.id)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold rounded-lg bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300 hover:bg-teal-100 transition cursor-pointer"
                                >
                                  View Layers
                                  <ChevronRight className="w-3 h-3" />
                                </button>
                                <button
                                  type="button"
                                  disabled={isRowRunning}
                                  onClick={() => runSingleRow(row, true)}
                                  className="p-1.5 rounded-lg border border-slate-200 dark:border-slate-700 text-slate-500 hover:text-teal-700 hover:bg-slate-100 cursor-pointer"
                                  title="Re-analyze this requirement (preserves human review decision)"
                                  aria-label={`Re-analyze ${row.req_id}`}
                                >
                                  <RotateCcw className="w-3 h-3" />
                                </button>
                              </>
                            ) : isRowRunning ? (
                              <button
                                type="button"
                                onClick={() => resetRowStatus(row)}
                                className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold rounded-lg bg-slate-100 hover:bg-slate-200 text-slate-700 cursor-pointer"
                                title="Release active lock and reset to queued"
                              >
                                Reset
                              </button>
                            ) : (
                              <>
                                <button
                                  type="button"
                                  disabled={isRunningQueue}
                                  onClick={() => runSingleRow(row, false)}
                                  className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold rounded-lg bg-teal-600 hover:bg-teal-500 text-white transition disabled:opacity-40 cursor-pointer"
                                  title="Run analysis for this requirement only"
                                >
                                  <Play className="w-3 h-3 fill-white" />
                                  Run
                                </button>
                                <button
                                  type="button"
                                  disabled={isRunningQueue}
                                  onClick={() => runFromRow(row)}
                                  className="inline-flex items-center gap-1 px-2 py-1 text-[11px] font-semibold rounded-lg bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 text-slate-700 dark:text-slate-300 transition disabled:opacity-40 cursor-pointer"
                                  title="Run from this requirement through the end of the document"
                                >
                                  <FastForward className="w-3 h-3" />
                                  From Here
                                </button>
                              </>
                            )}
                          </div>
                        </td>
                      </tr>
                    )
                  })
                )
              ) : (
                // Legacy /api/results fallback rendering
                filteredLegacyRows.map((result) => {
                  const req = result.requirement
                  const score = result.layer1_result?.overall_quality_score
                  const candDefects = result.layer1_result?.shortcomings.length ?? 0
                  const retainedDefects = result.layer2_result?.retained_defects.length ?? 0
                  const verdict = result.layer4_result?.verdict
                  const decision = result.layer5_result?.human_decision.status

                  return (
                    <tr
                      key={req.req_id}
                      className="hover:bg-slate-50/80 dark:hover:bg-slate-800/40 transition cursor-pointer"
                      onClick={() => setSelectedLegacyResult(result)}
                    >
                      <td className="p-3.5 font-mono whitespace-nowrap">
                        <span className="font-bold text-teal-700 dark:text-teal-400">{req.req_id}</span>
                      </td>
                      <td className="p-3.5 max-w-md text-xs text-slate-700 dark:text-slate-200">
                        <p className="line-clamp-2">{req.text}</p>
                      </td>
                      <td className="p-3.5 text-center">
                        {score !== undefined ? (
                          <span className="font-mono px-2.5 py-0.5 rounded-md font-bold text-[11px] bg-amber-100 text-amber-800">
                            {score.toFixed(1)} / 10
                          </span>
                        ) : (
                          '--'
                        )}
                      </td>
                      <td className="p-3.5 text-center">
                        {retainedDefects} real ({candDefects})
                      </td>
                      <td className="p-3.5 text-center uppercase text-[10px] font-bold">
                        {verdict || 'Pending'}
                      </td>
                      <td className="p-3.5 text-center">
                        <span className="px-2.5 py-0.5 rounded-full text-[10px] font-semibold uppercase bg-slate-100 text-slate-700">
                          {decision || 'pending_review'}
                        </span>
                      </td>
                      <td className="p-3.5 text-right">
                        <button
                          type="button"
                          onClick={(e) => {
                            e.stopPropagation()
                            setSelectedLegacyResult(result)
                          }}
                          className="inline-flex items-center gap-1 px-3 py-1.5 text-[11px] font-semibold rounded-xl bg-teal-50 text-teal-700 hover:bg-teal-100"
                        >
                          View Layers
                          <ChevronRight className="w-3 h-3" />
                        </button>
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Slide-over Drawer for Requirement 5-Layer Details */}
      {drawerResult && (
        <div
          className="fixed inset-0 z-50 overflow-hidden bg-slate-950/65 backdrop-blur-sm flex justify-end animate-fade-in"
          onClick={closeDrawer}
          role="dialog"
          aria-modal="true"
          aria-label={`Requirement Detail Dossier ${drawerResult.requirement.req_id}`}
        >
          <div
            className="w-full max-w-5xl bg-slate-50 dark:bg-[#070b14] h-full flex flex-col border-l border-slate-200 dark:border-slate-800 shadow-2xl animate-slide-in-right"
            onClick={(e) => e.stopPropagation()}
          >
            {/* Sticky Executive Header */}
            <div className="shrink-0 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-b border-slate-200 dark:border-slate-800 px-6 py-4 space-y-3">
              {/* Top Title + Controls Row */}
              <div className="flex flex-wrap items-center justify-between gap-3">
                <div className="flex flex-wrap items-center gap-2.5 min-w-0">
                  <div className="w-9 h-9 rounded-xl bg-gradient-to-br from-teal-600 to-cyan-600 text-white flex items-center justify-center shadow-sm shrink-0">
                    <Layers className="w-4 h-4" />
                  </div>
                  <div className="min-w-0">
                    <div className="flex flex-wrap items-center gap-2">
                      <h2 className="font-display text-base font-bold text-slate-900 dark:text-white truncate">
                        Requirement Detail Dossier: {drawerResult.requirement.req_id}
                      </h2>
                      <span
                        className={`text-[10px] font-bold uppercase px-2 py-0.5 rounded-md ${
                          (drawerResult.requirement.req_type || '').toLowerCase().includes('non')
                            ? 'bg-indigo-100 text-indigo-800 dark:bg-indigo-950/70 dark:text-indigo-300'
                            : 'bg-teal-100 text-teal-800 dark:bg-teal-950/70 dark:text-teal-300'
                        }`}
                      >
                        {(drawerResult.requirement.req_type || '').toLowerCase().includes('non') ? 'NFR' : 'FR'}
                      </span>
                      {drawerResult.requirement.section && (
                        <span className="text-[11px] px-2 py-0.5 rounded-md bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300 font-medium">
                          {drawerResult.requirement.section}
                          {drawerResult.requirement.source_page ? ` · p.${drawerResult.requirement.source_page}` : ''}
                        </span>
                      )}
                      {showExecutionTime && drawerResult.execution_time_seconds > 0 && (
                        <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-md">
                          <Clock className="w-3 h-3 text-teal-600 dark:text-teal-400" />
                          {drawerResult.execution_time_seconds.toFixed(2)}s
                        </span>
                      )}
                    </div>
                  </div>
                </div>

                <div className="flex items-center gap-2 shrink-0">
                  {completedNavInfo.total > 1 && completedNavInfo.index >= 0 && (
                    <div className="inline-flex items-center rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50 dark:bg-slate-800/80 p-0.5">
                      <button
                        type="button"
                        disabled={completedNavInfo.index === 0}
                        onClick={() => navigateDrawer(-1)}
                        className="p-1.5 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-white dark:hover:bg-slate-700 disabled:opacity-35 transition cursor-pointer"
                        title="Previous completed requirement"
                        aria-label="Previous requirement"
                      >
                        <ChevronLeft className="w-4 h-4" />
                      </button>
                      <span className="px-2 text-[11px] font-mono font-semibold text-slate-600 dark:text-slate-300 tabular-nums">
                        {completedNavInfo.index + 1} / {completedNavInfo.total}
                      </span>
                      <button
                        type="button"
                        disabled={completedNavInfo.index >= completedNavInfo.total - 1}
                        onClick={() => navigateDrawer(1)}
                        className="p-1.5 rounded-lg text-slate-600 dark:text-slate-300 hover:bg-white dark:hover:bg-slate-700 disabled:opacity-35 transition cursor-pointer"
                        title="Next completed requirement"
                        aria-label="Next requirement"
                      >
                        <ChevronRight className="w-4 h-4" />
                      </button>
                    </div>
                  )}

                  <button
                    type="button"
                    onClick={() => api.exportJson([drawerResult])}
                    className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 dark:text-slate-200 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 rounded-xl transition cursor-pointer"
                    title="Download single requirement JSON"
                  >
                    <Download className="w-3 h-3" />
                    JSON
                  </button>
                  <button
                    type="button"
                    onClick={() => api.exportCsv([drawerResult])}
                    className="hidden sm:inline-flex items-center gap-1 px-2.5 py-1.5 text-[11px] font-semibold text-slate-700 dark:text-slate-200 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 rounded-xl transition cursor-pointer"
                    title="Download single requirement CSV"
                  >
                    <Download className="w-3 h-3" />
                    CSV
                  </button>

                  <button
                    type="button"
                    onClick={closeDrawer}
                    className="p-2 rounded-xl text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-white hover:bg-slate-100 dark:hover:bg-slate-800 transition cursor-pointer"
                    aria-label="Close dossier drawer"
                    title="Close (Esc)"
                  >
                    <X className="w-5 h-5" />
                  </button>
                </div>
              </div>

              {/* KPI & Manual Review Strip */}
              <div className="flex flex-wrap items-center justify-between gap-2 text-xs pt-1">
                <div className="flex flex-wrap items-center gap-2">
                  {drawerResult.layer1_result && (
                    <span
                      className={`inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg font-mono font-bold text-[11px] ${
                        drawerResult.layer1_result.overall_quality_score >= 8
                          ? 'bg-emerald-50 text-emerald-800 border border-emerald-200 dark:bg-emerald-950/60 dark:text-emerald-300 dark:border-emerald-800'
                          : drawerResult.layer1_result.overall_quality_score >= 5.5
                          ? 'bg-amber-50 text-amber-800 border border-amber-200 dark:bg-amber-950/60 dark:text-amber-300 dark:border-amber-800'
                          : 'bg-rose-50 text-rose-800 border border-rose-200 dark:bg-rose-950/60 dark:text-rose-300 dark:border-rose-800'
                      }`}
                    >
                      Score: {drawerResult.layer1_result.overall_quality_score.toFixed(1)} / 10
                    </span>
                  )}
                  {drawerResult.layer2_result && (
                    <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-semibold bg-slate-100 dark:bg-slate-800 text-slate-700 dark:text-slate-300">
                      {drawerResult.layer2_result.retained_defects.length} Real Issue(s) · {drawerResult.layer2_result.discarded_defects.length} Discarded
                    </span>
                  )}
                  {drawerResult.layer4_result && (
                    <span
                      className={`inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-[11px] font-bold uppercase ${
                        drawerResult.layer4_result.verdict === 'validated'
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300'
                          : 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300'
                      }`}
                    >
                      Audit: {drawerResult.layer4_result.verdict}
                    </span>
                  )}
                </div>

                <div className="flex items-center gap-2 text-[11px] text-slate-500 dark:text-slate-400">
                  <Edit3 className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                  <span>
                    <strong className="text-slate-700 dark:text-slate-200">Manual Review Mode:</strong> Inspect layers &amp; sign off below
                  </span>
                </div>
              </div>

              {/* Quick Layer Navigation Tabs */}
              <div className="flex items-center gap-1.5 overflow-x-auto pb-0.5 pt-1">
                {(
                  [
                    { id: 'all', label: 'All 5 Layers' },
                    { id: 1, label: 'L1 · Quality Score' },
                    { id: 2, label: 'L2 · False-Positive Filter' },
                    { id: 3, label: 'L3 · Refinement' },
                    { id: 4, label: 'L4 · Safety Audit' },
                    { id: 5, label: 'L5 · Diff & Sign-Off' },
                  ] as const
                ).map((tab) => {
                  const active = drawerLayerTab === tab.id
                  return (
                    <button
                      key={String(tab.id)}
                      type="button"
                      onClick={() => setDrawerLayerTab(tab.id)}
                      className={`px-3 py-1.5 rounded-lg text-[11px] font-semibold whitespace-nowrap transition cursor-pointer ${
                        active
                          ? 'bg-slate-900 text-white dark:bg-teal-600 dark:text-white shadow-2xs'
                          : 'bg-slate-100 dark:bg-slate-800/80 text-slate-600 dark:text-slate-300 hover:bg-slate-200/80 dark:hover:bg-slate-700'
                      }`}
                    >
                      {tab.label}
                    </button>
                  )
                })}
              </div>
            </div>

            {/* Scrollable Body */}
            <div className="flex-1 overflow-y-auto px-6 py-5 space-y-5">
              {/* Executive Requirement Snapshot Card */}
              <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
                <div className="p-4 rounded-2xl bg-white dark:bg-slate-900/90 border border-slate-200/90 dark:border-slate-800 border-l-4 border-l-slate-300 dark:border-l-slate-700 space-y-1.5 shadow-2xs">
                  <div className="text-[10px] font-bold uppercase tracking-wider text-slate-400">
                    Original Requirement Statement
                  </div>
                  <p className="text-xs sm:text-[13px] text-slate-700 dark:text-slate-200 leading-relaxed">
                    {drawerResult.requirement.text}
                  </p>
                </div>

                <div className="p-4 rounded-2xl bg-white dark:bg-slate-900/90 border border-teal-200/80 dark:border-teal-900/60 border-l-4 border-l-teal-500 space-y-1.5 shadow-2xs">
                  <div className="flex items-center justify-between">
                    <span className="text-[10px] font-bold uppercase tracking-wider text-teal-700 dark:text-teal-400">
                      {drawerResult.layer5_result?.human_decision.status === 'edited_by_human'
                        ? 'Reviewer Edited Statement'
                        : drawerResult.layer5_result?.human_decision.status === 'rejected'
                        ? 'Retained Original Statement'
                        : 'Proposed / Final Statement'}
                    </span>
                    <span
                      className={`px-2 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                        drawerResult.layer5_result?.human_decision.status === 'accepted'
                          ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300'
                          : drawerResult.layer5_result?.human_decision.status === 'rejected'
                          ? 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300'
                          : drawerResult.layer5_result?.human_decision.status === 'edited_by_human'
                          ? 'bg-sky-100 text-sky-800 dark:bg-sky-950/70 dark:text-sky-300'
                          : 'bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300'
                      }`}
                    >
                      {drawerResult.layer5_result?.human_decision.status?.replace(/_/g, ' ') || 'pending review'}
                    </span>
                  </div>
                  <p className="text-xs sm:text-[13px] font-medium text-slate-900 dark:text-white leading-relaxed">
                    {drawerResult.layer5_result?.human_decision.final_text ||
                      drawerResult.layer3_result?.refined_text ||
                      drawerResult.requirement.text}
                  </p>
                </div>
              </div>

              <LayerStepper
                key={activeSelectedDocRow ? activeSelectedDocRow.id : drawerResult.requirement.req_id}
                result={drawerResult}
                hideMetaBar={true}
                focusedLayer={drawerLayerTab}
                onSubmitDecision={
                  activeSelectedDocRow
                    ? async (status, customText, reviewerComments) => {
                        const dbStatus = status === 'edited_by_human' ? 'modified' : status
                        const updatedRow = await handleRowDecision(
                          activeSelectedDocRow,
                          dbStatus,
                          customText,
                          reviewerComments
                        )
                        if (!updatedRow) {
                          throw new Error('Could not save decision to database.')
                        }
                        const converted = docRowToPipelineResult(updatedRow)
                        if (!converted) {
                          throw new Error('Missing layer outputs on saved requirement.')
                        }
                        return converted
                      }
                    : undefined
                }
                onDecisionUpdated={(u) => {
                  if (isLegacyMode) {
                    setSelectedLegacyResult(u)
                    setLegacyResults((prev) =>
                      prev.map((r) => (r.requirement.req_id === u.requirement.req_id ? u : r))
                    )
                  }
                }}
              />
            </div>

            {/* Sticky Bottom Bar */}
            <div className="shrink-0 bg-white/95 dark:bg-slate-900/95 backdrop-blur-md border-t border-slate-200 dark:border-slate-800 px-6 py-3 flex flex-wrap items-center justify-between gap-3">
              <div className="flex flex-wrap items-center gap-2 text-xs">
                <span className="text-slate-500 dark:text-slate-400">Decision:</span>
                <span className="font-mono font-bold text-slate-800 dark:text-slate-100 uppercase">
                  {drawerResult.layer5_result?.human_decision.status?.replace(/_/g, ' ') || 'PENDING REVIEW'}
                </span>
                {activeSelectedDocRow && (
                  <div className="flex items-center gap-1.5 ml-2">
                    <button
                      type="button"
                      disabled={rowDecisionBusyId === activeSelectedDocRow.id}
                      onClick={() =>
                        handleRowDecision(activeSelectedDocRow, 'accepted', undefined, 'Accepted in dossier')
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold rounded-lg bg-emerald-600 hover:bg-emerald-700 text-white transition cursor-pointer disabled:opacity-50"
                    >
                      <ThumbsUp className="w-3 h-3" />
                      Quick Accept
                    </button>
                    <button
                      type="button"
                      disabled={rowDecisionBusyId === activeSelectedDocRow.id}
                      onClick={() =>
                        handleRowDecision(activeSelectedDocRow, 'rejected', undefined, 'Rejected in dossier')
                      }
                      className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold rounded-lg bg-rose-600 hover:bg-rose-700 text-white transition cursor-pointer disabled:opacity-50"
                    >
                      <ThumbsDown className="w-3 h-3" />
                      Quick Reject
                    </button>
                  </div>
                )}
              </div>

              <div className="flex items-center gap-2">
                {completedNavInfo.total > 1 && completedNavInfo.index >= 0 && (
                  <>
                    <button
                      type="button"
                      disabled={completedNavInfo.index === 0}
                      onClick={() => navigateDrawer(-1)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
                    >
                      <ChevronLeft className="w-3.5 h-3.5" />
                      Prev
                    </button>
                    <button
                      type="button"
                      disabled={completedNavInfo.index >= completedNavInfo.total - 1}
                      onClick={() => navigateDrawer(1)}
                      className="inline-flex items-center gap-1 px-3 py-1.5 text-xs font-semibold rounded-xl border border-slate-200 dark:border-slate-700 bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-200 hover:bg-slate-50 disabled:opacity-40 cursor-pointer"
                    >
                      Next
                      <ChevronRight className="w-3.5 h-3.5" />
                    </button>
                  </>
                )}
                <button
                  type="button"
                  onClick={closeDrawer}
                  className="px-4 py-1.5 text-xs font-semibold rounded-xl bg-slate-900 dark:bg-teal-600 text-white hover:opacity-90 transition cursor-pointer"
                >
                  Done
                </button>
              </div>
            </div>
          </div>
        </div>
      )}
    </div>
  )
}

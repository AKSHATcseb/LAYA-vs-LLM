import React, { useState, useEffect, useRef } from 'react'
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
  ChevronRight,
  Database,
  Square,
  RotateCcw,
  Timer,
  Eye,
  EyeOff,
  Zap,
  ThumbsUp,
  ThumbsDown,
  CheckCheck,
  Check,
  Edit3,
} from 'lucide-react'
import {
  PipelineExecutionResult,
  Requirement,
  SettingsState,
} from '../types'
import { LayerStepper } from '../components/LayerStepper'
import { api } from '../api'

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

export const BatchScreen: React.FC<BatchScreenProps> = ({ settings }) => {
  const [file, setFile] = useState<File | null>(null)
  const [docTitle, setDocTitle] = useState('')
  const [requirements, setRequirements] = useState<Requirement[]>([])
  const [isParsing, setIsParsing] = useState(false)
  const [parseError, setParseError] = useState<string | null>(null)

  // Batch Job State
  const [activeJobId, setActiveJobId] = useState<string | null>(null)
  const [jobProgress, setJobProgress] = useState(0)
  const [currentReqId, setCurrentReqId] = useState<string | null>(null)
  const [jobStatus, setJobStatus] = useState<string | null>(null)
  const [jobError, setJobError] = useState<string | null>(null)
  const [results, setResults] = useState<PipelineExecutionResult[]>([])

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
  const liveTimerRef = useRef<NodeJS.Timeout | null>(null)

  const toggleShowExecutionTime = () => {
    setShowExecutionTime((prev) => {
      const next = !prev
      try {
        localStorage.setItem('sqam_show_execution_time', String(next))
      } catch {}
      return next
    })
  }

  // Table filtering and sorting
  const [searchQuery, setSearchQuery] = useState('')
  const [verdictFilter, setVerdictFilter] = useState<'all' | 'validated' | 'rejected' | 'pending'>('all')
  const [decisionFilter, setDecisionFilter] = useState<'all' | 'accepted' | 'rejected' | 'pending_review' | 'edited_by_human'>('all')
  const [sortField, setSortField] = useState<'id' | 'score' | 'defects'>('id')
  const [sortAsc, setSortAsc] = useState(true)

  // Detail Modal / Slide-over for selected requirement
  const [selectedResult, setSelectedResult] = useState<PipelineExecutionResult | null>(null)

  // Bulk Human Decision State
  const [isBulkSubmitting, setIsBulkSubmitting] = useState(false)
  const [bulkActionType, setBulkActionType] = useState<'accepted' | 'rejected' | null>(null)
  const [bulkFeedbackMessage, setBulkFeedbackMessage] = useState<string | null>(null)
  const [isExportingPdf, setIsExportingPdf] = useState(false)

  const pollingRef = useRef<NodeJS.Timeout | null>(null)
  const pollErrorCountRef = useRef<number>(0)

  useEffect(() => {
    api.getResults().then((resList) => {
      if (resList && resList.length > 0) {
        setResults(resList)
      }
    }).catch(() => {})

    return () => {
      if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    }
  }, [])

  useEffect(() => {
    if (!activeJobId) return
    pollErrorCountRef.current = 0

    pollingRef.current = setInterval(async () => {
      try {
        const job = await api.getBatchJobStatus(activeJobId)
        pollErrorCountRef.current = 0
        setJobProgress(job.progress_percentage)
        setCurrentReqId(job.current_req_id || null)
        setJobStatus(job.status)
        if (job.results && job.results.length > 0) {
          setResults(job.results)
        }

        if (job.status === 'completed' || job.status === 'failed' || job.status === 'cancelled') {
          if (pollingRef.current) clearInterval(pollingRef.current)
          if (liveTimerRef.current) clearInterval(liveTimerRef.current)
          if (job.error_message) setJobError(job.error_message)
          setActiveJobId(null)

          if (job.status === 'completed') {
            const finalDuration = job.duration_seconds ?? (jobStartTimeRef.current ? Math.round((Date.now() - jobStartTimeRef.current) / 10) / 100 : liveElapsedSeconds)
            const count = job.total_requirements || job.results.length || requirements.length || 1
            const avgTime = job.avg_time_per_req ?? (finalDuration > 0 ? Math.round((finalDuration / count) * 100) / 100 : 0)
            const metrics: ExecutionMetrics = {
              durationSeconds: finalDuration,
              avgTimePerReq: avgTime,
              totalRequirements: count,
              pipelineMode: job.pipeline_mode || ((settings?.judge === 'laya') ? 'LAYA Integrated' : `Pure LLM (${settings?.model || 'default'})`),
              judge: job.judge || settings?.judge || 'llm',
              model: job.model_name || settings?.model || 'default',
              completedAt: new Date().toLocaleTimeString(),
            }
            setExecutionMetrics(metrics)
            try {
              localStorage.setItem('sqam_batch_execution_metrics', JSON.stringify(metrics))
            } catch {}
          }
        }
      } catch (err: any) {
        pollErrorCountRef.current += 1
        // Allow up to 5 consecutive network hiccups before cancelling
        if (pollErrorCountRef.current > 5) {
          if (pollingRef.current) clearInterval(pollingRef.current)
          if (liveTimerRef.current) clearInterval(liveTimerRef.current)
          setJobError(`Backend connection interrupted (${err.message}). Click 'Resume / Run Batch' to reconnect.`)
          setActiveJobId(null)
        }
      }
    }, 1200)

    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }, [activeJobId, requirements.length, liveElapsedSeconds, settings])

  const handleFileUpload = async (uploadedFile: File) => {
    setFile(uploadedFile)
    setIsParsing(true)
    setParseError(null)
    try {
      const parsed = await api.parseSrsFile(uploadedFile)
      setDocTitle(parsed.document_title)
      setRequirements(parsed.requirements)
    } catch (err: any) {
      setParseError(err.message || 'Failed to parse file.')
    } finally {
      setIsParsing(false)
    }
  }

  const loadSampleBenchmark = async (benchmarkFilename: string) => {
    setIsParsing(true)
    setParseError(null)
    try {
      const data = await api.getBenchmarkContent(benchmarkFilename)
      const reqs: Requirement[] = (data || []).map((item: any, idx: number) => ({
        req_id: item.pair_id || `REQ-${idx + 1}`,
        text: item.v_n_text || item.text || '',
        req_type: 'Functional',
        section: item.section || 'Benchmark Specification',
      }))
      setDocTitle(benchmarkFilename)
      setRequirements(reqs)
    } catch (err: any) {
      setParseError(err.message || 'Failed to load benchmark.')
    } finally {
      setIsParsing(false)
    }
  }

  const startBatch = async () => {
    if (requirements.length === 0) return
    setJobError(null)
    setJobProgress(0)
    setJobStatus('queued')

    jobStartTimeRef.current = Date.now()
    setLiveElapsedSeconds(0)
    if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    liveTimerRef.current = setInterval(() => {
      if (jobStartTimeRef.current) {
        setLiveElapsedSeconds(Math.round((Date.now() - jobStartTimeRef.current) / 100) / 10)
      }
    }, 100)

    try {
      const res = await api.startBatchAnalysis(requirements, undefined, {
        provider: settings?.provider || 'mock',
        model: settings?.model,
        temperature: settings?.temperature ?? 0.0,
        judge: (settings?.judge as 'llm' | 'laya') || 'llm',
        laya_threshold: settings?.laya_threshold ?? 0.25,
      })
      setActiveJobId(res.job_id)
    } catch (err: any) {
      if (liveTimerRef.current) clearInterval(liveTimerRef.current)
      setJobError(err.message || 'Could not start batch analysis.')
      setJobStatus(null)
    }
  }

  const stopBatch = async () => {
    if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    if (activeJobId) {
      try {
        await api.cancelBatchJob(activeJobId)
      } catch {
        // fallback
      }
    }
    if (pollingRef.current) clearInterval(pollingRef.current)
    setJobStatus('cancelled')
    setActiveJobId(null)
    setCurrentReqId(null)
  }

  const resetBatch = async () => {
    if (liveTimerRef.current) clearInterval(liveTimerRef.current)
    if (activeJobId) {
      await stopBatch()
    }
    try {
      await api.resetBatchState()
    } catch {
      // fallback
    }
    setResults([])
    setRequirements([])
    setFile(null)
    setDocTitle('')
    setJobProgress(0)
    setJobStatus(null)
    setJobError(null)
    setSelectedResult(null)
    setExecutionMetrics(null)
    setLiveElapsedSeconds(0)
    jobStartTimeRef.current = null
    setIsBulkSubmitting(false)
    setBulkActionType(null)
    setBulkFeedbackMessage(null)
    setIsExportingPdf(false)
    try {
      localStorage.removeItem('sqam_batch_execution_metrics')
    } catch {}
  }

  // Real-time decision metrics across all analysed requirements
  const decisionCounts = {
    accepted: results.filter((r) => r.layer5_result?.human_decision?.status === 'accepted').length,
    rejected: results.filter((r) => r.layer5_result?.human_decision?.status === 'rejected').length,
    edited: results.filter((r) => r.layer5_result?.human_decision?.status === 'edited_by_human').length,
    pending: results.filter(
      (r) =>
        !r.layer5_result?.human_decision?.status ||
        r.layer5_result?.human_decision?.status === 'pending_review'
    ).length,
  }

  const handleBulkDecision = async (status: 'accepted' | 'rejected') => {
    const eligibleResults = results.filter((r) => r.layer5_result || r.status === 'completed')
    if (eligibleResults.length === 0) return

    const reqIds = eligibleResults.map((r) => r.requirement.req_id)
    setIsBulkSubmitting(true)
    setBulkActionType(status)
    setBulkFeedbackMessage(null)

    try {
      const comment =
        status === 'accepted' ? 'Accepted all in one click' : 'Rejected all (retaining original)'
      const updatedList = await api.submitBulkDecision(reqIds, status, comment)

      const updatedMap = new Map<string, PipelineExecutionResult>()
      if (updatedList && updatedList.length > 0) {
        updatedList.forEach((u) => updatedMap.set(u.requirement.req_id, u))
      }

      setResults((prev) =>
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

      if (selectedResult && reqIds.includes(selectedResult.requirement.req_id)) {
        const fromServer = updatedMap.get(selectedResult.requirement.req_id)
        if (fromServer) {
          setSelectedResult(fromServer)
        } else if (selectedResult.layer5_result) {
          const final =
            status === 'accepted'
              ? selectedResult.layer5_result.refined_text || selectedResult.requirement.text
              : selectedResult.requirement.text
          setSelectedResult({
            ...selectedResult,
            layer5_result: {
              ...selectedResult.layer5_result,
              human_decision: {
                ...selectedResult.layer5_result.human_decision,
                status,
                final_text: final,
                reviewer_comments: comment,
                decision_timestamp: new Date().toISOString(),
              },
            },
          })
        }
      }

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
  }

  const handleExportPdf = async () => {
    if (results.length === 0) return
    setIsExportingPdf(true)
    try {
      await api.exportPdf(results, docTitle || 'Software_Requirements_Specification', requirements)
      setBulkFeedbackMessage('Updated SRS PDF generated and downloaded in original sequence order!')
    } catch (err: any) {
      alert(`Failed to export PDF: ${err.message}`)
    } finally {
      setIsExportingPdf(false)
    }
  }

  const resultMap = new Map<string, PipelineExecutionResult>()
  results.forEach((r) => resultMap.set(r.requirement.req_id, r))

  const tableData = (requirements.length > 0
    ? requirements.map((req) => ({
        req,
        result: resultMap.get(req.req_id) || null,
      }))
    : results.map((res) => ({
        req: res.requirement,
        result: res,
      }))
  ).filter(({ req, result }) => {
    const matchesSearch =
      req.req_id.toLowerCase().includes(searchQuery.toLowerCase()) ||
      req.text.toLowerCase().includes(searchQuery.toLowerCase())

    if (!matchesSearch) return false

    if (verdictFilter !== 'all') {
      const verd = result?.layer4_result?.verdict
      if (verdictFilter === 'pending' && verd) return false
      if (verdictFilter === 'validated' && verd !== 'validated') return false
      if (verdictFilter === 'rejected' && verd !== 'rejected') return false
    }

    if (decisionFilter !== 'all') {
      const dec = result?.layer5_result?.human_decision.status
      if (decisionFilter !== dec) return false
    }

    return true
  })

  tableData.sort((a, b) => {
    let cmp = 0
    if (sortField === 'id') {
      cmp = a.req.req_id.localeCompare(b.req.req_id)
    } else if (sortField === 'score') {
      const sA = a.result?.layer1_result?.overall_quality_score ?? -1
      const sB = b.result?.layer1_result?.overall_quality_score ?? -1
      cmp = sA - sB
    } else if (sortField === 'defects') {
      const dA = a.result?.layer1_result?.shortcomings.length ?? -1
      const dB = b.result?.layer1_result?.shortcomings.length ?? -1
      cmp = dA - dB
    }
    return sortAsc ? cmp : -cmp
  })

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white">
            Batch / SRS Document Upload
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Upload an SRS specification (.pdf, .md, .txt, or .json) or load a benchmark to run asynchronous multi-requirement quality analysis.
          </p>
        </div>

        {/* Export, Timing & Reset Buttons */}
        <div className="flex flex-wrap items-center gap-2">
          {/* Toggle Execution Time Button */}
          {(executionMetrics || results.length > 0 || activeJobId) && (
            <button
              type="button"
              onClick={toggleShowExecutionTime}
              className={`inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold rounded-xl border transition shadow-2xs cursor-pointer ${
                showExecutionTime
                  ? 'bg-teal-50 text-teal-800 dark:bg-teal-950/70 dark:text-teal-300 border-teal-200 dark:border-teal-800 hover:bg-teal-100 dark:hover:bg-teal-900/60'
                  : 'bg-white dark:bg-slate-800 text-slate-700 dark:text-slate-300 border-slate-200 dark:border-slate-700 hover:bg-slate-50 dark:hover:bg-slate-700/80'
              }`}
              title={showExecutionTime ? 'Hide execution benchmark metrics' : 'Show execution benchmark metrics'}
            >
              {showExecutionTime ? (
                <>
                  <EyeOff className="w-3.5 h-3.5" />
                  Hide Timing
                </>
              ) : (
                <>
                  <Timer className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                  Show Timing {executionMetrics ? `(${executionMetrics.durationSeconds.toFixed(1)}s)` : ''}
                </>
              )}
            </button>
          )}

          {results.length > 0 && (
            <>
              {/* Quick Bulk Decision in Header when analysis is finished */}
              {!activeJobId && (
                <>
                  <button
                    type="button"
                    disabled={isBulkSubmitting}
                    onClick={() => handleBulkDecision('accepted')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl shadow-2xs transition active:scale-95 disabled:opacity-50 cursor-pointer"
                    title={`Accept all ${results.length} analysed requirements in one click`}
                  >
                    {isBulkSubmitting && bulkActionType === 'accepted' ? (
                      <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    ) : (
                      <ThumbsUp className="w-3.5 h-3.5" />
                    )}
                    Accept All ({results.length})
                  </button>
                  <button
                    type="button"
                    disabled={isBulkSubmitting}
                    onClick={() => handleBulkDecision('rejected')}
                    className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-xl shadow-2xs transition active:scale-95 disabled:opacity-50 cursor-pointer"
                    title={`Reject all ${results.length} analysed requirements in one click (retain original specifications)`}
                  >
                    {isBulkSubmitting && bulkActionType === 'rejected' ? (
                      <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    ) : (
                      <ThumbsDown className="w-3.5 h-3.5" />
                    )}
                    Reject All ({results.length})
                  </button>
                </>
              )}

              <button
                type="button"
                onClick={() => api.exportJson(results)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-slate-700 bg-white dark:bg-slate-800 dark:text-slate-200 border border-slate-200 dark:border-slate-700 rounded-xl hover:bg-slate-50 dark:hover:bg-slate-700/80 shadow-2xs transition"
              >
                <Download className="w-3.5 h-3.5" />
                Export JSON ({results.length})
              </button>
              <button
                type="button"
                onClick={() => api.exportCsv(results)}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-slate-700 bg-white dark:bg-slate-800 dark:text-slate-200 border border-slate-200 dark:border-slate-700 rounded-xl hover:bg-slate-50 dark:hover:bg-slate-700/80 shadow-2xs transition"
              >
                <Download className="w-3.5 h-3.5" />
                Export CSV
              </button>
              <button
                type="button"
                disabled={isExportingPdf}
                onClick={handleExportPdf}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-teal-800 dark:text-teal-200 bg-teal-50 dark:bg-teal-950/70 border border-teal-200 dark:border-teal-800 rounded-xl hover:bg-teal-100 dark:hover:bg-teal-900/60 shadow-2xs transition disabled:opacity-50 cursor-pointer"
                title="Download updated requirements as an ISO 29148 compliant SRS PDF in original sequence"
              >
                {isExportingPdf ? (
                  <div className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
                ) : (
                  <FileText className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
                )}
                Export PDF
              </button>
            </>
          )}
          {(requirements.length > 0 || results.length > 0) && (
            <button
              type="button"
              onClick={resetBatch}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-rose-700 bg-rose-50 dark:bg-rose-950/60 dark:text-rose-300 border border-rose-200 dark:border-rose-800 rounded-xl hover:bg-rose-100 dark:hover:bg-rose-900/60 transition cursor-pointer"
              title="Reset and start a completely new evaluation"
            >
              <RotateCcw className="w-3.5 h-3.5" />
              Start New SRS
            </button>
          )}
        </div>
      </div>

      {/* Upload & Ingestion Section */}
      <div className="grid grid-cols-1 lg:grid-cols-3 gap-6">
        {/* Dropzone Card */}
        <div className="lg:col-span-2 rounded-2xl border-2 border-dashed border-slate-300/80 dark:border-slate-700/80 bg-white/60 dark:bg-slate-900/40 p-8 flex flex-col items-center justify-center text-center relative group hover:border-teal-500/80 dark:hover:border-teal-400/80 hover:bg-teal-50/20 dark:hover:bg-teal-950/10 transition-all duration-200">
          <input
            type="file"
            accept=".txt,.md,.pdf,.json"
            onChange={(e) => {
              if (e.target.files && e.target.files[0]) {
                handleFileUpload(e.target.files[0])
              }
            }}
            className="absolute inset-0 opacity-0 cursor-pointer w-full h-full z-10"
          />
          <div className="w-14 h-14 rounded-2xl bg-gradient-to-br from-teal-50 to-cyan-50 dark:from-teal-950/60 dark:to-cyan-950/40 text-teal-600 dark:text-teal-400 flex items-center justify-center mb-4 shadow-sm border border-teal-100 dark:border-teal-900/50 group-hover:scale-105 transition-transform duration-200">
            <UploadCloud className="w-7 h-7" />
          </div>
          <span className="text-sm font-semibold text-slate-800 dark:text-slate-200">
            {file ? file.name : 'Upload SRS Specification Document'}
          </span>
          <p className="text-xs text-slate-400 dark:text-slate-500 mt-1 max-w-sm">
            Drag and drop or browse for an SRS document (<span className="font-mono text-teal-600 dark:text-teal-400">.pdf, .md, .txt</span>) or structured benchmark (<span className="font-mono text-teal-600 dark:text-teal-400">.json</span>).
          </p>
          {isParsing && (
            <div className="mt-4 flex items-center gap-2 text-xs font-semibold text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/50 px-3 py-1.5 rounded-full border border-teal-200/60">
              <div className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
              Parsing requirement units...
            </div>
          )}
        </div>

        {/* Quick Benchmarks Card */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-6 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm flex flex-col justify-between space-y-4">
          <div>
            <span className="text-xs font-bold uppercase tracking-wider text-slate-400 block mb-3">
              Pre-Compiled Benchmark Datasets
            </span>
            <div className="space-y-2.5">
              <button
                type="button"
                disabled={isParsing || !!activeJobId}
                onClick={() => loadSampleBenchmark('sample_benchmark.json')}
                className="w-full text-left p-3 rounded-xl border border-slate-200/80 dark:border-slate-800/80 hover:border-teal-500/50 dark:hover:border-teal-500/50 hover:bg-slate-50/80 dark:hover:bg-slate-800/60 transition-all text-xs flex items-center justify-between group shadow-2xs"
              >
                <div>
                  <span className="font-semibold text-slate-800 dark:text-slate-200 block group-hover:text-teal-600 dark:group-hover:text-teal-400 transition">
                    Sample Benchmark
                  </span>
                  <span className="text-[11px] text-slate-400">4 Cross-Domain Cases</span>
                </div>
                <FileCode className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition" />
              </button>

              <button
                type="button"
                disabled={isParsing || !!activeJobId}
                onClick={() => loadSampleBenchmark('benchmark_15_projects.json')}
                className="w-full text-left p-3 rounded-xl border border-slate-200/80 dark:border-slate-800/80 hover:border-teal-500/50 dark:hover:border-teal-500/50 hover:bg-slate-50/80 dark:hover:bg-slate-800/60 transition-all text-xs flex items-center justify-between group shadow-2xs"
              >
                <div>
                  <span className="font-semibold text-slate-800 dark:text-slate-200 block group-hover:text-teal-600 dark:group-hover:text-teal-400 transition">
                    15-Project Historical Benchmark
                  </span>
                  <span className="text-[11px] text-slate-400">All 15 System Specifications</span>
                </div>
                <FileCode className="w-4 h-4 text-slate-400 group-hover:text-teal-600 transition" />
              </button>
            </div>
          </div>

          {requirements.length > 0 && (
            <div className="pt-4 border-t border-slate-100 dark:border-slate-800 space-y-3">
              <div className="flex items-center justify-between text-xs">
                <span className="text-slate-400">Ready to Analyze:</span>
                <span className="font-mono font-bold text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/60 px-2.5 py-0.5 rounded-lg">
                  {requirements.length} Requirements
                </span>
              </div>
              <div className="flex items-center gap-2">
                <button
                  type="button"
                  disabled={!!activeJobId}
                  onClick={startBatch}
                  className="flex-1 inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-gradient-to-r from-teal-600 to-cyan-600 hover:from-teal-500 hover:to-cyan-500 text-white font-semibold rounded-xl text-xs shadow-md shadow-teal-500/25 transition disabled:opacity-50 cursor-pointer"
                >
                  <Play className="w-3.5 h-3.5 fill-white" />
                  {activeJobId ? 'Processing Batch...' : results.length > 0 ? 'Resume / Run Batch' : 'Start Batch Analysis'}
                </button>
                {activeJobId ? (
                  <button
                    type="button"
                    onClick={stopBatch}
                    className="inline-flex items-center justify-center gap-1.5 py-2.5 px-4 bg-rose-600 hover:bg-rose-500 text-white font-semibold rounded-xl text-xs shadow-md shadow-rose-500/20 transition cursor-pointer"
                    title="Stop evaluation"
                  >
                    <Square className="w-3.5 h-3.5 fill-white" />
                    Stop
                  </button>
                ) : (
                  <button
                    type="button"
                    onClick={resetBatch}
                    className="inline-flex items-center justify-center gap-1.5 py-2.5 px-3 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-700 dark:text-slate-300 font-semibold rounded-xl text-xs transition cursor-pointer"
                    title="Start new analysis / reset"
                  >
                    <RotateCcw className="w-3.5 h-3.5" />
                    Start New
                  </button>
                )}
              </div>
            </div>
          )}
        </div>
      </div>

      {parseError && (
        <div className="p-4 bg-rose-50 text-rose-800 rounded-2xl border border-rose-200 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
          {parseError}
        </div>
      )}

      {/* Live Asynchronous Progress Bar */}
      {activeJobId && (
        <div className="rounded-2xl border border-teal-200/80 bg-teal-50/50 p-5 dark:border-teal-900/60 dark:bg-teal-950/30 space-y-3 shadow-sm animate-fade-in">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between text-xs font-semibold gap-2">
            <span className="flex items-center gap-2 text-teal-800 dark:text-teal-300">
              <div className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
              Batch Pipeline Active: Analyzing {currentReqId || 'Requirements'}...
            </span>
            <div className="flex items-center gap-3">
              {showExecutionTime && (
                <span className="font-mono text-teal-800 dark:text-teal-300 bg-teal-100/80 dark:bg-teal-900/80 px-2 py-0.5 rounded-md flex items-center gap-1 text-[11px]">
                  <Clock className="w-3 h-3 text-teal-600 dark:text-teal-400" />
                  Elapsed: {liveElapsedSeconds.toFixed(1)}s
                </span>
              )}
              <span className="font-mono text-teal-700 dark:text-teal-400 font-bold">
                {jobProgress.toFixed(0)}% Complete
              </span>
              <button
                type="button"
                onClick={stopBatch}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-semibold rounded-lg bg-rose-100 hover:bg-rose-200 text-rose-800 dark:bg-rose-950/80 dark:text-rose-300 dark:hover:bg-rose-900 transition cursor-pointer"
              >
                <Square className="w-3 h-3 fill-rose-700 dark:fill-rose-300" />
                Stop
              </button>
            </div>
          </div>

          <div className="w-full h-2.5 rounded-full bg-teal-100 dark:bg-teal-900/60 overflow-hidden">
            <div
              className="h-full bg-gradient-to-r from-teal-600 to-cyan-500 transition-all duration-300 rounded-full"
              style={{ width: `${jobProgress}%` }}
            />
          </div>
        </div>
      )}

      {jobError && (
        <div className="p-4 bg-rose-50 text-rose-800 rounded-2xl border border-rose-200 text-xs flex items-center gap-2">
          <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
          {jobError}
        </div>
      )}

      {/* Execution Benchmark & Timing Banner (shown when completed or while active, when showExecutionTime is true) */}
      {showExecutionTime && (executionMetrics || (activeJobId && liveElapsedSeconds > 0)) && (
        <div className="rounded-2xl border border-teal-200/90 dark:border-teal-900/70 bg-gradient-to-r from-teal-50/70 via-cyan-50/40 to-slate-50/80 dark:from-teal-950/40 dark:via-cyan-950/20 dark:to-slate-900/60 p-5 shadow-sm space-y-4 animate-fade-in">
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 pb-3 border-b border-teal-200/50 dark:border-teal-900/50">
            <div className="flex items-center gap-2.5">
              <div className="w-8 h-8 rounded-xl bg-teal-600 text-white flex items-center justify-center shadow-sm">
                <Timer className="w-4 h-4" />
              </div>
              <div>
                <div className="flex items-center gap-2">
                  <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                    Pipeline Execution Benchmark
                  </h2>
                  {activeJobId ? (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-amber-100 text-amber-800 dark:bg-amber-950/80 dark:text-amber-300 animate-pulse">
                      <span className="w-1.5 h-1.5 rounded-full bg-amber-500" />
                      Live Profiling
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-300">
                      <CheckCircle2 className="w-3 h-3" />
                      Completed {executionMetrics?.completedAt ? `at ${executionMetrics.completedAt}` : ''}
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Wall-clock execution metrics to compare performance between Pure LLM and LAYA Integrated pipelines.
                </p>
              </div>
            </div>

            <div className="flex items-center gap-2">
              <button
                type="button"
                onClick={toggleShowExecutionTime}
                className="inline-flex items-center gap-1 px-2.5 py-1 text-[11px] font-medium text-slate-500 hover:text-slate-700 dark:hover:text-slate-200 rounded-lg hover:bg-slate-200/50 dark:hover:bg-slate-800 transition cursor-pointer"
                title="Hide benchmark metrics"
              >
                <EyeOff className="w-3.5 h-3.5" />
                Hide
              </button>
            </div>
          </div>

          {/* Metric Cards Grid */}
          <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-3.5">
            {/* Total Duration */}
            <div className="p-3.5 rounded-xl bg-white/80 dark:bg-slate-800/80 border border-slate-200/70 dark:border-slate-700/70 shadow-2xs">
              <div className="flex items-center justify-between text-slate-400 text-[11px] font-medium mb-1">
                <span>Total Wall-Clock Time</span>
                <Clock className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
              </div>
              <div className="font-mono text-xl font-extrabold text-slate-900 dark:text-white">
                {activeJobId ? `${liveElapsedSeconds.toFixed(1)}s` : formatDuration(executionMetrics?.durationSeconds ?? 0)}
              </div>
              <span className="text-[10px] text-slate-500 dark:text-slate-400">
                {activeJobId ? 'Elapsed timer' : `Across ${executionMetrics?.totalRequirements ?? requirements.length} requirements`}
              </span>
            </div>

            {/* Average Latency per Req */}
            <div className="p-3.5 rounded-xl bg-white/80 dark:bg-slate-800/80 border border-slate-200/70 dark:border-slate-700/70 shadow-2xs">
              <div className="flex items-center justify-between text-slate-400 text-[11px] font-medium mb-1">
                <span>Avg. Latency / Requirement</span>
                <Zap className="w-3.5 h-3.5 text-amber-500" />
              </div>
              <div className="font-mono text-xl font-extrabold text-slate-900 dark:text-white">
                {activeJobId
                  ? `${(liveElapsedSeconds / Math.max(1, results.length || 1)).toFixed(2)}s`
                  : `${(executionMetrics?.avgTimePerReq ?? 0).toFixed(2)}s`}
              </div>
              <span className="text-[10px] text-slate-500 dark:text-slate-400">
                Per requirement full 5-layer pass
              </span>
            </div>

            {/* Pipeline Architecture Mode */}
            <div className="p-3.5 rounded-xl bg-white/80 dark:bg-slate-800/80 border border-slate-200/70 dark:border-slate-700/70 shadow-2xs">
              <div className="flex items-center justify-between text-slate-400 text-[11px] font-medium mb-1">
                <span>Pipeline Architecture</span>
                <Layers className="w-3.5 h-3.5 text-indigo-500" />
              </div>
              <div className="font-semibold text-xs text-slate-900 dark:text-white truncate">
                {executionMetrics?.pipelineMode || ((settings?.judge === 'laya') ? 'LAYA Integrated' : 'Pure LLM')}
              </div>
              <div className="mt-1">
                {(executionMetrics?.judge === 'laya' || settings?.judge === 'laya') ? (
                  <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-teal-100 text-teal-800 dark:bg-teal-950 dark:text-teal-300">
                    ⚡ Local LAYA (L2 & L4)
                  </span>
                ) : (
                  <span className="inline-flex items-center gap-1 px-1.5 py-0.5 rounded text-[10px] font-bold bg-indigo-100 text-indigo-800 dark:bg-indigo-950 dark:text-indigo-300">
                    🌐 Cloud LLM ({settings?.model || 'Gemini'})
                  </span>
                )}
              </div>
            </div>

            {/* Benchmark Insight */}
            <div className="p-3.5 rounded-xl bg-white/80 dark:bg-slate-800/80 border border-slate-200/70 dark:border-slate-700/70 shadow-2xs flex flex-col justify-between">
              <div className="flex items-center justify-between text-slate-400 text-[11px] font-medium mb-1">
                <span>Performance Insight</span>
                <ArrowUpDown className="w-3.5 h-3.5 text-cyan-500" />
              </div>
              <p className="text-[10px] text-slate-600 dark:text-slate-300 leading-snug">
                {(executionMetrics?.judge === 'laya' || settings?.judge === 'laya')
                  ? '⚡ LAYA replaces L2 & L4 with local inference, avoiding 15 RPM cooldowns & saving 100% of reasoning tokens.'
                  : '🌐 Pure LLM calls external APIs for all layers, subject to network round-trips & 15 RPM rate limits.'}
              </p>
            </div>
          </div>
        </div>
      )}

      {/* Bulk Human Review & Decision Sign-Off Banner */}
      {!activeJobId && results.length > 0 && (
        <div className="rounded-2xl border border-teal-200/90 dark:border-teal-900/70 bg-gradient-to-r from-teal-50/70 via-cyan-50/40 to-slate-50/80 dark:from-teal-950/40 dark:via-cyan-950/20 dark:to-slate-900/60 p-5 shadow-sm space-y-4 animate-fade-in">
          <div className="flex flex-col lg:flex-row lg:items-center justify-between gap-4 pb-3 border-b border-teal-200/50 dark:border-teal-900/50">
            <div className="flex items-start sm:items-center gap-3">
              <div className="w-10 h-10 rounded-2xl bg-teal-600 text-white flex items-center justify-center shrink-0 shadow-sm">
                <CheckCheck className="w-5 h-5" />
              </div>
              <div>
                <div className="flex flex-wrap items-center gap-2">
                  <h2 className="text-sm font-bold text-slate-900 dark:text-white">
                    Bulk Human Decision & Sign-Off
                  </h2>
                  <span className="px-2 py-0.5 rounded-full text-[10px] font-bold bg-teal-100 text-teal-800 dark:bg-teal-950/80 dark:text-teal-300">
                    {results.length} Requirements Analysed
                  </span>
                  {decisionCounts.pending === 0 && results.length > 0 && (
                    <span className="inline-flex items-center gap-1 px-2 py-0.5 rounded-full text-[10px] font-bold bg-emerald-100 text-emerald-800 dark:bg-emerald-950/80 dark:text-emerald-300">
                      <CheckCircle2 className="w-3 h-3" />
                      All Decided
                    </span>
                  )}
                </div>
                <p className="text-xs text-slate-600 dark:text-slate-300 mt-0.5">
                  Accept or reject all analysed requirements in one click. To review diffs or manually edit specific requirements, click <span className="font-semibold text-slate-900 dark:text-white">View Layers</span> on any row below.
                </p>
              </div>
            </div>

            {/* The 2 Primary Action Buttons */}
            <div className="flex flex-wrap items-center gap-2.5 shrink-0">
              <button
                type="button"
                disabled={isBulkSubmitting}
                onClick={() => handleBulkDecision('accepted')}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl shadow-md shadow-emerald-600/20 active:scale-95 transition disabled:opacity-50 cursor-pointer"
                title={`Accept AI-validated refinements for all ${results.length} requirements in one click`}
              >
                {isBulkSubmitting && bulkActionType === 'accepted' ? (
                  <>
                    <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>Accepting All...</span>
                  </>
                ) : (
                  <>
                    <ThumbsUp className="w-4 h-4" />
                    <span>Accept All Requirements ({results.length})</span>
                  </>
                )}
              </button>

              <button
                type="button"
                disabled={isBulkSubmitting}
                onClick={() => handleBulkDecision('rejected')}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-xl shadow-md shadow-rose-600/20 active:scale-95 transition disabled:opacity-50 cursor-pointer"
                title={`Reject AI refinements and retain original specifications for all ${results.length} requirements in one click`}
              >
                {isBulkSubmitting && bulkActionType === 'rejected' ? (
                  <>
                    <div className="w-3.5 h-3.5 border-2 border-white border-t-transparent rounded-full animate-spin" />
                    <span>Rejecting All...</span>
                  </>
                ) : (
                  <>
                    <ThumbsDown className="w-4 h-4" />
                    <span>Reject All Requirements ({results.length})</span>
                  </>
                )}
              </button>

              <button
                type="button"
                disabled={isExportingPdf}
                onClick={handleExportPdf}
                className="inline-flex items-center gap-2 px-4 py-2.5 text-xs font-semibold text-teal-800 dark:text-teal-200 bg-white dark:bg-slate-800 border border-teal-300 dark:border-teal-700 hover:bg-teal-50 dark:hover:bg-teal-950/50 rounded-xl shadow-md shadow-teal-500/10 active:scale-95 transition disabled:opacity-50 cursor-pointer"
                title="Download updated requirements as an ISO 29148 compliant SRS PDF in original sequence"
              >
                {isExportingPdf ? (
                  <>
                    <div className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
                    <span>Generating PDF...</span>
                  </>
                ) : (
                  <>
                    <FileText className="w-4 h-4 text-teal-600 dark:text-teal-400" />
                    <span>Export Updated SRS (PDF)</span>
                  </>
                )}
              </button>
            </div>
          </div>

          {/* Decision Status Badges & Dynamic Confirmation */}
          <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-3 text-xs pt-1">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-[11px] font-medium text-slate-500 dark:text-slate-400">Current Status:</span>
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 border border-emerald-200/60 dark:border-emerald-800/60">
                <CheckCircle2 className="w-3.5 h-3.5 text-emerald-600 dark:text-emerald-400" />
                Accepted: {decisionCounts.accepted}
              </span>
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300 border border-rose-200/60 dark:border-rose-800/60">
                <XCircle className="w-3.5 h-3.5 text-rose-600 dark:text-rose-400" />
                Rejected: {decisionCounts.rejected}
              </span>
              {decisionCounts.edited > 0 && (
                <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-sky-50 text-sky-700 dark:bg-sky-950/60 dark:text-sky-300 border border-sky-200/60 dark:border-sky-800/60">
                  <Edit3 className="w-3.5 h-3.5 text-sky-600 dark:text-sky-400" />
                  Edited Manually: {decisionCounts.edited}
                </span>
              )}
              <span className="inline-flex items-center gap-1 px-2.5 py-1 rounded-lg text-xs font-semibold bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 border border-slate-200 dark:border-slate-700">
                <Clock className="w-3.5 h-3.5 text-slate-400" />
                Pending Review: {decisionCounts.pending}
              </span>
            </div>

            {bulkFeedbackMessage && (
              <div className="flex items-center gap-2 text-xs font-medium text-teal-800 dark:text-teal-200 bg-teal-100/70 dark:bg-teal-900/50 px-3 py-1.5 rounded-lg border border-teal-300/60 dark:border-teal-700/60 animate-fade-in">
                <Check className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400 shrink-0" />
                <span>{bulkFeedbackMessage}</span>
              </div>
            )}
          </div>
        </div>
      )}

      {/* Filter & Search Bar */}
      <div className="flex flex-col md:flex-row items-center justify-between gap-3 p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 text-xs shadow-sm">
        {/* Search */}
        <div className="relative w-full md:w-80">
          <Search className="w-3.5 h-3.5 absolute left-3.5 top-3 text-slate-400" />
          <input
            type="text"
            value={searchQuery}
            onChange={(e) => setSearchQuery(e.target.value)}
            placeholder="Search by ID or statement text..."
            className="w-full pl-9 pr-3.5 py-2 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-800/50 text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/40 shadow-2xs text-xs"
          />
        </div>

        {/* Filters & Quick Bulk Decision */}
        <div className="flex flex-wrap items-center gap-2.5 w-full md:w-auto">
          <span className="text-slate-400 flex items-center gap-1 font-medium">
            <Filter className="w-3.5 h-3.5" /> Filter:
          </span>
          <select
            value={verdictFilter}
            onChange={(e) => setVerdictFilter(e.target.value as any)}
            className="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-800/50 text-slate-700 dark:text-slate-300 shadow-2xs font-medium"
          >
            <option value="all">All Verdicts</option>
            <option value="validated">VALIDATED</option>
            <option value="rejected">REJECTED</option>
            <option value="pending">Pending</option>
          </select>

          <select
            value={decisionFilter}
            onChange={(e) => setDecisionFilter(e.target.value as any)}
            className="px-3 py-1.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-800/50 text-slate-700 dark:text-slate-300 shadow-2xs font-medium"
          >
            <option value="all">All Decisions</option>
            <option value="accepted">Accepted</option>
            <option value="rejected">Rejected</option>
            <option value="edited_by_human">Edited</option>
            <option value="pending_review">Pending Review</option>
          </select>

          {/* Quick Bulk Buttons in Filter Bar */}
          {!activeJobId && results.length > 0 && (
            <div className="flex items-center gap-2 sm:border-l sm:border-slate-200 dark:sm:border-slate-700 sm:pl-2.5">
              <button
                type="button"
                disabled={isBulkSubmitting}
                onClick={() => handleBulkDecision('accepted')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl shadow-2xs transition active:scale-95 disabled:opacity-50 cursor-pointer"
                title="Accept all requirements in one click"
              >
                <ThumbsUp className="w-3 h-3" />
                Accept All
              </button>
              <button
                type="button"
                disabled={isBulkSubmitting}
                onClick={() => handleBulkDecision('rejected')}
                className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-xl shadow-2xs transition active:scale-95 disabled:opacity-50 cursor-pointer"
                title="Reject all requirements in one click"
              >
                <ThumbsDown className="w-3 h-3" />
                Reject All
              </button>
            </div>
          )}
        </div>
      </div>

      {/* Requirements Table */}
      <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800/80 bg-white dark:bg-slate-900 overflow-hidden shadow-sm">
        <div className="overflow-x-auto">
          <table className="w-full text-left text-xs">
            <thead className="bg-slate-50/80 dark:bg-slate-800/50 text-slate-500 dark:text-slate-400 font-semibold border-b border-slate-200/80 dark:border-slate-800/80 select-none">
              <tr>
                <th
                  className="p-3.5 cursor-pointer hover:text-slate-900 dark:hover:text-white transition"
                  onClick={() => {
                    setSortField('id')
                    setSortAsc(sortField === 'id' ? !sortAsc : true)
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
                    Overall Score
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
                    Defects
                    <ArrowUpDown className="w-3 h-3 text-slate-400" />
                  </div>
                </th>
                <th className="p-3.5 text-center">L4 Verdict</th>
                <th className="p-3.5 text-center">Human Decision</th>
                <th className="p-3.5 text-right">Action</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60">
              {tableData.length === 0 ? (
                <tr>
                  <td colSpan={7} className="p-12 text-center text-slate-400">
                    No requirements match the search or filter criteria.
                  </td>
                </tr>
              ) : (
                tableData.map(({ req, result }) => {
                  const score = result?.layer1_result?.overall_quality_score
                  const candDefects = result?.layer1_result?.shortcomings.length ?? 0
                  const retainedDefects = result?.layer2_result?.retained_defects.length ?? 0
                  const verdict = result?.layer4_result?.verdict
                  const decision = result?.layer5_result?.human_decision.status

                  return (
                    <tr
                      key={req.req_id}
                      className="hover:bg-slate-50/70 dark:hover:bg-slate-800/40 transition group cursor-pointer"
                      onClick={() => {
                        if (result) setSelectedResult(result)
                      }}
                    >
                      <td className="p-3.5 font-mono whitespace-nowrap">
                        <div className="font-bold text-teal-600 dark:text-teal-400">{req.req_id}</div>
                        {showExecutionTime && result && result.execution_time_seconds > 0 ? (
                          <div className="text-[10px] text-slate-400 dark:text-slate-500 flex items-center gap-1 mt-0.5 font-sans">
                            <Clock className="w-2.5 h-2.5 text-teal-500" />
                            {result.execution_time_seconds.toFixed(2)}s
                          </div>
                        ) : null}
                      </td>
                      <td className="p-3.5 max-w-md font-mono text-[11px] text-slate-800 dark:text-slate-200 leading-relaxed">
                        <p className="line-clamp-2">
                          {req.text}
                        </p>
                      </td>
                      <td className="p-3.5 text-center whitespace-nowrap">
                        {score !== undefined ? (
                          <span
                            className={`px-2 py-0.5 rounded-md font-bold text-[11px] ${
                              score >= 8
                                ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300'
                                : score >= 5
                                ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300'
                                : 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300'
                            }`}
                          >
                            {score.toFixed(1)}
                          </span>
                        ) : (
                          <span className="text-slate-400 font-sans">--</span>
                        )}
                      </td>
                      <td className="p-3.5 text-center whitespace-nowrap">
                        {result ? (
                          <span className="text-slate-600 dark:text-slate-400 font-medium text-xs">
                            {retainedDefects} <span className="text-[10px] text-slate-400">({candDefects} cand)</span>
                          </span>
                        ) : (
                          <span className="text-slate-400 font-sans">--</span>
                        )}
                      </td>
                      <td className="p-3.5 text-center whitespace-nowrap">
                        {verdict ? (
                          <span
                            className={`px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase ${
                              verdict === 'validated'
                                ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-300/60'
                                : 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300 border border-rose-300/60'
                            }`}
                          >
                            {verdict}
                          </span>
                        ) : result?.status === 'error' ? (
                          <span
                            className="px-2.5 py-0.5 rounded-full text-[10px] font-bold uppercase bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300 border border-amber-300/60"
                            title={result.error_message || 'API Error'}
                          >
                            Rate Limited
                          </span>
                        ) : (
                          <span className="text-slate-400 font-sans text-[11px]">Pending</span>
                        )}
                      </td>
                      <td className="p-3.5 text-center whitespace-nowrap">
                        {decision ? (
                          <span
                            className={`px-2.5 py-0.5 rounded-full text-[10px] font-semibold uppercase ${
                              decision === 'accepted'
                                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-200'
                                : decision === 'rejected'
                                ? 'bg-rose-50 text-rose-700 dark:bg-rose-950/70 dark:text-rose-300 border border-rose-200'
                                : decision === 'edited_by_human'
                                ? 'bg-sky-50 text-sky-700 dark:bg-sky-950/70 dark:text-sky-300 border border-sky-200'
                                : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                            }`}
                          >
                            {decision.replace(/_/g, ' ')}
                          </span>
                        ) : (
                          <span className="text-slate-400 font-sans">--</span>
                        )}
                      </td>
                      <td className="p-3.5 text-right whitespace-nowrap">
                        {result ? (
                          <button
                            type="button"
                            onClick={(e) => {
                              e.stopPropagation()
                              setSelectedResult(result)
                            }}
                            className="inline-flex items-center gap-1 px-3 py-1 text-[11px] font-semibold rounded-xl bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300 hover:bg-teal-100 dark:hover:bg-teal-900/60 transition"
                          >
                            View Layers
                            <ChevronRight className="w-3 h-3" />
                          </button>
                        ) : (
                          <span className="text-[11px] text-slate-400 font-sans">Queued</span>
                        )}
                      </td>
                    </tr>
                  )
                })
              )}
            </tbody>
          </table>
        </div>
      </div>

      {/* Slide-over Drawer / Modal for Requirement 5-Layer Details */}
      {selectedResult && (
        <div className="fixed inset-0 z-50 overflow-hidden bg-slate-950/60 backdrop-blur-sm flex justify-end animate-fade-in">
          <div className="w-full max-w-3xl bg-slate-50 dark:bg-slate-950 h-full overflow-y-auto p-6 border-l border-slate-200 dark:border-slate-800 shadow-2xl space-y-6">
            <div className="flex items-center justify-between pb-4 border-b border-slate-200/80 dark:border-slate-800/80">
              <div className="flex items-center gap-3">
                <h2 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
                  <Layers className="w-5 h-5 text-teal-600 dark:text-teal-400" />
                  Requirement Detail Dossier: {selectedResult.requirement.req_id}
                </h2>
                {showExecutionTime && selectedResult.execution_time_seconds > 0 && (
                  <span className="inline-flex items-center gap-1 font-mono text-[11px] font-semibold text-slate-600 dark:text-slate-300 bg-slate-100 dark:bg-slate-800 px-2 py-0.5 rounded-lg border border-slate-200 dark:border-slate-700">
                    <Clock className="w-3 h-3 text-teal-600 dark:text-teal-400" />
                    {selectedResult.execution_time_seconds.toFixed(2)}s
                  </span>
                )}
              </div>
              <button
                type="button"
                onClick={() => setSelectedResult(null)}
                className="p-2 rounded-xl text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-200/60 dark:hover:bg-slate-800 transition"
              >
                <X className="w-5 h-5" />
              </button>
            </div>

            {/* Individual Review & Manual Editor Notice */}
            <div className="px-4 py-2.5 rounded-xl bg-teal-50/70 dark:bg-teal-950/40 border border-teal-200/70 dark:border-teal-900/50 text-xs text-slate-700 dark:text-slate-300 flex items-center justify-between">
              <span className="flex items-center gap-2">
                <Edit3 className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400 shrink-0" />
                <span>
                  <strong>Manual Review Mode:</strong> Review 5-layer audit below. You can accept, reject, or edit this specification individually in Layer 5.
                </span>
              </span>
              <span className="text-[11px] font-mono text-teal-700 dark:text-teal-400 font-semibold shrink-0 ml-2">
                {selectedResult.layer5_result?.human_decision.status?.replace(/_/g, ' ').toUpperCase() || 'PENDING'}
              </span>
            </div>

            <LayerStepper
              result={selectedResult}
              onDecisionUpdated={(u) => {
                setSelectedResult(u)
                setResults((prev) =>
                  prev.map((r) => (r.requirement.req_id === u.requirement.req_id ? u : r))
                )
              }}
            />
          </div>
        </div>
      )}
    </div>
  )
}

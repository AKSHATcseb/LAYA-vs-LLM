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

  // Table filtering and sorting
  const [searchQuery, setSearchQuery] = useState('')
  const [verdictFilter, setVerdictFilter] = useState<'all' | 'validated' | 'rejected' | 'pending'>('all')
  const [decisionFilter, setDecisionFilter] = useState<'all' | 'accepted' | 'rejected' | 'pending_review' | 'edited_by_human'>('all')
  const [sortField, setSortField] = useState<'id' | 'score' | 'defects'>('id')
  const [sortAsc, setSortAsc] = useState(true)

  // Detail Modal / Slide-over for selected requirement
  const [selectedResult, setSelectedResult] = useState<PipelineExecutionResult | null>(null)

  const pollingRef = useRef<NodeJS.Timeout | null>(null)

  useEffect(() => {
    api.getResults().then((resList) => {
      if (resList && resList.length > 0) {
        setResults(resList)
      }
    }).catch(() => {})
  }, [])

  useEffect(() => {
    if (!activeJobId) return

    pollingRef.current = setInterval(async () => {
      try {
        const job = await api.getBatchJobStatus(activeJobId)
        setJobProgress(job.progress_percentage)
        setCurrentReqId(job.current_req_id || null)
        setJobStatus(job.status)
        if (job.results && job.results.length > 0) {
          setResults(job.results)
        }

        if (job.status === 'completed' || job.status === 'failed') {
          if (pollingRef.current) clearInterval(pollingRef.current)
          if (job.error_message) setJobError(job.error_message)
          setActiveJobId(null)
        }
      } catch (err: any) {
        if (pollingRef.current) clearInterval(pollingRef.current)
        setJobError(err.message)
        setActiveJobId(null)
      }
    }, 1200)

    return () => {
      if (pollingRef.current) clearInterval(pollingRef.current)
    }
  }, [activeJobId])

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
      setJobError(err.message || 'Could not start batch analysis.')
      setJobStatus(null)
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

        {/* Export Buttons */}
        {results.length > 0 && (
          <div className="flex items-center gap-2">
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
          </div>
        )}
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
              <button
                type="button"
                disabled={!!activeJobId}
                onClick={startBatch}
                className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-gradient-to-r from-teal-600 to-cyan-600 hover:from-teal-500 hover:to-cyan-500 text-white font-semibold rounded-xl text-xs shadow-md shadow-teal-500/25 transition disabled:opacity-50"
              >
                <Play className="w-3.5 h-3.5 fill-white" />
                {activeJobId ? 'Processing Batch...' : 'Start Batch Analysis'}
              </button>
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
          <div className="flex items-center justify-between text-xs font-semibold">
            <span className="flex items-center gap-2 text-teal-800 dark:text-teal-300">
              <div className="w-3.5 h-3.5 border-2 border-teal-600 border-t-transparent rounded-full animate-spin" />
              Batch Pipeline Active: Analyzing {currentReqId || 'Requirements'}...
            </span>
            <span className="font-mono text-teal-700 dark:text-teal-400 font-bold">
              {jobProgress.toFixed(0)}% Complete
            </span>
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

        {/* Filters */}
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
                      <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400 whitespace-nowrap">
                        {req.req_id}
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
              <h2 className="text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
                <Layers className="w-5 h-5 text-teal-600 dark:text-teal-400" />
                Requirement Detail Dossier: {selectedResult.requirement.req_id}
              </h2>
              <button
                type="button"
                onClick={() => setSelectedResult(null)}
                className="p-2 rounded-xl text-slate-400 hover:text-slate-600 dark:hover:text-slate-200 hover:bg-slate-200/60 dark:hover:bg-slate-800 transition"
              >
                <X className="w-5 h-5" />
              </button>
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

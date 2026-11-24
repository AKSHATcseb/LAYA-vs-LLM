import React, { useState, useEffect } from 'react'
import {
  GitCompare,
  FolderGit2,
  Play,
  CheckCircle2,
  AlertTriangle,
  XCircle,
  Tag,
  ArrowRight,
  Info,
  Sparkles,
} from 'lucide-react'
import {
  EvolutionResponse,
  ProjectInfo,
  SettingsState,
} from '../types'
import { api } from '../api'

interface EvolutionScreenProps {
  settings: SettingsState | null
}

export const EvolutionScreen: React.FC<EvolutionScreenProps> = ({ settings }) => {
  const [projects, setProjects] = useState<ProjectInfo[]>([])
  const [selectedProject, setSelectedProject] = useState<string>('1_FROG')
  const [mode, setMode] = useState<'project' | 'custom'>('project')

  // Custom text mode
  const [vNText, setVNText] = useState(
    'REQ-01: The vehicle shall quickly recalculate its trajectory if an obstacle is detected in its path.'
  )
  const [vN1Text, setVN1Text] = useState(
    'REQ-01: The vehicle shall recalculate its trajectory within 500 milliseconds if an obstacle is detected within 10 meters of its path.'
  )

  const [isLoading, setIsLoading] = useState(false)
  const [error, setError] = useState<string | null>(null)
  const [evolutionData, setEvolutionData] = useState<EvolutionResponse | null>(null)

  // Filter aligned items
  const [filterRating, setFilterRating] = useState<'all' | 'MATCHED' | 'PARTIALLY_MATCHED' | 'NOT_MATCHED'>('all')

  useEffect(() => {
    api.getAvailableProjects().then((projs) => {
      setProjects(projs)
      if (projs.length > 0) setSelectedProject(projs[0].project_id)
    }).catch(() => {})
  }, [])

  const handleCompare = async () => {
    setIsLoading(true)
    setError(null)

    try {
      const res = await api.compareEvolution({
        project_name: mode === 'project' ? selectedProject : undefined,
        v_n_text: mode === 'custom' ? vNText : undefined,
        v_n1_text: mode === 'custom' ? vN1Text : undefined,
        options: {
          provider: settings?.provider || 'mock',
          model: settings?.model,
          temperature: settings?.temperature ?? 0.0,
        },
      })
      setEvolutionData(res)
    } catch (err: any) {
      setError(err.message || 'Evolution comparison failed.')
    } finally {
      setIsLoading(false)
    }
  }

  // Filtered benchmark items
  const filteredResults = (evolutionData?.benchmark_results || []).filter((b) => {
    if (filterRating === 'all') return true
    return b.correspondence_rating === filterRating
  })

  const summary = evolutionData?.summary_report

  return (
    <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2">
            <GitCompare className="w-6 h-6 text-teal-600 dark:text-teal-400" />
            SRS Historical Evolution & Semantic Correspondence
          </h1>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-1">
            Align Version N (Draft) against Version N+1 (Final Release) and benchmark pipeline proposals against real-world human engineering revisions.
          </p>
        </div>

        {/* Mode Toggle */}
        <div className="inline-flex rounded-xl bg-slate-100 dark:bg-slate-800 p-0.5 border border-slate-200/80 dark:border-slate-700/80 text-xs shadow-2xs">
          <button
            type="button"
            onClick={() => setMode('project')}
            className={`px-3 py-1.5 font-semibold rounded-lg transition-all ${
              mode === 'project'
                ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            15 SRS Benchmark Projects
          </button>
          <button
            type="button"
            onClick={() => setMode('custom')}
            className={`px-3 py-1.5 font-semibold rounded-lg transition-all ${
              mode === 'custom'
                ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                : 'text-slate-500 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            Custom Text Comparison
          </button>
        </div>
      </div>

      {/* Control Card */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-4">
        {mode === 'project' ? (
          <div className="grid grid-cols-1 md:grid-cols-3 gap-4 items-end">
            <div className="md:col-span-2 space-y-1.5">
              <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
                Choose SRS Benchmark Project:
              </label>
              <select
                value={selectedProject}
                onChange={(e) => setSelectedProject(e.target.value)}
                className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-800/50 text-xs text-slate-900 dark:text-slate-100 font-medium shadow-2xs focus:ring-2 focus:ring-teal-500/40"
              >
                {projects.map((p) => (
                  <option key={p.project_id} value={p.project_id}>
                    {p.name} ({p.files.join(' vs ')})
                  </option>
                ))}
              </select>
            </div>

            <button
              type="button"
              disabled={isLoading}
              onClick={handleCompare}
              className="w-full inline-flex items-center justify-center gap-2 py-2.5 px-4 bg-gradient-to-r from-teal-600 to-cyan-600 hover:from-teal-500 hover:to-cyan-500 text-white font-semibold rounded-xl text-xs shadow-md shadow-teal-500/25 transition disabled:opacity-50"
            >
              {isLoading ? (
                <>
                  <div className="w-4 h-4 border-2 border-white border-t-transparent rounded-full animate-spin" />
                  Aligning Versions...
                </>
              ) : (
                <>
                  <Play className="w-4 h-4 fill-white" />
                  Compare & Benchmark Versions
                </>
              )}
            </button>
          </div>
        ) : (
          <div className="space-y-4">
            <div className="grid grid-cols-1 md:grid-cols-2 gap-4">
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                  Version N (Working Draft / Initial Release):
                </label>
                <textarea
                  value={vNText}
                  onChange={(e) => setVNText(e.target.value)}
                  rows={4}
                  className="w-full p-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-950/50 font-mono text-xs shadow-2xs focus:ring-2 focus:ring-teal-500/40"
                />
              </div>
              <div>
                <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300 mb-1.5">
                  Version N+1 (Final Release / Real Historical Revision):
                </label>
                <textarea
                  value={vN1Text}
                  onChange={(e) => setVN1Text(e.target.value)}
                  rows={4}
                  className="w-full p-3.5 rounded-xl border border-slate-200 dark:border-slate-700 bg-slate-50/50 dark:bg-slate-950/50 font-mono text-xs shadow-2xs focus:ring-2 focus:ring-teal-500/40"
                />
              </div>
            </div>

            <div className="flex justify-end">
              <button
                type="button"
                disabled={isLoading}
                onClick={handleCompare}
                className="inline-flex items-center gap-2 py-2.5 px-6 bg-gradient-to-r from-teal-600 to-cyan-600 hover:from-teal-500 hover:to-cyan-500 text-white font-semibold rounded-xl text-xs shadow-md shadow-teal-500/25 transition disabled:opacity-50"
              >
                {isLoading ? 'Aligning...' : 'Run Alignment & Classification'}
              </button>
            </div>
          </div>
        )}
      </div>

      {error && (
        <div className="p-4 bg-rose-50 text-rose-800 rounded-2xl border border-rose-200 text-xs">
          {error}
        </div>
      )}

      {/* Summary Metrics Report */}
      {summary && (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3.5">
          <div className="p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 shadow-sm space-y-1">
            <span className="text-[10px] uppercase font-bold text-slate-400 block">
              Aligned Pairs
            </span>
            <span className="text-2xl font-mono font-bold text-slate-900 dark:text-white">
              {summary.total_aligned_pairs || evolutionData?.aligned_pairs.length}
            </span>
          </div>

          <div className="p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 shadow-sm space-y-1">
            <span className="text-[10px] uppercase font-bold text-emerald-600 dark:text-emerald-400 block">
              Matched
            </span>
            <span className="text-2xl font-mono font-bold text-emerald-600 dark:text-emerald-400">
              {summary.proposals_matched ?? 0}
            </span>
          </div>

          <div className="p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 shadow-sm space-y-1">
            <span className="text-[10px] uppercase font-bold text-amber-600 dark:text-amber-400 block">
              Partial Match
            </span>
            <span className="text-2xl font-mono font-bold text-amber-600 dark:text-amber-400">
              {summary.proposals_partial ?? 0}
            </span>
          </div>

          <div className="p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 shadow-sm space-y-1">
            <span className="text-[10px] uppercase font-bold text-rose-600 dark:text-rose-400 block">
              Not Matched
            </span>
            <span className="text-2xl font-mono font-bold text-rose-600 dark:text-rose-400">
              {summary.proposals_not_matched ?? 0}
            </span>
          </div>

          <div className="p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 shadow-sm space-y-1">
            <span className="text-[10px] uppercase font-bold text-teal-600 dark:text-teal-400 block">
              Strict Match Rate
            </span>
            <span className="text-2xl font-mono font-bold text-teal-600 dark:text-teal-400">
              {((summary.proposal_strict_match_rate ?? 0) * 100).toFixed(1)}%
            </span>
          </div>

          <div className="p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 shadow-sm space-y-1">
            <span className="text-[10px] uppercase font-bold text-sky-600 dark:text-sky-400 block">
              Combined Match
            </span>
            <span className="text-2xl font-mono font-bold text-sky-600 dark:text-sky-400">
              {((summary.proposal_combined_match_rate ?? 0) * 100).toFixed(1)}%
            </span>
          </div>
        </div>
      )}

      {/* Aligned Cards List */}
      {evolutionData && (
        <div className="space-y-4">
          <div className="flex items-center justify-between">
            <h2 className="text-xs font-bold uppercase tracking-wider text-slate-400">
              Aligned Evolution Cases ({filteredResults.length})
            </h2>

            {/* Filter buttons */}
            <div className="flex items-center gap-1.5 text-xs">
              <button
                type="button"
                onClick={() => setFilterRating('all')}
                className={`px-3 py-1 rounded-xl font-medium transition ${
                  filterRating === 'all'
                    ? 'bg-slate-800 text-white dark:bg-slate-200 dark:text-slate-900 shadow-2xs'
                    : 'bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400'
                }`}
              >
                All
              </button>
              <button
                type="button"
                onClick={() => setFilterRating('MATCHED')}
                className={`px-3 py-1 rounded-xl font-medium transition ${
                  filterRating === 'MATCHED'
                    ? 'bg-emerald-600 text-white shadow-2xs'
                    : 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                }`}
              >
                Matched
              </button>
              <button
                type="button"
                onClick={() => setFilterRating('PARTIALLY_MATCHED')}
                className={`px-3 py-1 rounded-xl font-medium transition ${
                  filterRating === 'PARTIALLY_MATCHED'
                    ? 'bg-amber-600 text-white shadow-2xs'
                    : 'bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300'
                }`}
              >
                Partially Matched
              </button>
              <button
                type="button"
                onClick={() => setFilterRating('NOT_MATCHED')}
                className={`px-3 py-1 rounded-xl font-medium transition ${
                  filterRating === 'NOT_MATCHED'
                    ? 'bg-rose-600 text-white shadow-2xs'
                    : 'bg-rose-50 text-rose-700 dark:bg-rose-950/60 dark:text-rose-300'
                }`}
              >
                Not Matched
              </button>
            </div>
          </div>

          <div className="space-y-4">
            {filteredResults.map((item, idx) => {
              const isMatched = item.correspondence_rating === 'MATCHED'
              const isPartial = item.correspondence_rating === 'PARTIALLY_MATCHED'

              return (
                <div
                  key={idx}
                  className="rounded-2xl border border-slate-200/80 bg-white p-5 sm:p-6 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-4"
                >
                  {/* Header: ID, Taxonomy Category, Correspondence Rating */}
                  <div className="flex flex-wrap items-center justify-between gap-3 border-b border-slate-100 dark:border-slate-800 pb-3">
                    <div className="flex items-center gap-2.5">
                      <span className="font-mono font-bold text-xs px-2.5 py-1 rounded-lg bg-slate-100 text-slate-800 dark:bg-slate-800 dark:text-slate-200">
                        {item.req_id}
                      </span>
                      <span className="text-[11px] font-semibold text-slate-500 uppercase flex items-center gap-1.5">
                        <Tag className="w-3.5 h-3.5 text-slate-400" />
                        {item.historical_change_category.replace(/_/g, ' ')}
                      </span>
                    </div>

                    <div className="flex items-center gap-2">
                      <span
                        className={`inline-flex items-center gap-1.5 text-xs font-bold px-3 py-1 rounded-full uppercase ${
                          isMatched
                            ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-300/60'
                            : isPartial
                            ? 'bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300 border border-amber-300/60'
                            : 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300 border border-rose-300/60'
                        }`}
                      >
                        {isMatched ? (
                          <CheckCircle2 className="w-3.5 h-3.5" />
                        ) : isPartial ? (
                          <AlertTriangle className="w-3.5 h-3.5" />
                        ) : (
                          <XCircle className="w-3.5 h-3.5" />
                        )}
                        {item.correspondence_rating.replace(/_/g, ' ')}
                      </span>
                    </div>
                  </div>

                  {/* Side-by-Side Comparison */}
                  <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs font-mono">
                    {/* Left: Version N + Proposed */}
                    <div className="p-4 bg-slate-50/80 dark:bg-slate-950/60 rounded-xl border border-slate-200/80 dark:border-slate-800/80 space-y-2.5">
                      <span className="font-sans font-semibold text-[10px] uppercase tracking-wider text-slate-400 block">
                        Version N (Draft Statement)
                      </span>
                      <p className="text-slate-800 dark:text-slate-200 leading-relaxed text-[13px]">
                        {item.original_v_n_text}
                      </p>

                      {item.layer3_refinement_text && (
                        <div className="mt-3 pt-2.5 border-t border-slate-200/60 dark:border-slate-800 text-teal-700 dark:text-teal-300">
                          <span className="font-sans font-semibold text-[10px] uppercase tracking-wider block text-teal-600 dark:text-teal-400 mb-1">
                            Pipeline L3 Proposal:
                          </span>
                          <p className="text-[13px]">{item.layer3_refinement_text}</p>
                        </div>
                      )}
                    </div>

                    {/* Right: Version N+1 Actual */}
                    <div className="p-4 bg-emerald-50/40 dark:bg-emerald-950/20 rounded-xl border border-emerald-200/60 dark:border-emerald-900/40 space-y-2.5">
                      <span className="font-sans font-semibold text-[10px] uppercase tracking-wider text-emerald-700 dark:text-emerald-400 block">
                        Version N+1 (Final Release Ground Truth)
                      </span>
                      <p className="text-slate-900 dark:text-slate-100 leading-relaxed font-medium text-[13px]">
                        {item.v_next_actual_text || item.original_v_n_text}
                      </p>
                    </div>
                  </div>

                  {/* Rationale explanation */}
                  {item.explanation && (
                    <div className="text-xs text-slate-600 dark:text-slate-400 bg-slate-50/60 dark:bg-slate-800/30 p-3 rounded-xl border border-slate-100 dark:border-slate-800/60 flex items-start gap-2.5">
                      <Info className="w-4 h-4 text-teal-600 dark:text-teal-400 shrink-0 mt-0.5" />
                      <span>{item.explanation}</span>
                    </div>
                  )}
                </div>
              )
            })}
          </div>
        </div>
      )}
    </div>
  )
}

import React, { useState } from 'react'
import {
  CheckCircle2,
  XCircle,
  FileCheck,
  Filter,
  Sparkles,
  ShieldCheck,
  UserCheck,
  ChevronDown,
  ChevronUp,
  Download,
  Edit3,
  ThumbsUp,
  ThumbsDown,
  Check,
  Clock,
  ExternalLink,
} from 'lucide-react'
import {
  HumanDecisionStatus,
  PipelineExecutionResult,
} from '../types'
import { RadarChart } from './RadarChart'
import { DiffView } from './DiffView'
import { api } from '../api'

interface LayerStepperProps {
  result: PipelineExecutionResult
  onDecisionUpdated?: (updated: PipelineExecutionResult) => void
  onExportJson?: () => void
  onExportCsv?: () => void
}

export const LayerStepper: React.FC<LayerStepperProps> = ({
  result,
  onDecisionUpdated,
}) => {
  const [expandedLayers, setExpandedLayers] = useState<Record<number, boolean>>({
    1: true,
    2: true,
    3: true,
    4: true,
    5: true,
  })

  // Layer 5 Human Edit state
  const [isEditing, setIsEditing] = useState(false)
  const [customText, setCustomText] = useState(
    result.layer5_result?.human_decision.final_text ||
      result.layer3_result?.refined_text ||
      result.requirement.text
  )
  const [reviewerComments, setReviewerComments] = useState(
    result.layer5_result?.human_decision.reviewer_comments || ''
  )
  const [isSubmitting, setIsSubmitting] = useState(false)

  const toggleLayer = (layerNum: number) => {
    setExpandedLayers((prev) => ({ ...prev, [layerNum]: !prev[layerNum] }))
  }

  const handleDecision = async (status: HumanDecisionStatus) => {
    try {
      setIsSubmitting(true)
      const textToSave = status === 'edited_by_human' ? customText : undefined
      const updated = await api.submitDecision(
        result.requirement.req_id,
        status,
        textToSave,
        reviewerComments
      )
      if (onDecisionUpdated) {
        onDecisionUpdated(updated)
      }
      setIsEditing(false)
    } catch (err: any) {
      alert(`Failed to save decision: ${err.message}`)
    } finally {
      setIsSubmitting(false)
    }
  }

  const l1 = result.layer1_result
  const l2 = result.layer2_result
  const l3 = result.layer3_result
  const l4 = result.layer4_result
  const l5 = result.layer5_result

  const decisionStatus = l5?.human_decision.status || 'pending_review'

  return (
    <div className="space-y-6">
      {/* Top Meta Bar */}
      <div className="flex flex-wrap items-center justify-between gap-3 p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 shadow-sm">
        <div className="flex flex-wrap items-center gap-2.5">
          <span className="px-3 py-1 text-xs font-mono font-bold bg-teal-50 dark:bg-teal-950/70 text-teal-600 dark:text-teal-400 rounded-lg border border-teal-200/60 dark:border-teal-800/60">
            {result.requirement.req_id}
          </span>
          <span className="text-xs font-medium px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
            Type: {result.requirement.req_type || 'Functional'}
          </span>
          {result.requirement.section && (
            <span className="text-xs px-2.5 py-1 rounded-lg bg-slate-100/70 text-slate-500 dark:bg-slate-800/70 dark:text-slate-500 dark:text-slate-400">
              {result.requirement.section}
            </span>
          )}
        </div>

        <div className="flex items-center gap-2">
          <span className="inline-flex items-center gap-1 text-xs text-slate-500 dark:text-slate-400 font-mono px-2 py-1">
            <Clock className="w-3 h-3" />
            {result.execution_time_seconds.toFixed(3)}s
          </span>
          <button
            type="button"
            onClick={() => api.exportJson([result])}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-900 dark:text-slate-100 bg-slate-100/80 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 rounded-xl transition"
          >
            <Download className="w-3.5 h-3.5" />
            JSON
          </button>
          <button
            type="button"
            onClick={() => api.exportCsv([result])}
            className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-900 dark:text-slate-100 bg-slate-100/80 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 rounded-xl transition"
          >
            <Download className="w-3.5 h-3.5" />
            CSV
          </button>
        </div>
      </div>

      {/* Stepper Timeline */}
      <div className="relative border-l-2 border-slate-200 dark:border-slate-800 ml-4 sm:ml-5 pl-5 sm:pl-7 space-y-6">
        {/* =================================================================== */}
        {/* LAYER 1: Document Understanding, Scoring & Candidate Shortcomings   */}
        {/* =================================================================== */}
        <div className="relative group">
          <div className="absolute -left-[31px] sm:-left-[39px] top-2 flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-teal-700 text-white shadow-md shadow-teal-500/20 ring-4 ring-white dark:ring-slate-900">
            <FileCheck className="h-4 w-4" />
          </div>

          <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800/80 bg-white p-5 sm:p-6 border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm transition-all hover:shadow-md">
            <div
              className="flex items-center justify-between cursor-pointer select-none"
              onClick={() => toggleLayer(1)}
            >
              <div className="flex items-center gap-3">
                <span className="text-[11px] font-bold uppercase tracking-wider text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-slate-200/80 dark:border-slate-800/80">
                  Layer 1
                </span>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Document Understanding & ISO 29148 Quality Scoring
                </h3>
              </div>
              <div className="flex items-center gap-3">
                {l1 && (
                  <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-lg bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:bg-teal-950/70 dark:text-teal-300 border border-slate-200/80 dark:border-slate-800/80">
                    Quality: {l1.overall_quality_score.toFixed(1)} / 10
                  </span>
                )}
                {expandedLayers[1] ? <ChevronUp className="w-4 h-4 text-slate-500 dark:text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-500 dark:text-slate-400" />}
              </div>
            </div>

            {expandedLayers[1] && l1 && (
              <div className="mt-5 pt-5 border-t border-slate-100 dark:border-slate-800 space-y-5 animate-fade-in">
                <div className="text-xs text-slate-500 dark:text-slate-400 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/80 dark:border-slate-800/80 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">Context Summary: </span>
                  {l1.document_understanding_summary}
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-2 gap-6 items-center">
                  <div className="flex justify-center bg-slate-50/40 dark:bg-slate-950/30 p-4 rounded-2xl border border-slate-200/80 dark:border-slate-800/80">
                    <RadarChart scores={l1.attribute_scores} size={280} />
                  </div>

                  {/* Attribute Breakdown table */}
                  <div className="space-y-2">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Attribute Breakdown
                    </span>
                    <div className="space-y-1.5 max-h-64 overflow-y-auto pr-1">
                      {l1.attribute_scores.map((item) => (
                        <div
                          key={item.attribute}
                          className="flex items-center justify-between text-xs p-2.5 rounded-xl bg-slate-50 dark:bg-slate-800/40 border border-slate-200/80 dark:border-slate-800/80 transition hover:border-slate-200 dark:border-slate-800 dark:hover:border-slate-700"
                        >
                          <span className="font-medium text-slate-900 dark:text-slate-100">
                            {item.attribute}
                          </span>
                          <div className="flex items-center gap-2">
                            <span className="text-[11px] text-slate-500 dark:text-slate-400 truncate max-w-[170px]" title={item.rationale}>
                              {item.rationale}
                            </span>
                            <span
                              className={`font-mono font-bold px-2 py-0.5 rounded-md text-[11px] ${
                                item.score >= 8
                                  ? 'bg-emerald-100/80 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300'
                                  : item.score >= 5
                                  ? 'bg-amber-100/80 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300'
                                  : 'bg-rose-100/80 text-rose-800 dark:bg-rose-950/60 dark:text-rose-300'
                              }`}
                            >
                              {item.score.toFixed(1)}
                            </span>
                          </div>
                        </div>
                      ))}
                    </div>
                  </div>
                </div>

                {/* Candidate Shortcomings */}
                <div>
                  <div className="flex items-center justify-between mb-3">
                    <span className="text-xs font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Candidate Shortcomings ({l1.shortcomings.length})
                    </span>
                  </div>
                  {l1.shortcomings.length === 0 ? (
                    <div className="text-xs text-emerald-600 dark:text-emerald-400 p-3.5 bg-emerald-50/60 dark:bg-emerald-950/30 rounded-xl border border-emerald-200/60 dark:border-emerald-900/40 flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      No candidate shortcomings detected in initial scan. Requirement conforms cleanly to ISO 29148.
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {l1.shortcomings.map((def) => (
                        <div
                          key={def.defect_id}
                          className="p-4 bg-slate-50/80 dark:bg-slate-950/70 rounded-xl border border-slate-200/80 dark:border-slate-800/80 text-xs space-y-2 shadow-2xs"
                        >
                          <div className="flex items-center justify-between">
                            <span className="font-mono font-bold text-teal-700 dark:text-teal-400">
                              {def.defect_id}
                            </span>
                            <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                              {def.severity}
                            </span>
                          </div>
                          <div>
                            <span className="text-slate-500 dark:text-slate-400">Attribute: </span>
                            <span className="font-semibold text-slate-900 dark:text-slate-100">{def.attribute}</span>
                          </div>
                          <div className="bg-rose-50/80 dark:bg-rose-950/40 p-2 rounded-lg border border-rose-200/60 dark:border-rose-900/40 text-rose-800 dark:text-rose-300 font-mono text-[11px]">
                            "{def.problematic_excerpt}"
                          </div>
                          <p className="text-slate-500 dark:text-slate-400 leading-normal">{def.explanation}</p>
                        </div>
                      ))}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* =================================================================== */}
        {/* LAYER 2: Contextual False-Positive Filter (Defect Reasoning)        */}
        {/* =================================================================== */}
        <div className="relative group">
          <div className="absolute -left-[31px] sm:-left-[39px] top-2 flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-teal-700 text-white shadow-md shadow-teal-500/20 ring-4 ring-white dark:ring-slate-900">
            <Filter className="h-4 w-4" />
          </div>

          <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800/80 bg-white p-5 sm:p-6 border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm transition-all hover:shadow-md">
            <div
              className="flex items-center justify-between cursor-pointer select-none"
              onClick={() => toggleLayer(2)}
            >
              <div className="flex items-center gap-3">
                <span className="text-[11px] font-bold uppercase tracking-wider text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-slate-200/80 dark:border-slate-800/80">
                  Layer 2
                </span>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Contextual False-Positive Filter (Defect Reasoning)
                </h3>
              </div>
              <div className="flex items-center gap-3">
                {l2 && (
                  <div className="flex items-center gap-1.5 text-xs font-medium">
                    <span className="px-2.5 py-0.5 rounded-full bg-emerald-100/80 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 font-mono">
                      {l2.retained_defects.length} Justified
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-500 dark:text-slate-400 font-mono">
                      {l2.discarded_defects.length} Discarded
                    </span>
                  </div>
                )}
                {expandedLayers[2] ? <ChevronUp className="w-4 h-4 text-slate-500 dark:text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-500 dark:text-slate-400" />}
              </div>
            </div>

            {expandedLayers[2] && l2 && (
              <div className="mt-5 pt-5 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                <div className="text-xs text-slate-500 dark:text-slate-400 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/80 dark:border-slate-800/80 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">Filter Synthesis: </span>
                  {l2.reasoning_summary}
                </div>

                {l2.evaluations.length === 0 ? (
                  <div className="text-xs text-slate-500 dark:text-slate-400 p-4 bg-slate-50 dark:bg-slate-900/40 rounded-xl text-center">
                    No candidate defects required false-positive filtering.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {l2.evaluations.map((evalItem) => {
                      const isJustified = evalItem.status === 'justified'
                      return (
                        <div
                          key={evalItem.defect_id}
                          className={`p-4 rounded-xl border text-xs space-y-2.5 transition ${
                            isJustified
                              ? 'bg-amber-50/30 border-amber-200/80 dark:bg-amber-950/20 dark:border-amber-900/40'
                              : 'bg-slate-50 dark:bg-slate-800/60 border-slate-200 dark:border-slate-800 bg-slate-50/40 dark:bg-slate-950/40 border-slate-200 dark:border-slate-800'
                          }`}
                        >
                          <div className="flex items-center justify-between">
                            <div className="flex items-center gap-2">
                              <span className="font-mono font-bold text-slate-900 dark:text-slate-100">
                                {evalItem.defect_id}
                              </span>
                              <span className="text-slate-500 dark:text-slate-400 font-medium">({evalItem.attribute})</span>
                            </div>
                            <div className="flex items-center gap-2">
                              <span className="text-[10px] text-slate-500 dark:text-slate-400 font-mono">
                                Confidence: {(evalItem.confidence * 100).toFixed(0)}%
                              </span>
                              <span
                                className={`px-2.5 py-0.5 rounded-full font-bold uppercase text-[10px] ${
                                  isJustified
                                    ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-300/60 dark:border-emerald-800/60'
                                    : 'bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-500 dark:text-slate-400 border border-slate-300/60 border-slate-300/60 dark:border-slate-700/60'
                                }`}
                              >
                                {evalItem.status}
                              </span>
                            </div>
                          </div>

                          <div className="font-mono text-slate-900 dark:text-slate-100 bg-white/90 bg-slate-50 dark:bg-slate-950/90 p-2.5 rounded-lg border border-slate-200/80 dark:border-slate-800/80/50 border-slate-200 dark:border-slate-800 text-[11px]">
                            Flagged excerpt: "{evalItem.original_problematic_excerpt}"
                          </div>

                          <p className="text-slate-500 dark:text-slate-400 leading-relaxed">
                            <span className="font-semibold text-slate-900 dark:text-slate-100">Context Reasoning: </span>
                            {evalItem.context_reasoning}
                          </p>
                        </div>
                      )
                    })}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>

        {/* =================================================================== */}
        {/* LAYER 3: Solution Generation (Intent-Preserving Refinement)         */}
        {/* =================================================================== */}
        <div className="relative group">
          <div className="absolute -left-[31px] sm:-left-[39px] top-2 flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-teal-700 text-white shadow-md shadow-teal-500/20 ring-4 ring-white dark:ring-slate-900">
            <Sparkles className="h-4 w-4" />
          </div>

          <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800/80 bg-white p-5 sm:p-6 border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm transition-all hover:shadow-md">
            <div
              className="flex items-center justify-between cursor-pointer select-none"
              onClick={() => toggleLayer(3)}
            >
              <div className="flex items-center gap-3">
                <span className="text-[11px] font-bold uppercase tracking-wider text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-slate-200/80 dark:border-slate-800/80">
                  Layer 3
                </span>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Solution Generation (Intent-Preserving Refinement)
                </h3>
              </div>
              <div className="flex items-center gap-3">
                {expandedLayers[3] ? <ChevronUp className="w-4 h-4 text-slate-500 dark:text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-500 dark:text-slate-400" />}
              </div>
            </div>

            {expandedLayers[3] && l3 && (
              <div className="mt-5 pt-5 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-xs">
                  <div className="p-4 bg-slate-50/80 dark:bg-slate-950/60 rounded-xl border border-slate-200/80 dark:border-slate-800/80 space-y-2">
                    <span className="font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider text-[10px] block">
                      Original Statement
                    </span>
                    <p className="font-mono text-slate-900 dark:text-slate-100 leading-relaxed text-[13px]">
                      {l3.original_text}
                    </p>
                  </div>
                  <div className="p-4 bg-teal-50/40 dark:bg-teal-950/20 rounded-xl border border-teal-200/60 dark:border-teal-900/40 space-y-2">
                    <span className="font-semibold text-teal-700 dark:text-teal-400 uppercase tracking-wider text-[10px] block">
                      Targeted Refinement
                    </span>
                    <p className="font-mono text-slate-900 dark:text-slate-100 font-medium leading-relaxed text-[13px]">
                      {l3.refined_text}
                    </p>
                  </div>
                </div>

                {l3.changes_made && l3.changes_made.length > 0 && (
                  <div>
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-2">
                      Surgical Changes Made
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {l3.changes_made.map((ch, idx) => (
                        <span
                          key={idx}
                          className="px-2.5 py-1 rounded-lg text-xs bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 font-medium"
                        >
                          • {ch}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div className="text-xs text-slate-500 dark:text-slate-400 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/80 dark:border-slate-800/80 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">Intent Preservation Rationale: </span>
                  {l3.functional_intent_preservation_rationale}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* =================================================================== */}
        {/* LAYER 4: Independent Solution Audit & Validation                    */}
        {/* =================================================================== */}
        <div className="relative group">
          <div className="absolute -left-[31px] sm:-left-[39px] top-2 flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-teal-700 text-white shadow-md shadow-teal-500/20 ring-4 ring-white dark:ring-slate-900">
            <ShieldCheck className="h-4 w-4" />
          </div>

          <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800/80 bg-white p-5 sm:p-6 border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm transition-all hover:shadow-md">
            <div
              className="flex items-center justify-between cursor-pointer select-none"
              onClick={() => toggleLayer(4)}
            >
              <div className="flex items-center gap-3">
                <span className="text-[11px] font-bold uppercase tracking-wider text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-slate-200/80 dark:border-slate-800/80">
                  Layer 4
                </span>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Independent Solution Audit & Validation
                </h3>
              </div>
              <div className="flex items-center gap-3">
                {l4 && (
                  <span
                    className={`px-3 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider ${
                      l4.verdict === 'validated'
                        ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-300/60'
                        : 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300 border border-rose-300/60'
                    }`}
                  >
                    {l4.verdict}
                  </span>
                )}
                {expandedLayers[4] ? <ChevronUp className="w-4 h-4 text-slate-500 dark:text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-500 dark:text-slate-400" />}
              </div>
            </div>

            {expandedLayers[4] && l4 && (
              <div className="mt-5 pt-5 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                <div className="overflow-hidden rounded-xl border border-slate-200/80 dark:border-slate-800/80">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-600 dark:text-slate-300 font-semibold border-b border-slate-100 dark:border-slate-800 border-slate-200 dark:border-slate-800">
                      <tr>
                        <th className="p-3">Audit Criterion</th>
                        <th className="p-3 w-28">Status</th>
                        <th className="p-3">Auditor Observations</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800 font-mono">
                      {l4.checks.map((chk, idx) => (
                        <tr key={idx} className="hover:hover:bg-slate-50 dark:hover:bg-slate-800/30 transition">
                          <td className="p-3 font-sans font-medium text-slate-900 dark:text-slate-100">
                            {chk.criterion}
                          </td>
                          <td className="p-3">
                            {chk.passed ? (
                              <span className="inline-flex items-center gap-1 font-bold text-emerald-600 dark:text-emerald-400">
                                <CheckCircle2 className="w-3.5 h-3.5" />
                                PASS
                              </span>
                            ) : (
                              <span className="inline-flex items-center gap-1 font-bold text-rose-600 dark:text-rose-400">
                                <XCircle className="w-3.5 h-3.5" />
                                FAIL
                              </span>
                            )}
                          </td>
                          <td className="p-3 font-sans text-slate-500 dark:text-slate-400">
                            {chk.observations}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {l4.unwarranted_assumptions_detected.length > 0 && (
                  <div className="p-3 bg-amber-50/70 dark:bg-amber-950/30 rounded-xl border border-amber-200/70 text-xs text-amber-800 dark:text-amber-300">
                    <span className="font-bold">Unwarranted Assumptions: </span>
                    {l4.unwarranted_assumptions_detected.join('; ')}
                  </div>
                )}

                {l4.new_ambiguities_detected.length > 0 && (
                  <div className="p-3 bg-amber-50/70 dark:bg-amber-950/30 rounded-xl border border-amber-200/70 text-xs text-amber-800 dark:text-amber-300">
                    <span className="font-bold">New Ambiguities: </span>
                    {l4.new_ambiguities_detected.join('; ')}
                  </div>
                )}

                <div className="text-xs text-slate-500 dark:text-slate-400 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/80 dark:border-slate-800/80 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-slate-100">Auditor Critique: </span>
                  {l4.critique_and_feedback}
                </div>
              </div>
            )}
          </div>
        </div>

        {/* =================================================================== */}
        {/* LAYER 5: Comparison & Human-in-the-Loop Sign-Off                   */}
        {/* =================================================================== */}
        <div className="relative group">
          <div className="absolute -left-[31px] sm:-left-[39px] top-2 flex h-8 w-8 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-teal-700 text-white shadow-md shadow-teal-500/20 ring-4 ring-white dark:ring-slate-900">
            <UserCheck className="h-4 w-4" />
          </div>

          <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800/80 bg-white p-5 sm:p-6 border-slate-200 dark:border-slate-800 bg-white dark:bg-slate-900 shadow-sm transition-all hover:shadow-md">
            <div
              className="flex items-center justify-between cursor-pointer select-none"
              onClick={() => toggleLayer(5)}
            >
              <div className="flex items-center gap-3">
                <span className="text-[11px] font-bold uppercase tracking-wider text-teal-600 dark:text-teal-400 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-slate-200/80 dark:border-slate-800/80">
                  Layer 5
                </span>
                <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                  Word Diff & Human Decision Dossier
                </h3>
              </div>
              <div className="flex items-center gap-3">
                <span
                  className={`px-3 py-0.5 rounded-full text-xs font-bold uppercase tracking-wider ${
                    decisionStatus === 'accepted'
                      ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-300/60'
                      : decisionStatus === 'rejected'
                      ? 'bg-rose-100 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300 border border-rose-300/60'
                      : decisionStatus === 'edited_by_human'
                      ? 'bg-sky-100 text-sky-800 dark:bg-sky-950/70 dark:text-sky-300 border border-sky-300/60'
                      : 'bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300 border border-amber-300/60'
                  }`}
                >
                  {decisionStatus.replace(/_/g, ' ')}
                </span>
                {expandedLayers[5] ? <ChevronUp className="w-4 h-4 text-slate-500 dark:text-slate-400" /> : <ChevronDown className="w-4 h-4 text-slate-500 dark:text-slate-400" />}
              </div>
            </div>

            {expandedLayers[5] && l5 && (
              <div className="mt-5 pt-5 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                {/* Word Diff */}
                <DiffView
                  original={l5.original_text}
                  refined={l5.refined_text || l5.original_text}
                  diffMarkup={l5.diff?.diff_markup}
                />

                {/* Inline Editing Mode or Action Buttons */}
                {isEditing ? (
                  <div className="p-5 bg-sky-50/40 dark:bg-sky-950/20 rounded-2xl border border-sky-200/80 dark:border-sky-900/50 space-y-4 animate-fade-in">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-sky-800 dark:text-sky-300 uppercase tracking-wider">
                        Human-in-the-Loop Manual Specification Editor
                      </span>
                      <button
                        type="button"
                        onClick={() => setIsEditing(false)}
                        className="text-xs text-slate-500 dark:text-slate-400 hover:text-slate-600 dark:hover:text-slate-300 transition"
                      >
                        Cancel
                      </button>
                    </div>
                    <textarea
                      value={customText}
                      onChange={(e) => setCustomText(e.target.value)}
                      rows={3}
                      className="w-full p-3.5 rounded-xl border border-sky-300 dark:border-sky-800 bg-white dark:bg-slate-900 text-sm font-mono text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-500 shadow-sm"
                      placeholder="Modify the specification statement..."
                    />
                    <div>
                      <input
                        type="text"
                        value={reviewerComments}
                        onChange={(e) => setReviewerComments(e.target.value)}
                        placeholder="Reviewer rationale / audit notes (optional)..."
                        className="w-full px-3.5 py-2 rounded-xl border border-slate-200/80 dark:border-slate-800/80 text-xs bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-sm"
                      />
                    </div>
                    <div className="flex justify-end gap-2.5">
                      <button
                        type="button"
                        onClick={() => setIsEditing(false)}
                        className="px-4 py-2 text-xs font-medium text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800 rounded-xl transition"
                      >
                        Cancel
                      </button>
                      <button
                        type="button"
                        disabled={isSubmitting || !customText.trim()}
                        onClick={() => handleDecision('edited_by_human')}
                        className="px-5 py-2 text-xs font-semibold bg-sky-600 hover:bg-sky-700 text-white rounded-xl shadow-md shadow-sky-600/20 transition disabled:opacity-50"
                      >
                        {isSubmitting ? 'Saving...' : 'Apply & Save Edited Specification'}
                      </button>
                    </div>
                  </div>
                ) : (
                  <div className="p-5 bg-slate-50 dark:bg-slate-800/50 rounded-2xl border border-slate-200/80 dark:border-slate-800/80 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                      <div>
                        <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 block">
                          Reviewer Decision Actions
                        </span>
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">
                          Sign off on the validated refinement, revert to the original, or edit manually.
                        </span>
                      </div>

                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          disabled={isSubmitting}
                          onClick={() => handleDecision('accepted')}
                          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-emerald-600 hover:bg-emerald-700 rounded-xl shadow-sm shadow-emerald-600/20 transition active:scale-95 disabled:opacity-50"
                        >
                          <ThumbsUp className="w-3.5 h-3.5" />
                          Accept Refinement
                        </button>
                        <button
                          type="button"
                          disabled={isSubmitting}
                          onClick={() => handleDecision('rejected')}
                          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-white bg-rose-600 hover:bg-rose-700 rounded-xl shadow-sm shadow-rose-600/20 transition active:scale-95 disabled:opacity-50"
                        >
                          <ThumbsDown className="w-3.5 h-3.5" />
                          Reject (Retain Original)
                        </button>
                        <button
                          type="button"
                          disabled={isSubmitting}
                          onClick={() => setIsEditing(true)}
                          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-slate-900 dark:text-slate-100 bg-white dark:bg-slate-800 border border-slate-200/80 dark:border-slate-800/80 hover:bg-white dark:bg-slate-900 dark:hover:bg-slate-700/80 rounded-xl shadow-sm transition active:scale-95"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          Edit Manually
                        </button>
                      </div>
                    </div>

                    {l5.human_decision.reviewer_comments && (
                      <div className="pt-3 text-xs text-slate-500 dark:text-slate-400 border-t border-slate-100 dark:border-slate-800">
                        <span className="font-semibold text-slate-900 dark:text-slate-100">Reviewer Notes: </span>
                        {l5.human_decision.reviewer_comments}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
      </div>
    </div>
  )
}

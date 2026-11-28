import React, { useState, useEffect } from 'react'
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
  Clock,
  ArrowRight,
} from 'lucide-react'
import {
  HumanDecisionStatus,
  PipelineExecutionResult,
} from '../types'
import { RadarChart } from './RadarChart'
import { DiffView } from './DiffView'
import { getAttributeInfo } from '../utils/qualityLabels'
import { api } from '../api'

interface LayerStepperProps {
  result: PipelineExecutionResult
  onDecisionUpdated?: (updated: PipelineExecutionResult) => void
  onSubmitDecision?: (
    status: HumanDecisionStatus,
    customText?: string,
    reviewerComments?: string
  ) => Promise<PipelineExecutionResult>
  hideMetaBar?: boolean
  focusedLayer?: 'all' | 1 | 2 | 3 | 4 | 5
  onExportJson?: () => void
  onExportCsv?: () => void
}

export const LayerStepper: React.FC<LayerStepperProps> = ({
  result,
  onDecisionUpdated,
  onSubmitDecision,
  hideMetaBar = false,
  focusedLayer = 'all',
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

  useEffect(() => {
    setCustomText(
      result.layer5_result?.human_decision.final_text ||
        result.layer3_result?.refined_text ||
        result.requirement.text
    )
    setReviewerComments(result.layer5_result?.human_decision.reviewer_comments || '')
  }, [
    result.requirement.req_id,
    result.layer5_result?.human_decision.final_text,
    result.layer5_result?.human_decision.reviewer_comments,
    result.layer3_result?.refined_text,
    result.requirement.text,
  ])

  const toggleLayer = (layerNum: number) => {
    setExpandedLayers((prev) => ({ ...prev, [layerNum]: !prev[layerNum] }))
  }

  const showLayer = (layerNum: number) => focusedLayer === 'all' || focusedLayer === layerNum
  const isSingleFocus = focusedLayer !== 'all'

  const handleDecision = async (status: HumanDecisionStatus) => {
    try {
      setIsSubmitting(true)
      const textToSave = status === 'edited_by_human' ? customText : undefined
      let updated: PipelineExecutionResult
      if (onSubmitDecision) {
        updated = await onSubmitDecision(status, textToSave, reviewerComments)
      } else {
        try {
          updated = await api.submitDecision(
            result.requirement.req_id,
            status,
            textToSave,
            reviewerComments
          )
        } catch (apiErr: any) {
          // On stateless serverless instances, the result may not exist in another container's RAM.
          // Fall back to computing the Layer 5 decision update directly when layer5_result is present.
          if (!result.layer5_result) {
            throw apiErr
          }
          const finalText =
            status === 'edited_by_human' && textToSave !== undefined
              ? textToSave
              : status === 'accepted'
                ? result.layer5_result.refined_text || result.requirement.text
                : result.requirement.text
          updated = {
            ...result,
            layer5_result: {
              ...result.layer5_result,
              human_decision: {
                status,
                final_text: finalText,
                reviewer_comments: reviewerComments || null,
                decision_timestamp: new Date().toISOString(),
              },
            },
          }
        }
      }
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
    <div className="space-y-5">
      {/* Top Meta Bar (hidden when embedded in a slide-over drawer with its own sticky header) */}
      {!hideMetaBar && (
        <div className="flex flex-wrap items-center justify-between gap-3 p-4 bg-white dark:bg-slate-900 rounded-2xl border border-slate-200/80 dark:border-slate-800 shadow-2xs">
          <div className="flex flex-wrap items-center gap-2">
            <span className="px-3 py-1 text-xs font-mono font-bold bg-teal-50 dark:bg-teal-950/70 text-teal-700 dark:text-teal-300 rounded-lg border border-teal-200/70 dark:border-teal-800/60">
              {result.requirement.req_id}
            </span>
            <span className="text-xs font-medium px-2.5 py-1 rounded-lg bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-300">
              {result.requirement.req_type || 'Functional'}
            </span>
            {result.requirement.section && (
              <span className="text-xs px-2.5 py-1 rounded-lg bg-slate-100/70 text-slate-500 dark:bg-slate-800/70 dark:text-slate-400">
                {result.requirement.section}
              </span>
            )}
          </div>

          <div className="flex items-center gap-2">
            <span className="inline-flex items-center gap-1.5 text-xs text-slate-500 dark:text-slate-400 font-mono px-2.5 py-1 rounded-lg bg-slate-50 dark:bg-slate-800/60">
              <Clock className="w-3.5 h-3.5 text-teal-600 dark:text-teal-400" />
              {result.execution_time_seconds.toFixed(3)}s
            </span>
            <button
              type="button"
              onClick={() => api.exportJson([result])}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 rounded-xl transition"
            >
              <Download className="w-3.5 h-3.5" />
              JSON
            </button>
            <button
              type="button"
              onClick={() => api.exportCsv([result])}
              className="inline-flex items-center gap-1.5 px-3 py-1.5 text-xs font-medium text-slate-700 dark:text-slate-200 bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 rounded-xl transition"
            >
              <Download className="w-3.5 h-3.5" />
              CSV
            </button>
          </div>
        </div>
      )}

      {/* Stepper Timeline */}
      <div
        className={
          isSingleFocus
            ? 'space-y-4'
            : 'relative border-l-2 border-slate-200/80 dark:border-slate-800 ml-3 sm:ml-4 pl-5 sm:pl-6 space-y-4'
        }
      >
        {/* =================================================================== */}
        {/* LAYER 1: Document Understanding, Scoring & Candidate Shortcomings   */}
        {/* =================================================================== */}
        {showLayer(1) && (
        <div className="relative group">
          {!isSingleFocus && (
            <div className="absolute -left-[30px] sm:-left-[34px] top-4 flex h-7 w-7 items-center justify-center rounded-lg bg-teal-600 text-white shadow-sm ring-4 ring-slate-50 dark:ring-[#070b14]">
              <FileCheck className="h-3.5 w-3.5" />
            </div>
          )}

          <div className="rounded-2xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900/95 p-5 shadow-2xs transition hover:border-slate-300 dark:hover:border-slate-700">
            <div
              className="flex items-start sm:items-center justify-between gap-3 cursor-pointer select-none"
              onClick={() => toggleLayer(1)}
            >
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-teal-700 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-teal-200/70 dark:border-teal-800/60">
                    Layer 1
                  </span>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Document Understanding &amp; ISO 29148 Quality Scoring
                  </h3>
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Reads the project context, scores 7 quality rules out of 10, and flags potential wording problems.
                </p>
              </div>
              <div className="flex items-center gap-2.5 shrink-0">
                {l1 && (
                  <span className="text-xs font-mono font-bold px-2.5 py-1 rounded-lg bg-teal-50 dark:bg-teal-950/70 text-teal-700 dark:text-teal-300 border border-teal-200/70 dark:border-teal-800/60">
                    Quality: {l1.overall_quality_score.toFixed(1)} / 10
                  </span>
                )}
                {expandedLayers[1] ? (
                  <ChevronUp className="w-4 h-4 text-slate-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                )}
              </div>
            </div>

            {expandedLayers[1] && l1 && (
              <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 space-y-5 animate-fade-in">
                <div className="text-xs text-slate-600 dark:text-slate-300 bg-slate-50 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/70 dark:border-slate-800 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-white">Context Summary: </span>
                  {l1.document_understanding_summary}
                </div>

                <div className="grid grid-cols-1 lg:grid-cols-12 gap-5 items-center">
                  <div className="lg:col-span-5 flex justify-center bg-slate-50/70 dark:bg-slate-950/40 p-3 rounded-xl border border-slate-200/70 dark:border-slate-800">
                    <RadarChart scores={l1.attribute_scores} size={250} />
                  </div>

                  {/* 7-Rule Attribute Breakdown */}
                  <div className="lg:col-span-7 space-y-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 block">
                      7-Rule Quality Breakdown
                    </span>
                    <div className="space-y-2 max-h-72 overflow-y-auto pr-1">
                      {l1.attribute_scores.map((item) => {
                        const info = getAttributeInfo(item.attribute)
                        return (
                          <div
                            key={item.attribute}
                            className="p-2.5 rounded-xl bg-slate-50/80 dark:bg-slate-800/40 border border-slate-200/70 dark:border-slate-800 space-y-1"
                          >
                            <div className="flex items-center justify-between text-xs gap-2">
                              <div className="flex items-center gap-1.5">
                                <span className="font-semibold text-slate-900 dark:text-slate-100">
                                  {info.friendlyName}
                                </span>
                                <span className="text-[10px] text-slate-400">
                                  ({item.attribute})
                                </span>
                              </div>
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
                            <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-snug">
                              {item.rationale}
                            </p>
                          </div>
                        )
                      })}
                    </div>
                  </div>
                </div>

                {/* Candidate Shortcomings */}
                <div>
                  <div className="flex items-center justify-between mb-2">
                    <span className="text-[11px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400">
                      Potential Issues Spotted ({l1.shortcomings.length})
                    </span>
                  </div>
                  {l1.shortcomings.length === 0 ? (
                    <div className="text-xs text-emerald-700 dark:text-emerald-300 p-3.5 bg-emerald-50/60 dark:bg-emerald-950/30 rounded-xl border border-emerald-200/70 dark:border-emerald-900/40 flex items-center gap-2">
                      <CheckCircle2 className="w-4 h-4 shrink-0" />
                      No quality issues spotted in the initial scan.
                    </div>
                  ) : (
                    <div className="grid grid-cols-1 md:grid-cols-2 gap-3">
                      {l1.shortcomings.map((def) => {
                        const info = getAttributeInfo(def.attribute)
                        return (
                          <div
                            key={def.defect_id}
                            className="p-3.5 bg-slate-50/70 dark:bg-slate-950/60 rounded-xl border border-slate-200/80 dark:border-slate-800 border-l-4 border-l-amber-500 text-xs space-y-2"
                          >
                            <div className="flex items-center justify-between">
                              <span className="font-mono font-bold text-slate-800 dark:text-slate-200">
                                {def.defect_id} · {info.friendlyName}
                              </span>
                              <span className="px-2 py-0.5 rounded-full text-[10px] font-semibold uppercase bg-amber-100 text-amber-800 dark:bg-amber-950/60 dark:text-amber-300">
                                {def.severity}
                              </span>
                            </div>
                            <div className="bg-white dark:bg-slate-900 px-2.5 py-1.5 rounded-lg border border-slate-200/70 dark:border-slate-800 text-rose-700 dark:text-rose-300 font-mono text-[11px]">
                              &ldquo;{def.problematic_excerpt}&rdquo;
                            </div>
                            <p className="text-slate-600 dark:text-slate-400 leading-relaxed">
                              {def.explanation}
                            </p>
                          </div>
                        )
                      })}
                    </div>
                  )}
                </div>
              </div>
            )}
          </div>
        </div>
        )}

        {/* =================================================================== */}
        {/* LAYER 2: Contextual False-Positive Filter (Defect Reasoning)        */}
        {/* =================================================================== */}
        {showLayer(2) && (
        <div className="relative group">
          {!isSingleFocus && (
            <div className="absolute -left-[30px] sm:-left-[34px] top-4 flex h-7 w-7 items-center justify-center rounded-lg bg-indigo-600 text-white shadow-sm ring-4 ring-slate-50 dark:ring-[#070b14]">
              <Filter className="h-3.5 w-3.5" />
            </div>
          )}

          <div className="rounded-2xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900/95 p-5 shadow-2xs transition hover:border-slate-300 dark:hover:border-slate-700">
            <div
              className="flex items-start sm:items-center justify-between gap-3 cursor-pointer select-none"
              onClick={() => toggleLayer(2)}
            >
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-teal-700 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-teal-200/70 dark:border-teal-800/60">
                    Layer 2
                  </span>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Contextual False-Positive Filter (Defect Reasoning)
                  </h3>
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Checks each potential issue against your project glossary so real domain terms aren&apos;t flagged by mistake.
                </p>
              </div>
              <div className="flex items-center gap-2 shrink-0">
                {l2 && (
                  <div className="flex items-center gap-1.5 text-xs font-medium">
                    <span className="px-2.5 py-0.5 rounded-full bg-emerald-100/80 text-emerald-800 dark:bg-emerald-950/60 dark:text-emerald-300 font-mono">
                      {l2.retained_defects.length} Justified
                    </span>
                    <span className="px-2.5 py-0.5 rounded-full bg-slate-100 text-slate-600 dark:bg-slate-800 dark:text-slate-400 font-mono">
                      {l2.discarded_defects.length} Discarded
                    </span>
                  </div>
                )}
                {expandedLayers[2] ? (
                  <ChevronUp className="w-4 h-4 text-slate-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                )}
              </div>
            </div>

            {expandedLayers[2] && l2 && (
              <div className="mt-5 pt-5 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                <div className="text-xs text-slate-600 dark:text-slate-300 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/70 dark:border-slate-800 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-white">Filter Summary: </span>
                  {l2.reasoning_summary}
                </div>

                {l2.evaluations.length === 0 ? (
                  <div className="text-xs text-slate-500 dark:text-slate-400 p-4 bg-slate-50/70 dark:bg-slate-950/40 rounded-xl text-center">
                    No issues needed filtering.
                  </div>
                ) : (
                  <div className="space-y-3">
                    {l2.evaluations.map((evalItem) => {
                      const isJustified = evalItem.status === 'justified'
                      const confPct = Math.round(evalItem.confidence * 100)
                      return (
                        <div
                          key={evalItem.defect_id}
                          className={`p-4 rounded-xl border text-xs space-y-2.5 transition ${
                            isJustified
                              ? 'bg-amber-50/35 border-amber-200/80 dark:bg-amber-950/20 dark:border-amber-900/40'
                              : 'bg-slate-50/60 border-slate-200/80 dark:bg-slate-950/40 dark:border-slate-800'
                          }`}
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <div className="flex items-center gap-2">
                              <span className="font-mono font-bold text-slate-900 dark:text-slate-100">
                                {evalItem.defect_id}
                              </span>
                              <span className="text-slate-500 dark:text-slate-400 font-medium">
                                ({getAttributeInfo(evalItem.attribute).friendlyName})
                              </span>
                            </div>
                            <div className="flex items-center gap-2.5">
                              <div className="flex items-center gap-1.5 text-[11px] text-slate-500 dark:text-slate-400">
                                <span>Confidence: {confPct}%</span>
                                <div className="w-14 h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                                  <div
                                    className={`h-full rounded-full ${isJustified ? 'bg-emerald-500' : 'bg-slate-400'}`}
                                    style={{ width: `${confPct}%` }}
                                  />
                                </div>
                              </div>
                              <span
                                className={`px-2.5 py-0.5 rounded-full font-semibold uppercase text-[10px] ${
                                  isJustified
                                    ? 'bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 border border-emerald-300/60 dark:border-emerald-800/60'
                                    : 'bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-400 border border-slate-300/60 dark:border-slate-700/60'
                                }`}
                              >
                                {isJustified ? 'Real Issue' : 'False Alarm'} ({evalItem.status})
                              </span>
                            </div>
                          </div>

                          <div className="text-slate-800 dark:text-slate-200 bg-white/90 dark:bg-slate-900/90 p-2.5 rounded-lg border border-slate-200/70 dark:border-slate-800 text-xs">
                            <span className="text-slate-400 mr-1">Phrase checked:</span>
                            &ldquo;{evalItem.original_problematic_excerpt}&rdquo;
                          </div>

                          <p className="text-slate-600 dark:text-slate-300 leading-relaxed">
                            <span className="font-semibold text-slate-900 dark:text-white">Why: </span>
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
        )}

        {/* =================================================================== */}
        {/* LAYER 3: Solution Generation (Intent-Preserving Refinement)         */}
        {/* =================================================================== */}
        {showLayer(3) && (
        <div className="relative group">
          {!isSingleFocus && (
            <div className="absolute -left-[30px] sm:-left-[34px] top-4 flex h-7 w-7 items-center justify-center rounded-lg bg-cyan-600 text-white shadow-sm ring-4 ring-slate-50 dark:ring-[#070b14]">
              <Sparkles className="h-3.5 w-3.5" />
            </div>
          )}

          <div className="rounded-2xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900/95 p-5 shadow-2xs transition hover:border-slate-300 dark:hover:border-slate-700">
            <div
              className="flex items-start sm:items-center justify-between gap-3 cursor-pointer select-none"
              onClick={() => toggleLayer(3)}
            >
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-cyan-700 dark:text-cyan-300 bg-cyan-50 dark:bg-cyan-950/60 px-2 py-0.5 rounded-md border border-cyan-200/70 dark:border-cyan-800/60">
                    Layer 3
                  </span>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Solution Generation (Intent-Preserving Refinement)
                  </h3>
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Rewrites only the confirmed flaws so the requirement is testable without changing what the system does.
                </p>
              </div>
              <div className="flex items-center gap-3 shrink-0">
                {expandedLayers[3] ? (
                  <ChevronUp className="w-4 h-4 text-slate-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                )}
              </div>
            </div>

            {expandedLayers[3] && l3 && (
              <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
                  <div className="p-4 bg-slate-50/90 dark:bg-slate-950/60 rounded-xl border border-slate-200/80 dark:border-slate-800 border-l-4 border-l-slate-300 dark:border-l-slate-700 space-y-1.5">
                    <span className="font-semibold text-slate-500 dark:text-slate-400 uppercase tracking-wider text-[10px] block">
                      Original Statement
                    </span>
                    <p className="text-slate-700 dark:text-slate-200 leading-relaxed text-[13px]">
                      {l3.original_text}
                    </p>
                  </div>
                  <div className="p-4 bg-teal-50/40 dark:bg-teal-950/20 rounded-xl border border-teal-200/70 dark:border-teal-900/40 border-l-4 border-l-teal-500 space-y-1.5">
                    <span className="font-semibold text-teal-700 dark:text-teal-400 uppercase tracking-wider text-[10px] block">
                      Improved Statement
                    </span>
                    <p className="text-slate-900 dark:text-white font-medium leading-relaxed text-[13px]">
                      {l3.refined_text}
                    </p>
                  </div>
                </div>

                {l3.changes_made && l3.changes_made.length > 0 && (
                  <div>
                    <span className="text-[10px] font-semibold uppercase tracking-wider text-slate-500 dark:text-slate-400 block mb-2">
                      Specific Fixes Applied
                    </span>
                    <div className="flex flex-wrap gap-2">
                      {l3.changes_made.map((ch, idx) => (
                        <span
                          key={idx}
                          className="inline-flex items-center gap-1.5 px-2.5 py-1 rounded-lg text-xs bg-slate-100 text-slate-700 dark:bg-slate-800 dark:text-slate-300 font-medium border border-slate-200/60 dark:border-slate-700/60"
                        >
                          <ArrowRight className="w-3 h-3 text-teal-500 shrink-0" />
                          {ch}
                        </span>
                      ))}
                    </div>
                  </div>
                )}

                <div className="text-xs text-slate-600 dark:text-slate-300 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/70 dark:border-slate-800 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-white">How original meaning was kept: </span>
                  {l3.functional_intent_preservation_rationale}
                </div>
              </div>
            )}
          </div>
        </div>
        )}

        {/* =================================================================== */}
        {/* LAYER 4: Independent Solution Audit & Validation                    */}
        {/* =================================================================== */}
        {showLayer(4) && (
        <div className="relative group">
          {!isSingleFocus && (
            <div
              className={`absolute -left-[30px] sm:-left-[34px] top-4 flex h-7 w-7 items-center justify-center rounded-lg text-white shadow-sm ring-4 ring-slate-50 dark:ring-[#070b14] ${
                l4?.verdict === 'rejected' ? 'bg-rose-600' : 'bg-emerald-600'
              }`}
            >
              <ShieldCheck className="h-3.5 w-3.5" />
            </div>
          )}

          <div className="rounded-2xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900/95 p-5 shadow-2xs transition hover:border-slate-300 dark:hover:border-slate-700">
            <div
              className="flex items-start sm:items-center justify-between gap-3 cursor-pointer select-none"
              onClick={() => toggleLayer(4)}
            >
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-emerald-700 dark:text-emerald-300 bg-emerald-50 dark:bg-emerald-950/60 px-2 py-0.5 rounded-md border border-emerald-200/70 dark:border-emerald-800/60">
                    Layer 4
                  </span>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Independent Solution Audit &amp; Validation
                  </h3>
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  A separate safety check verifying the rewrite solved the problem without inventing new assumptions.
                </p>
              </div>
              <div className="flex items-center gap-2.5 shrink-0">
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
                {expandedLayers[4] ? (
                  <ChevronUp className="w-4 h-4 text-slate-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                )}
              </div>
            </div>

            {expandedLayers[4] && l4 && (
              <div className="mt-4 pt-4 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                <div className="overflow-hidden rounded-xl border border-slate-200/80 dark:border-slate-800">
                  <table className="w-full text-left text-xs">
                    <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-600 dark:text-slate-300 font-semibold border-b border-slate-200/80 dark:border-slate-800">
                      <tr>
                        <th className="p-3">Safety Check</th>
                        <th className="p-3 w-24">Result</th>
                        <th className="p-3">Explanation</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-slate-100 dark:divide-slate-800">
                      {l4.checks.map((chk, idx) => (
                        <tr key={idx} className="hover:bg-slate-50/70 dark:hover:bg-slate-800/30 transition">
                          <td className="p-3 font-medium text-slate-900 dark:text-slate-100">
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
                          <td className="p-3 text-slate-600 dark:text-slate-400">
                            {chk.observations}
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>

                {l4.unwarranted_assumptions_detected.length > 0 && (
                  <div className="p-3.5 bg-amber-50/70 dark:bg-amber-950/30 rounded-xl border border-amber-200/70 dark:border-amber-900/50 text-xs text-amber-800 dark:text-amber-300">
                    <span className="font-bold">Extra Assumptions Flagged: </span>
                    {l4.unwarranted_assumptions_detected.join('; ')}
                  </div>
                )}

                {l4.new_ambiguities_detected.length > 0 && (
                  <div className="p-3.5 bg-amber-50/70 dark:bg-amber-950/30 rounded-xl border border-amber-200/70 dark:border-amber-900/50 text-xs text-amber-800 dark:text-amber-300">
                    <span className="font-bold">New Ambiguities Flagged: </span>
                    {l4.new_ambiguities_detected.join('; ')}
                  </div>
                )}

                <div className="text-xs text-slate-600 dark:text-slate-300 bg-slate-50/80 dark:bg-slate-950/60 p-3.5 rounded-xl border border-slate-200/70 dark:border-slate-800 leading-relaxed">
                  <span className="font-semibold text-slate-900 dark:text-white">Auditor Summary: </span>
                  {l4.critique_and_feedback}
                </div>
              </div>
            )}
          </div>
        </div>
        )}

        {/* =================================================================== */}
        {/* LAYER 5: Comparison & Human-in-the-Loop Sign-Off                   */}
        {/* =================================================================== */}
        {showLayer(5) && (
        <div className="relative group">
          {!isSingleFocus && (
            <div className="absolute -left-[30px] sm:-left-[34px] top-4 flex h-7 w-7 items-center justify-center rounded-lg bg-slate-800 dark:bg-teal-600 text-white shadow-sm ring-4 ring-slate-50 dark:ring-[#070b14]">
              <UserCheck className="h-3.5 w-3.5" />
            </div>
          )}

          <div className="rounded-2xl border border-slate-200/90 dark:border-slate-800 bg-white dark:bg-slate-900/95 p-5 shadow-2xs transition hover:border-slate-300 dark:hover:border-slate-700">
            <div
              className="flex items-start sm:items-center justify-between gap-3 cursor-pointer select-none"
              onClick={() => toggleLayer(5)}
            >
              <div className="space-y-0.5">
                <div className="flex flex-wrap items-center gap-2.5">
                  <span className="text-[10px] font-bold uppercase tracking-wider text-teal-700 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/60 px-2 py-0.5 rounded-md border border-teal-200/70 dark:border-teal-800/60">
                    Layer 5
                  </span>
                  <h3 className="text-sm font-semibold text-slate-900 dark:text-slate-100">
                    Word Diff &amp; Human Decision Dossier
                  </h3>
                </div>
                <p className="text-[11px] text-slate-500 dark:text-slate-400">
                  Review the exact changes side-by-side and choose whether to accept, keep the original, or edit yourself.
                </p>
              </div>
              <div className="flex items-center gap-2.5 shrink-0">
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
                {expandedLayers[5] ? (
                  <ChevronUp className="w-4 h-4 text-slate-400" />
                ) : (
                  <ChevronDown className="w-4 h-4 text-slate-400" />
                )}
              </div>
            </div>

            {expandedLayers[5] && l5 && (
              <div className="mt-5 pt-5 border-t border-slate-100 dark:border-slate-800 space-y-4 animate-fade-in">
                <DiffView
                  original={l5.original_text}
                  refined={l5.refined_text || l5.original_text}
                  diffMarkup={l5.diff?.diff_markup}
                />

                {isEditing ? (
                  <div className="p-5 bg-sky-50/40 dark:bg-sky-950/20 rounded-2xl border border-sky-200/80 dark:border-sky-900/50 space-y-4 animate-fade-in">
                    <div className="flex items-center justify-between">
                      <span className="text-xs font-bold text-sky-800 dark:text-sky-300 uppercase tracking-wider">
                        Manual Specification Editor
                      </span>
                      <button
                        type="button"
                        onClick={() => setIsEditing(false)}
                        className="text-xs text-slate-500 hover:text-slate-700 dark:text-slate-400 dark:hover:text-slate-200 transition"
                      >
                        Cancel
                      </button>
                    </div>
                    <textarea
                      value={customText}
                      onChange={(e) => setCustomText(e.target.value)}
                      rows={3}
                      className="w-full p-3.5 rounded-xl border border-sky-300 dark:border-sky-800 bg-white dark:bg-slate-900 text-sm text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-sky-500 shadow-2xs"
                      placeholder="Modify the specification statement..."
                    />
                    <div>
                      <input
                        type="text"
                        value={reviewerComments}
                        onChange={(e) => setReviewerComments(e.target.value)}
                        placeholder="Optional note explaining your edit..."
                        className="w-full px-3.5 py-2 rounded-xl border border-slate-200/80 dark:border-slate-800 text-xs bg-white dark:bg-slate-900 text-slate-900 dark:text-slate-100 shadow-2xs"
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
                  <div className="p-5 bg-slate-50/80 dark:bg-slate-800/40 rounded-2xl border border-slate-200/80 dark:border-slate-800 space-y-4">
                    <div className="flex flex-wrap items-center justify-between gap-4">
                      <div>
                        <span className="text-xs font-semibold text-slate-900 dark:text-slate-100 block">
                          Your Final Decision
                        </span>
                        <span className="text-[11px] text-slate-500 dark:text-slate-400">
                          Approve the suggested rewrite, keep the original wording, or customize it manually.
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
                          className="inline-flex items-center gap-1.5 px-4 py-2 text-xs font-semibold text-slate-800 dark:text-slate-100 bg-white dark:bg-slate-800 border border-slate-200/80 dark:border-slate-700 hover:bg-slate-100 dark:hover:bg-slate-700/80 rounded-xl shadow-2xs transition active:scale-95"
                        >
                          <Edit3 className="w-3.5 h-3.5" />
                          Edit Manually
                        </button>
                      </div>
                    </div>

                    {l5.human_decision.reviewer_comments && (
                      <div className="pt-3 text-xs text-slate-600 dark:text-slate-300 border-t border-slate-200/70 dark:border-slate-800">
                        <span className="font-semibold text-slate-900 dark:text-white">Reviewer Notes: </span>
                        {l5.human_decision.reviewer_comments}
                      </div>
                    )}
                  </div>
                )}
              </div>
            )}
          </div>
        </div>
        )}
      </div>
    </div>
  )
}

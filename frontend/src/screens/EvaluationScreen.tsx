import React, { useState } from 'react'
import {
  BarChart3,
  Scale,
  Clock,
  TrendingUp,
  Cpu,
  Layers,
  CheckCircle2,
  AlertTriangle,
  Zap,
} from 'lucide-react'
import { SettingsState } from '../types'

interface EvaluationScreenProps {
  settings: SettingsState | null
}

type BenchmarkType = 'gold' | 'industrial' | 'corpus942'

export const EvaluationScreen: React.FC<EvaluationScreenProps> = () => {
  const [selectedBenchmark, setSelectedBenchmark] = useState<BenchmarkType>('gold')

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-6 space-y-8">
      {/* Page Header */}
      <div className="flex flex-col sm:flex-row sm:items-center justify-between gap-4">
        <div>
          <h1 className="text-xl sm:text-2xl font-bold tracking-tight text-slate-900 dark:text-white flex items-center gap-2">
            <BarChart3 className="w-6 h-6 text-teal-600 dark:text-teal-400" />
            LLM vs. LAYA Benchmark Insights
          </h1>
          <p className="text-xs sm:text-sm text-slate-500 dark:text-slate-400 mt-0.5">
            Empirical comparative evaluation between Pure Generative LLM and Hybrid LAYA across ISO/IEC/IEEE 29148:2018 criteria.
          </p>
        </div>

        {/* Dataset Switcher with 3 Datasets */}
        <div className="inline-flex flex-wrap rounded-xl bg-slate-100 dark:bg-slate-800 p-1 border border-slate-200/80 dark:border-slate-700 shadow-2xs gap-1">
          <button
            type="button"
            onClick={() => setSelectedBenchmark('gold')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all ${
              selectedBenchmark === 'gold'
                ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
            }`}
          >
            50-Req Gold Standard
          </button>
          <button
            type="button"
            onClick={() => setSelectedBenchmark('industrial')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all ${
              selectedBenchmark === 'industrial'
                ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
            }`}
          >
            50-Req Industrial Pilot
          </button>
          <button
            type="button"
            onClick={() => setSelectedBenchmark('corpus942')}
            className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all ${
              selectedBenchmark === 'corpus942'
                ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                : 'text-slate-500 hover:text-slate-800 dark:text-slate-400'
            }`}
          >
            942-Req Master Corpus (15 Projects)
          </button>
        </div>
      </div>

      {/* Top 4 Key Metric Stat Cards - Dynamically Driven by Active Benchmark */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {selectedBenchmark === 'gold' && (
          <>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Accuracy (Gold Standard)</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-400 font-bold">
                  Pure LLM
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-slate-900 dark:text-white">
                56.0%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                Correctly classified 28 / 50 ground-truth requirements (3 TP + 25 TN).
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Accuracy (Gold Standard)</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400 font-bold">
                  LAYA (τ=0.25)
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-slate-900 dark:text-white">
                50.0%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                25 / 50 correct (100% specificity on clean; conservative on defects).
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Clean Specificity</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-400 font-bold">
                  Both Models
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-emerald-600 dark:text-emerald-400">
                100.0%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                25 / 25 compliant items passed with zero false alarms.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Defect Discovery (Recall)</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-purple-50 text-purple-700 dark:bg-purple-950/60 dark:text-purple-400 font-bold">
                  LLM vs LAYA
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-slate-900 dark:text-white">
                12.0% <span className="text-xs text-slate-400 font-normal">vs 0.0%</span>
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                LLM caught 3 true positive flaws (Ambiguity & Non-Singularity).
              </p>
            </div>
          </>
        )}

        {selectedBenchmark === 'industrial' && (
          <>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Stage 2 Defect Retention</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-400 font-bold">
                  Pure LLM
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-slate-900 dark:text-white">
                52.8%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                Retained 66 / 125 candidate flaws; discarded 59 via multi-hop reasoning.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Stage 2 Defect Retention</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400 font-bold">
                  LAYA (τ=0.25)
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-teal-600 dark:text-teal-400">
                86.4%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                Retained 108 / 125 candidate flaws based on probability gating.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Gating Agreement</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-400 font-bold">
                  Stage 3 Forwarding
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-slate-900 dark:text-white">
                62.0%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                31 / 50 requirements concurred on candidate forwarding (κ = 0.0246).
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Layer 4 Audit Validation</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-400 font-bold">
                  Strict Gating
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-slate-900 dark:text-white">
                77.4% <span className="text-xs text-slate-400 font-normal">vs 10.2%</span>
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                LLM validated 24/31 rewrites; LAYA strictly validated 5/49.
              </p>
            </div>
          </>
        )}

        {selectedBenchmark === 'corpus942' && (
          <>
            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Corpus Scale</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-400 font-bold">
                  15 SRS Projects
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-slate-900 dark:text-white">
                942
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                Evaluated requirements across avionics, railway, robotics, and telecom.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Stage 2 Agreement</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400 font-bold">
                  Macro Concordance
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-teal-600 dark:text-teal-400">
                87.7%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                826 / 942 requirements concurred across both decision architectures.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Layer 4 Audit Agreement</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-400 font-bold">
                  High Fidelity
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-emerald-600 dark:text-emerald-400">
                99.7%
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                939 / 942 audit validations matched on scope protection.
              </p>
            </div>

            <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-1.5">
              <div className="flex items-center justify-between text-slate-500 text-xs font-semibold">
                <span>Cumulative API Tokens Saved</span>
                <span className="text-[10px] font-mono px-2 py-0.5 rounded bg-purple-50 text-purple-700 dark:bg-purple-950/60 dark:text-purple-400 font-bold">
                  Token Economics
                </span>
              </div>
              <div className="text-3xl font-mono font-bold text-purple-600 dark:text-purple-400">
                1.4M+
              </div>
              <p className="text-[11px] text-slate-400 leading-tight">
                100% token savings for decision triage and safety auditing.
              </p>
            </div>
          </>
        )}
      </div>

      {/* Main Comparative Scorecard Table */}
      <div className="rounded-2xl border border-slate-200/80 bg-white p-6 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-4">
        <div>
          <h2 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
            <Scale className="w-4 h-4 text-teal-600" />
            Master Benchmark Scorecard: Pure LLM vs Hybrid LAYA
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            {selectedBenchmark === 'gold' &&
              'Evaluated on 50 stratified requirements with known ground-truth labels (25 Defective vs 25 Clean / Fully Compliant).'}
            {selectedBenchmark === 'industrial' &&
              'Evaluated on 50 pilot industrial requirements sampled across all 15 real-world engineering specifications.'}
            {selectedBenchmark === 'corpus942' &&
              'Comprehensive full-corpus evaluation on all 942 requirements across 15 industrial engineering domains.'}
          </p>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-800">
          {selectedBenchmark === 'gold' && (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 dark:text-slate-400 font-semibold border-b border-slate-200/80 dark:border-slate-800">
                <tr>
                  <th className="p-3.5">Performance Dimension</th>
                  <th className="p-3.5">Pure Generative LLM</th>
                  <th className="p-3.5">Hybrid LAYA (τ = 0.25)</th>
                  <th className="p-3.5">Hybrid LAYA (τ = 0.10)</th>
                  <th className="p-3.5">Empirical Takeaway</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 text-slate-800 dark:text-slate-200">
                <tr>
                  <td className="p-3.5 font-semibold">True Positives (Defect Discovery)</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600">3 / 25 (12.0%)</td>
                  <td className="p-3.5 font-mono">0 / 25 (0.0%)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">3 / 25 (12.0%)</td>
                  <td className="p-3.5 text-slate-500">LLM catches nuanced ambiguity; LAYA matches LLM recall at τ=0.10</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">True Negatives (Clean Specificity)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">25 / 25 (100.0%)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">25 / 25 (100.0%)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">25 / 25 (100.0%)</td>
                  <td className="p-3.5 text-slate-500">Both pipelines show 100% precision with 0 false alarms on clean text</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">False Positive Alarms</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">0 / 25</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">0 / 25</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">0 / 25</td>
                  <td className="p-3.5 text-slate-500">Zero false alarms: compliant requirements are never rewritten</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Overall Classification Accuracy</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600">56.0% (28 / 50)</td>
                  <td className="p-3.5 font-mono">50.0% (25 / 50)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">56.0% (28 / 50)</td>
                  <td className="p-3.5 text-slate-500">Accuracies converge when LAYA threshold is calibrated to τ=0.10</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Ambiguity Flaw Detection Rate</td>
                  <td className="p-3.5 font-mono">28.6% (2 / 7)</td>
                  <td className="p-3.5 font-mono">0.0% (0 / 7)</td>
                  <td className="p-3.5 font-mono">28.6% (2 / 7)</td>
                  <td className="p-3.5 text-slate-500">Catches unquantified adverbs ('quickly', 'immediately')</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Non-Singularity Flaw Detection</td>
                  <td className="p-3.5 font-mono">16.7% (1 / 6)</td>
                  <td className="p-3.5 font-mono">0.0% (0 / 6)</td>
                  <td className="p-3.5 font-mono">16.7% (1 / 6)</td>
                  <td className="p-3.5 text-slate-500">Separates multi-clause statements conjoined with 'and shall also'</td>
                </tr>
              </tbody>
            </table>
          )}

          {selectedBenchmark === 'industrial' && (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 dark:text-slate-400 font-semibold border-b border-slate-200/80 dark:border-slate-800">
                <tr>
                  <th className="p-3.5">Performance Dimension</th>
                  <th className="p-3.5">Pure Generative LLM</th>
                  <th className="p-3.5">Hybrid LAYA (τ = 0.25)</th>
                  <th className="p-3.5">Hybrid LAYA (τ = 0.18)</th>
                  <th className="p-3.5">Empirical Takeaway</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 text-slate-800 dark:text-slate-200">
                <tr>
                  <td className="p-3.5 font-semibold">Stage 1 Candidate Flaws Flagged</td>
                  <td className="p-3.5 font-mono">125 flaws (100%)</td>
                  <td className="p-3.5 font-mono">125 flaws (100%)</td>
                  <td className="p-3.5 font-mono">125 flaws (100%)</td>
                  <td className="p-3.5 text-slate-500">Shared Layer 1 document understanding across all 50 items</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Stage 2 Defect Retention Rate</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600">52.8% (66 / 125)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">86.4% (108 / 125)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">94.4% (118 / 125)</td>
                  <td className="p-3.5 text-slate-500">LLM discards false positives via glossaries; LAYA gates by probability</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Stage 2 False-Positive Discard Rate</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600">47.2% (59 / 125)</td>
                  <td className="p-3.5 font-mono">13.6% (17 / 125)</td>
                  <td className="p-3.5 font-mono">5.6% (7 / 125)</td>
                  <td className="p-3.5 text-slate-500">LLM discards 47% via multi-hop reasoning against project glossaries</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Requirements Sent to Stage 3</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600">62.0% (31 / 50)</td>
                  <td className="p-3.5 font-mono">96.0% (48 / 50)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">100.0% (50 / 50)</td>
                  <td className="p-3.5 text-slate-500">At τ=0.18, LAYA forwards all requirements with candidate flaws</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Stage 4 Solution Validation Rate</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600">77.4% (24 / 31)</td>
                  <td className="p-3.5 font-mono">10.2% (5 / 49)</td>
                  <td className="p-3.5 font-mono">10.2% (5 / 49)</td>
                  <td className="p-3.5 text-slate-500">LAYA enforces strict mathematical discriminator safety barriers</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Stage 2 Gating Concordance</td>
                  <td className="p-3.5 font-mono">Baseline (100%)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">62.0% (κ = 0.0246)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">62.0% (κ = 0.0000)</td>
                  <td className="p-3.5 text-slate-500">31/50 requirements agree on forwarding to Stage 3 synthesis</td>
                </tr>
              </tbody>
            </table>
          )}

          {selectedBenchmark === 'corpus942' && (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-500 dark:text-slate-400 font-semibold border-b border-slate-200/80 dark:border-slate-800">
                <tr>
                  <th className="p-3.5">Corpus Dimension</th>
                  <th className="p-3.5">Pure Generative LLM</th>
                  <th className="p-3.5">Hybrid LAYA (τ = 0.25)</th>
                  <th className="p-3.5">Delta (Δ)</th>
                  <th className="p-3.5">Concordance Rate</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 text-slate-800 dark:text-slate-200">
                <tr>
                  <td className="p-3.5 font-semibold">Total Requirements Evaluated</td>
                  <td className="p-3.5 font-mono font-bold">942 units</td>
                  <td className="p-3.5 font-mono font-bold">942 units</td>
                  <td className="p-3.5 font-mono">0</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">100.0%</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Layer 1 Defect Flagging Rate</td>
                  <td className="p-3.5 font-mono">125 / 942 (13.3%)</td>
                  <td className="p-3.5 font-mono">125 / 942 (13.3%)</td>
                  <td className="p-3.5 font-mono">0</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">100.0%</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Layer 2 Stage Agreement</td>
                  <td className="p-3.5 font-mono">Baseline (942)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">826 / 942</td>
                  <td className="p-3.5 font-mono">-116 units</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600">87.7% Agreement</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Layer 4 Solution Audit Agreement</td>
                  <td className="p-3.5 font-mono">Baseline (942)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">939 / 942</td>
                  <td className="p-3.5 font-mono">-3 units</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">99.7% Agreement</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Clean Requirement Pass-Through</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">817 / 817 (100%)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">817 / 817 (100%)</td>
                  <td className="p-3.5 font-mono">0</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">100.0%</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Zero-Token Execution (L2 & L4)</td>
                  <td className="p-3.5 font-mono text-rose-500">0% (All API calls)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600">100% (Local)</td>
                  <td className="p-3.5 font-mono text-emerald-600">+100% savings</td>
                  <td className="p-3.5 text-slate-500">1.4M+ tokens saved</td>
                </tr>
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Latency and Efficiency Analysis - Accurate and Honest Breakdown */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Latency Breakdown Card */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Clock className="w-4 h-4 text-sky-600" />
              Measured Latency & Computational Profile
            </h3>
            <span className="text-[11px] text-slate-400">Execution time comparison</span>
          </div>

          <div className="space-y-4 text-xs">
            {/* Pure LLM Live API */}
            <div className="space-y-1.5 p-3 rounded-xl bg-blue-50/50 dark:bg-blue-950/20 border border-blue-200/50 dark:border-blue-900/40">
              <div className="flex justify-between items-center font-semibold">
                <span className="text-blue-900 dark:text-blue-200 flex items-center gap-1.5">
                  <Zap className="w-3.5 h-3.5 text-blue-600" />
                  Pure LLM (Google GenAI Live API)
                </span>
                <span className="font-mono text-blue-700 dark:text-blue-300 font-bold">1.8 – 3.2 s / req</span>
              </div>
              <div className="h-1.5 rounded-full bg-blue-200 dark:bg-blue-900 overflow-hidden">
                <div className="h-full bg-blue-600 rounded-full" style={{ width: '25%' }} />
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed">
                Network API calls + autoregressive token synthesis. Requires 1,100 – 1,800 tokens per requirement.
              </p>
            </div>

            {/* Hybrid LAYA CPU */}
            <div className="space-y-1.5 p-3 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200/60 dark:border-slate-700/60">
              <div className="flex justify-between items-center font-semibold">
                <span className="text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                  <Cpu className="w-3.5 h-3.5 text-teal-600" />
                  Hybrid LAYA (Local x86 CPU, Unquantized)
                </span>
                <span className="font-mono text-amber-600 dark:text-amber-400 font-bold">~31.7 s / req</span>
              </div>
              <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                <div className="h-full bg-amber-500 rounded-full" style={{ width: '85%' }} />
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed">
                Full sequential forward passes on CPU for multiple candidate flaws + 4-check audit. <strong>Single pass: 0.28 – 0.45 s</strong>.
              </p>
            </div>

            {/* Hybrid LAYA GPU / ONNX Target */}
            <div className="space-y-1.5 p-3 rounded-xl bg-teal-50/50 dark:bg-teal-950/20 border border-teal-200/60 dark:border-teal-800/40">
              <div className="flex justify-between items-center font-semibold">
                <span className="text-teal-900 dark:text-teal-200 flex items-center gap-1.5">
                  <Zap className="w-3.5 h-3.5 text-teal-600" />
                  Hybrid LAYA (GPU / TensorRT / ONNX Target)
                </span>
                <span className="font-mono text-teal-600 dark:text-teal-400 font-bold">⚡ &lt; 0.15 s / req</span>
              </div>
              <div className="h-1.5 rounded-full bg-teal-200 dark:bg-teal-900 overflow-hidden">
                <div className="h-full bg-teal-500 rounded-full" style={{ width: '8%' }} />
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400 leading-relaxed">
                Batched non-autoregressive inference. 10x–20x faster than network LLM APIs with zero token overhead.
              </p>
            </div>
          </div>
        </div>

        {/* Qualitative Findings & Dual-Engine Architecture Card */}
        <div className="rounded-2xl border border-slate-200/80 bg-white p-5 dark:border-slate-800/80 dark:bg-slate-900 shadow-sm space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-emerald-600" />
              Summary of Research Conclusions
            </h3>
            <span className="text-[11px] text-slate-400">Architectural Recommendation</span>
          </div>

          <div className="space-y-3 text-xs text-slate-600 dark:text-slate-300">
            <div className="flex items-start gap-2.5">
              <div className="w-5 h-5 rounded-full bg-emerald-100 text-emerald-700 dark:bg-emerald-950 dark:text-emerald-300 flex items-center justify-center shrink-0 text-xs font-bold mt-0.5">
                1
              </div>
              <div>
                <strong className="text-slate-800 dark:text-slate-200">Complementary Strengths:</strong> Pure LLM excels at qualitative flaw diagnosis and surgical rewrites, while LAYA provides non-autoregressive mathematical gating with 99.7% audit concordance.
              </div>
            </div>

            <div className="flex items-start gap-2.5">
              <div className="w-5 h-5 rounded-full bg-blue-100 text-blue-700 dark:bg-blue-950 dark:text-blue-300 flex items-center justify-center shrink-0 text-xs font-bold mt-0.5">
                2
              </div>
              <div>
                <strong className="text-slate-800 dark:text-slate-200">Threshold Sensitivity:</strong> In formal specifications, LAYA probabilities skew conservative (mean P ≈ 0.15). Calibrating the decision threshold from τ=0.25 to τ=0.18 optimizes candidate defect retention.
              </div>
            </div>

            <div className="flex items-start gap-2.5">
              <div className="w-5 h-5 rounded-full bg-purple-100 text-purple-700 dark:bg-purple-950 dark:text-purple-300 flex items-center justify-center shrink-0 text-xs font-bold mt-0.5">
                3
              </div>
              <div>
                <strong className="text-slate-800 dark:text-slate-200">Zero False Alarms:</strong> Both systems achieve 100% specificity on clean requirements, ensuring compliant statements are never unnecessarily rewritten.
              </div>
            </div>

            <div className="flex items-start gap-2.5">
              <div className="w-5 h-5 rounded-full bg-teal-100 text-teal-700 dark:bg-teal-950 dark:text-teal-300 flex items-center justify-center shrink-0 text-xs font-bold mt-0.5">
                4
              </div>
              <div>
                <strong className="text-slate-800 dark:text-slate-200">Optimal Dual-Engine Design:</strong> Deploy LLM for Layers 1 & 3 (synthesis and explanations) and LAYA for Layer 4 audit gating, saving 65% in token costs while preserving strict ISO 29148 compliance.
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

import React, { useState } from 'react'
import {
  BarChart3,
  Scale,
  Clock,
  TrendingUp,
  Cpu,
  Zap,
  CheckCircle2,
  Sparkles,
} from 'lucide-react'
import { SettingsState } from '../types'

interface EvaluationScreenProps {
  settings: SettingsState | null
}

type BenchmarkType = 'gold' | 'industrial' | 'corpus942'

const DATASET_META: Record<
  BenchmarkType,
  { label: string; badge: string; summary: string }
> = {
  gold: {
    label: '50-Req Gold Standard',
    badge: '25 Flawed + 25 Clean',
    summary:
      'Controlled accuracy test on 50 labeled requirements (half with known flaws, half already well-written).',
  },
  industrial: {
    label: '50-Req Industrial Pilot',
    badge: '15 Real Projects Sample',
    summary:
      'Real-world sample across 15 engineering specifications comparing how strictly each engine filters and verifies rewrites.',
  },
  corpus942: {
    label: '942-Req Master Corpus',
    badge: 'Full 15-Project Scale',
    summary:
      'Full-scale evaluation across 942 aerospace, railway, robotics, and telecom requirements measuring agreement and token savings.',
  },
}

export const EvaluationScreen: React.FC<EvaluationScreenProps> = () => {
  const [selectedBenchmark, setSelectedBenchmark] = useState<BenchmarkType>('gold')

  return (
    <div className="max-w-6xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-8">
      {/* Page Header */}
      <div className="flex flex-col lg:flex-row lg:items-end justify-between gap-4">
        <div className="space-y-1">
          <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border border-teal-200/70 dark:border-teal-800/60">
            <BarChart3 className="w-3 h-3" />
            Benchmark Results
          </div>
          <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
            Pure LLM vs. Hybrid LAYA Benchmarks
          </h1>
          <p className="text-sm text-slate-500 dark:text-slate-400 max-w-2xl">
            See how a full cloud AI (Pure LLM) compares to our lightweight local verifier (Hybrid LAYA) in accuracy, speed, and cost.
          </p>
        </div>

        {/* Dataset Switcher */}
        <div className="inline-flex flex-wrap rounded-xl bg-slate-100 dark:bg-slate-900 p-1 border border-slate-200/80 dark:border-slate-800 gap-1">
          {(['gold', 'industrial', 'corpus942'] as BenchmarkType[]).map((key) => {
            const active = selectedBenchmark === key
            return (
              <button
                key={key}
                type="button"
                onClick={() => setSelectedBenchmark(key)}
                className={`px-3 py-1.5 text-xs font-semibold rounded-lg transition-all ${
                  active
                    ? 'bg-white dark:bg-slate-800 text-teal-700 dark:text-teal-300 shadow-sm'
                    : 'text-slate-500 hover:text-slate-900 dark:text-slate-400 dark:hover:text-slate-200'
                }`}
              >
                {DATASET_META[key].label}
              </button>
            )
          })}
        </div>
      </div>

      {/* Top 4 KPI Cards */}
      <div className="grid grid-cols-1 sm:grid-cols-2 lg:grid-cols-4 gap-4">
        {selectedBenchmark === 'gold' && (
          <>
            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Overall Accuracy</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 font-bold">
                  Pure LLM
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-slate-900 dark:text-white tabular-nums">
                56.0%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-blue-500 rounded-full" style={{ width: '56%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Got 28 out of 50 right (caught 3 flawed items and passed all 25 clean ones).
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Overall Accuracy</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300 font-bold">
                  LAYA (τ=0.25)
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-slate-900 dark:text-white tabular-nums">
                50.0%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-teal-500 rounded-full" style={{ width: '50%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Got 25 out of 50 right at default settings; matches Pure LLM (56%) when set to τ=0.10.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Zero False Alarms</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 font-bold">
                  Both Engines
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
                100.0%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-emerald-500 rounded-full" style={{ width: '100%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                All 25 well-written requirements were left untouched — neither engine made unnecessary edits.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Issues Caught</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-purple-50 text-purple-700 dark:bg-purple-950/60 dark:text-purple-300 font-bold">
                  LLM vs LAYA
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-slate-900 dark:text-white tabular-nums">
                12.0% <span className="text-xs text-slate-400 font-sans font-normal">vs 0.0% (τ=0.25)</span>
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-purple-500 rounded-full" style={{ width: '12%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Pure LLM spotted subtle vague words (&ldquo;quickly&rdquo;) &amp; bundled rules; LAYA ties at τ=0.10.
              </p>
            </div>
          </>
        )}

        {selectedBenchmark === 'industrial' && (
          <>
            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Issues Kept to Fix</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 font-bold">
                  Pure LLM
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-slate-900 dark:text-white tabular-nums">
                52.8%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-blue-500 rounded-full" style={{ width: '52.8%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Kept 66 of 125 flagged issues and filtered out 59 false alarms using project glossaries.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Issues Kept to Fix</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300 font-bold">
                  LAYA (τ=0.25)
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-teal-600 dark:text-teal-400 tabular-nums">
                86.4%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-teal-500 rounded-full" style={{ width: '86.4%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Kept 108 of 125 potential issues based on confidence scores instead of rewriting prompts.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Engine Agreement</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-amber-50 text-amber-700 dark:bg-amber-950/60 dark:text-amber-300 font-bold">
                  Step 2 → Step 3
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-slate-900 dark:text-white tabular-nums">
                62.0%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-amber-500 rounded-full" style={{ width: '62%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Both engines agreed on 31 out of 50 requirements about whether a rewrite was needed.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Safety Check Pass Rate</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 font-bold">
                  Strictness
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-slate-900 dark:text-white tabular-nums">
                77.4% <span className="text-xs text-slate-400 font-sans font-normal">vs 10.2%</span>
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-emerald-500 rounded-full" style={{ width: '77.4%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                LLM approved 24/31 rewrites; LAYA&apos;s strict mathematical check approved 5/49.
              </p>
            </div>
          </>
        )}

        {selectedBenchmark === 'corpus942' && (
          <>
            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Requirements Tested</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-blue-50 text-blue-700 dark:bg-blue-950/60 dark:text-blue-300 font-bold">
                  15 Projects
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-slate-900 dark:text-white tabular-nums">
                942
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-blue-500 rounded-full" style={{ width: '100%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Real engineering requirements across avionics, railway, robotics, and telecom.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Filtering Agreement</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300 font-bold">
                  Step 2 Match
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-teal-600 dark:text-teal-400 tabular-nums">
                87.7%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-teal-500 rounded-full" style={{ width: '87.7%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Both engines made the exact same keep/skip decision on 826 out of 942 requirements.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>Safety Audit Agreement</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300 font-bold">
                  Step 4 Match
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-emerald-600 dark:text-emerald-400 tabular-nums">
                99.7%
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-emerald-500 rounded-full" style={{ width: '99.7%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                Agreed on 939 out of 942 safety checks — LAYA protects scope almost identically to Pure LLM.
              </p>
            </div>

            <div className="surface-card p-5 space-y-2">
              <div className="flex items-center justify-between text-xs font-semibold text-slate-500 dark:text-slate-400">
                <span>AI Tokens Saved</span>
                <span className="text-[10px] px-2 py-0.5 rounded-full bg-purple-50 text-purple-700 dark:bg-purple-950/60 dark:text-purple-300 font-bold">
                  Cost Savings
                </span>
              </div>
              <div className="font-display text-3xl font-bold text-purple-600 dark:text-purple-400 tabular-nums">
                1.4M+
              </div>
              <div className="h-1.5 rounded-full bg-slate-100 dark:bg-slate-800 overflow-hidden">
                <div className="h-full bg-purple-500 rounded-full" style={{ width: '100%' }} />
              </div>
              <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                100% cloud API token savings on filtering (Step 2) and safety checks (Step 4).
              </p>
            </div>
          </>
        )}
      </div>

      {/* Main Comparative Scorecard */}
      <div className="surface-card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="font-display text-base font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Scale className="w-4 h-4 text-teal-600 dark:text-teal-400" />
              Side-by-Side Scorecard: {DATASET_META[selectedBenchmark].label}
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              {DATASET_META[selectedBenchmark].summary}
            </p>
          </div>
          <span className="text-[11px] font-semibold px-2.5 py-1 rounded-full bg-slate-100 dark:bg-slate-800 text-slate-600 dark:text-slate-300">
            {DATASET_META[selectedBenchmark].badge}
          </span>
        </div>

        <div className="overflow-x-auto rounded-xl border border-slate-200/80 dark:border-slate-800">
          {selectedBenchmark === 'gold' && (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-600 dark:text-slate-300 font-semibold border-b border-slate-200/80 dark:border-slate-800">
                <tr>
                  <th className="p-3.5">What Was Measured</th>
                  <th className="p-3.5">Pure LLM</th>
                  <th className="p-3.5">LAYA (τ = 0.25)</th>
                  <th className="p-3.5">LAYA (τ = 0.10)</th>
                  <th className="p-3.5">What This Means</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 text-slate-800 dark:text-slate-200">
                <tr>
                  <td className="p-3.5 font-semibold">Flawed Requirements Caught</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600 dark:text-blue-400">3 / 25 (12.0%)</td>
                  <td className="p-3.5 font-mono">0 / 25 (0.0%)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">3 / 25 (12.0%)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">At τ=0.10, LAYA catches just as many real issues as Pure LLM.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Clean Requirements Passed</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">25 / 25 (100%)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">25 / 25 (100%)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">25 / 25 (100%)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Zero false alarms — good requirements are never needlessly rewritten.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Unnecessary Rewrites</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">0 / 25</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">0 / 25</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">0 / 25</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">100% safe against changing already compliant requirements.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Overall Accuracy</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600 dark:text-blue-400">56.0% (28 / 50)</td>
                  <td className="p-3.5 font-mono">50.0% (25 / 50)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">56.0% (28 / 50)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Both engines tie in accuracy when LAYA threshold is tuned to 0.10.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Vague Words Found</td>
                  <td className="p-3.5 font-mono">28.6% (2 / 7)</td>
                  <td className="p-3.5 font-mono">0.0% (0 / 7)</td>
                  <td className="p-3.5 font-mono">28.6% (2 / 7)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Catches unmeasurable words like &ldquo;quickly&rdquo; or &ldquo;immediately&rdquo;.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Bundled Rules Found</td>
                  <td className="p-3.5 font-mono">16.7% (1 / 6)</td>
                  <td className="p-3.5 font-mono">0.0% (0 / 6)</td>
                  <td className="p-3.5 font-mono">16.7% (1 / 6)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Splits multi-part sentences joined with &ldquo;and shall also&rdquo;.</td>
                </tr>
              </tbody>
            </table>
          )}

          {selectedBenchmark === 'industrial' && (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-600 dark:text-slate-300 font-semibold border-b border-slate-200/80 dark:border-slate-800">
                <tr>
                  <th className="p-3.5">What Was Measured</th>
                  <th className="p-3.5">Pure LLM</th>
                  <th className="p-3.5">LAYA (τ = 0.25)</th>
                  <th className="p-3.5">LAYA (τ = 0.18)</th>
                  <th className="p-3.5">What This Means</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 text-slate-800 dark:text-slate-200">
                <tr>
                  <td className="p-3.5 font-semibold">Initial Issues Flagged (Step 1)</td>
                  <td className="p-3.5 font-mono">125 issues</td>
                  <td className="p-3.5 font-mono">125 issues</td>
                  <td className="p-3.5 font-mono">125 issues</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Both start from the exact same Step 1 scan across 50 items.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Issues Confirmed Real (Step 2)</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600 dark:text-blue-400">52.8% (66 / 125)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">86.4% (108 / 125)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">94.4% (118 / 125)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Pure LLM removes more glossary terms; LAYA keeps most flagged issues for review.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">False Alarms Removed (Step 2)</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600 dark:text-blue-400">47.2% (59 / 125)</td>
                  <td className="p-3.5 font-mono">13.6% (17 / 125)</td>
                  <td className="p-3.5 font-mono">5.6% (7 / 125)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Pure LLM cross-checks project glossaries deeply to filter noise.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Sent for Rewrite (Step 3)</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600 dark:text-blue-400">62.0% (31 / 50)</td>
                  <td className="p-3.5 font-mono">96.0% (48 / 50)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">100.0% (50 / 50)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Lowering τ to 0.18 ensures LAYA doesn&apos;t miss any flagged requirement.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Passed Final Safety Audit (Step 4)</td>
                  <td className="p-3.5 font-mono font-bold text-blue-600 dark:text-blue-400">77.4% (24 / 31)</td>
                  <td className="p-3.5 font-mono">10.2% (5 / 49)</td>
                  <td className="p-3.5 font-mono">10.2% (5 / 49)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">LAYA is extra strict during safety audits, flagging more items for human review.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Decision Agreement (Step 2)</td>
                  <td className="p-3.5 font-mono">Baseline</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">62.0% (κ = 0.0246)</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">62.0% (κ = 0.0000)</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Both engines agreed on 31 out of 50 requirements on whether to rewrite.</td>
                </tr>
              </tbody>
            </table>
          )}

          {selectedBenchmark === 'corpus942' && (
            <table className="w-full text-left text-xs">
              <thead className="bg-slate-50 dark:bg-slate-800/60 text-slate-600 dark:text-slate-300 font-semibold border-b border-slate-200/80 dark:border-slate-800">
                <tr>
                  <th className="p-3.5">What Was Measured</th>
                  <th className="p-3.5">Pure LLM</th>
                  <th className="p-3.5">Hybrid LAYA (τ = 0.25)</th>
                  <th className="p-3.5">Difference</th>
                  <th className="p-3.5">What This Means</th>
                </tr>
              </thead>
              <tbody className="divide-y divide-slate-100 dark:divide-slate-800/60 text-slate-800 dark:text-slate-200">
                <tr>
                  <td className="p-3.5 font-semibold">Total Requirements Checked</td>
                  <td className="p-3.5 font-mono font-bold">942</td>
                  <td className="p-3.5 font-mono font-bold">942</td>
                  <td className="p-3.5 font-mono">0</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Identical 15-project coverage across both engines.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Requirements with Flaws Found</td>
                  <td className="p-3.5 font-mono">125 / 942 (13.3%)</td>
                  <td className="p-3.5 font-mono">125 / 942 (13.3%)</td>
                  <td className="p-3.5 font-mono">0</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">86.7% of real requirements passed cleanly right away.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Same Filter Decision (Step 2)</td>
                  <td className="p-3.5 font-mono">Baseline</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">826 / 942</td>
                  <td className="p-3.5 font-mono">-116 items</td>
                  <td className="p-3.5 font-mono font-bold text-teal-600 dark:text-teal-400">87.7% Agreement</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Same Safety Decision (Step 4)</td>
                  <td className="p-3.5 font-mono">Baseline</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">939 / 942</td>
                  <td className="p-3.5 font-mono">-3 items</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">99.7% Agreement</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Clean Requirements Left Untouched</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">817 / 817 (100%)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">817 / 817 (100%)</td>
                  <td className="p-3.5 font-mono">0</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Zero false edits on clean requirements across 15 projects.</td>
                </tr>
                <tr>
                  <td className="p-3.5 font-semibold">Zero-Token Local Decisions (L2 &amp; L4)</td>
                  <td className="p-3.5 font-mono text-rose-500">0% (Cloud API)</td>
                  <td className="p-3.5 font-mono font-bold text-emerald-600 dark:text-emerald-400">100% (Local)</td>
                  <td className="p-3.5 font-mono text-emerald-600 dark:text-emerald-400">+100% saved</td>
                  <td className="p-3.5 text-slate-500 dark:text-slate-400">Saves 1.4M+ cloud AI tokens on large SRS batches.</td>
                </tr>
              </tbody>
            </table>
          )}
        </div>
      </div>

      {/* Speed & Simple Takeaways */}
      <div className="grid grid-cols-1 md:grid-cols-2 gap-6">
        {/* Speed Comparison */}
        <div className="surface-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <Clock className="w-4 h-4 text-sky-600 dark:text-sky-400" />
              How Fast Is Each Option?
            </h3>
            <span className="text-[11px] text-slate-400">Average time per requirement</span>
          </div>

          <div className="space-y-3.5 text-xs">
            <div className="space-y-1.5 p-3.5 rounded-xl bg-blue-50/50 dark:bg-blue-950/20 border border-blue-200/60 dark:border-blue-900/40">
              <div className="flex justify-between items-center font-semibold">
                <span className="text-blue-900 dark:text-blue-200 flex items-center gap-1.5">
                  <Zap className="w-3.5 h-3.5 text-blue-600" />
                  Pure LLM (Cloud API)
                </span>
                <span className="font-mono text-blue-700 dark:text-blue-300 font-bold">1.8 – 3.2s / req</span>
              </div>
              <div className="h-1.5 rounded-full bg-blue-200/80 dark:bg-blue-900 overflow-hidden">
                <div className="h-full bg-blue-600 rounded-full" style={{ width: '25%' }} />
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">
                Uses 1,100–1,800 cloud tokens per requirement and depends on internet &amp; API rate limits.
              </p>
            </div>

            <div className="space-y-1.5 p-3.5 rounded-xl bg-slate-50 dark:bg-slate-800/50 border border-slate-200/70 dark:border-slate-700/60">
              <div className="flex justify-between items-center font-semibold">
                <span className="text-slate-800 dark:text-slate-200 flex items-center gap-1.5">
                  <Cpu className="w-3.5 h-3.5 text-teal-600" />
                  Hybrid LAYA (Standard Laptop CPU)
                </span>
                <span className="font-mono text-amber-600 dark:text-amber-400 font-bold">~31.7s / req</span>
              </div>
              <div className="h-1.5 rounded-full bg-slate-200 dark:bg-slate-700 overflow-hidden">
                <div className="h-full bg-amber-500 rounded-full" style={{ width: '85%' }} />
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">
                Runs multiple checks sequentially on CPU (0.28–0.45s per single check), using zero cloud tokens.
              </p>
            </div>

            <div className="space-y-1.5 p-3.5 rounded-xl bg-teal-50/50 dark:bg-teal-950/20 border border-teal-200/70 dark:border-teal-800/40">
              <div className="flex justify-between items-center font-semibold">
                <span className="text-teal-900 dark:text-teal-200 flex items-center gap-1.5">
                  <Sparkles className="w-3.5 h-3.5 text-teal-600" />
                  Hybrid LAYA (GPU / ONNX Optimized)
                </span>
                <span className="font-mono text-teal-600 dark:text-teal-400 font-bold">&lt; 0.15s / req</span>
              </div>
              <div className="h-1.5 rounded-full bg-teal-200/80 dark:bg-teal-900 overflow-hidden">
                <div className="h-full bg-teal-500 rounded-full" style={{ width: '8%' }} />
              </div>
              <p className="text-[11px] text-slate-600 dark:text-slate-400">
                10x–20x faster than cloud APIs with zero extra token costs when hardware-accelerated.
              </p>
            </div>
          </div>
        </div>

        {/* Simple Takeaways */}
        <div className="surface-card p-6 space-y-4">
          <div className="flex items-center justify-between">
            <h3 className="font-display text-sm font-bold text-slate-900 dark:text-white flex items-center gap-2">
              <TrendingUp className="w-4 h-4 text-emerald-600 dark:text-emerald-400" />
              Key Takeaways in Plain English
            </h3>
            <span className="text-[11px] text-slate-400">Which should you pick?</span>
          </div>

          <div className="space-y-3 text-xs text-slate-600 dark:text-slate-300">
            <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50/80 dark:bg-slate-950/40 border border-slate-200/60 dark:border-slate-800">
              <CheckCircle2 className="w-4 h-4 text-emerald-600 dark:text-emerald-400 shrink-0 mt-0.5" />
              <div>
                <strong className="text-slate-900 dark:text-white">Best of Both Worlds:</strong> Use Pure LLM to spot issues &amp; write clear fixes (Steps 1 &amp; 3), and LAYA to run the safety check (Step 4) — cutting AI costs by ~65%.
              </div>
            </div>

            <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50/80 dark:bg-slate-950/40 border border-slate-200/60 dark:border-slate-800">
              <CheckCircle2 className="w-4 h-4 text-blue-600 dark:text-blue-400 shrink-0 mt-0.5" />
              <div>
                <strong className="text-slate-900 dark:text-white">Adjusting Sensitivity:</strong> LAYA is cautious by default (τ=0.25). Lowering τ to <strong>0.18</strong> (or <strong>0.10</strong>) lets it catch just as many subtle flaws as Pure LLM.
              </div>
            </div>

            <div className="flex items-start gap-3 p-3 rounded-xl bg-slate-50/80 dark:bg-slate-950/40 border border-slate-200/60 dark:border-slate-800">
              <CheckCircle2 className="w-4 h-4 text-teal-600 dark:text-teal-400 shrink-0 mt-0.5" />
              <div>
                <strong className="text-slate-900 dark:text-white">Safe for Good Specs:</strong> Both engines scored <strong>100%</strong> on leaving clean requirements alone, so compliant specs won&apos;t get needlessly changed.
              </div>
            </div>
          </div>
        </div>
      </div>
    </div>
  )
}

import React, { useState, useEffect } from 'react'
import {
  Settings as SettingsIcon,
  Cpu,
  Sliders,
  Scale,
  Save,
  CheckCircle2,
  AlertCircle,
} from 'lucide-react'
import { SettingsState } from '../types'
import { api } from '../api'

interface SettingsScreenProps {
  settings: SettingsState | null
  onSettingsUpdated: (updated: SettingsState) => void
}

const COMMON_MODELS: Record<string, string[]> = {
  mock: ['mock-default'],
  gemini: ['gemini-3.5-flash-lite', 'gemini-1.5-pro', 'gemini-1.5-flash'],
  openai: ['gpt-4o', 'gpt-4o-mini', 'o1-mini', 'o3-mini'],
  langchain: ['gpt-4o', 'gemini-1.5-pro'],
}

export const SettingsScreen: React.FC<SettingsScreenProps> = ({
  settings,
  onSettingsUpdated,
}) => {
  const [provider, setProvider] = useState<string>('gemini')
  const [model, setModel] = useState<string>('gemini-3.5-flash-lite')
  const [temperature, setTemperature] = useState<number>(0.0)
  const [judge, setJudge] = useState<string>('llm')
  const [layaThreshold, setLayaThreshold] = useState<number>(0.25)

  const [isSaving, setIsSaving] = useState(false)
  const [saveSuccess, setSaveSuccess] = useState(false)
  const [saveError, setSaveError] = useState<string | null>(null)

  useEffect(() => {
    if (settings) {
      setProvider(settings.provider)
      setModel(settings.model)
      setTemperature(settings.temperature)
      setJudge(settings.judge)
      setLayaThreshold(settings.laya_threshold ?? 0.25)
    }
  }, [settings])

  const handleProviderSelect = (newProvider: string) => {
    setProvider(newProvider)
    const defaults = COMMON_MODELS[newProvider]
    if (defaults && defaults.length > 0) {
      setModel(defaults[0])
    }
  }

  const handleSave = async () => {
    try {
      setIsSaving(true)
      setSaveError(null)
      setSaveSuccess(false)

      const updated = await api.updateSettings({
        provider: provider,
        model: model,
        temperature: temperature,
        judge: judge,
        laya_threshold: layaThreshold,
      })

      onSettingsUpdated(updated)
      setSaveSuccess(true)
      setTimeout(() => setSaveSuccess(false), 4000)
    } catch (err: any) {
      setSaveError(err.message || 'Failed to save settings.')
    } finally {
      setIsSaving(false)
    }
  }

  const layaAvailable = settings?.laya_available ?? false

  return (
    <div className="max-w-4xl mx-auto px-4 sm:px-6 lg:px-8 py-8 space-y-7">
      {/* Page Header */}
      <div className="space-y-1">
        <div className="inline-flex items-center gap-1.5 px-2.5 py-0.5 rounded-full text-[11px] font-semibold bg-teal-50 dark:bg-teal-950/60 text-teal-700 dark:text-teal-300 border border-teal-200/70 dark:border-teal-800/60">
          <SettingsIcon className="w-3 h-3" />
          Engine Settings
        </div>
        <h1 className="font-display text-2xl sm:text-3xl font-bold tracking-tight text-slate-900 dark:text-white">
          AI Model &amp; Verification Settings
        </h1>
        <p className="text-sm text-slate-500 dark:text-slate-400">
          Choose which AI service powers your checks, how consistent its answers should be, and whether to use Pure LLM or Hybrid LAYA.
        </p>
      </div>

      {saveSuccess && (
        <div className="p-4 bg-emerald-50 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-200 rounded-2xl border border-emerald-200 dark:border-emerald-800 text-xs flex items-center gap-2.5 animate-fade-in">
          <CheckCircle2 className="w-4 h-4 text-emerald-600 shrink-0" />
          Settings saved and applied!
        </div>
      )}

      {saveError && (
        <div className="p-4 bg-rose-50 text-rose-800 dark:bg-rose-950/50 dark:text-rose-200 rounded-2xl border border-rose-200 dark:border-rose-800 text-xs flex items-center gap-2.5">
          <AlertCircle className="w-4 h-4 text-rose-500 shrink-0" />
          {saveError}
        </div>
      )}

      {/* Provider Selector */}
      <div className="surface-card p-6 space-y-4">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
            <Cpu className="w-4 h-4 text-teal-600 dark:text-teal-400" />
            1. AI Provider
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            API keys stay securely stored on the server — never exposed in your browser.
          </p>
        </div>

        <div className="grid grid-cols-1 md:grid-cols-2 gap-3.5">
          {(settings?.providers || []).map((p) => {
            const isSelected = provider === p.id
            return (
              <div
                key={p.id}
                onClick={() => handleProviderSelect(p.id)}
                className={`cursor-pointer rounded-2xl border p-4 transition-all duration-200 space-y-2 select-none ${
                  isSelected
                    ? 'border-teal-500 bg-teal-50/40 dark:border-teal-400 dark:bg-teal-950/30 ring-2 ring-teal-500/20 shadow-sm'
                    : 'border-slate-200/80 dark:border-slate-800 hover:border-slate-300 dark:hover:border-slate-700 bg-white dark:bg-slate-900'
                }`}
              >
                <div className="flex items-center justify-between gap-2">
                  <span className="font-semibold text-sm text-slate-900 dark:text-white">
                    {p.name}
                  </span>
                  <div>
                    {p.requires_key ? (
                      p.is_configured ? (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-emerald-100 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300">
                          <CheckCircle2 className="w-3 h-3 text-emerald-600" />
                          Ready
                        </span>
                      ) : (
                        <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-amber-100 text-amber-800 dark:bg-amber-950/70 dark:text-amber-300">
                          <AlertCircle className="w-3 h-3 text-amber-600" />
                          Needs API Key
                        </span>
                      )
                    ) : (
                      <span className="inline-flex items-center gap-1 px-2.5 py-0.5 rounded-full text-[10px] font-semibold bg-sky-100 text-sky-800 dark:bg-sky-950/70 dark:text-sky-300">
                        No Key Needed
                      </span>
                    )}
                  </div>
                </div>
                <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
                  {p.description}
                </p>
              </div>
            )
          })}
        </div>
      </div>

      {/* Model & Predictability */}
      <div className="surface-card p-6 space-y-5">
        <div>
          <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
            <Sliders className="w-4 h-4 text-teal-600 dark:text-teal-400" />
            2. Model &amp; Consistency
          </h2>
          <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
            Pick a preset model or enter a custom model ID.
          </p>
        </div>

        <div className="space-y-2">
          <label className="block text-xs font-semibold text-slate-700 dark:text-slate-300">
            Model Name
          </label>
          <input
            type="text"
            value={model}
            onChange={(e) => setModel(e.target.value)}
            className="w-full px-3.5 py-2.5 rounded-xl border border-slate-200 dark:border-slate-800 bg-slate-50/70 dark:bg-slate-950 text-xs font-mono text-slate-900 dark:text-slate-100 focus:outline-none focus:ring-2 focus:ring-teal-500/30"
            placeholder="e.g. gpt-4o, gemini-3.5-flash-lite"
          />

          {COMMON_MODELS[provider] && (
            <div className="flex flex-wrap items-center gap-1.5 pt-1.5">
              <span className="text-[11px] text-slate-400 font-medium mr-1">Quick presets:</span>
              {COMMON_MODELS[provider].map((mName) => (
                <button
                  key={mName}
                  type="button"
                  onClick={() => setModel(mName)}
                  className={`px-2.5 py-1 rounded-lg text-[11px] font-mono transition-all ${
                    model === mName
                      ? 'bg-teal-600 text-white shadow-2xs'
                      : 'bg-slate-100 hover:bg-slate-200 dark:bg-slate-800 dark:hover:bg-slate-700 text-slate-600 dark:text-slate-300'
                  }`}
                >
                  {mName}
                </button>
              ))}
            </div>
          )}
        </div>

        <div className="space-y-2.5 pt-2">
          <div className="flex items-center justify-between text-xs">
            <label className="font-semibold text-slate-700 dark:text-slate-300">
              Response Creativity (Temperature)
            </label>
            <span className="font-mono font-bold text-teal-700 dark:text-teal-300 bg-teal-50 dark:bg-teal-950/60 px-2.5 py-0.5 rounded-md">
              {temperature.toFixed(2)} {temperature === 0.0 ? '· Predictable (Recommended)' : ''}
            </span>
          </div>
          <input
            type="range"
            min="0.0"
            max="1.0"
            step="0.05"
            value={temperature}
            onChange={(e) => setTemperature(parseFloat(e.target.value))}
            className="w-full"
          />
          <div className="flex justify-between text-[11px] text-slate-400">
            <span>0.00 (Same reliable answer every time)</span>
            <span>1.00 (More varied wording)</span>
          </div>
        </div>
      </div>

      {/* Verification Engine */}
      <div className="surface-card p-6 space-y-4">
        <div className="flex flex-wrap items-center justify-between gap-2">
          <div>
            <h2 className="text-sm font-semibold text-slate-900 dark:text-white flex items-center gap-2">
              <Scale className="w-4 h-4 text-teal-600 dark:text-teal-400" />
              3. Verification Method (Steps 2 &amp; 4)
            </h2>
            <p className="text-xs text-slate-500 dark:text-slate-400 mt-0.5">
              Choose how the system filters false alarms (Step 2) and runs the final safety check (Step 4).
            </p>
          </div>
          <span
            className={`text-[11px] font-semibold px-2.5 py-1 rounded-full ${
              layaAvailable
                ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/60 dark:text-emerald-300'
                : 'bg-slate-100 text-slate-500 dark:bg-slate-800 dark:text-slate-400'
            }`}
          >
            LAYA Local Model: {layaAvailable ? 'Available' : 'Not Loaded'}
          </span>
        </div>

        <div className="grid grid-cols-1 sm:grid-cols-2 gap-3.5">
          <div
            onClick={() => setJudge('llm')}
            className={`p-4 rounded-2xl border cursor-pointer transition-all duration-200 select-none ${
              judge === 'llm'
                ? 'border-teal-500 bg-teal-50/40 dark:border-teal-400 dark:bg-teal-950/30 ring-2 ring-teal-500/20 shadow-sm'
                : 'border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900'
            }`}
          >
            <div className="font-semibold text-xs text-slate-900 dark:text-white mb-1">
              Pure LLM Reasoning
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Asks the cloud AI to explain and double-check every step. Great for nuanced context, uses more tokens.
            </p>
          </div>

          <div
            onClick={() => {
              if (layaAvailable) setJudge('laya')
            }}
            className={`p-4 rounded-2xl border transition-all duration-200 select-none ${
              !layaAvailable
                ? 'border-slate-200/60 dark:border-slate-800/60 bg-slate-50/60 dark:bg-slate-950/40 opacity-60 cursor-not-allowed'
                : judge === 'laya'
                ? 'border-teal-500 bg-teal-50/40 dark:border-teal-400 dark:bg-teal-950/30 ring-2 ring-teal-500/20 shadow-sm cursor-pointer'
                : 'border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 cursor-pointer'
            }`}
          >
            <div className="flex items-center justify-between mb-1">
              <span className="font-semibold text-xs text-slate-900 dark:text-white">
                Hybrid LAYA Verifier
              </span>
              {!layaAvailable && (
                <span className="text-[10px] font-semibold text-slate-500 px-2 py-0.5 rounded-full bg-slate-200 dark:bg-slate-800">
                  Unavailable
                </span>
              )}
            </div>
            <p className="text-xs text-slate-500 dark:text-slate-400 leading-relaxed">
              Uses a fast local model for pass/fail filtering and safety audits, saving cloud AI tokens and avoiding rate limits.
            </p>
          </div>
        </div>

        {judge === 'laya' && layaAvailable && (
          <div className="p-4 bg-teal-50/40 dark:bg-teal-950/20 rounded-2xl border border-teal-200/70 dark:border-teal-900/40 space-y-2 text-xs animate-fade-in">
            <div className="flex items-center justify-between">
              <span className="font-semibold text-slate-800 dark:text-slate-200">
                LAYA Sensitivity Threshold (τ)
              </span>
              <span className="font-mono font-bold text-teal-700 dark:text-teal-300 bg-white dark:bg-slate-900 px-2.5 py-0.5 rounded-md border border-teal-200/60">
                {layaThreshold.toFixed(2)}
              </span>
            </div>
            <input
              type="range"
              min="0.1"
              max="0.9"
              step="0.05"
              value={layaThreshold}
              onChange={(e) => setLayaThreshold(parseFloat(e.target.value))}
              className="w-full"
            />
            <div className="flex justify-between text-[11px] text-slate-500 dark:text-slate-400">
              <span>0.10 (Flag more subtle issues)</span>
              <span>0.90 (Only high-certainty flaws)</span>
            </div>
          </div>
        )}
      </div>

      {/* Save Button */}
      <div className="flex justify-end pt-1">
        <button
          type="button"
          disabled={isSaving}
          onClick={handleSave}
          className="inline-flex items-center gap-2 py-2.5 px-6 bg-gradient-to-r from-teal-600 to-cyan-600 hover:from-teal-500 hover:to-cyan-500 text-white font-semibold rounded-xl text-xs shadow-md shadow-teal-500/20 transition disabled:opacity-50"
        >
          <Save className="w-4 h-4" />
          {isSaving ? 'Saving...' : 'Save & Apply Settings'}
        </button>
      </div>
    </div>
  )
}

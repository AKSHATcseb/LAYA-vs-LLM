import React from 'react'
import {
  Zap,
  Layers,
  BarChart3,
  Settings as SettingsIcon,
  Moon,
  Sun,
  AlertCircle,
} from 'lucide-react'
import { SettingsState } from '../types'

export type TabType = 'analyse' | 'benchmarks' | 'batch' | 'settings'

interface HeaderProps {
  currentTab: TabType
  onTabChange: (tab: TabType) => void
  isDark: boolean
  onToggleTheme: () => void
  settings: SettingsState | null
  backendOnline: boolean
}

export const Header: React.FC<HeaderProps> = ({
  currentTab,
  onTabChange,
  isDark,
  onToggleTheme,
  settings,
  backendOnline,
}) => {
  const tabs = [
    { id: 'analyse' as TabType, label: 'Live Compare', icon: Zap },
    { id: 'batch' as TabType, label: 'Batch SRS', icon: Layers },
    { id: 'benchmarks' as TabType, label: 'Benchmarks', icon: BarChart3 },
    { id: 'settings' as TabType, label: 'Settings', icon: SettingsIcon },
  ]

  const providerLabel = settings
    ? `${settings.provider.charAt(0).toUpperCase() + settings.provider.slice(1)} · ${settings.model}`
    : null

  return (
    <header className="sticky top-0 z-40 glass shadow-[0_1px_20px_-6px_rgba(15,23,42,0.08)] dark:shadow-[0_1px_24px_-6px_rgba(0,0,0,0.45)]">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16 gap-4">
          {/* Brand Identity */}
          <div className="flex items-center gap-3 shrink-0">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 via-teal-600 to-cyan-600 text-white font-display font-bold text-sm tracking-tight shadow-md shadow-teal-500/20 ring-1 ring-white/20">
              SQ
            </div>
            <div className="hidden sm:block">
              <div className="flex items-center gap-2">
                <span className="font-display font-bold text-[15px] tracking-tight text-slate-900 dark:text-white">
                  SQAM Quality Lab
                </span>
                <span className="text-[10px] font-semibold tracking-wide px-2 py-0.5 rounded-full bg-teal-50 text-teal-700 dark:bg-teal-950/70 dark:text-teal-300 border border-teal-200/70 dark:border-teal-800/60">
                  LLM vs LAYA
                </span>
              </div>
              <p className="text-[11px] text-slate-500 dark:text-slate-400">
                Simple Requirement Quality Checker & Enhancer
              </p>
            </div>
          </div>

          {/* Segmented Navigation */}
          <nav
            aria-label="Primary Navigation"
            className="hidden md:flex items-center bg-slate-100/90 dark:bg-slate-900/90 border border-slate-200/70 dark:border-slate-800 rounded-xl p-1 gap-1"
          >
            {tabs.map((tab) => {
              const Icon = tab.icon
              const active = currentTab === tab.id
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onTabChange(tab.id)}
                  className={`flex items-center gap-1.5 px-3.5 py-1.5 rounded-lg text-xs font-semibold transition-all duration-200 select-none ${
                    active
                      ? 'bg-white dark:bg-slate-800 text-teal-700 dark:text-teal-300 shadow-sm ring-1 ring-slate-200/70 dark:ring-slate-700/70'
                      : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-100 hover:bg-white/60 dark:hover:bg-slate-800/50'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${active ? 'text-teal-600 dark:text-teal-400' : 'opacity-75'}`} />
                  {tab.label}
                </button>
              )
            })}
          </nav>

          {/* Right Utilities */}
          <div className="flex items-center gap-2 shrink-0">
            {/* Engine Status Pill */}
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium border transition-colors ${
                backendOnline
                  ? 'bg-emerald-50/90 text-emerald-700 border-emerald-200/70 dark:bg-emerald-950/40 dark:text-emerald-300 dark:border-emerald-800/50'
                  : 'bg-rose-50/90 text-rose-700 border-rose-200/70 dark:bg-rose-950/40 dark:text-rose-300 dark:border-rose-800/50'
              }`}
              title={backendOnline ? 'Backend API is connected and ready' : 'Backend API is offline'}
            >
              {backendOnline ? (
                <>
                  <span className="relative flex h-2 w-2">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                  </span>
                  <span className="hidden sm:inline">Ready</span>
                </>
              ) : (
                <>
                  <AlertCircle className="w-3 h-3 text-rose-500" />
                  <span className="hidden sm:inline">Offline</span>
                </>
              )}
            </div>

            {/* Active Model Pill */}
            {providerLabel && (
              <button
                type="button"
                onClick={() => onTabChange('settings')}
                title="Click to configure AI provider and model"
                className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium bg-slate-100/90 dark:bg-slate-800/70 text-slate-600 dark:text-slate-300 border border-slate-200/70 dark:border-slate-700/70 hover:border-teal-300 dark:hover:border-teal-700 transition"
              >
                <span className="w-1.5 h-1.5 rounded-full bg-teal-500"></span>
                <span className="max-w-[175px] truncate">{providerLabel}</span>
              </button>
            )}

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label="Toggle Dark Mode"
              className="p-2 rounded-xl text-slate-500 hover:text-slate-800 dark:text-slate-400 dark:hover:text-slate-100 hover:bg-slate-100 dark:hover:bg-slate-800/70 border border-transparent hover:border-slate-200/70 dark:hover:border-slate-700/70 transition-all duration-200"
            >
              {isDark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Mobile Navigation */}
        <div className="flex md:hidden overflow-x-auto pb-2.5 pt-1 gap-1.5 -mx-1">
          {tabs.map((tab) => {
            const Icon = tab.icon
            const active = currentTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`flex shrink-0 items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-semibold whitespace-nowrap transition-all ${
                  active
                    ? 'bg-teal-50 text-teal-700 dark:bg-teal-950/70 dark:text-teal-300 border border-teal-200/70 dark:border-teal-800/60 shadow-2xs'
                    : 'text-slate-500 dark:text-slate-400 hover:bg-slate-100 dark:hover:bg-slate-800/50'
                }`}
              >
                <Icon className="w-3.5 h-3.5" />
                {tab.label}
              </button>
            )
          })}
        </div>
      </div>
    </header>
  )
}

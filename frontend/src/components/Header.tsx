import React from 'react'
import {
  Zap,
  Layers,
  BarChart3,
  Settings as SettingsIcon,
  Moon,
  Sun,
  CheckCircle2,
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
    { id: 'benchmarks' as TabType, label: 'Benchmarks & Latency', icon: BarChart3 },
    { id: 'settings' as TabType, label: 'Settings', icon: SettingsIcon },
  ]

  return (
    <header className="sticky top-0 z-40 glass shadow-glass dark:shadow-glass-dark py-2">
      <div className="max-w-7xl mx-auto px-4 sm:px-6 lg:px-8">
        <div className="flex items-center justify-between h-16">
          {/* Logo & Title */}
          <div className="flex items-center gap-3">
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-gradient-to-br from-teal-500 to-cyan-600 text-white font-bold text-sm tracking-wider shadow-md shadow-teal-500/25">
              SQ
            </div>
            <div className="hidden sm:block">
              <div className="flex items-center gap-2">
                <span className="font-bold text-[15px] tracking-tight text-slate-900 dark:text-white">
                  SQAM Quality Lab
                </span>
                <span className="text-[9px] uppercase font-bold tracking-widest px-1.5 py-0.5 rounded-md bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-400 border border-teal-200/60 dark:border-teal-800/60">
                  LLM vs LAYA
                </span>
              </div>
              <p className="text-[11px] text-slate-400 dark:text-slate-500 font-medium">
                Comparative Requirement Quality Evaluator
              </p>
            </div>
          </div>

          {/* Navigation Tabs */}
          <nav className="hidden md:flex items-center bg-slate-100/80 dark:bg-slate-800/50 rounded-xl p-1 gap-0.5">
            {tabs.map((tab) => {
              const Icon = tab.icon
              const active = currentTab === tab.id
              return (
                <button
                  key={tab.id}
                  type="button"
                  onClick={() => onTabChange(tab.id)}
                  className={`flex items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium transition-all duration-200 select-none ${
                    active
                      ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                      : 'text-slate-500 dark:text-slate-400 hover:text-slate-800 dark:hover:text-slate-200 hover:bg-white/50 dark:hover:bg-slate-700/50'
                  }`}
                >
                  <Icon className={`w-3.5 h-3.5 ${active ? 'text-teal-600 dark:text-teal-400' : ''}`} />
                  {tab.label}
                </button>
              )
            })}
          </nav>

          {/* Right Utilities */}
          <div className="flex items-center gap-2">
            {/* Backend Status */}
            <div
              className={`flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-medium transition-colors ${
                backendOnline
                  ? 'bg-emerald-50 text-emerald-700 dark:bg-emerald-950/40 dark:text-emerald-400'
                  : 'bg-rose-50 text-rose-700 dark:bg-rose-950/40 dark:text-rose-400'
              }`}
              title={backendOnline ? 'FastAPI Backend Online' : 'FastAPI Backend Offline'}
            >
              {backendOnline ? (
                <>
                  <span className="relative flex h-2 w-2">
                    <span className="animate-ping absolute inline-flex h-full w-full rounded-full bg-emerald-400 opacity-75"></span>
                    <span className="relative inline-flex rounded-full h-2 w-2 bg-emerald-500"></span>
                  </span>
                  <span className="hidden sm:inline">Online</span>
                </>
              ) : (
                <>
                  <AlertCircle className="w-3 h-3 text-rose-500" />
                  <span className="hidden sm:inline">Offline</span>
                </>
              )}
            </div>

            {/* Provider Pill */}
            {settings && (
              <span className="hidden lg:inline-flex items-center gap-1.5 px-2.5 py-1 rounded-full text-[11px] font-mono font-medium bg-slate-100/80 dark:bg-slate-800/50 text-slate-600 dark:text-slate-400 border border-slate-200/60 dark:border-slate-700/60">
                <span className="w-1.5 h-1.5 rounded-full bg-teal-500"></span>
                {settings.provider.toUpperCase()} · {settings.model}
              </span>
            )}

            {/* Theme Toggle */}
            <button
              type="button"
              onClick={onToggleTheme}
              aria-label="Toggle Dark Mode"
              className="p-2 rounded-xl text-slate-400 hover:text-slate-700 dark:hover:text-slate-200 hover:bg-slate-100/80 dark:hover:bg-slate-800/50 transition-all duration-200"
            >
              {isDark ? <Sun className="w-4 h-4 text-amber-400" /> : <Moon className="w-4 h-4" />}
            </button>
          </div>
        </div>

        {/* Mobile Navigation */}
        <div className="flex md:hidden overflow-x-auto py-2 gap-1 -mx-1">
          {tabs.map((tab) => {
            const Icon = tab.icon
            const active = currentTab === tab.id
            return (
              <button
                key={tab.id}
                type="button"
                onClick={() => onTabChange(tab.id)}
                className={`flex shrink-0 items-center gap-1.5 px-3 py-1.5 rounded-lg text-xs font-medium whitespace-nowrap transition-all ${
                  active
                    ? 'bg-teal-50 text-teal-700 dark:bg-teal-950/60 dark:text-teal-300 shadow-sm'
                    : 'text-slate-500 dark:text-slate-400'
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

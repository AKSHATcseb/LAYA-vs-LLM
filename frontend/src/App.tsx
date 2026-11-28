import React, { useState, useEffect } from 'react'
import { Header, TabType } from './components/Header'
import { AnalyseScreen } from './screens/AnalyseScreen'
import { BatchScreen } from './screens/BatchScreen'
import { EvaluationScreen } from './screens/EvaluationScreen'
import { SettingsScreen } from './screens/SettingsScreen'
import { SettingsState } from './types'
import { api } from './api'

export function App() {
  const [currentTab, setCurrentTab] = useState<TabType>('analyse')
  const [isDark, setIsDark] = useState<boolean>(() => {
    if (typeof window !== 'undefined') {
      const saved = localStorage.getItem('sqam-theme')
      if (saved) return saved === 'dark'
      return window.matchMedia('(prefers-color-scheme: dark)').matches
    }
    return false
  })

  const [settings, setSettings] = useState<SettingsState | null>(null)
  const [backendOnline, setBackendOnline] = useState<boolean>(false)

  useEffect(() => {
    if (isDark) {
      document.documentElement.classList.add('dark')
      localStorage.setItem('sqam-theme', 'dark')
    } else {
      document.documentElement.classList.remove('dark')
      localStorage.setItem('sqam-theme', 'light')
    }
  }, [isDark])

  useEffect(() => {
    const checkBackend = async () => {
      try {
        const s = await api.getSettings()
        try {
          const savedRaw = localStorage.getItem('sqam_user_settings')
          if (savedRaw) {
            const saved = JSON.parse(savedRaw)
            const customLayaUrl = typeof saved.laya_base_url === 'string' ? saved.laya_base_url.trim() : ''
            setSettings({
              ...s,
              provider: saved.provider ?? s.provider,
              model: saved.model ?? s.model,
              temperature: saved.temperature ?? s.temperature,
              judge: saved.judge ?? s.judge,
              laya_threshold: saved.laya_threshold ?? s.laya_threshold,
              laya_base_url: customLayaUrl || undefined,
              laya_api_key: typeof saved.laya_api_key === 'string' ? saved.laya_api_key : undefined,
              laya_available: s.laya_available || Boolean(customLayaUrl),
              laya_mode: s.laya_available ? s.laya_mode : customLayaUrl ? 'remote_custom' : s.laya_mode,
            })
          } else {
            setSettings(s)
          }
        } catch {
          setSettings(s)
        }
        setBackendOnline(true)
      } catch {
        setBackendOnline(false)
      }
    }
    checkBackend()
    const interval = setInterval(checkBackend, 10000)
    return () => clearInterval(interval)
  }, [])

  return (
    <div className="min-h-screen flex flex-col font-sans">
      <Header
        currentTab={currentTab}
        onTabChange={(tab) => setCurrentTab(tab)}
        isDark={isDark}
        onToggleTheme={() => setIsDark(!isDark)}
        settings={settings}
        backendOnline={backendOnline}
      />

      <main className="flex-1 pb-8">
        <div className="animate-fade-in">
          {currentTab === 'analyse' && <AnalyseScreen settings={settings} />}
          {currentTab === 'benchmarks' && <EvaluationScreen settings={settings} />}
          {currentTab === 'batch' && <BatchScreen settings={settings} />}
          {currentTab === 'settings' && (
            <SettingsScreen
              settings={settings}
              onSettingsUpdated={(updated) => setSettings(updated)}
            />
          )}
        </div>
      </main>

      <footer className="border-t border-slate-200/70 dark:border-slate-800/70 py-6 text-center">
        <p className="text-xs text-slate-500 dark:text-slate-400 tracking-wide">
          <span className="font-display font-semibold text-slate-700 dark:text-slate-300">SQAM Quality Lab</span>
          <span className="mx-2 text-slate-300 dark:text-slate-700">·</span>
          Aligned with ISO/IEC/IEEE 29148
          <span className="mx-2 text-slate-300 dark:text-slate-700">·</span>
          5-Step Quality &amp; Verification Pipeline
        </p>
      </footer>
    </div>
  )
}

export default App

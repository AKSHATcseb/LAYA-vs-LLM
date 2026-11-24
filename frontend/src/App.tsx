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
        setSettings(s)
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

      <footer className="border-t border-slate-200/60 dark:border-slate-800/60 py-5 text-center">
        <p className="text-xs text-slate-400 dark:text-slate-500 tracking-wide">
          <span className="font-semibold text-slate-500 dark:text-slate-400">SQAM Quality Analyzer</span>
          <span className="mx-2 text-slate-300 dark:text-slate-700">·</span>
          ISO/IEC/IEEE 29148:2018 & IEEE 830
          <span className="mx-2 text-slate-300 dark:text-slate-700">·</span>
          5-Layer AI Pipeline
        </p>
      </footer>
    </div>
  )
}

export default App

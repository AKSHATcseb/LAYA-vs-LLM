import React, { useState } from 'react'
import { Split, AlignLeft } from 'lucide-react'

interface DiffViewProps {
  original: string
  refined: string
  diffMarkup?: string | null
}

export interface DiffToken {
  type: 'equal' | 'delete' | 'insert'
  text: string
}

export function parseDiffMarkup(markup: string): DiffToken[] {
  const tokens: DiffToken[] = []
  // Matches [-deleted text-] and [+inserted text+]
  const regex = /(\[-\s*[\s\S]*?\s*-\]|\[\+\s*[\s\S]*?\s*\+\])/g
  let lastIdx = 0
  let match: RegExpExecArray | null

  while ((match = regex.exec(markup)) !== null) {
    if (match.index > lastIdx) {
      tokens.push({
        type: 'equal',
        text: markup.substring(lastIdx, match.index),
      })
    }
    const tokenStr = match[0]
    if (tokenStr.startsWith('[-')) {
      tokens.push({
        type: 'delete',
        text: tokenStr.slice(2, -2).trim(),
      })
    } else if (tokenStr.startsWith('[+')) {
      tokens.push({
        type: 'insert',
        text: tokenStr.slice(2, -2).trim(),
      })
    }
    lastIdx = regex.lastIndex
  }

  if (lastIdx < markup.length) {
    tokens.push({
      type: 'equal',
      text: markup.substring(lastIdx),
    })
  }
  return tokens
}

// Fallback naive word-by-word diff if markup is absent
export function computeNaiveWordDiff(orig: string, ref: string): DiffToken[] {
  const origWords = orig.trim().split(/\s+/)
  const refWords = ref.trim().split(/\s+/)
  const tokens: DiffToken[] = []

  let i = 0
  let j = 0

  while (i < origWords.length || j < refWords.length) {
    if (i < origWords.length && j < refWords.length && origWords[i] === refWords[j]) {
      tokens.push({ type: 'equal', text: origWords[i] + ' ' })
      i++
      j++
    } else {
      if (i < origWords.length) {
        tokens.push({ type: 'delete', text: origWords[i] + ' ' })
        i++
      }
      if (j < refWords.length) {
        tokens.push({ type: 'insert', text: refWords[j] + ' ' })
        j++
      }
    }
  }
  return tokens
}

export const DiffView: React.FC<DiffViewProps> = ({ original, refined, diffMarkup }) => {
  const [viewMode, setViewMode] = useState<'inline' | 'split'>('inline')

  const tokens = diffMarkup ? parseDiffMarkup(diffMarkup) : computeNaiveWordDiff(original, refined)
  const changeCount = tokens.filter((t) => t.type !== 'equal').length

  return (
    <div className="rounded-2xl border border-slate-200/80 dark:border-slate-800 bg-white dark:bg-slate-900 overflow-hidden shadow-2xs">
      {/* Toolbar */}
      <div className="flex flex-wrap items-center justify-between gap-2 px-4 py-3 bg-slate-50/80 dark:bg-slate-950/60 border-b border-slate-100 dark:border-slate-800">
        <div className="flex items-center gap-2.5">
          <span className="text-xs font-semibold text-slate-700 dark:text-slate-200">
            Word-Level Specification Diff
          </span>
          <span className="text-[11px] font-medium px-2 py-0.5 rounded-full bg-slate-200/70 dark:bg-slate-800 text-slate-600 dark:text-slate-300 tabular-nums">
            {changeCount} {changeCount === 1 ? 'change' : 'changes'}
          </span>
        </div>

        <div className="flex items-center p-0.5 rounded-xl bg-slate-200/70 dark:bg-slate-800 text-xs">
          <button
            type="button"
            onClick={() => setViewMode('inline')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-lg font-medium transition-all duration-150 ${
              viewMode === 'inline'
                ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            <AlignLeft className="w-3.5 h-3.5" />
            Inline Diff
          </button>
          <button
            type="button"
            onClick={() => setViewMode('split')}
            className={`flex items-center gap-1.5 px-3 py-1 rounded-lg font-medium transition-all duration-150 ${
              viewMode === 'split'
                ? 'bg-white dark:bg-slate-700 text-teal-700 dark:text-teal-300 shadow-sm'
                : 'text-slate-600 dark:text-slate-400 hover:text-slate-900 dark:hover:text-slate-200'
            }`}
          >
            <Split className="w-3.5 h-3.5" />
            Side-by-Side
          </button>
        </div>
      </div>

      {/* Diff Body */}
      <div className="p-4 sm:p-5">
        {viewMode === 'inline' ? (
          <div className="space-y-2.5">
            <div className="p-4 bg-slate-50/70 dark:bg-slate-950/60 rounded-xl text-sm leading-relaxed border border-slate-200/60 dark:border-slate-800/70">
              {tokens.map((token, idx) => {
                if (token.type === 'delete') {
                  return (
                    <span
                      key={idx}
                      className="inline-block bg-rose-100/90 text-rose-800 dark:bg-rose-950/70 dark:text-rose-300 line-through rounded-md px-1.5 py-0.5 mx-0.5 border border-rose-200/80 dark:border-rose-900/60 font-medium"
                    >
                      {token.text}
                    </span>
                  )
                }
                if (token.type === 'insert') {
                  return (
                    <span
                      key={idx}
                      className="inline-block bg-emerald-100/90 text-emerald-800 dark:bg-emerald-950/70 dark:text-emerald-300 rounded-md px-1.5 py-0.5 mx-0.5 border border-emerald-200/80 dark:border-emerald-900/60 font-semibold"
                    >
                      {token.text}
                    </span>
                  )
                }
                return (
                  <span key={idx} className="text-slate-700 dark:text-slate-200">
                    {token.text}
                  </span>
                )
              })}
            </div>
            <div className="flex items-center gap-4 text-[11px] text-slate-500 dark:text-slate-400 px-1">
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-rose-200 dark:bg-rose-900 border border-rose-300 dark:border-rose-700" />
                Removed vague wording
              </span>
              <span className="inline-flex items-center gap-1.5">
                <span className="w-2.5 h-2.5 rounded-sm bg-emerald-200 dark:bg-emerald-900 border border-emerald-300 dark:border-emerald-700" />
                Added measurable wording
              </span>
            </div>
          </div>
        ) : (
          <div className="grid grid-cols-1 md:grid-cols-2 gap-4 text-sm">
            <div className="p-4 bg-rose-50/40 dark:bg-rose-950/20 rounded-xl border border-rose-200/70 dark:border-rose-900/40 space-y-2">
              <div className="text-xs font-semibold text-rose-700 dark:text-rose-400 flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-rose-500"></span>
                Original Requirement (Version N)
              </div>
              <p className="text-slate-800 dark:text-slate-200 leading-relaxed">
                {original}
              </p>
            </div>
            <div className="p-4 bg-emerald-50/40 dark:bg-emerald-950/20 rounded-xl border border-emerald-200/70 dark:border-emerald-900/40 space-y-2">
              <div className="text-xs font-semibold text-emerald-700 dark:text-emerald-400 flex items-center gap-1.5">
                <span className="w-2 h-2 rounded-full bg-emerald-500"></span>
                Refined Specification
              </div>
              <p className="text-slate-900 dark:text-white leading-relaxed font-medium">
                {refined}
              </p>
            </div>
          </div>
        )}
      </div>
    </div>
  )
}

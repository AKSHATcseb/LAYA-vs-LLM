import React from 'react'
import { AttributeScore, QualityAttribute } from '../types'

interface RadarChartProps {
  scores: AttributeScore[]
  size?: number
}

const ATTRIBUTES_ORDER: QualityAttribute[] = [
  'Unambiguity',
  'Completeness',
  'Consistency',
  'Conformance',
  'Correctness',
  'Singularity',
  'Verifiability/Feasibility',
]

export const RadarChart: React.FC<RadarChartProps> = ({ scores, size = 290 }) => {
  const padding = 54
  const viewSize = size + padding * 2
  const center = viewSize / 2
  const radius = size * 0.38
  const angleStep = (Math.PI * 2) / ATTRIBUTES_ORDER.length

  const scoreMap = new Map<string, number>()
  scores.forEach((s) => scoreMap.set(s.attribute, s.score))

  const levels = [2, 4, 6, 8, 10]

  const getCoordinates = (index: number, value: number) => {
    const angle = index * angleStep - Math.PI / 2
    const r = (value / 10) * radius
    return {
      x: center + r * Math.cos(angle),
      y: center + r * Math.sin(angle),
    }
  }

  const dataPoints = ATTRIBUTES_ORDER.map((attr, idx) => {
    const val = scoreMap.get(attr) ?? 0
    return getCoordinates(idx, val)
  })

  const polygonPath = dataPoints.map((p) => `${p.x},${p.y}`).join(' ')
  const gradId = `radar-grad-${size}`

  const shortLabels: Record<QualityAttribute, string> = {
    Unambiguity: 'Clear',
    Completeness: 'Complete',
    Consistency: 'Consistent',
    Conformance: 'Standard',
    Correctness: 'Accurate',
    Singularity: 'Focused',
    'Verifiability/Feasibility': 'Testable',
  }

  return (
    <div className="flex flex-col items-center w-full">
      <svg
        viewBox={`0 0 ${viewSize} ${viewSize}`}
        className="w-full max-w-[320px] h-auto select-none overflow-visible"
        role="img"
        aria-label="7-dimension requirement quality chart"
      >
        <defs>
          <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="rgb(13, 148, 136)" stopOpacity="0.30" />
            <stop offset="100%" stopColor="rgb(6, 182, 212)" stopOpacity="0.16" />
          </linearGradient>
        </defs>

        {/* Concentric grid rings */}
        {levels.map((lvl) => {
          const pts = ATTRIBUTES_ORDER.map((_, i) => getCoordinates(i, lvl))
          const path = pts.map((p) => `${p.x},${p.y}`).join(' ')
          return (
            <polygon
              key={lvl}
              points={path}
              fill="none"
              stroke="currentColor"
              className="text-slate-200 dark:text-slate-700/60"
              strokeWidth={lvl === 10 ? '1.25' : '0.75'}
              strokeDasharray={lvl === 10 ? undefined : '3,3'}
              opacity={lvl === 10 ? 0.9 : 0.65}
            />
          )
        })}

        {/* Axis lines */}
        {ATTRIBUTES_ORDER.map((_, idx) => {
          const outer = getCoordinates(idx, 10)
          return (
            <line
              key={idx}
              x1={center}
              y1={center}
              x2={outer.x}
              y2={outer.y}
              stroke="currentColor"
              className="text-slate-200 dark:text-slate-700/60"
              strokeWidth="0.75"
            />
          )
        })}

        {/* Data polygon */}
        <polygon
          points={polygonPath}
          fill={`url(#${gradId})`}
          stroke="rgb(13, 148, 136)"
          className="dark:stroke-teal-400"
          strokeWidth="2.25"
          strokeLinejoin="round"
        />

        {/* Points & Labels */}
        {ATTRIBUTES_ORDER.map((attr, idx) => {
          const val = scoreMap.get(attr) ?? 0
          const pt = getCoordinates(idx, val)
          const labelPt = getCoordinates(idx, 12.1)
          const angle = idx * angleStep - Math.PI / 2
          const isLeft = Math.cos(angle) < -0.15
          const isRight = Math.cos(angle) > 0.15
          const textAnchor = isRight ? 'start' : isLeft ? 'end' : 'middle'

          const scoreColor =
            val >= 8
              ? 'fill-emerald-600 dark:fill-emerald-400'
              : val >= 5
              ? 'fill-amber-600 dark:fill-amber-400'
              : 'fill-rose-600 dark:fill-rose-400'

          return (
            <g key={attr}>
              <circle
                cx={pt.x}
                cy={pt.y}
                r="7"
                className="fill-teal-500/15 dark:fill-teal-400/15"
              />
              <circle
                cx={pt.x}
                cy={pt.y}
                r="4"
                className="fill-teal-600 dark:fill-teal-400 stroke-white dark:stroke-slate-900"
                strokeWidth="2"
              />
              <text
                x={pt.x}
                y={pt.y - 10}
                textAnchor="middle"
                className={`text-[10px] font-bold font-mono ${scoreColor}`}
              >
                {val.toFixed(1)}
              </text>
              <text
                x={labelPt.x}
                y={labelPt.y + 4}
                textAnchor={textAnchor}
                className="text-[11px] font-semibold fill-slate-600 dark:fill-slate-300"
              >
                {shortLabels[attr]}
              </text>
            </g>
          )
        })}

        <circle
          cx={center}
          cy={center}
          r="2.5"
          className="fill-slate-300 dark:fill-slate-600"
        />
      </svg>
    </div>
  )
}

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

export const RadarChart: React.FC<RadarChartProps> = ({ scores, size = 300 }) => {
  const center = size / 2
  const radius = size * 0.36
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

  // Create smooth path using polygon
  const polygonPath = dataPoints.map((p) => `${p.x},${p.y}`).join(' ')

  // Gradient ID
  const gradId = `radar-grad-${size}`

  const shortLabels: Record<QualityAttribute, string> = {
    Unambiguity: 'Unambiguous',
    Completeness: 'Complete',
    Consistency: 'Consistent',
    Conformance: 'Conformance',
    Correctness: 'Correct',
    Singularity: 'Singular',
    'Verifiability/Feasibility': 'Verifiable',
  }

  return (
    <div className="flex flex-col items-center">
      <svg width={size} height={size} className="overflow-visible select-none drop-shadow-sm">
        <defs>
          <linearGradient id={gradId} x1="0%" y1="0%" x2="100%" y2="100%">
            <stop offset="0%" stopColor="rgb(13, 148, 136)" stopOpacity="0.25" />
            <stop offset="100%" stopColor="rgb(6, 182, 212)" stopOpacity="0.15" />
          </linearGradient>
          <filter id="glow">
            <feGaussianBlur stdDeviation="2" result="coloredBlur"/>
            <feMerge>
              <feMergeNode in="coloredBlur"/>
              <feMergeNode in="SourceGraphic"/>
            </feMerge>
          </filter>
        </defs>

        {/* Concentric grid rings */}
        {levels.map((lvl) => {
          const pts = ATTRIBUTES_ORDER.map((_, i) => getCoordinates(i, lvl))
          const path = pts.map((p) => `${p.x},${p.y}`).join(' ')
          return (
            <g key={lvl}>
              <polygon
                points={path}
                fill="none"
                stroke="currentColor"
                className="text-slate-200 dark:text-slate-700/50"
                strokeWidth={lvl === 10 ? '1.5' : '0.75'}
                strokeDasharray={lvl === 10 ? undefined : '3,3'}
                opacity={lvl === 10 ? 1 : 0.6}
              />
            </g>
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
              className="text-slate-200 dark:text-slate-700/50"
              strokeWidth="0.75"
            />
          )
        })}

        {/* Data polygon with gradient fill */}
        <polygon
          points={polygonPath}
          fill={`url(#${gradId})`}
          stroke="rgb(13, 148, 136)"
          className="dark:stroke-teal-400"
          strokeWidth="2"
          strokeLinejoin="round"
          filter="url(#glow)"
        />

        {/* Points & Labels */}
        {ATTRIBUTES_ORDER.map((attr, idx) => {
          const val = scoreMap.get(attr) ?? 0
          const pt = getCoordinates(idx, val)
          const labelPt = getCoordinates(idx, 12.2)
          const angle = idx * angleStep - Math.PI / 2
          const isLeft = Math.cos(angle) < -0.1
          const isRight = Math.cos(angle) > 0.1
          const textAnchor = isRight ? 'start' : isLeft ? 'end' : 'middle'

          const scoreColor = val >= 8 ? 'fill-emerald-600 dark:fill-emerald-400' :
                            val >= 5 ? 'fill-amber-600 dark:fill-amber-400' :
                            'fill-rose-600 dark:fill-rose-400'

          return (
            <g key={attr}>
              {/* Outer glow on point */}
              <circle
                cx={pt.x}
                cy={pt.y}
                r="7"
                className="fill-teal-500/10 dark:fill-teal-400/10"
              />
              {/* Point dot */}
              <circle
                cx={pt.x}
                cy={pt.y}
                r="4"
                className="fill-teal-600 dark:fill-teal-400"
                stroke="white"
                strokeWidth="2"
              />
              {/* Score value */}
              <text
                x={pt.x}
                y={pt.y - 10}
                textAnchor="middle"
                className={`text-[10px] font-bold font-mono ${scoreColor}`}
              >
                {val.toFixed(1)}
              </text>
              {/* Axis label */}
              <text
                x={labelPt.x}
                y={labelPt.y + 4}
                textAnchor={textAnchor}
                className="text-[11px] font-medium fill-slate-600 dark:fill-slate-400"
              >
                {shortLabels[attr]}
              </text>
            </g>
          )
        })}

        {/* Center dot */}
        <circle
          cx={center}
          cy={center}
          r="2"
          className="fill-slate-300 dark:fill-slate-600"
        />
      </svg>
    </div>
  )
}

import { QualityAttribute, ValidationVerdict, HumanDecisionStatus } from '../types'

export interface AttributePlainInfo {
  friendlyName: string
  technicalName: QualityAttribute
  question: string
  shortHint: string
}

export const ATTRIBUTE_INFO: Record<QualityAttribute, AttributePlainInfo> = {
  Unambiguity: {
    friendlyName: 'Clear & Specific',
    technicalName: 'Unambiguity',
    question: 'Can this be read in only one way?',
    shortHint: 'Avoids vague words like "quickly" or "adequate"',
  },
  Completeness: {
    friendlyName: 'Complete Details',
    technicalName: 'Completeness',
    question: 'Are all conditions and outcomes stated?',
    shortHint: 'No missing triggers, limits, or edge cases',
  },
  Consistency: {
    friendlyName: 'Consistent Terms',
    technicalName: 'Consistency',
    question: 'Does it match the rest of the document?',
    shortHint: 'Uses the same terminology without contradictions',
  },
  Conformance: {
    friendlyName: 'Standard Format',
    technicalName: 'Conformance',
    question: 'Does it follow standard phrasing?',
    shortHint: 'Uses formal requirement structure ("shall")',
  },
  Correctness: {
    friendlyName: 'Accurate Logic',
    technicalName: 'Correctness',
    question: 'Does it reflect real system behavior?',
    shortHint: 'Facts, units, and domain logic are sound',
  },
  Singularity: {
    friendlyName: 'One Goal Only',
    technicalName: 'Singularity',
    question: 'Does it ask for just one thing?',
    shortHint: 'Not bundled with unrelated "and also" actions',
  },
  'Verifiability/Feasibility': {
    friendlyName: 'Testable & Realistic',
    technicalName: 'Verifiability/Feasibility',
    question: 'Can QA objectively test pass or fail?',
    shortHint: 'Includes measurable numbers or clear criteria',
  },
}

export function getAttributeInfo(attr: QualityAttribute | string): AttributePlainInfo {
  if (attr in ATTRIBUTE_INFO) {
    return ATTRIBUTE_INFO[attr as QualityAttribute]
  }
  return {
    friendlyName: attr,
    technicalName: attr as QualityAttribute,
    question: 'Quality check',
    shortHint: '',
  }
}

export function getScoreRating(score: number): {
  label: string
  tone: 'emerald' | 'amber' | 'rose'
  summary: string
} {
  if (score >= 8.0) {
    return {
      label: 'Strong',
      tone: 'emerald',
      summary: 'Clear, testable, and ready for engineering.',
    }
  }
  if (score >= 5.5) {
    return {
      label: 'Fair',
      tone: 'amber',
      summary: 'Good foundation, but a few terms can be sharper.',
    }
  }
  return {
    label: 'Needs Work',
    tone: 'rose',
    summary: 'Contains vague or bundled phrasing that may cause confusion.',
  }
}

export function getVerdictLabel(verdict?: ValidationVerdict | null): {
  label: string
  description: string
  isPositive: boolean
} {
  if (verdict === 'validated') {
    return {
      label: 'Safety Check Passed',
      description: 'Verified that the rewrite fixes the issue without changing your intent.',
      isPositive: true,
    }
  }
  if (verdict === 'needs_human_attention') {
    return {
      label: 'Needs Human Review',
      description: 'The automated check wants a person to double-check before approving.',
      isPositive: false,
    }
  }
  return {
    label: 'Flagged by Safety Check',
    description: 'The safety check detected an unverified assumption or remaining ambiguity.',
    isPositive: false,
  }
}

export function getDecisionLabel(status: HumanDecisionStatus): string {
  switch (status) {
    case 'accepted':
      return 'Accepted'
    case 'rejected':
      return 'Kept Original'
    case 'edited_by_human':
      return 'Edited by You'
    default:
      return 'Awaiting Review'
  }
}

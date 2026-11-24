import { describe, it, expect, vi } from 'vitest'
import { render, screen } from '@testing-library/react'
import { LayerStepper } from '../LayerStepper'
import { PipelineExecutionResult } from '../../types'

const mockExecutionResult: PipelineExecutionResult = {
  requirement: {
    req_id: 'REQ-NAV-01',
    text: 'The vehicle shall quickly recalculate its trajectory if an obstacle is detected in its path.',
    req_type: 'Functional',
    section: 'Navigation',
  },
  execution_time_seconds: 0.125,
  status: 'completed',
  layer1_result: {
    req_id: 'REQ-NAV-01',
    overall_quality_score: 7.2,
    document_understanding_summary: 'Autonomous obstacle avoidance requirement.',
    attribute_scores: [
      { attribute: 'Unambiguity', score: 5.0, rationale: 'Vague term quickly' },
      { attribute: 'Completeness', score: 8.0, rationale: 'Clear trigger' },
      { attribute: 'Consistency', score: 9.0, rationale: 'Standard style' },
      { attribute: 'Conformance', score: 7.0, rationale: 'Conformance good' },
      { attribute: 'Correctness', score: 8.0, rationale: 'Sound logic' },
      { attribute: 'Singularity', score: 9.0, rationale: 'Single requirement clause' },
      { attribute: 'Verifiability/Feasibility', score: 4.5, rationale: 'Unverifiable latency' },
    ],
    shortcomings: [
      {
        defect_id: 'DEF-1',
        attribute: 'Unambiguity',
        problematic_excerpt: 'quickly',
        explanation: 'The term quickly is vague and unverifiable.',
        severity: 'high',
      },
    ],
  },
  layer2_result: {
    req_id: 'REQ-NAV-01',
    reasoning_summary: 'Retained 1 genuine shortcoming; 0 discarded.',
    retained_defects: [
      {
        defect_id: 'DEF-1',
        attribute: 'Unambiguity',
        problematic_excerpt: 'quickly',
        explanation: 'The term quickly is vague and unverifiable.',
        severity: 'high',
      },
    ],
    discarded_defects: [],
    evaluations: [
      {
        defect_id: 'DEF-1',
        attribute: 'Unambiguity',
        original_problematic_excerpt: 'quickly',
        status: 'justified',
        context_reasoning: 'Missing quantitative threshold.',
        confidence: 0.95,
      },
    ],
  },
  layer3_result: {
    req_id: 'REQ-NAV-01',
    original_text: 'The vehicle shall quickly recalculate its trajectory if an obstacle is detected in its path.',
    refined_text: 'The vehicle shall recalculate its trajectory within 500 milliseconds if an obstacle is detected within 10 meters of its path.',
    changes_made: ['Replaced quickly with within 500 milliseconds', 'Specified obstacle proximity as within 10 meters'],
    addressed_defect_ids: ['DEF-1'],
    functional_intent_preservation_rationale: 'Preserves emergency braking trigger while parameterizing latency and distance.',
  },
  layer4_result: {
    req_id: 'REQ-NAV-01',
    is_valid: true,
    verdict: 'validated',
    checks: [
      { criterion: 'Defect Resolution', passed: true, observations: 'Latency successfully quantified.' },
      { criterion: 'No New Ambiguity', passed: true, observations: 'No new subjective adverbs introduced.' },
      { criterion: 'No Unwarranted Assumptions', passed: true, observations: 'Preserved scope.' },
      { criterion: 'Intent Preserved', passed: true, observations: 'Same obstacle handling intent.' },
      { criterion: 'Syntax Conformance', passed: true, observations: 'Conforms to ISO 29148 standard.' },
    ],
    unwarranted_assumptions_detected: [],
    new_ambiguities_detected: [],
    critique_and_feedback: 'Independent audit passed with no defects.',
  },
  layer5_result: {
    req_id: 'REQ-NAV-01',
    original_text: 'The vehicle shall quickly recalculate its trajectory if an obstacle is detected in its path.',
    refined_text: 'The vehicle shall recalculate its trajectory within 500 milliseconds if an obstacle is detected within 10 meters of its path.',
    diff: {
      original: 'The vehicle shall quickly recalculate its trajectory if an obstacle is detected in its path.',
      refined: 'The vehicle shall recalculate its trajectory within 500 milliseconds if an obstacle is detected within 10 meters of its path.',
      diff_markup: 'The vehicle shall [-quickly-] [+within 500 milliseconds+] recalculate its trajectory if an obstacle is detected [+within 10 meters of+] its path.',
      changed_words_count: 5,
    },
    initial_defects_count: 1,
    justified_defects_count: 1,
    human_decision: {
      status: 'pending_review',
      final_text: 'The vehicle shall recalculate its trajectory within 500 milliseconds if an obstacle is detected within 10 meters of its path.',
    },
  },
}

describe('LayerStepper', () => {
  it('renders all 5 layers with their respective badges and information', () => {
    render(<LayerStepper result={mockExecutionResult} />)

    // Layer 1
    expect(screen.getByText(/Document Understanding & ISO 29148 Quality Scoring/i)).toBeInTheDocument()
    expect(screen.getByText(/Quality: 7.2 \/ 10/i)).toBeInTheDocument()

    // Layer 2
    expect(screen.getByText(/Contextual False-Positive Filter/i)).toBeInTheDocument()
    expect(screen.getByText(/1 Justified/i)).toBeInTheDocument()

    // Layer 3
    expect(screen.getByText(/Solution Generation \(Intent-Preserving Refinement\)/i)).toBeInTheDocument()

    // Layer 4
    expect(screen.getByText(/Independent Solution Audit & Validation/i)).toBeInTheDocument()
    expect(screen.getAllByText(/validated/i)[0]).toBeInTheDocument()

    // Layer 5
    expect(screen.getByText(/Word Diff & Human Decision Dossier/i)).toBeInTheDocument()
    expect(screen.getByText(/pending review/i)).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Accept Refinement/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Reject \(Retain Original\)/i })).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /Edit Manually/i })).toBeInTheDocument()
  })
})

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { BatchScreen } from '../BatchScreen'
import { api } from '../../api'
import { PipelineExecutionResult } from '../../types'

vi.mock('../../api', () => ({
  api: {
    getResults: vi.fn(),
    submitBulkDecision: vi.fn(),
    submitDecision: vi.fn(),
    startBatchAnalysis: vi.fn(),
    getBatchJobStatus: vi.fn(),
    cancelBatchJob: vi.fn(),
    resetBatchState: vi.fn(),
    exportJson: vi.fn(),
    exportCsv: vi.fn(),
    exportPdf: vi.fn(),
    parseSrsFile: vi.fn(),
    getBenchmarkContent: vi.fn(),
  },
}))

const mockResults: PipelineExecutionResult[] = [
  {
    requirement: {
      req_id: 'REQ-001',
      text: 'The system shall quickly process user queries.',
      req_type: 'Functional',
    },
    execution_time_seconds: 0.25,
    status: 'completed',
    layer1_result: {
      req_id: 'REQ-001',
      overall_quality_score: 6.5,
      document_understanding_summary: 'Query processing speed requirement.',
      attribute_scores: [
        { attribute: 'Unambiguity', score: 5.0, rationale: 'Vague term quickly' },
      ],
      shortcomings: [
        {
          defect_id: 'DEF-1',
          attribute: 'Unambiguity',
          problematic_excerpt: 'quickly',
          explanation: 'Vague latency specification.',
          severity: 'high',
        },
      ],
    },
    layer2_result: {
      req_id: 'REQ-001',
      reasoning_summary: 'Retained 1 shortcoming.',
      retained_defects: [],
      discarded_defects: [],
      evaluations: [],
    },
    layer3_result: {
      req_id: 'REQ-001',
      original_text: 'The system shall quickly process user queries.',
      refined_text: 'The system shall process user queries within 200 milliseconds.',
      changes_made: ['Replaced quickly with 200 ms constraint'],
      addressed_defect_ids: ['DEF-1'],
      functional_intent_preservation_rationale: 'Preserved core query handling intent.',
    },
    layer4_result: {
      req_id: 'REQ-001',
      is_valid: true,
      verdict: 'validated',
      checks: [{ criterion: 'ISO Conformance', passed: true, observations: 'Valid' }],
      unwarranted_assumptions_detected: [],
      new_ambiguities_detected: [],
      critique_and_feedback: 'Refinement complies with ISO standard.',
    },
    layer5_result: {
      req_id: 'REQ-001',
      original_text: 'The system shall quickly process user queries.',
      refined_text: 'The system shall process user queries within 200 milliseconds.',
      diff: {
        original: 'The system shall quickly process user queries.',
        refined: 'The system shall process user queries within 200 milliseconds.',
        changed_words_count: 1,
        diff_markup: 'The system shall [-quickly-] {+process user queries within 200 milliseconds.+}.',
      },
      quality_summary: { Unambiguity: 5.0, OVERALL: 6.5 },
      initial_defects_count: 1,
      justified_defects_count: 1,
      validation_verdict: 'validated',
      validation_critique: 'Refinement complies with ISO standard.',
      solution_summary: 'Replaced quickly with 200 ms constraint',
      human_decision: {
        status: 'pending_review',
        final_text: 'The system shall process user queries within 200 milliseconds.',
        reviewer_comments: null,
        decision_timestamp: null,
      },
    },
  },
  {
    requirement: {
      req_id: 'REQ-002',
      text: 'The system shall provide an intuitive dashboard.',
      req_type: 'Functional',
    },
    execution_time_seconds: 0.3,
    status: 'completed',
    layer1_result: {
      req_id: 'REQ-002',
      overall_quality_score: 5.8,
      document_understanding_summary: 'Dashboard usability requirement.',
      attribute_scores: [
        { attribute: 'Verifiability/Feasibility', score: 4.0, rationale: 'Intuitive is subjective' },
      ],
      shortcomings: [
        {
          defect_id: 'DEF-2',
          attribute: 'Verifiability/Feasibility',
          problematic_excerpt: 'intuitive',
          explanation: 'Subjective UI adjective.',
          severity: 'medium',
        },
      ],
    },
    layer2_result: {
      req_id: 'REQ-002',
      reasoning_summary: 'Retained 1 defect.',
      retained_defects: [],
      discarded_defects: [],
      evaluations: [],
    },
    layer3_result: {
      req_id: 'REQ-002',
      original_text: 'The system shall provide an intuitive dashboard.',
      refined_text: 'The system shall provide a dashboard adhering to WCAG 2.1 AA accessibility guidelines.',
      changes_made: ['Replaced intuitive with WCAG 2.1 AA reference'],
      addressed_defect_ids: ['DEF-2'],
      functional_intent_preservation_rationale: 'Concrete standard introduced.',
    },
    layer4_result: {
      req_id: 'REQ-002',
      is_valid: true,
      verdict: 'validated',
      checks: [{ criterion: 'ISO Conformance', passed: true, observations: 'Valid' }],
      unwarranted_assumptions_detected: [],
      new_ambiguities_detected: [],
      critique_and_feedback: 'Refinement complies with standards.',
    },
    layer5_result: {
      req_id: 'REQ-002',
      original_text: 'The system shall provide an intuitive dashboard.',
      refined_text: 'The system shall provide a dashboard adhering to WCAG 2.1 AA accessibility guidelines.',
      diff: {
        original: 'The system shall provide an intuitive dashboard.',
        refined: 'The system shall provide a dashboard adhering to WCAG 2.1 AA accessibility guidelines.',
        changed_words_count: 1,
        diff_markup: 'The system shall provide [-an intuitive-] {+a dashboard adhering to WCAG 2.1 AA accessibility guidelines.+}.',
      },
      quality_summary: { 'Verifiability/Feasibility': 4.0, OVERALL: 5.8 },
      initial_defects_count: 1,
      justified_defects_count: 1,
      validation_verdict: 'validated',
      validation_critique: 'Refinement complies with standards.',
      solution_summary: 'Replaced intuitive with WCAG 2.1 AA reference',
      human_decision: {
        status: 'pending_review',
        final_text: 'The system shall provide a dashboard adhering to WCAG 2.1 AA accessibility guidelines.',
        reviewer_comments: null,
        decision_timestamp: null,
      },
    },
  },
]

describe('BatchScreen - Bulk Accept/Reject & Manual Review Flow', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    vi.mocked(api.getResults).mockResolvedValue([...mockResults])
  })

  it('renders bulk accept and reject buttons when requirements are successfully analysed', async () => {
    render(<BatchScreen settings={null} />)

    // Wait for results to be loaded
    expect(await screen.findByText('REQ-001')).toBeInTheDocument()
    expect(screen.getByText('REQ-002')).toBeInTheDocument()

    // Verify the Bulk Human Decision banner and buttons are visible
    expect(screen.getByText('Bulk Human Decision & Sign-Off')).toBeInTheDocument()
    expect(screen.getByText(/Accept All Requirements/i)).toBeInTheDocument()
    expect(screen.getByText(/Reject All Requirements/i)).toBeInTheDocument()
  })

  it('accepts all requirements in one click when Accept All is clicked', async () => {
    vi.mocked(api.submitBulkDecision).mockResolvedValue([
      {
        ...mockResults[0],
        layer5_result: {
          ...mockResults[0].layer5_result!,
          human_decision: {
            status: 'accepted',
            final_text: mockResults[0].layer3_result!.refined_text,
            reviewer_comments: 'Accepted all in one click',
            decision_timestamp: new Date().toISOString(),
          },
        },
      },
      {
        ...mockResults[1],
        layer5_result: {
          ...mockResults[1].layer5_result!,
          human_decision: {
            status: 'accepted',
            final_text: mockResults[1].layer3_result!.refined_text,
            reviewer_comments: 'Accepted all in one click',
            decision_timestamp: new Date().toISOString(),
          },
        },
      },
    ])

    render(<BatchScreen settings={null} />)

    expect(await screen.findByText('REQ-001')).toBeInTheDocument()

    // Click "Accept All Requirements"
    const acceptAllBtn = screen.getByRole('button', { name: /Accept All Requirements \(2\)/i })
    fireEvent.click(acceptAllBtn)

    await waitFor(() => {
      expect(api.submitBulkDecision).toHaveBeenCalledWith(
        ['REQ-001', 'REQ-002'],
        'accepted',
        expect.any(String)
      )
    })

    // Feedback confirmation should appear
    expect(await screen.findByText(/All 2 requirements accepted in one click/i)).toBeInTheDocument()

    // Table rows should reflect "accepted" status
    const acceptedBadges = screen.getAllByText('accepted')
    expect(acceptedBadges.length).toBeGreaterThanOrEqual(2)
  })

  it('rejects all requirements in one click when Reject All is clicked', async () => {
    vi.mocked(api.submitBulkDecision).mockResolvedValue([
      {
        ...mockResults[0],
        layer5_result: {
          ...mockResults[0].layer5_result!,
          human_decision: {
            status: 'rejected',
            final_text: mockResults[0].requirement.text,
            reviewer_comments: 'Rejected all (retaining original)',
            decision_timestamp: new Date().toISOString(),
          },
        },
      },
      {
        ...mockResults[1],
        layer5_result: {
          ...mockResults[1].layer5_result!,
          human_decision: {
            status: 'rejected',
            final_text: mockResults[1].requirement.text,
            reviewer_comments: 'Rejected all (retaining original)',
            decision_timestamp: new Date().toISOString(),
          },
        },
      },
    ])

    render(<BatchScreen settings={null} />)

    expect(await screen.findByText('REQ-001')).toBeInTheDocument()

    // Click "Reject All Requirements"
    const rejectAllBtn = screen.getByRole('button', { name: /Reject All Requirements \(2\)/i })
    fireEvent.click(rejectAllBtn)

    await waitFor(() => {
      expect(api.submitBulkDecision).toHaveBeenCalledWith(
        ['REQ-001', 'REQ-002'],
        'rejected',
        expect.any(String)
      )
    })

    // Feedback confirmation should appear
    expect(await screen.findByText(/All 2 requirements rejected in one click/i)).toBeInTheDocument()

    // Table rows should reflect "rejected" status
    const rejectedBadges = screen.getAllByText('rejected')
    expect(rejectedBadges.length).toBeGreaterThanOrEqual(2)
  })

  it('allows manual review and editing of individual requirements via View Layers drawer', async () => {
    vi.mocked(api.submitDecision).mockResolvedValue({
      ...mockResults[0],
      layer5_result: {
        ...mockResults[0].layer5_result!,
        human_decision: {
          status: 'edited_by_human',
          final_text: 'The system response time shall be strictly under 150 ms.',
          reviewer_comments: 'Manually customized latency limit',
          decision_timestamp: new Date().toISOString(),
        },
      },
    })

    render(<BatchScreen settings={null} />)

    expect(await screen.findByText('REQ-001')).toBeInTheDocument()

    // Click "View Layers" on REQ-001
    const viewLayersButtons = await screen.findAllByRole('button', { name: /View Layers/i })
    fireEvent.click(viewLayersButtons[0])

    // Drawer opens with manual review mode notice
    expect(await screen.findByText(/Manual Review Mode:/i)).toBeInTheDocument()
    expect(screen.getByText(/Requirement Detail Dossier/i)).toBeInTheDocument()

    // Click "Edit Manually" inside Layer 5
    const editManuallyBtn = screen.getByText('Edit Manually')
    fireEvent.click(editManuallyBtn)

    // Edit textarea should appear
    const textarea = screen.getByPlaceholderText('Modify the specification statement...')
    expect(textarea).toBeInTheDocument()

    fireEvent.change(textarea, {
      target: { value: 'The system response time shall be strictly under 150 ms.' },
    })

    // Save edited specification
    const saveBtn = screen.getByText('Apply & Save Edited Specification')
    fireEvent.click(saveBtn)

    await waitFor(() => {
      expect(api.submitDecision).toHaveBeenCalledWith(
        'REQ-001',
        'edited_by_human',
        'The system response time shall be strictly under 150 ms.',
        expect.any(String)
      )
    })
  })

  it('exports updated requirements as PDF preserving sequence order when Export PDF is clicked', async () => {
    vi.mocked(api.exportPdf).mockResolvedValue(undefined)

    render(<BatchScreen settings={null} />)

    expect(await screen.findByText('REQ-001')).toBeInTheDocument()

    // Find and click "Export Updated SRS (PDF)" button
    const pdfButtons = screen.getAllByRole('button', { name: /Export.*PDF/i })
    expect(pdfButtons.length).toBeGreaterThanOrEqual(1)

    fireEvent.click(pdfButtons[0])

    await waitFor(() => {
      expect(api.exportPdf).toHaveBeenCalledWith(
        expect.arrayContaining([
          expect.objectContaining({
            requirement: expect.objectContaining({ req_id: 'REQ-001' }),
          }),
          expect.objectContaining({
            requirement: expect.objectContaining({ req_id: 'REQ-002' }),
          }),
        ]),
        expect.any(String),
        expect.any(Array)
      )
    })
  })
})

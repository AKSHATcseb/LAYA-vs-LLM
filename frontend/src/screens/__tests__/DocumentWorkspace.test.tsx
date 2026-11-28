import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { BatchScreen } from '../BatchScreen'
import { api } from '../../api'
import { DocumentRequirement, SRSDocument } from '../../types'

vi.mock('../../api', () => {
  class MockApiError extends Error {
    status: number
    data?: any
    constructor(message: string, status: number, data?: any) {
      super(message)
      this.status = status
      this.data = data
    }
  }
  return {
    ApiError: MockApiError,
    api: {
      getDbHealth: vi.fn(),
      listDocuments: vi.fn(),
      getDocument: vi.fn(),
      deleteDocument: vi.fn(),
      createDocumentFromFile: vi.fn(),
      createDocumentFromRequirements: vi.fn(),
      analyzeDocumentRequirement: vi.fn(),
      submitDocumentDecision: vi.fn(),
      submitDocumentBulkDecision: vi.fn(),
      resetDocumentRequirement: vi.fn(),
      exportDocument: vi.fn(),
      getResults: vi.fn(),
      submitBulkDecision: vi.fn(),
      submitDecision: vi.fn(),
      exportJson: vi.fn(),
      exportCsv: vi.fn(),
      exportPdf: vi.fn(),
      parseSrsFile: vi.fn(),
      getBenchmarkContent: vi.fn(),
      resetBatchState: vi.fn(),
    },
  }
})

function makeRow(overrides: Partial<DocumentRequirement>): DocumentRequirement {
  return {
    id: 'row-uuid-1',
    document_id: 'doc-uuid-1',
    sequence_order: 0,
    req_id: 'REQ-001',
    text: 'The system shall authenticate users.',
    requirement_type: 'functional',
    section: '3.1',
    page: 1,
    analysis_status: 'queued',
    human_status: 'pending_review',
    final_text: 'The system shall authenticate users.',
    attempt_count: 0,
    ...overrides,
  }
}

const sampleCompletedRow = makeRow({
  id: 'row-uuid-1',
  sequence_order: 0,
  req_id: 'REQ-001',
  text: 'The system shall quickly log in.',
  analysis_status: 'completed',
  overall_score: 7.2,
  recommendation: 'ACCEPT_WITH_REVISION',
  layer1_output: {
    req_id: 'REQ-001',
    overall_quality_score: 7.2,
    attribute_scores: [{ attribute: 'Unambiguity', score: 6.0, rationale: 'Vague term' }],
    shortcomings: [
      {
        defect_id: 'D1',
        attribute: 'Unambiguity',
        problematic_excerpt: 'quickly',
        explanation: 'Unbounded latency',
        severity: 'medium',
      },
    ],
    document_understanding_summary: 'Auth speed check.',
  },
  layer2_output: {
    req_id: 'REQ-001',
    evaluations: [],
    retained_defects: [
      {
        defect_id: 'D1',
        attribute: 'Unambiguity',
        problematic_excerpt: 'quickly',
        explanation: 'Unbounded latency',
        severity: 'medium',
      },
    ],
    discarded_defects: [],
    reasoning_summary: 'Retained 1.',
  },
  layer3_output: {
    req_id: 'REQ-001',
    original_text: 'The system shall quickly log in.',
    refined_text: 'The system shall complete login within 500ms.',
    changes_made: ['Added 500ms bound'],
    addressed_defect_ids: ['D1'],
    functional_intent_preservation_rationale: 'Preserved auth intent.',
  },
  layer4_output: {
    req_id: 'REQ-001',
    is_valid: true,
    verdict: 'validated',
    checks: [{ criterion: 'ISO', passed: true, observations: 'OK' }],
    unwarranted_assumptions_detected: [],
    new_ambiguities_detected: [],
    critique_and_feedback: 'Looks good.',
  },
  final_text: 'The system shall complete login within 500ms.',
  attempt_count: 1,
})

const sampleQueuedRow2 = makeRow({
  id: 'row-uuid-2',
  sequence_order: 1,
  req_id: 'REQ-002',
  text: 'The system shall log out inactive sessions after 15 minutes.',
  analysis_status: 'queued',
})

const sampleQueuedRow3 = makeRow({
  id: 'row-uuid-3',
  sequence_order: 2,
  req_id: 'REQ-003',
  text: 'The system shall encrypt backups with AES-256.',
  requirement_type: 'non_functional',
  analysis_status: 'queued',
})

const baseDoc: SRSDocument = {
  id: 'doc-uuid-1',
  title: 'Persistent Workspace SRS',
  source_filename: 'samplesrs4.pdf',
  content_hash: 'deadbeef',
  total_requirements: 3,
  analyzed_count: 1,
  accepted_count: 0,
  rejected_count: 0,
  flagged_count: 0,
  requirements: [sampleCompletedRow, sampleQueuedRow2, sampleQueuedRow3],
}

describe('BatchScreen - Persistent Workspace & Concurrent Review Workflow', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
    vi.mocked(api.getDbHealth).mockResolvedValue({
      status: 'healthy',
      connected: true,
      dialect: 'sqlite',
    })
    vi.mocked(api.listDocuments).mockResolvedValue({
      documents: [
        { ...baseDoc, requirements: undefined },
        {
          ...baseDoc,
          id: 'doc-uuid-2',
          title: 'Second SRS Workspace',
          source_filename: 'second.pdf',
          requirements: undefined,
        },
      ],
      count: 2,
    })
    vi.mocked(api.getDocument).mockResolvedValue(baseDoc)
    vi.mocked(api.getResults).mockResolvedValue([])
  })

  it('restores active workspace from localStorage and shows DB dialect + Recent Workspaces', async () => {
    localStorage.setItem('sqam_active_doc_id', 'doc-uuid-1')
    render(<BatchScreen settings={null} />)

    expect(await screen.findByText('Persistent Workspace SRS')).toBeInTheDocument()
    expect(screen.getByText('SQLite Local')).toBeInTheDocument()
    expect(screen.getByText('REQ-001')).toBeInTheDocument()
    expect(screen.getByText('REQ-002')).toBeInTheDocument()
    expect(screen.getByText('REQ-003')).toBeInTheDocument()

    // Open Recent Workspaces drawer and switch to second workspace
    const recentBtn = await screen.findByRole('button', { name: /Recent Workspaces \(2\)/i })
    fireEvent.click(recentBtn)
    expect(await screen.findByText('Second SRS Workspace')).toBeInTheDocument()
  })

  it('allows inline Accept on completed row while another requirement is actively running', async () => {
    localStorage.setItem('sqam_active_doc_id', 'doc-uuid-1')

    // Keep row 2 analysis in-flight until we resolve it manually
    let resolveInFlight!: (val: any) => void
    const pendingPromise = new Promise((resolve) => {
      resolveInFlight = resolve
    })
    vi.mocked(api.analyzeDocumentRequirement).mockReturnValueOnce(pendingPromise as any)

    vi.mocked(api.submitDocumentDecision).mockResolvedValue({
      ...sampleCompletedRow,
      human_status: 'accepted',
      final_text: 'The system shall complete login within 500ms.',
      document: { ...baseDoc, accepted_count: 1, requirements: undefined },
    })

    render(<BatchScreen settings={null} />)
    expect(await screen.findByText('REQ-001')).toBeInTheDocument()

    // Start running only REQ-002 (leaves it in-flight)
    const runButtons = screen.getAllByRole('button', { name: /^Run$/i })
    fireEvent.click(runButtons[0])

    // Confirm queue is running
    expect(await screen.findByText(/Analyzing REQ-002/i)).toBeInTheDocument()

    // Even WHILE REQ-002 is running, REQ-001's inline Accept button AND Bulk Review bar remain active!
    expect(screen.getByText('Bulk Human Decision & Sign-Off')).toBeInTheDocument()
    const inlineAcceptBtn = screen.getByRole('button', { name: 'Accept REQ-001' })
    fireEvent.click(inlineAcceptBtn)

    await waitFor(() => {
      expect(api.submitDocumentDecision).toHaveBeenCalledWith('doc-uuid-1', 'row-uuid-1', {
        status: 'accepted',
        modified_text: undefined,
        comments: 'Accepted inline',
      })
    })

    // Resolve REQ-002 cleanly
    resolveInFlight({
      ...sampleQueuedRow2,
      analysis_status: 'completed',
      overall_score: 8.8,
      document: { ...baseDoc, analyzed_count: 2, accepted_count: 1, requirements: undefined },
    })

    await waitFor(() => {
      expect(screen.queryByText(/Analyzing REQ-002/i)).not.toBeInTheDocument()
    })
  })

  it('supports Run From Here and filtered DB-backed exports', async () => {
    localStorage.setItem('sqam_active_doc_id', 'doc-uuid-1')
    vi.mocked(api.analyzeDocumentRequirement).mockImplementation(async (_docId, rid) => {
      const base = rid === 'row-uuid-3' ? sampleQueuedRow3 : sampleQueuedRow2
      return {
        ...base,
        analysis_status: 'completed',
        overall_score: 8.0,
        document: { ...baseDoc, requirements: undefined },
      }
    })
    vi.mocked(api.exportDocument).mockResolvedValue(undefined)

    render(<BatchScreen settings={null} />)
    expect(await screen.findByText('REQ-002')).toBeInTheDocument()

    // Click "From Here" on REQ-002 -> runs REQ-002 and REQ-003 (skips completed REQ-001)
    const fromHereBtns = screen.getAllByRole('button', { name: /From Here/i })
    fireEvent.click(fromHereBtns[0])

    await waitFor(() => {
      expect(api.analyzeDocumentRequirement).toHaveBeenCalledTimes(2)
      expect(api.analyzeDocumentRequirement).toHaveBeenNthCalledWith(
        1,
        'doc-uuid-1',
        'row-uuid-2',
        expect.objectContaining({ force: false })
      )
      expect(api.analyzeDocumentRequirement).toHaveBeenNthCalledWith(
        2,
        'doc-uuid-1',
        'row-uuid-3',
        expect.objectContaining({ force: false })
      )
    })

    // Select partial export filter 'accepted_only' and click JSON
    const exportSelect = screen.getByTitle('Choose which requirements to include in export')
    fireEvent.change(exportSelect, { target: { value: 'accepted_only' } })

    const jsonBtn = screen.getByRole('button', { name: /^JSON$/i })
    fireEvent.click(jsonBtn)

    await waitFor(() => {
      expect(api.exportDocument).toHaveBeenCalledWith(
        'doc-uuid-1',
        'json',
        'accepted_only',
        'Persistent Workspace SRS'
      )
    })
  })

  it('opens upgraded Layer Dossier drawer with layer filter tabs and Quick Accept', async () => {
    localStorage.setItem('sqam_active_doc_id', 'doc-uuid-1')
    vi.mocked(api.submitDocumentDecision).mockResolvedValue({
      ...sampleCompletedRow,
      human_status: 'accepted',
      final_text: 'The system shall complete login within 500ms.',
      document: { ...baseDoc, accepted_count: 1, requirements: undefined },
    })

    render(<BatchScreen settings={null} />)
    expect(await screen.findByText('REQ-001')).toBeInTheDocument()

    // Open View Layers drawer
    fireEvent.click(screen.getByRole('button', { name: /View Layers/i }))

    expect(await screen.findByRole('dialog')).toBeInTheDocument()
    expect(screen.getByText('Original Requirement Statement')).toBeInTheDocument()
    expect(screen.getByRole('button', { name: /L5 · Diff & Sign-Off/i })).toBeInTheDocument()

    // Switch to L5 focused tab
    fireEvent.click(screen.getByRole('button', { name: /L5 · Diff & Sign-Off/i }))
    expect(screen.queryByText(/Document Understanding & ISO 29148 Quality Scoring/i)).not.toBeInTheDocument()
    expect(screen.getByText(/Word Diff & Human Decision Dossier/i)).toBeInTheDocument()

    // Click Quick Accept in sticky footer
    fireEvent.click(screen.getByRole('button', { name: /Quick Accept/i }))
    await waitFor(() => {
      expect(api.submitDocumentDecision).toHaveBeenCalledWith('doc-uuid-1', 'row-uuid-1', {
        status: 'accepted',
        modified_text: undefined,
        comments: 'Accepted in dossier',
      })
    })
  })
})

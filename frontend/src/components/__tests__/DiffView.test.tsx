import { describe, it, expect } from 'vitest'
import { render, screen, fireEvent } from '@testing-library/react'
import { DiffView, parseDiffMarkup, computeNaiveWordDiff } from '../DiffView'

describe('DiffView', () => {
  it('parses inline markup containing deletions and additions correctly', () => {
    const markup = 'The vehicle shall [-quickly-] [+within 500 ms+] recalculate trajectory.'
    const tokens = parseDiffMarkup(markup)

    expect(tokens.length).toBe(5)
    expect(tokens[0]).toEqual({ type: 'equal', text: 'The vehicle shall ' })
    expect(tokens[1]).toEqual({ type: 'delete', text: 'quickly' })
    expect(tokens[2]).toEqual({ type: 'equal', text: ' ' })
    expect(tokens[3]).toEqual({ type: 'insert', text: 'within 500 ms' })
    expect(tokens[4]).toEqual({ type: 'equal', text: ' recalculate trajectory.' })
  })

  it('computes fallback naive word diff when markup is not provided', () => {
    const orig = 'The vehicle shall quickly stop.'
    const ref = 'The vehicle shall immediately stop.'
    const tokens = computeNaiveWordDiff(orig, ref)

    expect(tokens.some((t) => t.type === 'delete' && t.text.includes('quickly'))).toBe(true)
    expect(tokens.some((t) => t.type === 'insert' && t.text.includes('immediately'))).toBe(true)
  })

  it('renders inline diff view by default and can toggle to side-by-side mode', () => {
    render(
      <DiffView
        original="The system should be fast."
        refined="The system shall respond within 100 milliseconds."
        diffMarkup="The system [-should be fast.-] [+shall respond within 100 milliseconds.+]"
      />
    )

    // Checks title
    expect(screen.getByText('Word-Level Specification Diff')).toBeInTheDocument()

    // Checks deleted token
    expect(screen.getByText('should be fast.')).toBeInTheDocument()

    // Toggle to side-by-side
    const splitBtn = screen.getByRole('button', { name: /side-by-side/i })
    fireEvent.click(splitBtn)

    expect(screen.getByText(/Original Requirement \(Version N\)/i)).toBeInTheDocument()
    expect(screen.getByText(/Refined Specification/i)).toBeInTheDocument()
  })
})

import { describe, it, expect, vi, beforeEach } from 'vitest'
import { render, screen, fireEvent, waitFor } from '@testing-library/react'
import { SettingsScreen } from '../SettingsScreen'
import { api } from '../../api'
import { SettingsState } from '../../types'

vi.mock('../../api', () => ({
  api: {
    updateSettings: vi.fn(),
    testLayaConnection: vi.fn(),
  },
}))

const baseSettings: SettingsState = {
  provider: 'gemini',
  model: 'gemini-3.5-flash-lite',
  temperature: 0.0,
  judge: 'llm',
  laya_threshold: 0.25,
  laya_available: false,
  laya_mode: 'unavailable',
  laya_url_masked: null,
  providers: [
    {
      id: 'gemini',
      name: 'Google Gemini',
      is_configured: true,
      requires_key: true,
      description: 'Gemini API',
    },
  ],
}

describe('SettingsScreen - Remote LAYA Configuration & Testing', () => {
  beforeEach(() => {
    vi.clearAllMocks()
    localStorage.clear()
  })

  it('allows entering a remote LAYA URL, testing connectivity, and enabling Hybrid LAYA Verifier', async () => {
    vi.mocked(api.testLayaConnection).mockResolvedValue({
      ok: true,
      mode: 'remote_custom',
      url_masked: 'https://user-laya.hf.space',
      status_code: 200,
      loaded: ['english'],
      device: 'cpu',
      latency_ms: 95.4,
      message: 'Connected to remote LAYA server (95.4ms).',
    })

    const onUpdated = vi.fn()
    vi.mocked(api.updateSettings).mockResolvedValue({
      ...baseSettings,
      judge: 'laya',
      laya_available: true,
      laya_mode: 'remote_custom',
      laya_url_masked: 'https://user-laya.hf.space',
    })

    render(<SettingsScreen settings={baseSettings} onSettingsUpdated={onUpdated} />)

    const urlInput = screen.getByPlaceholderText('https://your-space.hf.space')
    fireEvent.change(urlInput, { target: { value: 'https://user-laya.hf.space' } })

    // Click Test button
    fireEvent.click(screen.getByRole('button', { name: /^Test$/i }))

    await waitFor(() => {
      expect(api.testLayaConnection).toHaveBeenCalledWith('https://user-laya.hf.space', undefined)
    })
    expect(await screen.findByText(/Connected to remote LAYA server/i)).toBeInTheDocument()
    expect(screen.getByText(/Models: english/i)).toBeInTheDocument()

    // Select Hybrid LAYA Verifier card & save
    fireEvent.click(screen.getByText('Hybrid LAYA Verifier'))
    fireEvent.click(screen.getByRole('button', { name: /Save & Apply Settings/i }))

    await waitFor(() => {
      expect(api.updateSettings).toHaveBeenCalledWith(
        expect.objectContaining({
          judge: 'laya',
          laya_base_url: 'https://user-laya.hf.space',
        })
      )
      expect(onUpdated).toHaveBeenCalled()
    })
  })
})

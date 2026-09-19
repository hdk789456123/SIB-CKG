import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { CitationInline } from '@/components/CitationInline'

describe('CitationInline', () => {
  it('renders figure and panel anchors when panel-level citations are available', () => {
    render(
      <CitationInline
        defaultOpen
        citations={[
          {
            source_name: 'paper.md',
            modality: 'figure_caption',
            section: 'Results',
            figure_id: 'fig_3',
            panel_label: 'b',
            panel_id: 'fig_3b',
          },
        ]}
      />,
    )

    expect(screen.getByText('paper.md')).toBeInTheDocument()
    expect(screen.getByText(/fig_3/)).toBeInTheDocument()
    expect(screen.getByText(/fig_3b/)).toBeInTheDocument()
  })

  it('prefers display_name over raw source_name', () => {
    render(
      <CitationInline
        defaultOpen
        citations={[
          {
            source_name: '1-s2.0-S0008622320306394-main.pdf',
            display_name: 'A 3D porous honeycomb carbon as Na-ion battery anode material',
            original_source_name: '1-s2.0-S0008622320306394-main.pdf',
            modality: 'text',
          },
        ]}
      />,
    )

    expect(screen.getByText('A 3D porous honeycomb carbon as Na-ion battery anode material')).toBeInTheDocument()
    expect(screen.queryByText('1-s2.0-S0008622320306394-main.pdf')).not.toBeInTheDocument()
  })
})

import { render, screen } from '@testing-library/react'
import { describe, expect, it } from 'vitest'

import { CitationInline } from '@/components/CitationInline'

describe('CitationInline', () => {
  it('shows an unreviewed regex source without presenting it as verified', () => {
    render(<CitationInline defaultOpen citations={[{
      source_title: 'Regex source', paper_id: 'P101', data_origin: 'legacy_regex',
      claim_support: 'not_assessed', grounding_status: '', training_eligible: false,
    }]} />)
    expect(screen.getByText(/paper: P101/)).toHaveTextContent('正则抽取候选')
    expect(screen.getByText(/paper: P101/)).toHaveTextContent('来源主张未审核')
  })

  it('renders graph provenance and low-confidence figure limits', () => {
    render(
      <CitationInline
        defaultOpen
        citations={[{
          source_title: 'NVP study', paper_id: 'P058', doi: '10.1234/nvp',
          chunk_id: 'P058:c1', evidence_id: 'P058:e1', modality: 'figure',
          reading_confidence: 'low', numeric_use_allowed: false,
          visual_validation_status: 'unvalidated', visual_sample_id: 'F017',
          model: 'qwen3.8-flash', prompt_version: 'figure_v1', model_predicted_type: 'cv',
        }]}
      />,
    )

    expect(screen.getByText('NVP study')).toBeInTheDocument()
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('chunk: P058:c1')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('evidence: P058:e1')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('DOI: 10.1234/nvp')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('低置信度图像证据')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('不可作为实验数值')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('模型描述未人工验证')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('sample: F017')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('模型: qwen3.8-flash')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('提示版本: figure_v1')
    expect(screen.getByText(/paper: P058/)).toHaveTextContent('模型图类型: cv')
  })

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

  it('shows graph-derived statistics as dataset evidence with its contributing counts', () => {
    render(<CitationInline defaultOpen citations={[{
      source_name: 'Graph statistics', modality: 'graph_aggregate', aggregate_id: 'a'.repeat(64),
      aggregate_n: 100, aggregate_paper_count: 20, claim_support: 'not_assessed',
      aggregate_complete_source_snapshot_bound: false,
    }]} />)
    expect(screen.getByText(/图谱派生统计/)).toBeInTheDocument()
    expect(screen.getByText(/100 条测量记录/)).toBeInTheDocument()
    expect(screen.getByText(/20 篇来源/)).toBeInTheDocument()
    expect(screen.getByText(/未绑定完整图快照/)).toBeInTheDocument()
    expect(screen.getByText(/来源主张未审核/)).toBeInTheDocument()
    expect(screen.queryByText(/paper:/)).not.toBeInTheDocument()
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

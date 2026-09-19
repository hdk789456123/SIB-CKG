import { describe, expect, it } from 'vitest'

import { mapAgentResponseToContextSections } from '@/features/research-result/mappers'
import type { AgentResponse } from '@/lib/types'

const sampleResponse: AgentResponse = {
  task_type: 'comparison',
  plan: {
    sub_tasks: ['收集 A 材料性能', '对比循环稳定性'],
    retrieval_focus: ['text', 'table'],
    expected_output_format: 'markdown',
    entities: ['Na3V2(PO4)3', 'Prussian Blue'],
  },
  result: {
    summary: 'A 材料容量更高。',
  },
  citations: [
    {
      source_name: 'paper-a.pdf',
      section: 'Results',
      page: 4,
      modality: 'text',
    },
    {
      source_name: 'paper-b.pdf',
      section: 'Table 2',
      page: '11',
      modality: 'table',
      table_id: 'tbl-2',
    },
  ],
  trust_report: null,
  traces: [
    { name: 'planner', detail: '生成检索计划', status: 'completed' },
    { name: 'graph_retrieval', detail: '执行图谱检索', status: 'warning' },
  ],
}

describe('mapAgentResponseToContextSections', () => {
  it('maps plan/citations/traces for right-side context panel', () => {
    const sections = mapAgentResponseToContextSections(sampleResponse)

    expect(sections.plan).toEqual({
      taskType: 'comparison',
      taskTypeLabel: '对比分析',
      expectedOutputFormat: 'markdown',
      entities: ['Na3V2(PO4)3', 'Prussian Blue'],
      subTasks: ['收集 A 材料性能', '对比循环稳定性'],
      retrievalFocus: ['text', 'table'],
    })

    expect(sections.citations.summary).toEqual({
      total: 2,
      modalities: [
        { modality: 'text', count: 1 },
        { modality: 'table', count: 1 },
      ],
    })
    expect(sections.citations.items).toEqual([
      {
        id: 'citation-1',
        index: 1,
        sourceName: 'paper-a.pdf',
        locationLabel: 'Results · p.4',
        modality: 'text',
        tableId: null,
        figureId: null,
        figureGroupId: null,
        panelLabel: null,
        panelId: null,
        imagePath: null,
      },
      {
        id: 'citation-2',
        index: 2,
        sourceName: 'paper-b.pdf',
        locationLabel: 'Table 2 · p.11 · table: tbl-2',
        modality: 'table',
        tableId: 'tbl-2',
        figureId: null,
        figureGroupId: null,
        panelLabel: null,
        panelId: null,
        imagePath: null,
      },
    ])

    expect(sections.traces.summary).toEqual({
      total: 2,
      completed: 1,
      warning: 1,
      pending: 0,
    })
    expect(sections.traces.items).toEqual([
      {
        id: 'trace-1',
        index: 1,
        name: 'planner',
        detail: '生成检索计划',
        status: 'completed',
      },
      {
        id: 'trace-2',
        index: 2,
        name: 'graph_retrieval',
        detail: '执行图谱检索',
        status: 'warning',
      },
    ])
  })

  it('returns stable empty states when sections are missing', () => {
    const sections = mapAgentResponseToContextSections({
      ...sampleResponse,
      plan: {
        ...sampleResponse.plan,
        sub_tasks: [],
        entities: [],
        retrieval_focus: [],
      },
      citations: [],
      traces: [],
    })

    expect(sections.plan?.subTasks).toEqual([])
    expect(sections.citations.summary.total).toBe(0)
    expect(sections.citations.summary.modalities).toEqual([])
    expect(sections.citations.items).toEqual([])
    expect(sections.traces.summary).toEqual({ total: 0, completed: 0, warning: 0, pending: 0 })
    expect(sections.traces.items).toEqual([])
  })

  it('normalizes modality, preserves citation anchors, and applies source/location fallbacks', () => {
    const sections = mapAgentResponseToContextSections({
      ...sampleResponse,
      citations: [
        {
          source_name: '  ',
          modality: 'FIGURE_CAPTION',
          figure_id: 'fig_3',
          figure_group_id: 'fg-01',
          panel_label: 'b',
          panel_id: 'fig_3b',
        },
        {
          source_name: null,
          modality: ' TABLE ',
          table_id: 'tbl-9',
          image_path: '/assets/fig/table-9.png',
        },
        {
          source_name: null,
          modality: null,
          image_path: '/assets/fig/micro-2.png',
        },
      ],
    })

    expect(sections.citations.summary).toEqual({
      total: 3,
      modalities: [
        { modality: 'figure', count: 1 },
        { modality: 'table', count: 1 },
        { modality: 'text', count: 1 },
      ],
    })

    expect(sections.citations.items).toEqual([
      {
        id: 'citation-1',
        index: 1,
        sourceName: '未知来源',
        locationLabel: 'figure: fig_3 · panel: fig_3b · figure_group: fg-01',
        modality: 'figure',
        tableId: null,
        figureId: 'fig_3',
        figureGroupId: 'fg-01',
        panelLabel: 'b',
        panelId: 'fig_3b',
        imagePath: null,
      },
      {
        id: 'citation-2',
        index: 2,
        sourceName: 'table-9.png',
        locationLabel: 'table: tbl-9',
        modality: 'table',
        tableId: 'tbl-9',
        figureId: null,
        figureGroupId: null,
        panelLabel: null,
        panelId: null,
        imagePath: '/assets/fig/table-9.png',
      },
      {
        id: 'citation-3',
        index: 3,
        sourceName: 'micro-2.png',
        locationLabel: 'image: micro-2.png',
        modality: 'text',
        tableId: null,
        figureId: null,
        figureGroupId: null,
        panelLabel: null,
        panelId: null,
        imagePath: '/assets/fig/micro-2.png',
      },
    ])
  })

  it('prefers citation display metadata over raw filenames', () => {
    const sections = mapAgentResponseToContextSections({
      ...sampleResponse,
      citations: [
        {
          source_name: '1-s2.0-S0008622320306394-main.pdf',
          display_name: 'A 3D porous honeycomb carbon as Na-ion battery anode material',
          section: 'Results',
          page: 4,
          modality: 'text',
        },
        {
          source_name: ' ',
          original_source_name: 'raw-paper.pdf',
          modality: 'text',
        },
      ],
    })

    expect(sections.citations.items[0].sourceName).toBe(
      'A 3D porous honeycomb carbon as Na-ion battery anode material',
    )
    expect(sections.citations.items[1].sourceName).toBe('raw-paper.pdf')
  })

  it('maps trust section and clamps confidence score', () => {
    const high = mapAgentResponseToContextSections({
      ...sampleResponse,
      trust_report: {
        answer_supported: true,
        evidence_overlap: 0.3,
        unique_sources: 4,
        recommendation: '可信。',
        confidence: 1.8,
        judge_mode: 'llm_judge',
      },
    })
    const low = mapAgentResponseToContextSections({
      ...sampleResponse,
      trust_report: {
        answer_supported: false,
        evidence_overlap: 0.4,
        unique_sources: 2,
        recommendation: '请补充证据。',
        confidence: -0.2,
        judge_mode: 'keyword',
      },
    })

    expect(high.trust).toEqual({
      score: 1,
      percentage: 100,
      answerSupported: true,
      uniqueSources: 4,
      recommendation: '可信。',
      judgeMode: 'llm_judge',
      claimVerdicts: [],
    })
    expect(low.trust?.score).toBe(0)
    expect(low.trust?.percentage).toBe(0)
  })
})

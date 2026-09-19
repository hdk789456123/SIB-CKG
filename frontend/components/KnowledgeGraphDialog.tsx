'use client'

import { useEffect, useRef, useState } from 'react'
import { Network, RefreshCw, Loader2, X } from 'lucide-react'
import * as d3 from 'd3'
import { Dialog } from '@/components/Dialog'
import { useGraphQuery } from '@/features/tools/graph/hooks/use-graph-query'
import { GraphNode, GraphLink } from '@/lib/types'

type SimNode = GraphNode & d3.SimulationNodeDatum
type SimLink = Omit<GraphLink, 'source' | 'target'> & d3.SimulationLinkDatum<SimNode>

const TYPE_LABELS: Record<string, string> = {
  material: '材料', property: '性能', source: '文献', family: '族群',
}

interface Props {
  open: boolean
  onClose: () => void
}

export function KnowledgeGraphDialog({ open, onClose }: Props) {
  const svgRef = useRef<SVGSVGElement>(null)
  const [selectedType, setSelectedType] = useState<string | null>(null)
  const { graphData, isLoading, isFetching, errorMessage, refresh } = useGraphQuery({ enabled: open })

  useEffect(() => {
    if (!open) {
      if (svgRef.current) {
        d3.select(svgRef.current).selectAll('*').remove()
      }
      return
    }

    if (!graphData || !svgRef.current) return

    let nodes: SimNode[] = graphData.nodes.map(n => ({ ...n }))
    let links: SimLink[] = graphData.links.map(l => ({ ...l }))

    if (selectedType) {
      const nodeIds = new Set(nodes.filter(n => n.type === selectedType).map(n => n.id))
      links.forEach(l => {
        const src = typeof l.source === 'object' ? (l.source as SimNode).id : l.source as string
        const tgt = typeof l.target === 'object' ? (l.target as SimNode).id : l.target as string
        if (nodeIds.has(src)) nodeIds.add(tgt)
        if (nodeIds.has(tgt)) nodeIds.add(src)
      })
      nodes = nodes.filter(n => nodeIds.has(n.id))
      links = links.filter(l => {
        const src = typeof l.source === 'object' ? (l.source as SimNode).id : l.source as string
        const tgt = typeof l.target === 'object' ? (l.target as SimNode).id : l.target as string
        return nodeIds.has(src) && nodeIds.has(tgt)
      })
    }

    const svg = d3.select(svgRef.current)
    svg.selectAll('*').remove()

    const width = svgRef.current.clientWidth || 900
    const height = svgRef.current.clientHeight || 550

    const g = svg.append('g')
    svg.call(
      d3.zoom<SVGSVGElement, unknown>()
        .scaleExtent([0.2, 4])
        .on('zoom', (event) => { g.attr('transform', event.transform) })
    )

    const simulation = d3.forceSimulation(nodes)
      .force('link', d3.forceLink<SimNode, SimLink>(links).id(d => d.id).distance(90))
      .force('charge', d3.forceManyBody().strength(-200))
      .force('center', d3.forceCenter(width / 2, height / 2))
      .force('collision', d3.forceCollide(28))

    svg.append('defs').append('marker')
      .attr('id', 'arrow').attr('viewBox', '0 -5 10 10')
      .attr('refX', 20).attr('markerWidth', 6).attr('markerHeight', 6).attr('orient', 'auto')
      .append('path').attr('d', 'M0,-5L10,0L0,5').attr('fill', '#6b85a8')

    const link = g.append('g').selectAll('line').data(links).join('line')
      .attr('stroke', '#6b85a8').attr('stroke-opacity', 0.4).attr('stroke-width', 1.2).attr('marker-end', 'url(#arrow)')

    const linkLabel = g.append('g').selectAll('text').data(links).join('text')
      .attr('font-size', 9).attr('fill', 'var(--color-muted)').attr('text-anchor', 'middle')
      .text(d => (d as SimLink).relation)

    const node = g.append('g').selectAll<SVGGElement, SimNode>('g').data(nodes).join('g').attr('cursor', 'grab')
      .call(
        d3.drag<SVGGElement, SimNode>()
          .on('start', (event, d) => { if (!event.active) simulation.alphaTarget(0.3).restart(); d.fx = d.x; d.fy = d.y })
          .on('drag', (event, d) => { d.fx = event.x; d.fy = event.y })
          .on('end', (event, d) => { if (!event.active) simulation.alphaTarget(0); d.fx = null; d.fy = null })
      )

    node.append('circle')
      .attr('r', d => Math.min(6 + d.degree * 1.5, 22))
      .attr('fill', d => d.color).attr('stroke', 'var(--color-panel)').attr('stroke-width', 1.5).attr('fill-opacity', 0.85)

    node.append('text')
      .attr('font-size', 10).attr('dy', '0.35em').attr('text-anchor', 'middle')
      .attr('fill', 'var(--color-text)').attr('pointer-events', 'none')
      .text(d => d.label.length > 16 ? d.label.slice(0, 14) + '…' : d.label)

    node.append('title').text(d => `${d.label}\n类型: ${TYPE_LABELS[d.type] ?? d.type}\n度数: ${d.degree}`)

    simulation.on('tick', () => {
      link.attr('x1', d => (d.source as SimNode).x ?? 0).attr('y1', d => (d.source as SimNode).y ?? 0)
          .attr('x2', d => (d.target as SimNode).x ?? 0).attr('y2', d => (d.target as SimNode).y ?? 0)
      linkLabel.attr('x', d => (((d.source as SimNode).x ?? 0) + ((d.target as SimNode).x ?? 0)) / 2)
               .attr('y', d => (((d.source as SimNode).y ?? 0) + ((d.target as SimNode).y ?? 0)) / 2)
      node.attr('transform', d => `translate(${d.x ?? 0},${d.y ?? 0})`)
    })

    return () => { simulation.stop() }
  }, [graphData, selectedType, open])

  const typeOptions = graphData ? Array.from(new Set(graphData.nodes.map(n => n.type))) : []

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="知识图谱"
      subtitle={graphData ? `${graphData.nodes.length} 节点 / ${graphData.links.length} 边` : '点击刷新加载图谱'}
      icon={<Network className="h-5 w-5 text-[var(--brand-600)]" />}
      wide
    >
      <div className="space-y-3">
        <div className="grid gap-3 lg:grid-cols-[minmax(0,1fr)_auto]">
          <div className="rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-4 py-3">
            <div className="text-xs font-semibold uppercase tracking-[0.16em] text-[var(--text-muted)]">图谱概览</div>
            <p className="mt-2 text-sm text-[var(--text-secondary)]">支持类型筛选、拖拽浏览与缩放查看，适合快速梳理材料、性能与文献关系。</p>
          </div>

          <div className="flex items-center gap-3 flex-wrap">
          <button
            onClick={() => void refresh()}
            disabled={isFetching}
            className="inline-flex items-center gap-1.5 rounded-xl border border-[var(--workspace-border)] bg-white px-3 py-2 text-xs font-medium text-[var(--text-secondary)] transition hover:border-[var(--workspace-border-strong)] hover:bg-[var(--workspace-panel-muted)] disabled:opacity-40"
          >
            {isFetching ? <Loader2 className="h-3 w-3 animate-spin" /> : <RefreshCw className="h-3 w-3" />}
            {isFetching ? '加载中…' : '刷新图谱'}
          </button>

          {typeOptions.length > 0 && (
            <div className="flex gap-1.5">
              <button
                onClick={() => setSelectedType(null)}
                className={`text-[10px] font-bold px-2.5 py-1 rounded-full border transition ${
                  selectedType === null
                    ? 'border-[var(--workspace-border-strong)] bg-[var(--brand-100)] text-[var(--brand-600)]'
                    : 'border-[var(--workspace-border)] bg-white text-[var(--text-muted)]'
                }`}
              >全部</button>
              {typeOptions.map(t => (
                <button key={t} onClick={() => setSelectedType(prev => prev === t ? null : t)}
                  className={`text-[10px] font-bold px-2.5 py-1 rounded-full border transition ${
                    selectedType === t
                      ? 'border-[var(--workspace-border-strong)] bg-[var(--brand-100)] text-[var(--brand-600)]'
                      : 'border-[var(--workspace-border)] bg-white text-[var(--text-muted)]'
                  }`}
                >{TYPE_LABELS[t] ?? t}</button>
              ))}
            </div>
          )}
        </div>
        </div>

        {errorMessage && (
          <div className="flex items-center gap-2 rounded-2xl border border-[var(--danger-500)]/20 bg-[var(--danger-500)]/5 p-3 text-xs text-[var(--danger-500)]">
            <X className="h-3.5 w-3.5 shrink-0" /> {errorMessage}
          </div>
        )}

        {!graphData && !isLoading && !errorMessage && (
          <div className="rounded-[24px] border border-dashed border-[var(--workspace-border)] bg-white py-12 text-center text-sm text-[var(--text-muted)]">
            点击「刷新图谱」加载知识图谱数据
          </div>
        )}

        {graphData && (
          <>
            <svg ref={svgRef} className="h-[520px] w-full rounded-[24px] border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)]" />
            <div className="flex flex-wrap gap-4 text-[11px] text-[var(--text-muted)]">
              {[
                { color: '#4f9cf9', label: '材料' },
                { color: '#f97316', label: '性能' },
                { color: '#22c55e', label: '文献' },
                { color: '#a855f7', label: '族群' },
              ].map(({ color, label }) => (
                <span key={label} className="flex items-center gap-1.5">
                  <span className="inline-block h-2.5 w-2.5 rounded-full" style={{ background: color }} />
                  {label}
                </span>
              ))}
              <span className="text-[var(--text-muted)]/70">拖拽节点 · 滚轮缩放</span>
            </div>
          </>
        )}
      </div>
    </Dialog>
  )
}

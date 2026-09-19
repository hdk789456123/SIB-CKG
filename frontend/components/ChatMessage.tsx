'use client'

import { useState } from 'react'
import { User, Beaker, Copy, Check, Loader2 } from 'lucide-react'
import { MdRenderer } from '@/components/MdRenderer'
import { PlanCard } from '@/components/PlanCard'
import { TrustCard } from '@/components/TrustCard'
import { TraceTimeline } from '@/components/TraceTimeline'
import { CitationInline } from '@/components/CitationInline'
import { ComparisonChart } from '@/components/ComparisonChart'
import { AgentResponse, MaterialData } from '@/lib/types'

interface UserMessageProps {
  content: string
  mode?: string
  timestamp: number
}

export function UserMessage({ content, mode, timestamp }: UserMessageProps) {
  return (
    <div className="flex gap-3 justify-end animate-[fade-up_0.3s_ease-out]">
      <div className="max-w-[85%] sm:max-w-[70%]">
        <div className="chat-bubble-user rounded-2xl rounded-br-md px-4 py-3">
          <p className="text-sm text-text whitespace-pre-wrap">{content}</p>
        </div>
        <div className="flex items-center justify-end gap-2 mt-1.5 px-1">
          {mode && (
            <span className="text-[10px] text-muted bg-panel-soft px-1.5 py-0.5 rounded border border-line-soft">
              {mode}
            </span>
          )}
          <span className="text-[10px] text-muted/50">
            {new Date(timestamp).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}
          </span>
        </div>
      </div>
      <div className="w-8 h-8 rounded-full bg-gradient-to-br from-accent/30 to-blue/20 border border-accent/20 flex items-center justify-center shrink-0">
        <User className="w-4 h-4 text-accent" />
      </div>
    </div>
  )
}

interface AssistantMessageProps {
  response?: AgentResponse | null
  streamingText?: string
  streamingPlan?: AgentResponse['plan'] & { task_type?: string }
  loading?: boolean
  elapsed?: number | null
  timestamp: number
}

export function AssistantMessage({ response, streamingText, streamingPlan, loading, elapsed, timestamp }: AssistantMessageProps) {
  const [copied, setCopied] = useState(false)

  const handleCopy = () => {
    let text = ''
    if (response) {
      text = 'answer' in response.result
        ? response.result.answer
        : (response.result as any).summary ?? JSON.stringify(response.result, null, 2)
    } else {
      text = streamingText ?? ''
    }
    navigator.clipboard.writeText(text).then(
      () => { setCopied(true); setTimeout(() => setCopied(false), 2000) },
    )
  }

  const isStreaming = loading && !response
  const hasContent = response || streamingText

  return (
    <div className="flex gap-3 animate-[fade-up_0.3s_ease-out]">
      <div className="w-8 h-8 rounded-full bg-gradient-to-br from-panel-soft to-panel border border-line flex items-center justify-center shrink-0">
        <Beaker className="w-4 h-4 text-accent" />
      </div>
      <div className="max-w-[85%] sm:max-w-[75%] flex-1 min-w-0 space-y-2.5">
        {/* Plan card - shown during streaming or after completion */}
        {streamingPlan && !response && (
          <PlanCard plan={streamingPlan} taskType={streamingPlan.task_type} defaultOpen={true} />
        )}

        {/* Loading indicator */}
        {loading && !streamingText && !response && !streamingPlan && (
          <div className="chat-bubble-ai rounded-2xl rounded-bl-md px-4 py-4">
            <div className="flex items-center gap-3">
              <Loader2 className="w-4 h-4 text-accent animate-spin" />
              <span className="text-sm text-muted">正在检索与生成答案...</span>
            </div>
            <div className="mt-3 space-y-2">
              <div className="h-3 w-[85%] rounded-md bg-gradient-to-r from-panel-soft via-panel-hover to-panel-soft bg-[length:200%_100%] animate-[shimmer_1.5s_infinite]" />
              <div className="h-3 w-[65%] rounded-md bg-gradient-to-r from-panel-soft via-panel-hover to-panel-soft bg-[length:200%_100%] animate-[shimmer_1.5s_infinite]" />
              <div className="h-3 w-[75%] rounded-md bg-gradient-to-r from-panel-soft via-panel-hover to-panel-soft bg-[length:200%_100%] animate-[shimmer_1.5s_infinite]" />
            </div>
          </div>
        )}

        {/* Streaming text */}
        {streamingText && !response && (
          <div className="chat-bubble-ai rounded-2xl rounded-bl-md px-4 py-3">
            <MdRenderer text={streamingText} streaming={loading} />
          </div>
        )}

        {/* Final response */}
        {response && (
          <div className="space-y-2.5">
            {/* Plan */}
            {response.plan && (
              <PlanCard plan={response.plan} taskType={response.task_type} />
            )}

            {/* Main answer */}
            <div className="chat-bubble-ai rounded-2xl rounded-bl-md px-4 py-3">
              <RenderResult result={response.result} taskType={response.task_type} />
            </div>

            {/* Trust report */}
            {response.trust_report && (
              <TrustCard trust={response.trust_report} />
            )}

            {/* Citations */}
            {response.citations.length > 0 && (
              <CitationInline citations={response.citations} />
            )}

            {/* Traces */}
            <TraceTimeline data={response} />
          </div>
        )}

        {/* Footer: time, copy */}
        {hasContent && (
          <div className="flex items-center gap-2 px-1">
            <span className="text-[10px] text-muted/50">
              {new Date(timestamp).toLocaleTimeString('zh-CN', { hour: '2-digit', minute: '2-digit' })}
            </span>
            {elapsed != null && (
              <span className="text-[10px] text-muted/50">· {(elapsed / 1000).toFixed(1)}s</span>
            )}
            <button
              onClick={handleCopy}
              className="p-1 rounded-md text-muted/40 hover:text-text hover:bg-panel-soft transition"
              title="复制答案"
            >
              {copied ? <Check className="w-3 h-3 text-green" /> : <Copy className="w-3 h-3" />}
            </button>
          </div>
        )}
      </div>
    </div>
  )
}

function RenderResult({ result, taskType }: { result: AgentResponse['result']; taskType: string }) {
  if ('answer' in result) return <MdRenderer text={result.answer} />

  const { summary, materials = [], comparison_points = [] } = result as {
    summary?: string
    materials?: MaterialData[]
    comparison_points?: string[]
  }

  if (taskType === 'comparison') {
    return (
      <div className="space-y-3">
        {summary && <MdRenderer text={summary} />}
        {materials.length > 0 && (
          <>
            <ComparisonChart materials={materials} />
            <div className="grid grid-cols-2 gap-2.5">
              {materials.map(m => (
                <div key={m.name} className="rounded-xl bg-panel-soft/50 border border-line-soft p-3">
                  <div className="font-semibold mb-2 text-accent text-xs">{m.name}</div>
                  {m.records.map((r, i) => (
                    <div key={i} className={`grid grid-cols-[90px_1fr] gap-1.5 text-xs ${i > 0 ? 'mt-1.5' : ''}`}>
                      {r.max_capacity_mAh_g != null && <><div className="text-muted">容量</div><div className="text-text-dim">{r.max_capacity_mAh_g} mAh/g</div></>}
                      {r.best_retention_pct  != null && <><div className="text-muted">保持率</div><div className="text-text-dim">{r.best_retention_pct}%</div></>}
                      {r.max_cycle_count     != null && <><div className="text-muted">循环次数</div><div className="text-text-dim">{r.max_cycle_count}</div></>}
                    </div>
                  ))}
                </div>
              ))}
            </div>
          </>
        )}
        {comparison_points.length > 0 && (
          <div className="rounded-xl bg-panel-soft/50 border border-line-soft p-3">
            <div className="text-[10px] font-semibold uppercase tracking-wider text-muted mb-2">结论要点</div>
            {comparison_points.map((p, i) => (
              <div key={i} className={`flex gap-2 text-xs ${i > 0 ? 'mt-1.5' : ''}`}>
                <span className="text-accent shrink-0">•</span>
                <MdRenderer text={p} />
              </div>
            ))}
          </div>
        )}
      </div>
    )
  }

  if (summary) return <MdRenderer text={summary} />

  return (
    <pre className="text-xs text-text-dim whitespace-pre-wrap break-words">
      {JSON.stringify(result, null, 2)}
    </pre>
  )
}

export function TypingIndicator() {
  return (
    <div className="flex gap-3 animate-[fade-in_0.3s_ease-out]">
      <div className="w-8 h-8 rounded-full bg-gradient-to-br from-panel-soft to-panel border border-line flex items-center justify-center shrink-0">
        <Beaker className="w-4 h-4 text-accent" />
      </div>
      <div className="chat-bubble-ai rounded-2xl rounded-bl-md px-5 py-4">
        <div className="typing-dots flex gap-1.5">
          <span /><span /><span />
        </div>
      </div>
    </div>
  )
}

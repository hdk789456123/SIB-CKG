import { BookOpenText, Radar, Sparkles } from 'lucide-react'

export function WelcomeState() {
  return (
    <section className="mx-auto mt-12 w-full max-w-5xl rounded-[32px] border border-[var(--workspace-border)] bg-[linear-gradient(180deg,#ffffff_0%,#f8fbff_100%)] p-6 shadow-[var(--workspace-shadow-lg)]">
      <div className="grid gap-4 lg:grid-cols-[minmax(0,1.3fr)_minmax(280px,0.7fr)]">
        <div className="rounded-[28px] border border-[var(--workspace-border)] bg-white px-6 py-6">
          <div className="inline-flex items-center gap-2 rounded-full bg-[var(--workspace-panel-muted)] px-3 py-1 text-xs font-semibold text-[var(--brand-600)]">
            <Sparkles className="h-3.5 w-3.5" />
            新研究会话
          </div>
          <h2 className="mt-4 text-[28px] font-semibold tracking-tight text-[var(--text-primary)]">开始一次新的正极材料研究对话</h2>
          <p className="mt-3 max-w-2xl text-sm leading-7 text-[var(--text-muted)]">
            输入层状氧化物、聚阴离子化合物或普鲁士蓝类似物相关问题，系统会围绕材料体系、性能指标、证据来源与图谱关系组织可溯源回答。
          </p>

          <div className="mt-6 grid gap-3 md:grid-cols-2">
            <div className="rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] p-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <Radar className="h-4 w-4 text-[var(--brand-600)]" />
                推荐提问方式
              </div>
              <p className="mt-2 text-xs leading-6 text-[var(--text-muted)]">
                例如：请比较 P2/O3 层状氧化物与 Na3V2(PO4)3 在高压稳定性和循环保持率上的差异，并列出支撑证据。
              </p>
            </div>
            <div className="rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] p-4">
              <div className="flex items-center gap-2 text-sm font-semibold text-[var(--text-primary)]">
                <BookOpenText className="h-4 w-4 text-[var(--brand-600)]" />
                输出会同步到右侧
              </div>
              <p className="mt-2 text-xs leading-6 text-[var(--text-muted)]">
                回答生成后，计划、引用、轨迹与可信度会自动汇总到右侧上下文面板，方便继续追问。
              </p>
            </div>
          </div>
        </div>

        <div className="rounded-[28px] border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] p-5">
          <div className="text-xs font-semibold uppercase tracking-[0.18em] text-[var(--text-muted)]">Quick Start</div>
          <div className="mt-4 space-y-3">
            {[
              '分析高压层状氧化物的结构稳定性与衰减证据',
              '比较 Mg/Cu 掺杂对聚阴离子正极循环保持率的影响',
              '解释充放电曲线或 dQ/dV 峰位变化对应的电化学含义',
            ].map((item) => (
              <div key={item} className="rounded-2xl border border-white bg-white px-4 py-3 text-sm text-[var(--text-secondary)] shadow-[0_10px_20px_rgba(15,23,42,0.04)]">
                {item}
              </div>
            ))}
          </div>
        </div>
      </div>
    </section>
  )
}

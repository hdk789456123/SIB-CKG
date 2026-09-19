'use client'

import {
  BarChart, Bar, XAxis, YAxis, CartesianGrid, Tooltip, Legend, ResponsiveContainer,
} from 'recharts'
import { MaterialData } from '@/lib/types'

export function ComparisonChart({ materials }: { materials: MaterialData[] }) {
  const chartData = materials.map(m => {
    const rec = m.records[0] ?? {}
    return {
      name: m.name.length > 10 ? m.name.slice(0, 9) + '…' : m.name,
      ...(rec.max_capacity_mAh_g != null ? { '容量 (mAh/g)': rec.max_capacity_mAh_g } : {}),
      ...(rec.best_retention_pct  != null ? { '保持率 (%)':   rec.best_retention_pct  } : {}),
    }
  })

  const hasCapacity  = chartData.some(d => '容量 (mAh/g)' in d)
  const hasRetention = chartData.some(d => '保持率 (%)' in d)
  if (!hasCapacity && !hasRetention) return null

  return (
    <div className="rounded-xl border border-line-soft bg-panel-soft/50 p-4">
      <div className="text-[10px] font-semibold uppercase tracking-wider text-muted mb-3">性能对比图</div>
      <ResponsiveContainer width="100%" height={200}>
        <BarChart data={chartData} margin={{ top: 4, right: 16, left: 0, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="var(--color-line-soft)" />
          <XAxis dataKey="name" tick={{ fill: 'var(--color-muted)', fontSize: 11 }} axisLine={{ stroke: 'var(--color-line)' }} tickLine={false} />
          <YAxis tick={{ fill: 'var(--color-muted)', fontSize: 11 }} axisLine={false} tickLine={false} width={40} />
          <Tooltip
            contentStyle={{ background: 'var(--color-panel)', border: '1px solid var(--color-line)', borderRadius: 8, fontSize: 12 }}
            labelStyle={{ color: 'var(--color-text)', fontWeight: 700 }}
            itemStyle={{ color: 'var(--color-text-dim)' }}
          />
          <Legend wrapperStyle={{ fontSize: 11, color: 'var(--color-muted)', paddingTop: 8 }} />
          {hasCapacity  && <Bar dataKey="容量 (mAh/g)" fill="#2dd4bf" radius={[4, 4, 0, 0]} />}
          {hasRetention && <Bar dataKey="保持率 (%)"   fill="#60a5fa" radius={[4, 4, 0, 0]} />}
        </BarChart>
      </ResponsiveContainer>
    </div>
  )
}

import './globals.css'
import 'katex/dist/katex.min.css'
import type { Metadata } from 'next'

import { AppProviders } from '@/lib/providers'

export const metadata: Metadata = {
  title: 'SIB-CKG | 钠离子电池正极材料知识图谱增强研究平台',
  description: 'SIB-CKG 面向钠离子电池正极材料研究，支持材料—性能—证据可溯源分析与知识图谱增强检索。',
}

export default function RootLayout({ children }: { children: React.ReactNode }) {
  return (
    <html lang="zh-CN">
      <body className="antialiased">
        <AppProviders>{children}</AppProviders>
      </body>
    </html>
  )
}

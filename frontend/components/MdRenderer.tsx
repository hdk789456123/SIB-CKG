'use client'

import ReactMarkdown from 'react-markdown'
import remarkGfm from 'remark-gfm'
import remarkMath from 'remark-math'
import rehypeKatex from 'rehype-katex'
import type { Pluggable } from 'unified'

const REMARK_PLUGINS: Pluggable[] = [remarkGfm, remarkMath]
const REHYPE_PLUGINS: Pluggable[] = [rehypeKatex]

interface Props {
  text: string
  streaming?: boolean
}

export function MdRenderer({ text, streaming }: Props) {
  return (
    <div className={`markdown-body${streaming ? ' stream-cursor' : ''}`}>
      <ReactMarkdown remarkPlugins={REMARK_PLUGINS} rehypePlugins={REHYPE_PLUGINS}>
        {text}
      </ReactMarkdown>
    </div>
  )
}

'use client'

import { useState, useCallback, useRef, useEffect } from 'react'
import { useMutation } from '@tanstack/react-query'
import { ImageIcon, Upload, Loader2, X, Info } from 'lucide-react'
import { Dialog } from '@/components/Dialog'
import { searchByImage } from '@/lib/api/image-search'
import { ImageSearchResult } from '@/lib/types'

const MAX_FILE_BYTES = 10 * 1024 * 1024

interface Props {
  open: boolean
  onClose: () => void
}

export function ImageSearchDialog({ open, onClose }: Props) {
  const [results, setResults] = useState<ImageSearchResult[]>([])
  const [error, setError] = useState<string | null>(null)
  const [previewUrl, setPreviewUrl] = useState<string | null>(null)
  const [topK, setTopK] = useState(5)
  const [isDragging, setIsDragging] = useState(false)
  const [isSearching, setIsSearching] = useState(false)
  const inputRef = useRef<HTMLInputElement>(null)
  const previewUrlRef = useRef<string | null>(null)
  const latestRequestIdRef = useRef(0)

  const searchMutation = useMutation({
    mutationFn: ({ file, currentTopK }: { file: File; currentTopK: number }) => searchByImage(file, currentTopK),
  })

  useEffect(() => {
    return () => { if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current) }
  }, [])

  const handleFile = useCallback(async (file: File) => {
    if (!file.type.startsWith('image/')) { setError('请上传图片文件（jpg/png/webp）'); return }
    if (file.size > MAX_FILE_BYTES) {
      setError(`文件过大（${(file.size / 1024 / 1024).toFixed(1)} MB），最大 10 MB`)
      return
    }

    const requestId = latestRequestIdRef.current + 1
    latestRequestIdRef.current = requestId

    setError(null)
    setResults([])
    setIsSearching(true)

    if (previewUrlRef.current) URL.revokeObjectURL(previewUrlRef.current)
    const url = URL.createObjectURL(file)
    previewUrlRef.current = url
    setPreviewUrl(url)

    try {
      const data = await searchMutation.mutateAsync({ file, currentTopK: topK })
      if (requestId !== latestRequestIdRef.current) return
      setResults(data)
    } catch (e) {
      if (requestId !== latestRequestIdRef.current) return
      setError(e instanceof Error ? e.message : '搜索失败')
    } finally {
      if (requestId === latestRequestIdRef.current) {
        setIsSearching(false)
      }
    }
  }, [topK, searchMutation])

  return (
    <Dialog
      open={open}
      onClose={onClose}
      title="以图搜图"
      subtitle="上传图片，使用 Chinese-CLIP 语义检索相似图片"
      icon={<ImageIcon className="h-5 w-5 text-[var(--brand-600)]" />}
    >
      <div className="space-y-4">
        <div className="flex items-center gap-3">
          <label htmlFor="img-top-k" className="text-xs text-[var(--text-muted)]">返回数量</label>
          <select id="img-top-k" value={topK} onChange={e => setTopK(Number(e.target.value))}
            className="rounded-xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] px-2.5 py-1.5 text-xs text-[var(--text-primary)]">
            {[3, 5, 8, 10].map(k => <option key={k} value={k}>{k}</option>)}
          </select>
        </div>

        <div
          role="button" tabIndex={0}
          onDrop={e => { e.preventDefault(); setIsDragging(false); const f = e.dataTransfer.files?.[0]; if (f) void handleFile(f) }}
          onDragOver={e => { e.preventDefault(); setIsDragging(true) }}
          onDragLeave={() => setIsDragging(false)}
          onClick={() => inputRef.current?.click()}
          onKeyDown={e => { if (e.key === 'Enter' || e.key === ' ') inputRef.current?.click() }}
          className={`rounded-xl border-2 border-dashed p-8 text-center cursor-pointer transition outline-none ${
            isDragging ? 'border-[var(--brand-500)] bg-[var(--brand-100)]/60' : 'border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] hover:border-[var(--workspace-border-strong)]'
          }`}
        >
          <input ref={inputRef} type="file" accept="image/*" className="hidden"
            onChange={e => { const f = e.target.files?.[0]; if (f) void handleFile(f); e.target.value = '' }} />
          {previewUrl ? (
            <img src={previewUrl} alt="查询图片" className="max-h-[140px] max-w-full rounded-lg object-contain mx-auto" />
          ) : (
            <>
              <Upload className="mx-auto mb-3 h-8 w-8 text-[var(--text-muted)]" />
              <div className="text-sm text-[var(--text-muted)]">拖拽图片至此，或点击选择文件</div>
              <div className="mt-1 text-[11px] text-[var(--text-muted)]/70">JPG · PNG · WebP · 最大 10 MB</div>
            </>
          )}
        </div>

        {error && (
          <div className="flex items-center gap-2 rounded-2xl border border-[var(--danger-500)]/20 bg-[var(--danger-500)]/5 p-3 text-xs text-[var(--danger-500)]">
            <X className="h-3.5 w-3.5 shrink-0" /> {error}
          </div>
        )}

        {isSearching && (
          <div className="flex items-center gap-2 py-2 text-sm text-[var(--text-muted)]">
            <Loader2 className="h-4 w-4 animate-spin text-[var(--brand-600)]" /> Chinese-CLIP 检索中…
          </div>
        )}

        {results.length > 0 && (
          <div className="space-y-2">
            <div className="text-xs text-muted font-semibold">找到 {results.length} 个相似图片</div>
            {results.map((item, idx) => (
              <div key={item.figure_id ?? `${item.source_name ?? 'img'}-${idx}`}
                className="flex items-start gap-2.5 rounded-2xl border border-[var(--workspace-border)] bg-[var(--workspace-panel-muted)] p-3">
                <span className="min-w-[44px] rounded-xl border border-[var(--brand-100)] bg-[var(--brand-100)] px-2 py-1 text-center text-[10px] font-bold text-[var(--brand-600)]">
                  {item.retrieval_score != null ? (item.retrieval_score * 100).toFixed(0) + '%' : '--'}
                </span>
                <div className="flex-1 min-w-0">
                  <div className="text-xs font-semibold text-[var(--text-primary)]">
                    {item.source_name ?? '未知来源'}
                    {item.figure_id && <span className="ml-1.5 font-normal text-[var(--text-muted)]">{item.figure_id}</span>}
                    {item.figure_type && <span className="ml-1.5 rounded-md bg-[var(--brand-100)] px-1.5 py-0.5 text-[10px] font-medium text-[var(--brand-600)]">{item.figure_type}</span>}
                  </div>
                  {item.section_label && <div className="mt-0.5 text-[11px] text-[var(--text-muted)]">{item.section_label}</div>}
                  <div className="mt-1 text-xs leading-relaxed text-[var(--text-secondary)]">{item.caption || '（无 caption）'}</div>
                  {item.vlm_description && (
                    <div className="mt-1 text-[11px] text-[var(--text-secondary)]">
                      VLM: {item.vlm_description}
                    </div>
                  )}
                  {item.ocr_text && (
                    <div className="mt-1 text-[11px] italic text-[var(--text-muted)]">
                      OCR: {item.ocr_text.slice(0, 100)}{item.ocr_text.length > 100 ? '…' : ''}
                    </div>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}

        {!isSearching && !error && results.length === 0 && previewUrl && (
          <div className="flex items-center gap-2 rounded-2xl border border-[var(--brand-100)] bg-[var(--brand-100)]/60 p-3 text-xs text-[var(--brand-600)]">
            <Info className="h-3.5 w-3.5 shrink-0" /> 未找到相似图片（请确认已建立多模态索引）
          </div>
        )}
      </div>
    </Dialog>
  )
}

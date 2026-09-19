'use client'

import { Component, ErrorInfo, ReactNode } from 'react'
import { X, RefreshCw } from 'lucide-react'

interface Props {
  children: ReactNode
  label?: string
  resetKeys?: unknown[]
  onRetry?: () => void
}

interface State {
  hasError: boolean
  message: string
}

export class ErrorBoundary extends Component<Props, State> {
  state: State = { hasError: false, message: '' }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, message: error.message }
  }

  componentDidCatch(error: Error, info: ErrorInfo): void {
    console.error(`[ErrorBoundary: ${this.props.label ?? '组件'}]`, error, info.componentStack)
  }

  componentDidUpdate(prevProps: Props): void {
    if (this.state.hasError && this.props.resetKeys && prevProps.resetKeys) {
      const changed =
        this.props.resetKeys.length !== prevProps.resetKeys.length ||
        this.props.resetKeys.some((key, index) => !Object.is(key, prevProps.resetKeys?.[index]))

      if (changed) {
        this.setState({ hasError: false, message: '' })
      }
    }
  }

  render() {
    if (this.state.hasError) {
      return (
        <div className="rounded-2xl bg-panel border border-line p-5 shadow-sm">
          <div className="flex items-start gap-2.5 p-3 rounded-lg bg-red-dim border border-red/20 text-red text-sm">
            <X className="w-4 h-4 shrink-0 mt-0.5" />
            <div>
              <div className="font-bold mb-0.5">
                {this.props.label ?? '组件'} 渲染出错
              </div>
              <div className="text-xs text-red/80">{this.state.message}</div>
              <button
                className="inline-flex items-center gap-1.5 mt-2 px-3 py-1.5 text-xs font-medium rounded-lg bg-panel-soft border border-line text-text-dim hover:border-accent/30 hover:text-accent transition"
                onClick={() => {
                  this.setState({ hasError: false, message: '' })
                  this.props.onRetry?.()
                }}
              >
                <RefreshCw className="w-3 h-3" /> 重试
              </button>
            </div>
          </div>
        </div>
      )
    }
    return this.props.children
  }
}

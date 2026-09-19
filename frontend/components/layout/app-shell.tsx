import type { ReactNode } from 'react'

interface AppShellProps {
  sidebar: ReactNode
  topbar?: ReactNode
  children: ReactNode
}

export function AppShell({ sidebar, topbar, children }: AppShellProps) {
  return (
    <div className="workspace-shell flex h-screen overflow-hidden">
      {sidebar}

      <div className="flex min-w-0 flex-1 flex-col">
        {topbar}
        <main className="min-h-0 flex-1 overflow-auto p-4">{children}</main>
      </div>
    </div>
  )
}

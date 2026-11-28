function NavButton({ label, active, onClick }) {
  return (
    <button
      type="button"
      onClick={onClick}
      className={[
        'w-full rounded-xl px-4 py-3 text-left text-sm font-semibold transition',
        active
          ? 'bg-white text-primary shadow-sm'
          : 'text-slate-700 hover:bg-slate-200/80 hover:text-primary',
      ].join(' ')}
    >
      {label}
    </button>
  );
}

export default function AppShell({
  title,
  subtitle,
  navItems,
  currentPath,
  onNavigate,
  onLogout,
  user,
  children,
  topSlot = null,
}) {
  return (
    <div className="h-screen overflow-hidden bg-surface text-ink">
      <div className="flex h-full">
        <aside className="hidden h-screen w-72 shrink-0 overflow-hidden border-r border-slate-200 bg-slate-100/80 px-5 py-6 xl:flex xl:flex-col">
          <div className="mb-8 px-2">
            <div className="text-4xl font-bold tracking-tight text-primary">AutoEval</div>
            <div className="mt-1 text-[11px] font-bold uppercase tracking-[0.24em] text-slate-500">
              Academic Portal
            </div>
          </div>

          <nav className="space-y-2">
            {navItems.map((item) => (
              <NavButton
                key={item.path}
                label={item.label}
                active={currentPath === item.path}
                onClick={() => onNavigate(item.path)}
              />
            ))}
          </nav>

          <div className="mt-auto space-y-3 border-t border-slate-200 pt-6">
            <div className="rounded-xl bg-white px-4 py-3 text-sm text-slate-600 shadow-sm">
              <div className="font-semibold text-ink">{user?.name}</div>
              <div className="mt-1">{user?.email}</div>
            </div>
            <button
              type="button"
              onClick={onLogout}
              className="w-full rounded-xl border border-slate-300 px-4 py-3 text-sm font-semibold text-slate-700 transition hover:border-rose-200 hover:bg-rose-50 hover:text-rose-700"
            >
              Logout
            </button>
          </div>
        </aside>

        <div className="flex h-screen min-w-0 flex-1 flex-col overflow-hidden">
          <header className="sticky top-0 z-20 border-b border-slate-200 bg-white/85 px-6 py-5 backdrop-blur">
            <div className="flex flex-col gap-4 md:flex-row md:items-center md:justify-between">
              <div>
                <h1 className="text-4xl font-bold tracking-tight text-ink">{title}</h1>
                {subtitle ? <p className="mt-2 text-sm text-slate-500">{subtitle}</p> : null}
              </div>
              {topSlot ? <div className="flex items-center gap-4">{topSlot}</div> : null}
            </div>
          </header>

          <main className="min-h-0 flex-1 overflow-y-auto">
            <div className="mx-auto max-w-[1440px] p-6 xl:px-8">{children}</div>
          </main>
        </div>
      </div>
    </div>
  );
}

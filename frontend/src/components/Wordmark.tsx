export function Wordmark({ compact = false }: { compact?: boolean }) {
  return (
    <span className="flex items-center gap-2 sm:gap-2.5">
      <span
        aria-hidden="true"
        className={`h-8 w-8 items-center justify-center rounded-lg bg-brand text-sm font-extrabold tracking-tighter text-white sm:h-9 sm:w-9 sm:rounded-xl sm:text-[15px] ${compact ? 'hidden sm:flex' : 'flex'}`}
      >
        tg
      </span>
      <span
        className={`whitespace-nowrap font-extrabold leading-none tracking-tight text-ink-strong sm:text-[19px] ${compact ? 'text-[15px]' : 'text-base'}`}
      >
        twiggy<span className="text-brand">-genie</span>
      </span>
    </span>
  )
}

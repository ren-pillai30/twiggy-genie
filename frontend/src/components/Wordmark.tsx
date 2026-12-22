export function Wordmark() {
  return (
    <span className="flex items-center gap-2.5">
      <span
        aria-hidden="true"
        className="flex h-9 w-9 items-center justify-center rounded-xl bg-brand text-[15px] font-extrabold tracking-tighter text-white"
      >
        tg
      </span>
      <span className="text-[19px] font-extrabold leading-none tracking-tight text-ink-strong">
        twiggy<span className="text-brand">-genie</span>
      </span>
    </span>
  )
}

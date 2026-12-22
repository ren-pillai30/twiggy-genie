export function Wordmark() {
  return (
    <span className="flex items-center gap-2 sm:gap-2.5">
      <span
        aria-hidden="true"
        className="flex h-8 w-8 items-center justify-center rounded-lg bg-brand text-sm font-extrabold tracking-tighter text-white sm:h-9 sm:w-9 sm:rounded-xl sm:text-[15px]"
      >
        tg
      </span>
      <span className="text-base font-extrabold leading-none tracking-tight text-ink-strong sm:text-[19px]">
        twiggy<span className="text-brand">-genie</span>
      </span>
    </span>
  )
}

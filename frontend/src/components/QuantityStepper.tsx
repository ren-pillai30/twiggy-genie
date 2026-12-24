interface QuantityStepperProps {
  name: string
  quantity: number
  max: number
  disabled: boolean
  onChange: (next: number) => void
  compact?: boolean
}

export function QuantityStepper({ name, quantity, max, disabled, onChange, compact = false }: QuantityStepperProps) {
  const size = compact ? 'h-9 w-[92px] text-sm' : 'h-10 w-[112px] text-base shadow-[var(--shadow-add)]'
  const button = 'focus-inset flex h-full flex-1 items-center justify-center hover:bg-veg-soft disabled:text-faint'
  return (
    <div
      className={`inline-flex shrink-0 items-center overflow-hidden rounded-lg border border-line bg-canvas font-extrabold text-veg-ink ${size}`}
    >
      <button
        type="button"
        aria-label={`Decrease ${name}`}
        disabled={disabled}
        onClick={() => onChange(quantity - 1)}
        className={button}
      >
        −
      </button>
      <span className="min-w-6 text-center tabular-nums" aria-live="polite">
        <span key={quantity} className="animate-pop inline-block">
          {quantity}
        </span>
      </span>
      <button
        type="button"
        aria-label={`Increase ${name}`}
        disabled={disabled || quantity >= max}
        onClick={() => onChange(quantity + 1)}
        className={button}
      >
        +
      </button>
    </div>
  )
}

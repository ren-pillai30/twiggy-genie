interface QuantityStepperProps {
  name: string
  quantity: number
  max: number
  disabled: boolean
  onChange: (next: number) => void
  compact?: boolean
}

export function QuantityStepper({ name, quantity, max, disabled, onChange, compact = false }: QuantityStepperProps) {
  const size = compact ? 'h-8 text-sm' : 'h-[38px] w-[120px] text-base shadow-[var(--shadow-add)]'
  return (
    <div
      className={`inline-flex items-center justify-between rounded-lg border border-line bg-canvas font-extrabold text-veg ${size}`}
    >
      <button
        type="button"
        aria-label={`Decrease ${name}`}
        disabled={disabled}
        onClick={() => onChange(quantity - 1)}
        className="h-full px-3 hover:bg-strip disabled:text-faint"
      >
        −
      </button>
      <span className="min-w-6 text-center tabular-nums" aria-live="polite">
        {quantity}
      </span>
      <button
        type="button"
        aria-label={`Increase ${name}`}
        disabled={disabled || quantity >= max}
        onClick={() => onChange(quantity + 1)}
        className="h-full px-3 hover:bg-strip disabled:text-faint"
      >
        +
      </button>
    </div>
  )
}

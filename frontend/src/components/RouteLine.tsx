import type { OrderStatus } from '../api/types'
import { statusLabel } from '../format'
import { useLanguage } from '../i18n/context'
import { ORDER_FLOW, routeStep } from '../orderRoute'

const START_X = 24
const END_X = 296
const LINE_Y = 40

interface RouteLineProps {
  status: OrderStatus
  reached: readonly OrderStatus[]
}

export function RouteLine({ status, reached }: RouteLineProps) {
  const { strings } = useLanguage()
  const cancelled = status === 'CANCELLED'
  const moving = !cancelled && status !== 'DELIVERED'
  const progress = routeStep(status, reached) / (ORDER_FLOW.length - 1)
  const distance = progress * (END_X - START_X)
  return (
    <svg
      viewBox="0 0 320 56"
      role="img"
      aria-label={`${cancelled ? strings.routeStopped : strings.route}: ${statusLabel(status)}`}
      data-progress={progress}
      className={`block h-auto w-full ${cancelled ? 'text-faint' : 'text-brand'}`}
      fill="none"
      stroke="currentColor"
      strokeLinecap="round"
      strokeLinejoin="round"
    >
      <path d={`M${START_X} ${LINE_Y}H${END_X}`} className="stroke-edge" strokeWidth="2.5" strokeDasharray="2 8" />
      <path
        d={`M0 ${LINE_Y}H${END_X - START_X}`}
        strokeWidth="2.5"
        className="route-glide"
        style={{ transform: `translateX(${START_X}px) scaleX(${progress})` }}
      />
      {ORDER_FLOW.map((step, index) => (
        <circle
          key={step}
          cx={START_X + (index / (ORDER_FLOW.length - 1)) * (END_X - START_X)}
          cy={LINE_Y}
          r="3.5"
          strokeWidth="2"
          className={index / (ORDER_FLOW.length - 1) <= progress ? 'fill-current' : 'fill-canvas stroke-edge'}
        />
      ))}
      <g className="route-glide" style={{ transform: `translateX(${START_X + distance}px)` }}>
        <g className={moving ? 'route-ride' : ''} strokeWidth="2">
          <path d="M-13 28H-4L2 34H8L4 16H0M4 20H9" />
          <path d="M-15 17H-6V26H-15z" className="fill-canvas" />
          <circle cx="-9" cy="34" r="4" className="fill-canvas" />
          <circle cx="9" cy="34" r="4" className="fill-canvas" />
          <circle cx="-1" cy="8" r="3.5" className="fill-current" />
          <path d="M-2 13L-4 23H2M-2 15L4 18" />
        </g>
        {cancelled && <path d="M12 6L20 14M20 6L12 14" className="stroke-alert" strokeWidth="2.5" />}
      </g>
    </svg>
  )
}

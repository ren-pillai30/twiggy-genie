/*
  From Uiverse.io by mobinkakei - https://uiverse.io/mobinkakei/grumpy-turtle-41
  MIT License, Copyright (c) mobinkakei (Mobeen)
*/
import { useSlowWait } from '../hooks/useSlowWait'
import { useLanguage } from '../i18n/context'
import './BouncingDotsLoader.css'

interface BouncingDotsLoaderProps {
  label?: string
  compact?: boolean
  waking?: boolean
  color?: string
  className?: string
}

export function BouncingDotsLoader({
  label,
  compact = false,
  waking = true,
  color = '#FC8019',
  className = '',
}: BouncingDotsLoaderProps) {
  const { strings } = useLanguage()
  const slow = useSlowWait()
  const message = slow && waking ? strings.wakingServer : label

  return (
    <div
      role="status"
      aria-label={message ?? strings.loading}
      className={`tg-loader ${compact ? 'tg-loader-compact' : ''} ${className}`}
    >
      <div aria-hidden="true" className="tg-loader-stage" style={{ color }}>
        <div className="tg-loader-wrapper">
          <div className="tg-loader-circle" />
          <div className="tg-loader-circle" />
          <div className="tg-loader-circle" />
          <div className="tg-loader-shadow" />
          <div className="tg-loader-shadow" />
          <div className="tg-loader-shadow" />
        </div>
      </div>
      {message && (
        <p className={`max-w-[300px] text-center font-medium text-muted ${compact ? 'text-xs' : 'text-sm'} ${label ? 'animate-status' : ''}`}>
          {message}
        </p>
      )}
    </div>
  )
}

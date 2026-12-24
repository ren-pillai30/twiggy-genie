import { memo, useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useReadAloud } from '../hooks/useReadAloud'
import { useSpeech } from '../hooks/useSpeech'
import { useLanguage } from '../i18n/context'
import type { Strings } from '../i18n/strings'
import type { ChatEntry, GenieActivity } from '../state/genie'
import { waitLabel } from '../waitLabel'
import { BouncingDotsLoader } from './BouncingDotsLoader'
import { ICONS } from './icons'
import { LanguageToggle } from './LanguageToggle'
import { Markdown } from './Markdown'
import { Button, Chip, Icon } from './ui'

const MAX_CHARS = 1000

interface GeniePaneProps {
  entries: ChatEntry[]
  streaming: boolean
  activity: GenieActivity | null
  initialDraft: string
  onSend: (message: string) => void
  onRetry?: (notice: ChatEntry) => void
  onStop: () => void
}

function activityLabel(activity: GenieActivity, strings: Strings): string {
  if (activity.kind === 'waiting') {
    return `${strings.genieBusy} ${waitLabel(activity.seconds)}`
  }
  const labels: Readonly<Record<string, string>> = strings.genieSteps
  return (activity.kind === 'tool' && labels[activity.name]) || strings.genieThinking
}

interface BubbleProps {
  entry: ChatEntry
  activity: GenieActivity | null
  reading: boolean
  onRead: ((id: string, text: string) => void) | null
  onRetry: ((notice: ChatEntry) => void) | null
}

const Bubble = memo(function Bubble({ entry, activity, reading, onRead, onRetry }: BubbleProps) {
  const { strings } = useLanguage()
  if (entry.role === 'notice') {
    const notice = (
      <p
        role={entry.tone === 'error' ? 'alert' : 'status'}
        className={`animate-rise max-w-[90%] rounded-xl px-3.5 py-2 text-center text-[13px] font-medium ${entry.retryText === undefined ? 'mx-auto' : ''} ${
          entry.tone === 'error' ? 'bg-alert-soft text-alert' : 'bg-veg-soft text-veg-ink'
        }`}
      >
        {entry.text}
        {entry.retryAfter !== undefined && ` ${strings.limitReached} ${waitLabel(entry.retryAfter)}`}
      </p>
    )
    return onRetry && entry.retryText !== undefined ? (
      <div className="flex flex-wrap items-center justify-center gap-2">
        {notice}
        <Button
          variant="outline"
          className="min-h-9 px-3 py-1.5"
          aria-label={`${strings.retry}: ${strings.retryMessage}`}
          onClick={() => onRetry(entry)}
        >
          <Icon path={ICONS.retry} className="h-4 w-4" />
          {strings.retry}
        </Button>
      </div>
    ) : (
      notice
    )
  }
  const mine = entry.role === 'user'
  const readLabel = reading ? strings.stopReading : strings.readAloud
  return (
    <div className={`animate-rise flex items-end gap-1 ${mine ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[85%] break-words px-4 py-2.5 text-[15px] leading-relaxed ${
          mine
            ? 'whitespace-pre-wrap rounded-2xl rounded-br-md bg-inverse text-white'
            : 'rounded-2xl rounded-bl-md bg-strip text-ink'
        }`}
      >
        {mine ? entry.text : entry.text && <Markdown text={entry.text} />}
        {!mine && activity && (
          <BouncingDotsLoader compact label={activityLabel(activity, strings)} waking={activity.kind === 'connecting'} />
        )}
      </div>
      {!mine && onRead && entry.text.trim() && (
        <button
          type="button"
          aria-label={readLabel}
          title={readLabel}
          onClick={() => onRead(entry.id, entry.text)}
          className={`flex h-9 w-9 shrink-0 items-center justify-center rounded-full transition-colors hover:bg-strip hover:text-ink ${
            reading ? 'text-badge' : 'text-muted'
          }`}
        >
          <Icon path={reading ? ICONS.stop : ICONS.speaker} className="h-4 w-4" />
        </button>
      )}
    </div>
  )
})

export function GeniePane({ entries, streaming, activity, initialDraft, onSend, onRetry, onStop }: GeniePaneProps) {
  const { strings, speechLocale } = useLanguage()
  const [draft, setDraft] = useState(initialDraft.slice(0, MAX_CHARS))
  const scroller = useRef<HTMLDivElement>(null)
  const composer = useRef<HTMLTextAreaElement>(null)

  const appendTranscript = useCallback(
    (text: string) => setDraft((current) => `${current} ${text}`.trim().slice(0, MAX_CHARS)),
    [],
  )
  const speech = useSpeech(speechLocale, appendTranscript)
  const { supported: canRead, readingId, toggle: toggleReading, stop: stopReading } = useReadAloud(speechLocale)
  const streamingReply = streaming ? entries.findLastIndex((entry) => entry.role === 'assistant') : -1

  useEffect(() => {
    if (streaming) {
      stopReading()
    }
  }, [streaming, stopReading])

  const retry = useCallback(
    (notice: ChatEntry) => {
      composer.current?.focus()
      onRetry?.(notice)
    },
    [onRetry],
  )

  const listen = () => {
    stopReading()
    speech.start()
  }

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight })
  }, [entries, activity])

  const submit = (event?: FormEvent) => {
    event?.preventDefault()
    if (!draft.trim() || streaming) {
      return
    }
    onSend(draft)
    setDraft('')
  }

  const onKeyDown = (event: KeyboardEvent<HTMLTextAreaElement>) => {
    if (event.key === 'Enter' && !event.shiftKey) {
      event.preventDefault()
      submit()
    }
  }

  return (
    <section
      className="flex max-h-[max(420px,calc(100dvh-var(--header-h)-2rem))] flex-col self-start rounded-2xl border border-line bg-canvas shadow-[var(--shadow-card)] sm:max-h-[max(420px,calc(100dvh-var(--header-h)-2.5rem))] lg:sticky lg:top-[calc(var(--header-h)+1.25rem)]"
      aria-label={strings.genie}
    >
      <header className="flex items-center gap-3 border-b border-line px-5 py-4">
        <span className="flex h-9 w-9 items-center justify-center rounded-full bg-brand-soft text-brand">
          <Icon path={ICONS.genie} className="h-5 w-5" />
        </span>
        <div className="min-w-0 flex-1">
          <h2 className="text-[17px] font-extrabold tracking-tight text-ink-strong">{strings.askGenie}</h2>
          <p className="text-xs text-muted">{strings.tagline}</p>
        </div>
        <LanguageToggle compact className="lg:hidden" />
      </header>
      <div
        ref={scroller}
        role="log"
        aria-label={strings.askGenie}
        aria-live="polite"
        aria-busy={streaming && activity === null}
        tabIndex={0}
        className="focus-inset min-h-0 flex-auto space-y-3 overflow-y-auto px-5 py-5"
      >
        {entries.length === 0 ? (
          <div className="space-y-5 pt-4">
            <p className="animate-rise max-w-md text-[17px] font-semibold leading-snug text-ink">{strings.emptyChat}</p>
            <div className="stagger-rise flex flex-wrap gap-2">
              {strings.suggestions.map((suggestion, index) => (
                <Chip key={index} active={false} onClick={() => onSend(suggestion)}>
                  {suggestion}
                </Chip>
              ))}
            </div>
          </div>
        ) : (
          entries.map((entry, index) => (
            <Bubble
              key={entry.id}
              entry={entry}
              activity={index === entries.length - 1 ? activity : null}
              reading={readingId === entry.id}
              onRetry={onRetry && !streaming ? retry : null}
              onRead={canRead && index !== streamingReply ? toggleReading : null}
            />
          ))
        )}
      </div>
      <form onSubmit={submit} className="border-t border-line p-4">
        <div className="flex items-end gap-2 rounded-2xl border border-edge px-3 py-2 focus-within:border-badge focus-within:ring-1 focus-within:ring-badge">
          <textarea
            ref={composer}
            value={draft}
            onChange={(event) => setDraft(event.target.value.slice(0, MAX_CHARS))}
            onKeyDown={onKeyDown}
            rows={2}
            maxLength={MAX_CHARS}
            placeholder={speech.listening ? strings.listening : strings.askPlaceholder}
            aria-label={strings.askPlaceholder}
            className="min-h-[3rem] flex-1 resize-none bg-transparent py-1 text-base text-ink placeholder:text-faint focus:outline-none sm:text-[15px]"
          />
          <div className="flex items-center gap-1.5 pb-1">
            {speech.supported && (
              <button
                type="button"
                aria-pressed={speech.listening}
                aria-label={speech.listening ? strings.listening : strings.speak}
                title={speech.listening ? strings.listening : strings.speak}
                onClick={speech.listening ? speech.stop : listen}
                className={`flex h-10 w-10 items-center justify-center rounded-full transition-colors ${
                  speech.listening ? 'animate-pulse bg-alert-soft text-alert' : 'text-muted hover:bg-strip hover:text-ink'
                }`}
              >
                <Icon path={ICONS.mic} />
              </button>
            )}
            {streaming ? (
              <Button variant="outline" className="h-10 rounded-full px-4 py-0" onClick={onStop}>
                {strings.stop}
              </Button>
            ) : (
              <Button type="submit" className="h-10 rounded-full px-4 py-0" disabled={!draft.trim()}>
                {strings.send}
              </Button>
            )}
          </div>
        </div>
        <p className="mt-1.5 text-right text-[11px] text-faint tabular-nums">
          {draft.length}/{MAX_CHARS}
        </p>
      </form>
    </section>
  )
}

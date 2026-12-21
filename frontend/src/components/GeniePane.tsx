import { useCallback, useEffect, useRef, useState, type FormEvent, type KeyboardEvent } from 'react'
import { useSpeech } from '../hooks/useSpeech'
import { useLanguage } from '../i18n/context'
import type { ChatEntry } from '../state/genie'
import { Button, PaneHeader } from './ui'

const MAX_CHARS = 1000

interface GeniePaneProps {
  entries: ChatEntry[]
  streaming: boolean
  onSend: (message: string) => void
  onStop: () => void
}

function Bubble({ entry }: { entry: ChatEntry }) {
  if (entry.role === 'notice') {
    return (
      <p
        role={entry.tone === 'error' ? 'alert' : 'status'}
        className={`border-l-2 pl-3 font-mono text-xs ${entry.tone === 'error' ? 'border-paper text-paper' : 'border-strong text-dim'}`}
      >
        {entry.text}
      </p>
    )
  }
  const mine = entry.role === 'user'
  return (
    <div className={`flex ${mine ? 'justify-end' : 'justify-start'}`}>
      <div
        className={`max-w-[85%] whitespace-pre-wrap break-words px-4 py-3 text-[15px] leading-relaxed ${
          mine ? 'bg-paper text-ink' : 'border border-line bg-panel text-paper'
        }`}
      >
        {entry.text || <span className="animate-pulse text-faint">…</span>}
      </div>
    </div>
  )
}

export function GeniePane({ entries, streaming, onSend, onStop }: GeniePaneProps) {
  const { strings, speechLocale } = useLanguage()
  const [draft, setDraft] = useState('')
  const scroller = useRef<HTMLDivElement>(null)

  const appendTranscript = useCallback(
    (text: string) => setDraft((current) => `${current} ${text}`.trim().slice(0, MAX_CHARS)),
    [],
  )
  const speech = useSpeech(speechLocale, appendTranscript)

  useEffect(() => {
    scroller.current?.scrollTo({ top: scroller.current.scrollHeight })
  }, [entries])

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
    <section className="flex min-h-0 flex-col border-line lg:border-r" aria-label={strings.genie}>
      <PaneHeader index="01" title={strings.genie} />
      <div ref={scroller} className="flex-1 space-y-4 overflow-y-auto px-5 py-5" aria-live="polite">
        {entries.length === 0 ? (
          <div className="space-y-5 pt-6">
            <p className="max-w-sm font-serif text-xl leading-snug text-dim">{strings.emptyChat}</p>
            <div className="flex flex-wrap gap-2">
              {strings.suggestions.map((suggestion) => (
                <Button key={suggestion} variant="outline" onClick={() => onSend(suggestion)}>
                  {suggestion}
                </Button>
              ))}
            </div>
          </div>
        ) : (
          entries.map((entry) => <Bubble key={entry.id} entry={entry} />)
        )}
      </div>
      <form onSubmit={submit} className="border-t border-line p-4">
        <div className="flex items-end gap-2">
          <textarea
            value={draft}
            onChange={(event) => setDraft(event.target.value.slice(0, MAX_CHARS))}
            onKeyDown={onKeyDown}
            rows={2}
            maxLength={MAX_CHARS}
            placeholder={speech.listening ? strings.listening : strings.askPlaceholder}
            aria-label={strings.askPlaceholder}
            className="min-h-[3rem] flex-1 resize-none border border-line bg-panel px-3 py-2 text-[15px] text-paper placeholder:text-faint focus:border-paper focus:outline-none"
          />
          <div className="flex flex-col gap-2">
            {speech.supported && (
              <Button
                variant="outline"
                aria-pressed={speech.listening}
                onClick={speech.listening ? speech.stop : speech.start}
                className={speech.listening ? 'animate-pulse border-paper' : ''}
              >
                {speech.listening ? strings.listening : strings.speak}
              </Button>
            )}
            {streaming ? (
              <Button variant="outline" onClick={onStop}>
                {strings.stop}
              </Button>
            ) : (
              <Button type="submit" disabled={!draft.trim()}>
                {strings.send}
              </Button>
            )}
          </div>
        </div>
        <p className="mt-2 text-right font-mono text-[11px] text-faint">
          {draft.length}/{MAX_CHARS}
        </p>
      </form>
    </section>
  )
}

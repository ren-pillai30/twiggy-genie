import { useCallback, useEffect, useRef, useState } from 'react'
import { spokenSentences } from '../spokenText'

const FALLBACK_LOCALE = 'en-IN'

function synthesizer(): SpeechSynthesis | null {
  return 'speechSynthesis' in window && window.speechSynthesis && 'SpeechSynthesisUtterance' in window
    ? window.speechSynthesis
    : null
}

function pickVoice(voices: SpeechSynthesisVoice[], locale: string): SpeechSynthesisVoice | null {
  const matching = (wanted: string) =>
    voices.find((voice) => voice.lang.replace('_', '-').toLowerCase() === wanted.toLowerCase())
  return matching(locale) ?? matching(FALLBACK_LOCALE) ?? null
}

export interface ReadAloud {
  supported: boolean
  readingId: string | null
  toggle: (id: string, text: string) => void
  stop: () => void
}

export function useReadAloud(locale: string): ReadAloud {
  const [readingId, setReadingId] = useState<string | null>(null)
  const queue = useRef<SpeechSynthesisUtterance[]>([])
  const activeId = useRef<string | null>(null)
  const supported = synthesizer() !== null

  const stop = useCallback(() => {
    if (activeId.current === null) {
      return
    }
    activeId.current = null
    queue.current = []
    setReadingId(null)
    synthesizer()?.cancel()
  }, [])

  useEffect(() => {
    synthesizer()?.getVoices()
    window.addEventListener('pagehide', stop)
    return () => {
      window.removeEventListener('pagehide', stop)
      stop()
    }
  }, [stop])

  const toggle = useCallback(
    (id: string, text: string) => {
      const synth = synthesizer()
      const repeated = activeId.current === id
      stop()
      const sentences = spokenSentences(text)
      if (!synth || repeated || sentences.length === 0) {
        return
      }
      const voices = synth.getVoices()
      const voice = pickVoice(voices, locale)
      const utterances = sentences.map((sentence) => {
        const utterance = new SpeechSynthesisUtterance(sentence)
        if (voice) {
          utterance.voice = voice
          utterance.lang = voice.lang
        } else if (voices.length === 0) {
          utterance.lang = locale
        }
        return utterance
      })
      const finish = () => {
        if (queue.current === utterances) {
          stop()
        }
      }
      utterances.forEach((utterance, index) => {
        utterance.onerror = finish
        if (index === utterances.length - 1) {
          utterance.onend = finish
        }
      })
      queue.current = utterances
      activeId.current = id
      setReadingId(id)
      utterances.forEach((utterance) => synth.speak(utterance))
    },
    [locale, stop],
  )

  return { supported, readingId, toggle, stop }
}

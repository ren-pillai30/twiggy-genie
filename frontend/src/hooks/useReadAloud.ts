import { useCallback, useEffect, useRef, useState } from 'react'
import { spokenSentences } from '../spokenText'

const FALLBACK_LOCALE = 'en-IN'
const VOICES_WAIT_MS = 1000
const START_WAIT_MS = 5000

interface Reading {
  id: string
  utterance: SpeechSynthesisUtterance | null
}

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

async function loadVoices(synth: SpeechSynthesis): Promise<SpeechSynthesisVoice[]> {
  const ready = synth.getVoices()
  if (ready.length > 0) {
    return ready
  }
  return new Promise((resolve) => {
    const settle = () => {
      window.clearTimeout(timer)
      synth.removeEventListener?.('voiceschanged', settle)
      resolve(synth.getVoices())
    }
    const timer = window.setTimeout(settle, VOICES_WAIT_MS)
    synth.addEventListener?.('voiceschanged', settle)
  })
}

export interface ReadAloud {
  supported: boolean
  readingId: string | null
  toggle: (id: string, text: string) => void
  stop: () => void
}

export function useReadAloud(locale: string): ReadAloud {
  const [readingId, setReadingId] = useState<string | null>(null)
  const current = useRef<Reading | null>(null)
  const startTimer = useRef<number | undefined>(undefined)
  const voiceFailed = useRef(false)
  const supported = synthesizer() !== null

  const stop = useCallback(() => {
    if (current.current === null) {
      return
    }
    current.current = null
    window.clearTimeout(startTimer.current)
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

  const read = useCallback(
    (synth: SpeechSynthesis, reading: Reading, sentences: string[], preferred: SpeechSynthesisVoice | null) => {
      const speak = (index: number, fresh: boolean) => {
        const sentence = sentences[index]
        if (sentence === undefined) {
          stop()
          return
        }
        const voice = voiceFailed.current ? null : preferred
        const utterance = new SpeechSynthesisUtterance(sentence)
        if (voice) {
          utterance.voice = voice
          utterance.lang = voice.lang
        }
        const live = () => current.current === reading && reading.utterance === utterance
        const fail = () => {
          if (!live()) {
            return
          }
          window.clearTimeout(startTimer.current)
          if (voice) {
            voiceFailed.current = true
            speak(index, true)
          } else {
            stop()
          }
        }
        utterance.onstart = () => {
          if (live()) {
            window.clearTimeout(startTimer.current)
          }
        }
        utterance.onend = () => {
          if (live()) {
            window.clearTimeout(startTimer.current)
            speak(index + 1, false)
          }
        }
        utterance.onerror = fail
        reading.utterance = utterance
        if (fresh) {
          synth.cancel()
        }
        if (synth.paused) {
          synth.resume()
        }
        startTimer.current = window.setTimeout(fail, START_WAIT_MS)
        synth.speak(utterance)
      }
      speak(0, true)
    },
    [stop],
  )

  const toggle = useCallback(
    (id: string, text: string) => {
      const synth = synthesizer()
      const repeated = current.current?.id === id
      stop()
      const sentences = spokenSentences(text)
      if (!synth || repeated || sentences.length === 0) {
        return
      }
      const reading: Reading = { id, utterance: null }
      current.current = reading
      setReadingId(id)
      void loadVoices(synth).then((voices) => {
        if (current.current === reading) {
          read(synth, reading, sentences, pickVoice(voices, locale))
        }
      })
    },
    [locale, read, stop],
  )

  return { supported, readingId, toggle, stop }
}

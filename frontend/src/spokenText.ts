const MARKERS = /^\s*(?:#{1,6}|[-*•])\s+/gm
const EMPHASIS = /\*+/g
const PICTOGRAPHS = /[\p{Extended_Pictographic}\u{FE0F}\u{200D}]/gu
const SENTENCE_END = /([^\d\s][.!?।])\s+/g

export function spokenSentences(text: string): string[] {
  return text
    .replace(MARKERS, '')
    .replace(EMPHASIS, '')
    .replace(PICTOGRAPHS, '')
    .replace(SENTENCE_END, '$1\n')
    .split('\n')
    .map((sentence) => sentence.trim())
    .filter(Boolean)
}

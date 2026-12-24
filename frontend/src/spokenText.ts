const MAX_CHUNK = 200
const MIN_CLAUSE = 80
const LINK = /!?\[([^\]]*)\]\([^)]*\)/g
const URL = /<?\bhttps?:\/\/[^\s<>)]+>?/g
const MARKERS = /^[^\S\n]*(?:#{1,6}|[-*+•>])[^\S\n]+/gm
const EMPHASIS = /\*+|`+|~~|(?<![\p{L}\p{N}])_+|_+(?![\p{L}\p{N}])/gu
const PICTOGRAPHS = /[\p{Extended_Pictographic}\u{FE0F}\u{200D}]/gu
const SENTENCE_END = /([^\d\s][.!?।])\s+/g
const SPEAKABLE = /[\p{L}\p{N}]/u

function chunks(sentence: string): string[] {
  const parts: string[] = []
  let rest = sentence
  while (rest.length > MAX_CHUNK) {
    const head = rest.slice(0, MAX_CHUNK + 1)
    const clause = Math.max(...[', ', '; ', ': '].map((mark) => head.lastIndexOf(mark))) + 1
    const space = head.lastIndexOf(' ')
    const cut = clause > MIN_CLAUSE ? clause : space > 0 ? space : MAX_CHUNK
    parts.push(rest.slice(0, cut).trim())
    rest = rest.slice(cut).trim()
  }
  return [...parts, rest]
}

export function spokenSentences(text: string): string[] {
  return text
    .replace(LINK, '$1')
    .replace(URL, '')
    .replace(MARKERS, '')
    .replace(EMPHASIS, '')
    .replace(PICTOGRAPHS, '')
    .replace(SENTENCE_END, '$1\n')
    .split('\n')
    .map((sentence) => sentence.trim())
    .filter((sentence) => SPEAKABLE.test(sentence))
    .flatMap(chunks)
}

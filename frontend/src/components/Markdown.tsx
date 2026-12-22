import type { ReactNode } from 'react'

const INLINE = /\*\*(?=\S)(.+?)(?:\*\*|\*?$)|\*(?=\S)([^*\n]*[^\s*])\*(?!\*)/gm
const BULLET = /^\s*[-*•]\s+(.*)$/
const NUMBERED = /^\s*(\d{1,3})[.)]\s+(.*)$/
const HEADING = /^\s*#{1,6}\s+(.*)$/
const DANGLING = /[^\S\n]*\*\*$/gm

type Block =
  | { kind: 'text'; lines: string[] }
  | { kind: 'heading'; text: string }
  | { kind: 'bullets'; items: string[] }
  | { kind: 'numbers'; start: number; items: string[] }

function inline(text: string): ReactNode[] {
  const nodes: ReactNode[] = []
  let cursor = 0
  for (const match of text.matchAll(INLINE)) {
    nodes.push(text.slice(cursor, match.index))
    nodes.push(
      match[1] === undefined ? (
        <em key={match.index}>{match[2]}</em>
      ) : (
        <strong key={match.index} className="font-bold">
          {match[1]}
        </strong>
      ),
    )
    cursor = match.index + match[0].length
  }
  nodes.push(text.slice(cursor).replace(DANGLING, ''))
  return nodes
}

function parse(text: string): Block[] {
  const blocks: Block[] = []
  let gap = false
  for (const line of text.split(/\r?\n/)) {
    if (!line.trim()) {
      gap = true
      continue
    }
    const last = blocks.at(-1)
    const heading = HEADING.exec(line)
    const bullet = BULLET.exec(line)
    const numbered = NUMBERED.exec(line)
    if (heading) {
      blocks.push({ kind: 'heading', text: heading[1] ?? '' })
    } else if (bullet) {
      if (last?.kind === 'bullets') {
        last.items.push(bullet[1] ?? '')
      } else {
        blocks.push({ kind: 'bullets', items: [bullet[1] ?? ''] })
      }
    } else if (numbered) {
      if (last?.kind === 'numbers') {
        last.items.push(numbered[2] ?? '')
      } else {
        blocks.push({ kind: 'numbers', start: Number(numbered[1]), items: [numbered[2] ?? ''] })
      }
    } else if (last?.kind === 'text' && !gap) {
      last.lines.push(line)
    } else {
      blocks.push({ kind: 'text', lines: [line] })
    }
    gap = false
  }
  return blocks
}

function renderBlock(block: Block, key: number): ReactNode {
  switch (block.kind) {
    case 'heading':
      return (
        <p key={key} className="font-bold">
          {inline(block.text)}
        </p>
      )
    case 'bullets':
      return (
        <ul key={key} className="list-disc space-y-1 pl-5">
          {block.items.map((item, index) => (
            <li key={index}>{inline(item)}</li>
          ))}
        </ul>
      )
    case 'numbers':
      return (
        <ol key={key} start={block.start} className="list-decimal space-y-1 pl-5">
          {block.items.map((item, index) => (
            <li key={index}>{inline(item)}</li>
          ))}
        </ol>
      )
    case 'text':
      return (
        <p key={key} className="whitespace-pre-wrap">
          {inline(block.lines.join('\n'))}
        </p>
      )
  }
}

export function Markdown({ text }: { text: string }) {
  return <div className="space-y-2">{parse(text).map(renderBlock)}</div>
}

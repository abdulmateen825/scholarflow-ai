import type { Editor, JSONContent } from '@tiptap/react'
import type { Node } from '@tiptap/pm/model'

export type Section = { index: number; id: string | null; heading: string; headingPos: number; from: number; to: number }

/** Splits the page at its main headings, by the same rules as the server. */
export function sectionsOf(doc: Node): Section[] {
  const found: Section[] = []
  let current: Omit<Section, 'index'> = { id: null, heading: '', headingPos: -1, from: 0, to: 0 }
  let open = true
  const close = () => { if (current.heading || current.to > current.from) found.push({ ...current, index: found.length }) }
  doc.forEach((node, offset) => {
    const level = node.type.name === 'heading' ? node.attrs.level : 0
    if (level === 2) {
      close()
      const start = offset + node.nodeSize
      current = { id: node.attrs.sectionId ?? null, heading: node.textContent.trim(), headingPos: offset, from: start, to: start }
      open = true
    } else if (level === 1 || node.type.name === 'references') {
      if (current.to > current.from || current.headingPos >= 0) open = false
      else current.from = current.to = offset + node.nodeSize
    } else if (open) current.to = offset + node.nodeSize
  })
  close()
  return found
}

/** Adds a block below the paragraph being edited, so a sentence is never cut in two. An empty line is replaced. */
export function addBlock(editor: Editor, block: JSONContent) {
  const { $from } = editor.state.selection
  const chain = editor.chain().focus()
  if ($from.depth === 0) return chain.insertContent(block).run()
  const top = $from.node(1), from = $from.before(1), to = $from.after(1)
  return chain.insertContentAt(top.type.name === 'paragraph' && !top.content.size ? { from, to } : to, block).run()
}

export const sectionAt = (sections: Section[], position: number) => sections.findLast(item => item.headingPos >= 0 && item.headingPos <= position)

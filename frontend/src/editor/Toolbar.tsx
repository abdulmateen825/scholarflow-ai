import { useRef, useState } from 'react'
import type { KeyboardEvent, ReactNode } from 'react'
import { useEditorState } from '@tiptap/react'
import type { Editor } from '@tiptap/react'
import { Icon } from '../components/ui'
import type { IconName } from '../components/ui'

export type Insert = 'link' | 'cite' | 'picture' | 'diagram' | 'maths' | 'table' | 'history'
const BLOCKS = [{ value: 'p', label: 'Normal text' }, { value: '1', label: 'Title' }, { value: '2', label: 'Section heading' }, { value: '3', label: 'Subheading' }, { value: '4', label: 'Small heading' }]
const mac = /Mac|iPhone|iPad/.test(navigator.userAgent)
const keys = (value: string) => (mac ? value.replace('Ctrl', '⌘') : value)

type ToolProps = { label: string; shortcut?: string; icon?: IconName; on?: boolean; disabled?: boolean; run: () => void; children?: ReactNode }

function Tool({ label, shortcut, icon, on, disabled, run, children }: ToolProps) {
  return (
    <button type="button" className="tool" aria-label={label} aria-pressed={on} aria-disabled={disabled || undefined} title={shortcut ? `${label} (${keys(shortcut)})` : label}
      onMouseDown={event => event.preventDefault()} onClick={() => { if (!disabled) run() }}>
      {icon ? <Icon name={icon} /> : children}
    </button>
  )
}

export function Toolbar({ editor, onInsert }: { editor: Editor; onInsert: (kind: Insert) => void }) {
  const bar = useRef<HTMLDivElement>(null)
  const [active, setActive] = useState(0)
  const now = useEditorState({
    editor,
    selector: ({ editor: current }) => ({
      block: current.isActive('heading') ? String(current.getAttributes('heading').level) : 'p',
      bold: current.isActive('bold'), italic: current.isActive('italic'), underline: current.isActive('underline'), strike: current.isActive('strike'),
      bullets: current.isActive('bulletList'), numbers: current.isActive('orderedList'), quote: current.isActive('blockquote'), link: current.isActive('link'), table: current.isActive('table'),
      undo: current.can().undo(), redo: current.can().redo(),
    }),
  })
  const chain = () => editor.chain().focus()
  const setBlock = (value: string) => (value === 'p' ? chain().setParagraph().run() : chain().setHeading({ level: Number(value) as 1 | 2 | 3 | 4 }).run())

  // One Tab stop for the whole bar; arrow keys move inside it.
  const controls = () => Array.from(bar.current?.querySelectorAll<HTMLElement>('button, select') ?? [])
  const move = (event: KeyboardEvent) => {
    const step = { ArrowRight: 1, ArrowLeft: -1 }[event.key]
    if (!step && event.key !== 'Home' && event.key !== 'End') return
    const items = controls()
    const next = step ? (items.indexOf(event.target as HTMLElement) + step + items.length) % items.length : event.key === 'Home' ? 0 : items.length - 1
    event.preventDefault()
    items[next].focus()
  }
  const setStops = (node: HTMLDivElement | null) => {
    bar.current = node
    controls().forEach((item, index) => { item.tabIndex = index === active ? 0 : -1 })
  }

  return (
    <div ref={setStops} className="toolbar" role="toolbar" aria-label="Formatting" aria-controls="draft-page" onKeyDown={move}
      onFocus={event => setActive(Math.max(0, controls().indexOf(event.target)))}>
      <div className="tool-group">
        <Tool label="Undo" shortcut="Ctrl+Z" icon="undo" disabled={!now.undo} run={() => chain().undo().run()} />
        <Tool label="Redo" shortcut="Ctrl+Y" icon="redo" disabled={!now.redo} run={() => chain().redo().run()} />
      </div>
      <div className="tool-group">
        <select aria-label="Text style" value={now.block} onChange={event => setBlock(event.target.value)}>{BLOCKS.map(item => <option key={item.value} value={item.value}>{item.label}</option>)}</select>
      </div>
      <div className="tool-group">
        <Tool label="Bold" shortcut="Ctrl+B" on={now.bold} run={() => chain().toggleBold().run()}><b>B</b></Tool>
        <Tool label="Italic" shortcut="Ctrl+I" on={now.italic} run={() => chain().toggleItalic().run()}><i>I</i></Tool>
        <Tool label="Underline" shortcut="Ctrl+U" on={now.underline} run={() => chain().toggleUnderline().run()}><u>U</u></Tool>
        <Tool label="Strikethrough" shortcut="Ctrl+Shift+S" on={now.strike} run={() => chain().toggleStrike().run()}><s>S</s></Tool>
      </div>
      <div className="tool-group">
        <Tool label="Bulleted list" shortcut="Ctrl+Shift+8" icon="bullets" on={now.bullets} run={() => chain().toggleBulletList().run()} />
        <Tool label="Numbered list" shortcut="Ctrl+Shift+7" icon="numbers" on={now.numbers} run={() => chain().toggleOrderedList().run()} />
        <Tool label="Quote" shortcut="Ctrl+Shift+B" icon="quote" on={now.quote} run={() => chain().toggleBlockquote().run()} />
      </div>
      <div className="tool-group">
        <Tool label="Link" shortcut="Ctrl+K" icon="link" on={now.link} run={() => onInsert('link')} />
        <Tool label="Cite a source" icon="cite" run={() => onInsert('cite')} />
        <Tool label="Add a picture" icon="image" run={() => onInsert('picture')} />
        <Tool label="Add a diagram" icon="diagram" run={() => onInsert('diagram')} />
        <Tool label="Add a table" icon="table" disabled={now.table} run={() => onInsert('table')} />
        <Tool label="Add a formula" icon="maths" run={() => onInsert('maths')} />
        <Tool label="Add a dividing line" icon="rule" run={() => chain().setHorizontalRule().run()} />
      </div>
      {now.table && (
        <div className="tool-group tool-table" role="group" aria-label="Table">
          {([['Add row', () => chain().addRowAfter().run()], ['Add column', () => chain().addColumnAfter().run()], ['Remove row', () => chain().deleteRow().run()], ['Remove column', () => chain().deleteColumn().run()], ['Remove table', () => chain().deleteTable().run()]] as const)
            .map(([label, run]) => <button key={label} type="button" className="tool tool-word" onMouseDown={event => event.preventDefault()} onClick={run}>{label}</button>)}
        </div>
      )}
    </div>
  )
}

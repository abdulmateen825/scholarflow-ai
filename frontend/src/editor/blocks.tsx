import { useId, useState } from 'react'
import { NodeViewWrapper } from '@tiptap/react'
import type { ReactNodeViewProps } from '@tiptap/react'
import { Diagram } from '../components/Diagram'
import { ChartFigure } from '../components/Figure'
import { Button, Icon } from '../components/ui'
import { pictureUrl } from '../lib/documents'
import { EXAMPLES } from '../lib/mermaid'
import { usePage } from './context'
import { takeOpenRequest } from './open'

function Caption({ node, updateAttributes, editor }: Pick<ReactNodeViewProps, 'node' | 'updateAttributes' | 'editor'>) {
  const text: string = node.attrs.caption ?? ''
  return editor.isEditable
    ? <input aria-label="Caption" value={text} placeholder="Add a caption" onChange={event => updateAttributes({ caption: event.target.value })} />
    : <span>{text}</span>
}

export function MermaidBlock({ node, updateAttributes, deleteNode, editor, selected }: ReactNodeViewProps) {
  const [editing, setEditing] = useState(takeOpenRequest)
  const [pane, setPane] = useState<'code' | 'preview'>('code')
  const id = useId()
  const code: string = node.attrs.code ?? ''
  return (
    <NodeViewWrapper as="figure" className={`figure block ${selected ? 'is-selected' : ''}`} contentEditable={false}>
      {editing && editor.isEditable ? (
        <div className="diagram-editor" data-pane={pane}>
          <div className="diagram-tabs" role="group" aria-label="Diagram view">
            <Button tone="quiet" aria-pressed={pane === 'code'} onClick={() => setPane('code')}>Code</Button>
            <Button tone="quiet" aria-pressed={pane === 'preview'} onClick={() => setPane('preview')}>Preview</Button>
          </div>
          <div className="diagram-code">
            <label htmlFor={id}>Mermaid code</label>
            <textarea id={id} value={code} rows={Math.min(18, Math.max(8, code.split('\n').length + 1))} spellCheck={false} onChange={event => updateAttributes({ code: event.target.value })} />
            <label className="diagram-example"><span>Start from an example</span>
              <select value="" onChange={event => updateAttributes({ code: EXAMPLES[event.target.value].code })}>
                <option value="" disabled>Choose a type</option>
                {Object.entries(EXAMPLES).map(([type, example]) => <option key={type} value={type}>{example.name}</option>)}
              </select>
            </label>
          </div>
          <div className="diagram-preview"><Diagram code={code} label={node.attrs.caption} wait={350} /></div>
        </div>
      ) : <Diagram code={code} label={node.attrs.caption} />}
      <figcaption><Caption node={node} updateAttributes={updateAttributes} editor={editor} /></figcaption>
      {editor.isEditable && (
        <div className="block-tools">
          <Button tone="quiet" icon={editing ? 'check' : 'pen'} onClick={() => setEditing(value => !value)}>{editing ? 'Done' : 'Edit diagram'}</Button>
          <Button tone="quiet" icon="trash" onClick={deleteNode}>Remove</Button>
        </div>
      )}
    </NodeViewWrapper>
  )
}

export function PictureBlock({ node, updateAttributes, deleteNode, editor, selected }: ReactNodeViewProps) {
  const [broken, setBroken] = useState('')
  const { src, caption, credit, creditUrl } = node.attrs
  return (
    <NodeViewWrapper as="figure" className={`figure block ${selected ? 'is-selected' : ''}`} contentEditable={false}>
      {broken === src ? <p className="warn"><Icon name="alert" />This picture did not load. Check your connection, or remove it and add another.</p>
        : <img src={pictureUrl(src)} alt={caption || 'Picture without a caption'} onError={() => setBroken(src)} />}
      <figcaption>
        <Caption node={node} updateAttributes={updateAttributes} editor={editor} />
        {creditUrl ? <a href={creditUrl} target="_blank" rel="noreferrer">{credit}</a>
          : editor.isEditable ? <input aria-label="Credit" value={credit ?? ''} placeholder="Add a credit if the picture is not yours" onChange={event => updateAttributes({ credit: event.target.value })} /> : <span>{credit}</span>}
      </figcaption>
      {editor.isEditable && <div className="block-tools"><Button tone="quiet" icon="trash" onClick={deleteNode}>Remove</Button></div>}
    </NodeViewWrapper>
  )
}

export function ChartBlock({ node, deleteNode, editor, selected }: ReactNodeViewProps) {
  return (
    <NodeViewWrapper className={`block ${selected ? 'is-selected' : ''}`} contentEditable={false}>
      <ChartFigure chart={{ ...node.attrs.chart, caption: node.attrs.caption }} />
      {editor.isEditable && <div className="block-tools"><Button tone="quiet" icon="trash" onClick={deleteNode}>Remove</Button></div>}
    </NodeViewWrapper>
  )
}

const hostOf = (url: string) => { try { return new URL(url).hostname.replace(/^www\./, '') } catch { return '' } }

export function CitationChip({ node, selected }: ReactNodeViewProps) {
  const { sources, references } = usePage()
  const id: string = node.attrs.sourceId
  const source = sources.find(item => item.id === id)
  const inText = references.find(item => item.id === id)?.in_text
  const url = source && (source.url || (source.doi && `https://doi.org/${source.doi}`))
  const name = source ? `Source ${id}: ${source.title}` : `Source ${id} is missing`
  return (
    <NodeViewWrapper as="span" className={`cite ${selected ? 'is-selected' : ''} ${source ? '' : 'is-missing'}`}>
      {url ? <a href={url} target="_blank" rel="noreferrer" aria-label={name}>[{id}]</a> : <span className="cite-mark" tabIndex={0} role="note" aria-label={name}>[{id}]</span>}
      <span className="cite-card" aria-hidden="true">
        {source ? <><b>{source.title}</b><small>{[source.authors.slice(0, 3).join(', '), source.year, source.container || hostOf(source.url)].filter(Boolean).join(', ')}</small>{inText && <small>Shown as {inText} when you export</small>}</>
          : <b>This source is no longer in your list. Remove the citation or pick another source.</b>}
      </span>
    </NodeViewWrapper>
  )
}

export function ReferenceBlock({ selected }: ReactNodeViewProps) {
  const { references, style } = usePage()
  return (
    <NodeViewWrapper as="section" className={`references block ${selected ? 'is-selected' : ''}`} contentEditable={false} aria-label="Reference list">
      <h2>{style === 'mla' ? 'Works Cited' : 'References'}</h2>
      {references.length ? (
        <ul>{references.map(item => (
          <li key={item.id}>
            {item.runs.map((run, index) => {
              const text = run.italic ? <em key={index}>{run.text}</em> : run.text
              return run.url ? <a key={index} href={run.url} target="_blank" rel="noreferrer">{text}</a> : text
            })}
          </li>
        ))}</ul>
      ) : <p className="hint">Sources you cite are listed here and stay up to date.</p>}
    </NodeViewWrapper>
  )
}

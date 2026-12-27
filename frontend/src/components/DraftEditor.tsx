import { useEffect, useRef, useState } from 'react'
import { AnimatePresence, motion } from 'motion/react'
import { messageOf } from '../lib/api'
import { notify } from '../lib/feedback'
import type { AssignmentDraft, DraftImage, DraftSection } from '../lib/types'
import { ChartFigure } from './Figure'
import { PaperBody, References } from './Paper'
import { Button, Icon } from './ui'

const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/gif']
const MAX_IMAGE = 3 * 1024 * 1024
const newKey = () => crypto.randomUUID()

function readImage(file: File): Promise<DraftImage> {
  if (!IMAGE_TYPES.includes(file.type)) return Promise.reject(new Error('Choose a PNG, JPEG or GIF image.'))
  if (file.size > MAX_IMAGE) return Promise.reject(new Error('Images can be up to 3 MB. Choose a smaller one.'))
  return new Promise((resolve, reject) => {
    const reader = new FileReader()
    reader.onerror = () => reject(new Error('That image could not be read. Try another file.'))
    reader.onload = () => resolve({ query: file.name, url: String(reader.result), caption: file.name.replace(/\.\w+$/, '') })
    reader.readAsDataURL(file)
  })
}

function ImagePicker({ label, onPick }: { label: string; onPick: (image: DraftImage) => void }) {
  return (
    <label className="btn btn-quiet file-btn">
      <Icon name="image" />{label}
      <input type="file" accept={IMAGE_TYPES.join(',')} onChange={event => {
        const file = event.currentTarget.files?.[0]
        event.currentTarget.value = ''
        if (file) readImage(file).then(onPick, error => notify.error(messageOf(error)))
      }} />
    </label>
  )
}

type Props = {
  draft: AssignmentDraft
  onSave: (draft: AssignmentDraft) => Promise<void>
  onDirty: (dirty: boolean) => void
}

export function DraftEditor({ draft, onSave, onDirty }: Props) {
  const [working, setWorking] = useState(draft)
  const [keys, setKeys] = useState(() => draft.sections.map(newKey))
  const [baseline, setBaseline] = useState(() => JSON.stringify(draft))
  const [preview, setPreview] = useState(false)
  const [saving, setSaving] = useState(false)
  const areas = useRef(new Map<string, HTMLTextAreaElement>())
  const dirty = JSON.stringify(working) !== baseline
  const words = working.sections.reduce((total, section) => total + (section.body.match(/\S+/g)?.length ?? 0), 0)

  useEffect(() => { onDirty(dirty) }, [dirty, onDirty])

  const change = (index: number, update: Partial<DraftSection>) => setWorking(current => ({
    ...current, sections: current.sections.map((section, position) => (position === index ? { ...section, ...update } : section)),
  }))
  const add = () => {
    setWorking(current => ({ ...current, sections: [...current.sections, { heading: '', body: '', chart: null, image: null }] }))
    setKeys(current => [...current, newKey()])
  }
  const remove = (index: number) => {
    setWorking(current => ({ ...current, sections: current.sections.filter((_, position) => position !== index) }))
    setKeys(current => current.filter((_, position) => position !== index))
  }
  const wrap = (index: number, mark: string) => {
    const area = areas.current.get(keys[index])
    if (!area) return
    const { selectionStart: start, selectionEnd: end } = area
    const body = working.sections[index].body
    const inner = body.slice(start, end) || 'text'
    change(index, { body: body.slice(0, start) + mark + inner + mark + body.slice(end) })
    requestAnimationFrame(() => { area.focus(); area.setSelectionRange(start + mark.length, start + mark.length + inner.length) })
  }
  const save = async () => {
    if (!dirty || saving) return
    setSaving(true)
    try {
      await onSave(working)
      setBaseline(JSON.stringify(working))
    } catch (error) {
      notify.error(messageOf(error))
    } finally {
      setSaving(false)
    }
  }

  return (
    <div className="editor" onKeyDown={event => {
      if ((event.ctrlKey || event.metaKey) && event.key.toLowerCase() === 's') { event.preventDefault(); void save() }
    }}>
      <div className="editor-bar">
        <span role="status">{saving ? 'Saving' : dirty ? 'Unsaved changes' : 'All changes saved'}</span>
        <span>{words.toLocaleString('en')} words</span>
        <div>
          <Button tone="quiet" aria-pressed={preview} onClick={() => setPreview(value => !value)}>{preview ? 'Keep editing' : 'Preview'}</Button>
          <Button tone="primary" busy={saving} disabled={!dirty} onClick={() => void save()}>Save draft</Button>
        </div>
      </div>
      <article className="paper">
        <h2 className="sr-only">Draft</h2>
        <label className="ghost ghost-title"><span className="sr-only">Draft title</span>
          <textarea rows={1} maxLength={200} value={working.title} placeholder="Title" onChange={event => setWorking(current => ({ ...current, title: event.target.value.replace(/\n/g, ' ') }))} />
        </label>
        <label className="ghost ghost-author"><span className="sr-only">Author</span>
          <input maxLength={160} value={working.author ?? ''} placeholder="Your name" onChange={event => setWorking(current => ({ ...current, author: event.target.value }))} />
        </label>
        <AnimatePresence initial={false}>
          {working.sections.map((section, index) => (
            <motion.section key={keys[index]} className="editor-section"
              initial={{ opacity: 0, height: 0 }} animate={{ opacity: 1, height: 'auto' }} exit={{ opacity: 0, height: 0 }}
              transition={{ duration: 0.26 }}>
              <label className="ghost ghost-heading"><span className="sr-only">Heading for section {index + 1}</span>
                <textarea rows={1} maxLength={200} value={section.heading} placeholder="Section heading" onChange={event => change(index, { heading: event.target.value.replace(/\n/g, ' ') })} />
              </label>
              {preview ? <PaperBody text={section.body} references={working.references} /> : (
                <textarea ref={node => { if (node) areas.current.set(keys[index], node); else areas.current.delete(keys[index]) }}
                  aria-label={`Text of section ${index + 1}`} value={section.body} placeholder="Write this section"
                  rows={3}
                  onChange={event => change(index, { body: event.target.value })} />
              )}
              {section.chart && <ChartFigure chart={section.chart} />}
              {section.image?.url && (
                <figure className="figure">
                  <img src={section.image.url} alt={section.image.caption || 'Figure'} />
                  <div className="figure-edit">
                    <input aria-label={`Image caption for section ${index + 1}`} value={section.image.caption} placeholder="Caption" onChange={event => change(index, { image: { ...section.image!, caption: event.target.value } })} />
                    <Button tone="quiet" onClick={() => change(index, { image: null })}>Remove image</Button>
                  </div>
                </figure>
              )}
              {!preview && (
                <div className="section-tools" role="group" aria-label={`Tools for section ${index + 1}`}>
                  <button type="button" className="icon-btn" aria-label="Bold" onMouseDown={event => event.preventDefault()} onClick={() => wrap(index, '**')}><b>B</b></button>
                  <button type="button" className="icon-btn" aria-label="Italic" onMouseDown={event => event.preventDefault()} onClick={() => wrap(index, '*')}><i>I</i></button>
                  <ImagePicker label={section.image?.url ? 'Replace image' : 'Add image'} onPick={image => change(index, { image })} />
                  <Button tone="quiet" icon="trash" disabled={working.sections.length === 1} onClick={() => remove(index)}>Remove section</Button>
                </div>
              )}
            </motion.section>
          ))}
        </AnimatePresence>
        {!preview && <Button icon="plus" className="add-section" onClick={add}>Add section</Button>}
        <References items={working.references} />
      </article>
    </div>
  )
}

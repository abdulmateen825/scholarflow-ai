import { useEffect, useRef, useState } from 'react'
import ReactMarkdown from 'react-markdown'
import type { AssignmentChartData } from '../AssignmentChart'

export type AssignmentDraft = {
  title: string
  author?: string
  sections: {
    heading: string
    body: string
    chart: AssignmentChartData | null
    image: { query: string; url: string; caption: string } | null
  }[]
  references: { id: number; title: string; url: string; citation: string }[]
}

type AssignmentEditorProps = {
  draft: AssignmentDraft
  onSave: (draft: AssignmentDraft) => Promise<void>
}

const MAX_IMAGE_SIZE = 3 * 1024 * 1024
const IMAGE_TYPES = ['image/png', 'image/jpeg', 'image/gif']

export function AssignmentEditor({ draft, onSave }: AssignmentEditorProps) {
  const [workingDraft, setWorkingDraft] = useState(draft)
  const [saving, setSaving] = useState(false)
  const [saveError, setSaveError] = useState('')
  const [previewSections, setPreviewSections] = useState<number[]>([])
  const [imageError, setImageError] = useState('')
  const inputRefs = useRef<Array<HTMLTextAreaElement | null>>([])
  const dirty = JSON.stringify(workingDraft) !== JSON.stringify(draft)

  useEffect(() => {
    setWorkingDraft(draft)
    setSaveError('')
    setPreviewSections([])
  }, [draft])

  const updateSection = (index: number, update: Partial<AssignmentDraft['sections'][number]>) => {
    setWorkingDraft(current => ({
      ...current,
      sections: current.sections.map((section, sectionIndex) =>
        sectionIndex === index ? { ...section, ...update } : section,
      ),
    }))
  }

  const addSection = (image?: AssignmentDraft['sections'][number]['image']) => {
    setWorkingDraft(current => ({
      ...current,
      sections: [...current.sections, { heading: image ? 'Image' : '', body: '', chart: null, image: image ?? null }],
    }))
  }

  const addImage = (index: number | null, file: File) => {
    setImageError('')
    if (!IMAGE_TYPES.includes(file.type)) {
      setImageError('Choose a PNG, JPEG, GIF, or WebP image.')
      return
    }
    if (file.size > MAX_IMAGE_SIZE) {
      setImageError('Images must be 3 MB or smaller.')
      return
    }

    const reader = new FileReader()
    reader.onerror = () => setImageError('The selected image could not be read. Please try another file.')
    reader.onload = () => {
      if (typeof reader.result !== 'string') {
        setImageError('The selected image could not be read. Please try another file.')
        return
      }
      const image = { query: file.name, url: reader.result, caption: file.name }
      if (index === null) addSection(image)
      else updateSection(index, { image })
    }
    reader.readAsDataURL(file)
  }

  const insertFormatting = (index: number, marker: string) => {
    const textarea = inputRefs.current[index]
    const section = workingDraft.sections[index]
    if (!textarea || !section) return
    const start = textarea.selectionStart
    const end = textarea.selectionEnd
    const selected = section.body.slice(start, end) || 'text'
    const formatted = `${marker}${selected}${marker}`
    updateSection(index, { body: section.body.slice(0, start) + formatted + section.body.slice(end) })
  }

  const save = async () => {
    setSaveError('')
    setSaving(true)
    try {
      await onSave(workingDraft)
    } catch (error) {
      setSaveError(error instanceof Error ? error.message : 'Your draft could not be saved.')
    } finally {
      setSaving(false)
    }
  }

  return (
    <section className="assignment-editor" aria-label="Assignment draft editor">
      <div className="editor-toolbar">
        <div>
          <span className="eyebrow">YOUR DRAFT</span>
          <p>Write and organize your work. Your changes stay here until you save.</p>
        </div>
        <div className="editor-toolbar-actions">
          <button className="button secondary" type="button" onClick={() => addSection()}>+ Text section</button>
          <label className="button secondary editor-image-button">
            + Add image
            <input
              type="file"
              accept={IMAGE_TYPES.join(',')}
              aria-label="Add an image to the draft"
              onChange={event => {
                const file = event.currentTarget.files?.[0]
                if (file) addImage(null, file)
                event.currentTarget.value = ''
              }}
            />
          </label>
          <button className="button primary" type="button" disabled={!dirty || saving} onClick={() => void save()}>
            {saving ? 'Saving…' : 'Save draft'}
          </button>
        </div>
      </div>

      <div className="editor-canvas">
        <label className="canvas-title">
          <span>Assignment title</span>
          <input
            maxLength={200}
            value={workingDraft.title}
            onChange={event => setWorkingDraft(current => ({ ...current, title: event.target.value }))}
            placeholder="Give your work a title"
          />
        </label>
        <label className="canvas-author">
          <span>Author</span>
          <input
            maxLength={160}
            value={workingDraft.author ?? ''}
            onChange={event => setWorkingDraft(current => ({ ...current, author: event.target.value }))}
            placeholder="Your name"
          />
        </label>

        {workingDraft.sections.map((section, index) => (
          <article className="editor-section" key={index}>
            <div className="editor-section-heading">
              <label>
                <span>Section {index + 1}</span>
                <input
                  maxLength={200}
                  value={section.heading}
                  onChange={event => updateSection(index, { heading: event.target.value })}
                  placeholder="Section heading"
                />
              </label>
              <button
                className="editor-remove"
                type="button"
                disabled={workingDraft.sections.length === 1}
                onClick={() => {
                  setPreviewSections([])
                  setWorkingDraft(current => ({
                    ...current,
                    sections: current.sections.filter((_, sectionIndex) => sectionIndex !== index),
                  }))
                }}
                aria-label={`Remove section ${index + 1}`}
              >
                Remove section
              </button>
            </div>

            <div className="editor-format-toolbar" aria-label={`Formatting tools for section ${index + 1}`}>
              <button type="button" onMouseDown={event => event.preventDefault()} onClick={() => insertFormatting(index, '**')} aria-label="Bold">B</button>
              <button type="button" onMouseDown={event => event.preventDefault()} onClick={() => insertFormatting(index, '*')} aria-label="Italic"><i>I</i></button>
              <button
                type="button"
                onClick={() => setPreviewSections(current => current.includes(index) ? current.filter(item => item !== index) : [...current, index])}
              >
                {previewSections.includes(index) ? 'Edit text' : 'Preview'}
              </button>
              <label className="editor-add-image">
                Add image to section
                <input
                  type="file"
                  accept={IMAGE_TYPES.join(',')}
                  aria-label={`Add image to section ${index + 1}`}
                  onChange={event => {
                    const file = event.currentTarget.files?.[0]
                    if (file) addImage(index, file)
                    event.currentTarget.value = ''
                  }}
                />
              </label>
            </div>

            {previewSections.includes(index) ? (
              <div className="editor-preview"><ReactMarkdown>{section.body || 'Nothing to preview yet.'}</ReactMarkdown></div>
            ) : (
              <textarea
                ref={element => { inputRefs.current[index] = element }}
                value={section.body}
                onChange={event => updateSection(index, { body: event.target.value })}
                placeholder="Start writing your section. Markdown formatting is supported."
                rows={Math.max(5, Math.min(14, section.body.split('\n').length + 2))}
              />
            )}

            {section.image && (
              <figure className="editor-image">
                <img src={section.image.url} alt={section.image.caption || 'Draft image'} />
                <figcaption>
                  <input
                    aria-label={`Image caption for section ${index + 1}`}
                    value={section.image.caption}
                    onChange={event => updateSection(index, {
                      image: section.image ? { ...section.image, caption: event.target.value } : null,
                    })}
                    placeholder="Add an image caption"
                  />
                  <button type="button" className="editor-remove" onClick={() => updateSection(index, { image: null })}>Remove image</button>
                </figcaption>
              </figure>
            )}
          </article>
        ))}
        {workingDraft.sections.length === 0 && (
          <div className="editor-empty">
            <p>Your canvas is ready for a first section.</p>
            <button className="button secondary" type="button" onClick={() => addSection()}>Add a text section</button>
          </div>
        )}
      </div>

      {imageError && <p className="editor-error" role="alert">{imageError}</p>}
      {saveError && <p className="editor-error" role="alert">{saveError}</p>}
      <div className="editor-footer">
        <span role="status">{saving ? 'Saving your draft…' : dirty ? 'Unsaved changes' : 'All changes saved'}</span>
        <button className="button primary" type="button" disabled={!dirty || saving} onClick={() => void save()}>
          {saving ? 'Saving…' : 'Save draft'}
        </button>
      </div>
    </section>
  )
}

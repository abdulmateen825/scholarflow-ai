import { Node, mergeAttributes } from '@tiptap/core'
import Heading from '@tiptap/extension-heading'
import { BlockMath, InlineMath } from '@tiptap/extension-mathematics'
import { TableKit } from '@tiptap/extension-table'
import { CharacterCount, Placeholder } from '@tiptap/extensions'
import { ReactNodeViewRenderer } from '@tiptap/react'
import type { ReactNodeViewProps } from '@tiptap/react'
import StarterKit from '@tiptap/starter-kit'
import type { ComponentType } from 'react'
import { ChartBlock, CitationChip, MermaidBlock, PictureBlock, ReferenceBlock } from './blocks'

/** A block or chip the student edits through its own controls. Attributes travel as JSON when copied. */
const custom = (name: string, defaults: Record<string, unknown>, view: ComponentType<ReactNodeViewProps>, inline = false) =>
  Node.create({
    name,
    group: inline ? 'inline' : 'block',
    inline,
    atom: true,
    selectable: true,
    addAttributes: () => Object.fromEntries(Object.entries(defaults).map(([key, value]) => [key, { default: value, rendered: false }])),
    parseHTML: () => [{
      tag: `[data-block="${name}"]`,
      getAttrs: element => {
        try {
          const found = JSON.parse(element.getAttribute('data-values') ?? '{}')
          return Object.fromEntries(Object.keys(defaults).map(key => [key, found[key] ?? defaults[key]]))
        } catch { return false }
      },
    }],
    renderHTML: ({ node, HTMLAttributes }) => [inline ? 'span' : 'div', mergeAttributes(HTMLAttributes, { 'data-block': name, 'data-values': JSON.stringify(node.attrs) })],
    renderText: ({ node }) => (name === 'citation' ? `[${node.attrs.sourceId}]` : node.attrs.caption ?? ''),
    addNodeView: () => ReactNodeViewRenderer(view),
  })

const SectionHeading = Heading.extend({
  addAttributes() {
    return { ...this.parent?.(), sectionId: { default: null, keepOnSplit: false, parseHTML: element => element.getAttribute('data-section'), renderHTML: ({ sectionId }) => (sectionId ? { 'data-section': sectionId } : {}) } }
  },
}).configure({ levels: [1, 2, 3, 4] })

const EMPTY: Record<number, string> = { 1: 'Title', 2: 'Section heading', 3: 'Subheading', 4: 'Small heading' }

export const extensions = (onMaths: (latex: string, position: number, block: boolean) => void) => [
  // The page ends with its reference list, so no empty line is added after it.
  StarterKit.configure({ heading: false, trailingNode: false, link: { openOnClick: false, defaultProtocol: 'https', HTMLAttributes: { rel: 'noreferrer', target: '_blank' } } }),
  SectionHeading,
  TableKit.configure({ table: { resizable: false } }),
  InlineMath.configure({ onClick: (node, position) => onMaths(node.attrs.latex, position, false), katexOptions: { throwOnError: false } }),
  BlockMath.configure({ onClick: (node, position) => onMaths(node.attrs.latex, position, true), katexOptions: { throwOnError: false } }),
  CharacterCount,
  Placeholder.configure({ showOnlyCurrent: false, placeholder: ({ node, editor }) => (node.type.name === 'heading' ? EMPTY[node.attrs.level] : editor.state.doc.textContent.length < 200 && node.type.name === 'paragraph' ? 'Write here' : '') }),
  custom('citation', { sourceId: '' }, CitationChip, true),
  custom('mermaid', { code: '', caption: '' }, MermaidBlock),
  custom('figureImage', { src: '', caption: '', credit: '', creditUrl: '', license: '' }, PictureBlock),
  custom('chart', { chart: null, caption: '' }, ChartBlock),
  custom('references', {}, ReferenceBlock),
]

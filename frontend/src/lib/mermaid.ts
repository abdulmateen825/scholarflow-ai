import type { Mermaid } from 'mermaid'
import { token } from './theme'

/** Diagram types a draft may use. The server checks the same list. */
export const EXAMPLES: Record<string, { name: string; code: string }> = {
  flowchart: { name: 'Flowchart', code: 'flowchart TD\n  A[Start] --> B{Ready?}\n  B -->|Yes| C[Continue]\n  B -->|No| D[Prepare]\n  D --> B' },
  sequenceDiagram: { name: 'Sequence', code: 'sequenceDiagram\n  participant A as Student\n  participant B as Library\n  A->>B: Ask for a book\n  B-->>A: Lend the book' },
  classDiagram: { name: 'Classes', code: 'classDiagram\n  class Animal {\n    +name\n    +move()\n  }\n  Animal <|-- Bird' },
  erDiagram: { name: 'Data model', code: 'erDiagram\n  STUDENT ||--o{ LOAN : makes\n  BOOK ||--o{ LOAN : appears_in' },
  'stateDiagram-v2': { name: 'States', code: 'stateDiagram-v2\n  [*] --> Draft\n  Draft --> Reviewed\n  Reviewed --> [*]' },
  timeline: { name: 'Timeline', code: 'timeline\n  title Project plan\n  Week 1 : Read sources\n  Week 2 : Write draft' },
  mindmap: { name: 'Mind map', code: 'mindmap\n  root((Topic))\n    Causes\n    Effects\n    Evidence' },
  pie: { name: 'Pie', code: 'pie title Time spent\n  "Reading" : 40\n  "Writing" : 60' },
}

// Pictures made from an SVG cannot use web fonts, so diagrams use a system face everywhere and look the same in exports.
const FONT = 'Arial, Helvetica, sans-serif'
let loading: Promise<Mermaid> | undefined
let queue: Promise<unknown> = Promise.resolve()
let count = 0
const drawn = new Map<string, string>()

function load() {
  loading ??= import('mermaid').then(({ default: mermaid }) => {
    const [paper, ink, pencil, rule, ballpoint] = ['paper', 'ink', 'pencil', 'rule', 'ballpoint'].map(token)
    const fills = ['#e4ebf8', '#fff4c2', '#e2f1ea', '#f6e6ec', '#ece6f7', '#dff0f5', '#fbe9d9', '#e8edf3']
    // Labels must be real SVG text: HTML inside an SVG is lost in Word, PDF and canvas. The option is missing from Mermaid's types.
    const labels = { htmlLabels: false }
    mermaid.initialize({
      ...labels,
      startOnLoad: false, securityLevel: 'strict', suppressErrorRendering: true, theme: 'base', fontFamily: FONT,
      themeVariables: {
        fontFamily: FONT, fontSize: '15px', background: paper, primaryColor: fills[0], primaryTextColor: ink, primaryBorderColor: ballpoint, secondaryColor: fills[1], tertiaryColor: fills[2],
        lineColor: pencil, textColor: ink, noteBkgColor: fills[1], noteBorderColor: pencil, edgeLabelBackground: paper, clusterBkg: paper, clusterBorder: rule,
        pieStrokeColor: pencil, pieOuterStrokeColor: pencil, pieStrokeWidth: '1px', pieOuterStrokeWidth: '1px', pieOpacity: 1, pieSectionTextColor: ink, pieTitleTextColor: ink, pieLegendTextColor: ink,
        ...Object.fromEntries(fills.flatMap((fill, index) => [[`pie${index + 1}`, fill], [`cScale${index}`, fill], [`cScaleLabel${index}`, ink]])),
      },
    })
    return mermaid
  }).catch(error => { loading = undefined; throw error })
  return loading
}

/** Draws a diagram, or throws an error that says what is wrong with its code. */
export function draw(code: string): Promise<string> {
  const source = code.trim()
  const ready = drawn.get(source)
  if (ready) return Promise.resolve(ready)
  // Mermaid measures text in the page, so drawings take turns.
  const next = queue.then(async () => {
    if (!source) throw new Error('This diagram is empty.')
    if (!(source.split(/\s/, 1)[0] in EXAMPLES)) throw new Error(`Start with a diagram type: ${Object.keys(EXAMPLES).join(', ')}.`)
    const mermaid = await load().catch(() => { throw new Error('The diagram tool did not load. Check your connection and try again.') })
    try {
      await mermaid.parse(source)
      const result = await mermaid.render(`diagram-${++count}`, source)
      // The frame around the drawing carries its name for screen readers.
      const svg = result.svg.replace('<svg ', '<svg aria-hidden="true" ').replace(/ role="[^"]*"/, '')
      if (drawn.size > 100) drawn.clear()
      drawn.set(source, svg)
      return svg
    } catch (error) {
      throw new Error(error instanceof Error ? error.message.trim() : 'This diagram could not be read.', { cause: error })
    }
  })
  queue = next.catch(() => undefined)
  return next
}

const PAINT = ['fill', 'fill-opacity', 'stroke', 'stroke-width', 'stroke-dasharray', 'stroke-opacity', 'stroke-linecap', 'opacity', 'visibility', 'font-size', 'font-weight', 'font-style', 'text-anchor', 'dominant-baseline']

/** Writes the final look onto every shape, because PDF tools do not read Mermaid's stylesheet. */
function withoutStylesheet(svg: string) {
  const holder = document.createElement('div')
  holder.style.cssText = 'position:fixed;left:-10000px;top:0;visibility:visible'
  holder.innerHTML = svg
  document.body.append(holder)
  const root = holder.querySelector('svg')!
  const looks = Array.from(root.querySelectorAll<SVGElement>('g,path,rect,circle,ellipse,polygon,polyline,line,text,tspan')).map(shape => {
    const style = getComputedStyle(shape)
    return { shape, hidden: style.display === 'none', values: PAINT.map(name => [name, style.getPropertyValue(name)]) }
  })
  for (const { shape, hidden, values } of looks) {
    if (hidden) { shape.remove(); continue }
    shape.removeAttribute('style')
    for (const [name, value] of values) if (value) shape.setAttribute(name, name === 'stroke-dasharray' ? value.replace(/px/g, '') : value)
    if (shape.matches('text,tspan')) shape.setAttribute('font-family', FONT)
  }
  root.querySelectorAll('style').forEach(sheet => sheet.remove())
  holder.remove()
  return root
}

/** A sharp PNG and a stand-alone SVG of a drawn diagram, for exports. */
export async function toPicture(svg: string) {
  const root = withoutStylesheet(svg)
  const [, , width, height] = (root.getAttribute('viewBox') ?? '0 0 800 600').split(/[\s,]+/).map(Number)
  root.setAttribute('width', String(width))
  root.setAttribute('height', String(height))
  root.removeAttribute('style')
  const alone = new XMLSerializer().serializeToString(root)
  const image = new Image()
  image.src = `data:image/svg+xml;charset=utf-8,${encodeURIComponent(alone)}`
  await image.decode()
  const scale = Math.min(3, 4800 / Math.max(width, height))
  const canvas = document.createElement('canvas')
  canvas.width = Math.ceil(width * scale)
  canvas.height = Math.ceil(height * scale)
  const paint = canvas.getContext('2d')!
  paint.fillStyle = '#ffffff'
  paint.fillRect(0, 0, canvas.width, canvas.height)
  paint.drawImage(image, 0, 0, canvas.width, canvas.height)
  return { png: canvas.toDataURL('image/png'), svg: alone, scale }
}

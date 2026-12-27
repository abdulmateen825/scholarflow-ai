import { Bar, Doughnut, Line, Pie } from 'react-chartjs-2'
import { ArcElement, BarElement, CategoryScale, Chart, Legend, LinearScale, LineElement, PointElement, Tooltip } from 'chart.js'
import { token } from '../lib/theme'
import type { DraftChart, DraftSection } from '../lib/types'

Chart.register(ArcElement, BarElement, CategoryScale, LinearScale, LineElement, PointElement, Tooltip, Legend)
Chart.defaults.font.family = "'Atkinson Hyperlegible', system-ui, sans-serif"
Chart.defaults.font.size = 13

function Plot({ chart, label }: { chart: DraftChart; label: string }) {
  const series = [1, 2, 3, 4, 5, 6].map(slot => token(`series-${slot}`))
  const ink = token('pencil')
  const grid = { color: token('rule') }
  const round = chart.type === 'pie' || chart.type === 'doughnut'
  const data = {
    // Values sit in the legend because some light slices are too pale to read alone.
    labels: round ? chart.labels.map((name, index) => `${name}: ${chart.data[index]}`) : chart.labels,
    datasets: [{
      label: chart.dataset_label || chart.title,
      data: chart.data,
      backgroundColor: round ? series : token('ballpoint'),
      borderColor: chart.type === 'line' ? token('ballpoint') : token('paper'),
      borderWidth: chart.type === 'bar' ? 0 : 2,
      borderRadius: chart.type === 'bar' ? 4 : 0,
      maxBarThickness: 44,
      pointRadius: 4,
      pointBackgroundColor: token('ballpoint'),
    }],
  }
  const legend = { legend: { display: round, position: 'bottom' as const, labels: { color: ink } } }
  if (chart.type === 'pie') return <Pie aria-label={label} data={data} options={{ plugins: legend }} />
  if (chart.type === 'doughnut') return <Doughnut aria-label={label} data={data} options={{ plugins: legend, cutout: '58%' }} />
  const options = {
    plugins: legend,
    scales: {
      x: { grid: { display: false }, ticks: { color: ink } },
      y: { beginAtZero: chart.type === 'bar', grid, ticks: { color: ink }, border: { display: false }, title: { display: !!chart.dataset_label, text: chart.dataset_label, color: ink } },
    },
  }
  return chart.type === 'line' ? <Line aria-label={label} data={data} options={options} /> : <Bar aria-label={label} data={data} options={options} />
}

const hide = (event: { currentTarget: HTMLElement }) => { event.currentTarget.closest('figure')!.hidden = true }

export function ChartFigure({ chart }: { chart: DraftChart }) {
  const plotted = chart.type !== 'image' && chart.labels.length > 0 && chart.labels.length === chart.data.length
  const source = chart.image_url || chart.url
  const title = chart.caption || chart.title
  if (plotted) {
    return (
      <figure className="figure">
        <div className={chart.type === 'pie' || chart.type === 'doughnut' ? 'plot plot-round' : 'plot'}>
          <Plot chart={chart} label={`${title}: ${chart.labels.map((name, index) => `${name} ${chart.data[index]}`).join(', ')}`} />
        </div>
        <figcaption>{title}</figcaption>
      </figure>
    )
  }
  if (!source) return null
  return <figure className="figure"><img src={source} alt={title} onError={hide} /><figcaption>{title}</figcaption></figure>
}

/** The chart and image that belong to one section of a draft. */
export function SectionFigures({ section }: { section: DraftSection }) {
  return (
    <>
      {section.chart && <ChartFigure chart={section.chart} />}
      {section.image?.url && <figure className="figure"><img src={section.image.url} alt={section.image.caption || 'Figure'} onError={hide} /><figcaption>{section.image.caption}</figcaption></figure>}
    </>
  )
}

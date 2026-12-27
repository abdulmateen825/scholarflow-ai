import { Bar, Doughnut, Line, Pie } from 'react-chartjs-2'
import { ArcElement, BarElement, CategoryScale, Chart, Legend, LinearScale, LineElement, PointElement, Tooltip } from 'chart.js'
import type { DraftChart, DraftSection } from '../lib/types'

Chart.register(ArcElement, BarElement, CategoryScale, LinearScale, LineElement, PointElement, Tooltip, Legend)
Chart.defaults.font.family = "'Atkinson Hyperlegible Next Variable', sans-serif"
Chart.defaults.font.size = 13
Chart.defaults.color = '#53635c'

const SERIES = ['#1c8466', '#b9822a', '#4a76b0', '#b4564b', '#8a63a8', '#6f9440']
const SURFACE = '#fafcfb'

function Plot({ chart, label }: { chart: DraftChart; label: string }) {
  const round = chart.type === 'pie' || chart.type === 'doughnut'
  const data = {
    labels: chart.labels,
    datasets: [{
      label: chart.dataset_label || chart.title,
      data: chart.data,
      backgroundColor: round ? SERIES : SERIES[0],
      borderColor: chart.type === 'line' ? SERIES[0] : SURFACE,
      borderWidth: chart.type === 'bar' ? 0 : 2,
      borderRadius: chart.type === 'bar' ? 4 : 0,
      maxBarThickness: 44,
      pointRadius: 4,
      pointBackgroundColor: SERIES[0],
    }],
  }
  const legend = { legend: { display: round, position: 'bottom' as const } }
  if (chart.type === 'pie') return <Pie aria-label={label} data={data} options={{ plugins: legend }} />
  if (chart.type === 'doughnut') return <Doughnut aria-label={label} data={data} options={{ plugins: legend, cutout: '58%' }} />
  const options = {
    plugins: legend,
    scales: {
      x: { grid: { display: false } },
      y: { beginAtZero: chart.type === 'bar', grid: { color: '#e1e9e5' }, border: { display: false }, title: { display: !!chart.dataset_label, text: chart.dataset_label } },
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

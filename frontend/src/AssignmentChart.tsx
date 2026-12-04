import { useMemo } from 'react'
import { Bar, Doughnut, Line, Pie } from 'react-chartjs-2'
import { Chart as ChartJS, ArcElement, BarElement, CategoryScale, LinearScale, LineElement, PointElement, Tooltip, Legend } from 'chart.js'

ChartJS.register(ArcElement, BarElement, CategoryScale, LinearScale, LineElement, PointElement, Tooltip, Legend)

export type AssignmentChartData = { type: 'bar'|'line'|'pie'|'doughnut'; title: string; labels: string[]; dataset_label: string; data: number[]; path?: string; url?: string }

export function AssignmentChart({ chart, onExport }: { chart: AssignmentChartData; onExport?: (png: string) => void }) {
  const data = useMemo(() => ({ labels: chart.labels, datasets: [{ label: chart.dataset_label, data: chart.data, backgroundColor: ['#7065df','#62b591','#e5aa67','#67a8c5','#c47a9a','#9b91df'], borderColor: '#7065df', borderWidth: 1 }] }), [chart])
  const options = useMemo(() => ({ responsive: true, maintainAspectRatio: true, plugins: { title: { display: true, text: chart.title }, legend: { display: chart.type === 'pie' || chart.type === 'doughnut' } } }), [chart])
  const ref = (instance: { toBase64Image: () => string } | null) => { if(instance && onExport) onExport(instance.toBase64Image()) }
  const canvasRef = (value: { toBase64Image: () => string } | null) => ref(value)
  const common = { data, options, ref: canvasRef }
  return <div className="assignment-chart">{chart.type === 'bar' ? <Bar {...common}/> : chart.type === 'line' ? <Line {...common}/> : chart.type === 'pie' ? <Pie {...common}/> : <Doughnut {...common}/>}</div>
}

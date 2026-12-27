import { useState } from 'react'
import { motion } from 'motion/react'
import { Tick } from './ui'

const storageKey = (id: string) => `scholarflow.checked.${id}`

function readChecked(id: string): string[] {
  try {
    const value = JSON.parse(localStorage.getItem(storageKey(id)) ?? '[]')
    return Array.isArray(value) ? value : []
  } catch { return [] }
}

/** The rubric as a checklist the student ticks off. Ticks are kept in this browser. */
export function Requirements({ id, items, summary }: { id: string; items: string[]; summary?: string | null }) {
  const [checked, setChecked] = useState(() => readChecked(id))
  const done = items.filter(item => checked.includes(item)).length
  const toggle = (item: string) => {
    const next = checked.includes(item) ? checked.filter(value => value !== item) : [...checked, item]
    setChecked(next)
    try { localStorage.setItem(storageKey(id), JSON.stringify(next)) } catch { /* Ticks still work for this visit. */ }
  }
  return (
    <section className="margin-block requirements">
      <h2>Requirements <span className="count">{done} of {items.length} checked</span></h2>
      {summary && <p>{summary}</p>}
      <ul>
        {items.map((item, index) => {
          const on = checked.includes(item)
          return (
            <motion.li key={item} initial={{ opacity: 0, x: 14 }} animate={{ opacity: 1, x: 0 }} transition={{ delay: Math.min(index, 8) * 0.05, duration: 0.28 }}>
              <label className={on ? 'is-on' : ''}><input type="checkbox" checked={on} onChange={() => toggle(item)} /><Tick on={on} /><span><span>{item}</span></span></label>
            </motion.li>
          )
        })}
      </ul>
    </section>
  )
}

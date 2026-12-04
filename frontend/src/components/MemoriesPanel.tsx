import { useEffect, useState } from 'react'

type Memory = { id:string; content:string; category:string; created_at:string; updated_at:string }
const API = import.meta.env.VITE_API_URL || 'http://localhost:8000'

async function request<T>(path:string, init?:RequestInit):Promise<T> {
  const response = await fetch(`${API}${path}`, init)
  if (!response.ok) {
    const body = await response.json().catch(() => null)
    throw new Error(body?.error?.message || 'Could not load saved memories')
  }
  return response.status === 204 ? undefined as T : response.json()
}

export function MemoriesPanel() {
  const [memories,setMemories] = useState<Memory[]>([])
  const [content,setContent] = useState('')
  const [category,setCategory] = useState('general')
  const [busy,setBusy] = useState(false)
  const [error,setError] = useState('')

  const load = async () => {
    try { setMemories(await request<Memory[]>('/api/v1/memories/')); setError('') }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not load saved memories') }
  }
  useEffect(() => { void load() }, [])

  const save = async (event:React.FormEvent) => {
    event.preventDefault(); setBusy(true); setError('')
    try {
      await request<Memory>('/api/v1/memories/', {method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({content,category})})
      setContent(''); await load()
    } catch (e) { setError(e instanceof Error ? e.message : 'Could not save memory') }
    finally { setBusy(false) }
  }

  const remove = async (memory:Memory) => {
    if (!window.confirm('Delete this saved memory?')) return
    try { await request<void>(`/api/v1/memories/${memory.id}`,{method:'DELETE'}); await load() }
    catch (e) { setError(e instanceof Error ? e.message : 'Could not delete memory') }
  }

  return <section className="memories-page">
    <div className="eyebrow">YOUR STUDY NOTES</div><h1>Saved Memories</h1>
    <p>Keep course context and study preferences available in your workspace.</p>
    {error&&<div className="alert">{error}<button onClick={()=>setError('')}>Dismiss</button></div>}
    <form className="memory-form" onSubmit={save}>
      <label>Memory<textarea required maxLength={10000} rows={4} value={content} onChange={e=>setContent(e.target.value)} placeholder="A course concept, study preference, or useful reminder"/></label>
      <label>Category<input maxLength={80} value={category} onChange={e=>setCategory(e.target.value)} placeholder="general, course, study preference"/></label>
      <button className="button primary" disabled={busy||!content.trim()}>{busy?'Saving...':'Save memory'}</button>
    </form>
    <div className="sectionhead"><div><h2>Your memories</h2><p>{memories.length} saved</p></div></div>
    {memories.length===0?<div className="empty"><h3>No memories saved yet</h3><p>Add notes you want to keep close to your assignments.</p></div>:<div className="memory-list">{memories.map(memory=><article key={memory.id} className="memory-card"><div><small>{memory.category}</small><p>{memory.content}</p></div><button className="button secondary" onClick={()=>void remove(memory)}>Delete</button></article>)}</div>}
  </section>
}

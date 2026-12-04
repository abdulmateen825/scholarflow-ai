import { useEffect, useState } from 'react'
import { HumanizerMetricsBadge } from './HumanizerMetricsBadge'

type Tone='natural_student'|'concise_academic'|'conversational'
type Metrics={burstiness_score:number;opener_diversity_score:number;avg_sentence_length:number;filler_phrases_found:string[];needs_polish:boolean;paragraphs_rewritten:number;paragraphs_skipped:number;citations_preserved:number;protected_tokens_preserved:number}
export type HumanizerResult={configured:boolean;refined_text:string;refined_draft:{title:string;sections:{heading:string;body:string;chart:unknown|null;image:unknown|null}[];references:{id:number;title:string;url:string;citation:string}[]}|null;before_metrics:Metrics;after_metrics:Metrics;message:string}
const API=import.meta.env.VITE_API_URL||'http://localhost:8000'

export function HumanizerPanel({assignmentId,onPolished}: {assignmentId:string;onPolished:(draft:NonNullable<HumanizerResult['refined_draft']>)=>void|Promise<void>}) {
  const [enabled,setEnabled]=useState(false),[configured,setConfigured]=useState(false),[tone,setTone]=useState<Tone>('natural_student'),[styleSample,setStyleSample]=useState(''),[personalNotes,setPersonalNotes]=useState(''),[loading,setLoading]=useState(false),[error,setError]=useState(''),[result,setResult]=useState<HumanizerResult|null>(null)
  useEffect(()=>{void fetch(`${API}/api/v1/humanizer/status`).then(r=>r.json()).then(x=>{setEnabled(x.enabled);setConfigured(x.configured)}).catch(()=>setError('Could not load humanizer status'))},[])
  const refine=async()=>{setLoading(true);setError('');try{const response=await fetch(`${API}/api/v1/humanizer/refine`,{method:'POST',headers:{'Content-Type':'application/json'},body:JSON.stringify({assignment_id:assignmentId,tone,style_sample:styleSample||null,personal_notes:personalNotes||null,save_to_assignment:true})});const data=await response.json();if(!response.ok)throw Error(data?.detail||'Humanizer request failed');setResult(data);if(data.refined_draft&&data.configured)await onPolished(data.refined_draft)}catch(e){setError(e instanceof Error?e.message:'Humanizer request failed')}finally{setLoading(false)}}
  return <details className="humanizer-panel"><summary>Polish natural tone <span className={'pill '+(configured?'on':'')}>{configured?'Ready':enabled?'Diagnostics only':'Disabled'}</span></summary>
    <div className="humanizer-controls"><label>Tone preset<select value={tone} onChange={e=>setTone(e.target.value as Tone)}><option value="natural_student">Natural Student</option><option value="concise_academic">Concise Academic</option><option value="conversational">Conversational</option></select></label>
    <details><summary>Match my writing voice</summary><label>Paste 1 paragraph of your own writing to match your voice<textarea maxLength={1500} rows={4} value={styleSample} onChange={e=>setStyleSample(e.target.value)} placeholder="Your writing sample (optional)"/></label></details>
    <label>Add Class Notes or Personal Observations (Optional)<textarea maxLength={3000} rows={4} value={personalNotes} onChange={e=>setPersonalNotes(e.target.value)} placeholder="e.g., Prof. Smith emphasized the 2024 grid failure in lecture; connect this to section 2..."/></label>
    <button className="button primary" disabled={loading||!enabled} onClick={()=>void refine()}>{loading?'Polishing…':'Polish Natural Tone'}</button>{error&&<p className="humanizer-error">{error}</p>}{result&&<><p>{result.message||'Polishing complete.'}</p><HumanizerMetricsBadge before={result.before_metrics} after={result.after_metrics}/></>}</div>
  </details>
}

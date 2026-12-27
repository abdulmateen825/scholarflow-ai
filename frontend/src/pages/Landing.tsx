import { useEffect, useState } from 'react'
import { AnimatePresence, motion, useReducedMotion } from 'motion/react'
import { Button, Icon, Logo, Tick } from '../components/ui'
import { linkTo, navigate } from '../lib/router'

const BRIEF = [
  { text: 'Write a ' }, { text: '1,200-word report', mark: 0 }, { text: ' on how urban green space affects public health. ' },
  { text: 'Compare at least two cities', mark: 1 }, { text: ' and ' }, { text: 'cite four academic sources', mark: 2 },
  { text: '. Finish with ' }, { text: 'a recommendation for city planners', mark: 3 }, { text: '.' },
]
const NEEDS = ['Report of 1,200 words', 'Two cities compared', 'Four academic sources', 'Recommendation for planners']

/** The product in one gesture: requirements are highlighted, then collected in the margin. */
function MarkedBrief() {
  const still = useReducedMotion()
  const [played, setPlayed] = useState(0)
  const [run, setRun] = useState(0)
  const count = still ? NEEDS.length : played
  useEffect(() => {
    if (still) return
    const timers = NEEDS.map((_, index) => window.setTimeout(() => setPlayed(index + 1), 700 + index * 850))
    return () => timers.forEach(window.clearTimeout)
  }, [run, still])

  return (
    <>
      <section className="card" aria-label="Example brief">
        <p className="marked-label">Example brief</p>
        <p className="marked-text">
          {BRIEF.map((part, index) => part.mark === undefined ? <span key={index}>{part.text}</span> : <mark key={index} className={part.mark < count ? 'is-on' : ''}>{part.text}</mark>)}
        </p>
      </section>
      <section className="card marked-needs">
        <h2>What it asks for</h2>
        <ul>
          {NEEDS.map((need, index) => (
            <li key={need}>
              <AnimatePresence>
                {index < count && (
                  <motion.span initial={still ? false : { opacity: 0, x: -24 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, transition: { duration: 0.12 } }} transition={{ type: 'spring', stiffness: 210, damping: 24, delay: 0.3 }}>
                    <Tick on={false} />{need}
                  </motion.span>
                )}
              </AnimatePresence>
            </li>
          ))}
        </ul>
        {!still && <button type="button" className="replay" disabled={count < NEEDS.length} onClick={() => { setPlayed(0); setRun(value => value + 1) }}><Icon name="replay" size={16} />Play again</button>}
      </section>
    </>
  )
}

const STORY = [
  { title: 'Bring in the brief', text: 'Import coursework from Google Classroom, or add an assignment yourself with its PDF or Word files. The requirements become a checklist that stays beside your work.' },
  { title: 'Find sources worth citing', text: 'The search is limited to academic publishers, universities, government sites and official documentation. Every source keeps its link so you can read it.' },
  { title: 'Draft, then make it yours', text: 'You get a structured first draft with numbered citations. Rewrite any part of it, add your own images, or ignore it and start from a blank page.' },
  { title: 'Hand it in when you decide', text: 'Download it as Word or PDF, save it to Drive, or turn it in to Classroom. Nothing is submitted until you tick the approval box.' },
]
const DEMOS = [
  <div className="demo" aria-hidden="true"><span><Icon name="sync" />Google Classroom</span><span><Icon name="file" />PDF or Word file</span></div>,
  <div className="demo" aria-hidden="true">{['Journal article', 'University study', 'Government report'].map((kind, index) => <span key={kind}><b>{index + 1}</b>{kind}</span>)}</div>,
  <div className="demo demo-lines" aria-hidden="true">{[38, 94, 88, 60, 46, 92, 74].map((width, index) => <motion.i key={index} className={index % 4 ? '' : 'is-heading'} style={{ width: `${width}%` }} initial={{ scaleX: 0 }} whileInView={{ scaleX: 1 }} viewport={{ once: true }} transition={{ delay: index * 0.07, duration: 0.35 }} />)}</div>,
  <div className="demo" aria-hidden="true"><span><Tick on />I have read this and want to hand it in</span></div>,
]

const QUESTIONS = [
  { ask: 'Can it hand in work without me?', answer: 'No. Turning in to Classroom needs your tick on a review screen that shows the course, the version and the file type. If Google blocks the attachment, the file waits in your Drive and you turn it in yourself.' },
  { ask: 'Is a generated draft ready to submit?', answer: 'Treat it as a starting point. Open the sources, check the claims against them, and rewrite it in your own words. Follow your course rules on using AI.' },
  { ask: 'Can I use it without generating anything?', answer: 'Yes. You can keep track of deadlines, pull out requirements and write the whole assignment yourself in the editor.' },
  { ask: 'Where is my work kept?', answer: 'Assignments, notes and drafts are stored on the server that runs ScholarFlow. When you ask for a draft, the brief and its text go to the writing service. Copies reach your Drive only when you save or hand in.' },
]

export function Landing() {
  return (
    <div className="public landing">
      <header className="public-top">
        <a className="logo-link" {...linkTo('/')} aria-label="ScholarFlow home"><Logo /></a>
        <Button onClick={() => void navigate('/login')}>Sign in</Button>
      </header>
      <main>
        <div className="hero">
          <section className="card hero-main">
            <h1>Know what the assignment asks. Then answer it.</h1>
            <p>ScholarFlow turns a brief into a checklist, finds academic sources and helps you draft, edit and hand in from one place.</p>
            <Button tone="primary" className="btn-large" onClick={() => void navigate('/login')}>Get started with Google</Button>
          </section>
          <div className="stack"><MarkedBrief /></div>
        </div>
        <section aria-labelledby="story-title">
          <h2 id="story-title" className="section-title">From brief to handed in</h2>
          <ol className="steps">
            {STORY.map((item, index) => (
              <li key={item.title} className="card step">
                {DEMOS[index]}
                <div><h3>{item.title}</h3><p>{item.text}</p></div>
              </li>
            ))}
          </ol>
        </section>
        <section className="questions" aria-labelledby="questions-title">
          <h2 id="questions-title" className="section-title">Before you sign in</h2>
          <div className="card">{QUESTIONS.map(item => <details key={item.ask} name="questions"><summary>{item.ask}<Icon name="plus" /></summary><p>{item.answer}</p></details>)}</div>
        </section>
        <section className="card closing">
          <h2>Start with the assignment that is due next.</h2>
          <Button tone="primary" className="btn-large" onClick={() => void navigate('/login')}>Get started with Google</Button>
        </section>
      </main>
      <footer className="public-foot"><Logo /><p>You review every draft and approve every submission.</p></footer>
    </div>
  )
}

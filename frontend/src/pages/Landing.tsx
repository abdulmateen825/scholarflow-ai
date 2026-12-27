import { useEffect, useRef, useState } from 'react'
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
  const [focus, setFocus] = useState<number | null>(null)
  const count = still ? NEEDS.length : played
  useEffect(() => {
    if (still) return
    const timers = NEEDS.map((_, index) => window.setTimeout(() => setPlayed(index + 1), 700 + index * 850))
    return () => timers.forEach(window.clearTimeout)
  }, [run, still])

  return (
    <div className="marked">
      <div className="marked-brief">
        <p className="marked-label">Example brief</p>
        <p className="marked-text">
          {BRIEF.map((part, index) => part.mark === undefined ? <span key={index}>{part.text}</span> : (
            <mark key={index} className={`${part.mark < count ? 'is-on' : ''} ${focus === part.mark ? 'is-focus' : ''}`} onMouseEnter={() => setFocus(part.mark)} onMouseLeave={() => setFocus(null)}>{part.text}</mark>
          ))}
        </p>
      </div>
      <div className="marked-margin">
        <h2>What it asks for</h2>
        <ul>
          {NEEDS.map((need, index) => (
            <li key={need} className={focus === index ? 'is-focus' : ''} onMouseEnter={() => setFocus(index)} onMouseLeave={() => setFocus(null)}>
              <AnimatePresence>
                {index < count && (
                  <motion.span initial={still ? false : { opacity: 0, x: -56 }} animate={{ opacity: 1, x: 0 }} exit={{ opacity: 0, transition: { duration: 0.12 } }} transition={{ type: 'spring', stiffness: 210, damping: 24, delay: 0.3 }}>
                    <Tick on={false} />{need}
                  </motion.span>
                )}
              </AnimatePresence>
            </li>
          ))}
        </ul>
        {!still && <button type="button" className="replay" disabled={count < NEEDS.length} onClick={() => { setPlayed(0); setRun(value => value + 1) }}><Icon name="replay" size={16} />Play again</button>}
      </div>
    </div>
  )
}

const STORY = [
  { title: 'Bring in the brief', text: 'Import coursework from Google Classroom, or add an assignment yourself with its PDF or Word files. The requirements become a checklist that stays beside your work.' },
  { title: 'Find sources worth citing', text: 'The search is limited to academic publishers, universities, government sites and official documentation. Every source keeps its link so you can read it.' },
  { title: 'Draft, then make it yours', text: 'You get a structured first draft with numbered citations. Rewrite any part of it, add your own images, or ignore it and start from a blank page.' },
  { title: 'Hand it in when you decide', text: 'Download it as Word or PDF, save it to Drive, or turn it in to Classroom. Nothing is submitted until you tick the approval box.' },
]
const TICKED = [[], [2], [0, 1, 2], [0, 1, 2, 3]]
const LINES = [[94, 88, 97, 62], [91, 96, 84, 45], [97, 90, 70]]

function StorySheet({ stage }: { stage: number }) {
  return (
    <div className={`story-sheet stage-${stage}`} aria-hidden="true">
      <div className="story-page">
        <AnimatePresence mode="popLayout" initial={false}>
          {stage === 0 && (
            <motion.div key="brief" className="story-brief" exit={{ opacity: 0, y: -16 }} initial={{ opacity: 0 }} animate={{ opacity: 1 }}>
              {BRIEF.map((part, index) => part.mark === undefined ? <span key={index}>{part.text}</span> : <mark key={index} className="is-on">{part.text}</mark>)}
            </motion.div>
          )}
          {stage === 1 && (
            <motion.ul key="sources" className="story-sources" exit={{ opacity: 0, y: -16 }}>
              {['Journal article', 'University study', 'Government report', 'Conference paper'].map((kind, index) => (
                <motion.li key={kind} initial={{ opacity: 0, x: 60, rotate: 2 }} animate={{ opacity: 1, x: 0, rotate: 0 }} transition={{ delay: index * 0.1, type: 'spring', stiffness: 230, damping: 24 }}>
                  <b>{index + 1}</b><span>{kind}<i style={{ width: `${[82, 66, 90, 74][index]}%` }} /></span>
                </motion.li>
              ))}
            </motion.ul>
          )}
          {stage >= 2 && (
            <motion.div key="draft" className="story-draft" initial={{ opacity: 0 }} animate={{ opacity: 1 }} exit={{ opacity: 0 }}>
              {['Introduction', 'Two cities compared', 'Recommendation'].map((heading, block) => (
                <div key={heading}>
                  <b>{heading}</b>
                  {LINES[block].map((width, line) => (
                    <span key={line} style={{ width: `${width}%` }}>
                      <motion.i initial={{ scaleX: 0 }} animate={{ scaleX: 1 }} transition={{ delay: 0.12 + (block * 4 + line) * 0.07, duration: 0.3 }} />
                      {line === 1 && <motion.em initial={{ scale: 0 }} animate={{ scale: 1 }} transition={{ delay: 0.6 + block * 0.28, type: 'spring', stiffness: 420, damping: 18 }}>{block + 1}</motion.em>}
                    </span>
                  ))}
                </div>
              ))}
            </motion.div>
          )}
        </AnimatePresence>
        <AnimatePresence>
          {stage === 3 && <motion.div className="story-approve" initial={{ y: 70, opacity: 0 }} animate={{ y: 0, opacity: 1 }} exit={{ y: 70, opacity: 0 }} transition={{ type: 'spring', stiffness: 220, damping: 24, delay: 0.25 }}><Tick on delay={0.7} />I have read this and want to hand it in</motion.div>}
        </AnimatePresence>
      </div>
      <ul className="story-margin">{NEEDS.map((need, index) => <li key={need}><Tick on={TICKED[stage].includes(index)} delay={0.25 + index * 0.12} />{need}</li>)}</ul>
    </div>
  )
}

function Story() {
  const [stage, setStage] = useState(0)
  const steps = useRef<(HTMLLIElement | null)[]>([])
  useEffect(() => {
    const observer = new IntersectionObserver(entries => {
      for (const entry of entries) if (entry.isIntersecting) setStage(Number((entry.target as HTMLElement).dataset.stage))
    }, { rootMargin: '-48% 0px -48% 0px' })
    steps.current.forEach(node => { if (node) observer.observe(node) })
    return () => observer.disconnect()
  }, [])
  return (
    <section className="story" aria-labelledby="story-title">
      <h2 id="story-title">From brief to handed in</h2>
      <div className="story-grid">
        <ol>
          {STORY.map((item, index) => (
            <li key={item.title} data-stage={index} ref={node => { steps.current[index] = node }} className={stage === index ? 'is-on' : ''}>
              <h3>{item.title}</h3><p>{item.text}</p>
            </li>
          ))}
        </ol>
        <div className="story-stick"><StorySheet stage={stage} /></div>
      </div>
    </section>
  )
}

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
        <section className="hero">
          <div className="hero-copy">
            <h1>Know what the assignment asks. Then answer it.</h1>
            <div>
              <p>ScholarFlow turns a brief into a checklist, finds academic sources and helps you draft, edit and hand in from one place.</p>
              <Button tone="primary" className="btn-large" onClick={() => void navigate('/login')}>Get started with Google</Button>
            </div>
          </div>
          <MarkedBrief />
        </section>
        <Story />
        <section className="questions" aria-labelledby="questions-title">
          <h2 id="questions-title">Before you sign in</h2>
          <div>{QUESTIONS.map(item => <details key={item.ask} name="questions"><summary>{item.ask}<Icon name="plus" /></summary><p>{item.answer}</p></details>)}</div>
        </section>
        <section className="closing">
          <h2>Start with the assignment that is due next.</h2>
          <Button tone="primary" className="btn-large" onClick={() => void navigate('/login')}>Get started with Google</Button>
        </section>
      </main>
      <footer className="public-foot"><Logo /><p>You review every draft and approve every submission.</p></footer>
    </div>
  )
}

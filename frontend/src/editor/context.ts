import { createContext, useContext } from 'react'
import type { Reference, Source } from '../lib/documents'
import type { CitationStyle } from '../lib/runs'

/** What the blocks inside the page need to know about the document around them. */
export const PageContext = createContext<{ sources: Source[]; references: Reference[]; style: CitationStyle }>({ sources: [], references: [], style: 'apa' })
export const usePage = () => useContext(PageContext)

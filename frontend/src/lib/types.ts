export type ChartKind = 'bar' | 'line' | 'pie' | 'doughnut' | 'image'

export type DraftChart = {
  type: ChartKind
  title: string
  labels: string[]
  dataset_label: string
  data: number[]
  path?: string
  url?: string
  caption?: string | null
  image_path?: string | null
  image_url?: string | null
}

export type DraftImage = { query: string; url: string; caption: string; path?: string }
export type DraftReference = { id: number; title: string; url: string; citation: string }
export type DraftSection = { heading: string; body: string; chart: DraftChart | null; image: DraftImage | null }

export type AssignmentDraft = {
  title: string
  author?: string
  sections: DraftSection[]
  references: DraftReference[]
}

export type AssignmentStatus = 'Not started' | 'In progress' | 'Completed'

export type Assignment = {
  id: string
  title: string
  description: string
  course: string
  due_date: string | null
  status: AssignmentStatus
  created_at: string
  attachment_names: string[]
  extracted_text?: string
  draft_json?: AssignmentDraft | null
  humanized_draft_json?: AssignmentDraft | null
  classroom_coursework_id?: string | null
  classroom_link?: string | null
  analysis_summary?: string | null
  analysis_requirements?: string[]
}

export type Account = {
  connected: boolean
  auth_mode?: 'oauth' | 'env_token' | 'disconnected'
  profile_name?: string
  scopes?: string[]
}

export type Note = { id: string; content: string; category: string; updated_at: string }

export type DraftVersion = 'original' | 'humanized'
export type FileFormat = 'docx' | 'pdf'

import { api } from './api'

const AUTH = 'https://www.googleapis.com/auth/'

export const PERMISSIONS = [
  { scope: `${AUTH}classroom.courses.readonly`, name: 'See your classes', why: 'Lists the courses you are enrolled in.' },
  { scope: `${AUTH}classroom.coursework.me.readonly`, name: 'See your coursework', why: 'Imports briefs, links and due dates.' },
  { scope: `${AUTH}classroom.coursework.me`, name: 'Hand in work', why: 'Used only after you approve a submission.' },
  { scope: `${AUTH}drive.readonly`, name: 'Read Drive files', why: 'Lets you search for and attach your files.' },
  { scope: `${AUTH}drive.file`, name: 'Save to Drive', why: 'Stores exports in a ScholarFlow AI folder.' },
]

export async function beginGoogleSignIn() {
  const { authorization_url } = await api<{ authorization_url: string }>('/auth/google/login')
  window.location.href = authorization_url
}

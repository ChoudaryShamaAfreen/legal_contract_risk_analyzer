export type Severity = 'Critical' | 'High' | 'Medium' | 'Low' | 'Uncertain'
export type Options = { role: string; contract_type: string; jurisdiction: string }
export type Config = {
  types: Record<string, string>; roles: string[]; jurisdictions: string[]; categories: string[]
  levels: Severity[]; disclaimer: string; max_upload_mb: number; external_provider: string | null; local_explanations?: boolean
}
export type Summary = {
  id: string; name: string; created: string; status: string; error: string | null
  progress: number; options: Options; duplicate_of?: string | null; overall: Severity | null; counts: Record<Severity, number> | null
}
export type Evidence = { text: string; start: number; end: number; page: number | null; paragraph?: number | null }
export type Finding = {
  clause_id: string; category: string; severity: Severity; evidence: Evidence; explanation: string
  supporting_evidence?: (Evidence & {clause_id:string})[]
  consequence: string; suggestion: string; alternative: string; reason: string; rule: string
  title?: string | null; financial_exposure?: string[]; obligations?: string[]; uncertainty?: string | null
  provenance?: 'deterministic' | 'ollama'; explanation_model?: string | null; legal_sources?: Citation[]
  affected_party: string; related: string[]; confidence: number | null
}
export type Clause = {
  id: string; heading: string; section: string | null; text: string; start: number; end: number
  page: number | null; categories: string[]; classifier_categories?: string[] | null; classifier: string; findings: Finding[]; severity: Severity
  parent_section?: string | null; page_end?: number | null; paragraph?: number | null; paragraph_end?: number | null
  terms?: (Evidence & { kind: 'amount' | 'deadline' | 'duration'; context: string })[]
  explanation: string; confidence: number | null; related: string[]
}
export type Analysis = Options & {
  name: string; parties: string[]; clauses: Clause[]; counts: Record<Severity, number>; overall: Severity
  findings: Finding[]; missing: { title: string; suggestion: string; severity: Severity }[]
  warnings: string[]; text: string; classifier: string; summary: string
}
export type Citation = Partial<Evidence> & { id: string; title: string; text: string; clause_id?: string; url?: string; section?: string; jurisdiction?: string }
export type Chat = { question: string; answer: string; citations: Citation[]; uncertain: boolean; mode: string }
export type Comparison = {
  original: string; revised: string; before_severity: Severity; after_severity: Severity
  changes: { kind: string; before: Clause | null; after: Clause | null; introduced: string[]; potentially_resolved: string[] }[]
}
export type Review = { clause_category: string[]; risk_level: Severity | null; plain_english_explanation: string; decision: string }
export type ReviewRecord = Review & {
  record_id: string; clause_heading: string; clause_text: string; data_origin: string; evidence_span: string | null; review: Review | null
}
export type DatasetSource = { id: string; title: string; records: number; status: string; source_url: string; license: string; reason?: string }
export type Coverage = {
  clause_records: number; separate_real_nda_eval_documents: number; documents: Record<string, number>
  origin: Record<string, number>; clause_categories: Record<string, number>; risk_levels: Record<string, number>
  review_status: Record<string, number>; reviewed_records: number; limitations: string[]; unobserved_categories: string[]
}
export type Evaluation = {
  model: string; task: string; train_records: number; config?: { freeze_encoder?: boolean }
  results: Record<string, { records: number; accuracy: number; macro_f1: number; weighted_f1: number
    labels: string[]; confusion_matrix: number[][] | number[][][] }>
}

export const defaults: Options = {role:'freelancer', contract_type:'auto', jurisdiction:'Unconfirmed'}
export const levels: Severity[] = ['Critical','High','Medium','Low','Uncertain']
export const color: Record<Severity,string> = {Critical:'#c42d54',High:'#e16638',Medium:'#d99e28',Low:'#27937d',Uncertain:'#7276af'}
export const readable = (key: string) => key.replaceAll('_', ' ')

export async function api<T>(path: string, options?: RequestInit): Promise<T> {
  const response = await fetch('/api' + path, options)
  if (!response.ok) {
    let description = `Request failed (${response.status}).`
    try {
      const body = await response.json()
      if (typeof body.detail === 'string') description = body.detail
      if (Array.isArray(body.detail)) description = body.detail.map((item: {message?: string; msg?: string}) => item.message || item.msg).join(' ')
    } catch { /* Network and proxy errors keep the status description. */ }
    throw new Error(description)
  }
  if (response.status === 204) return undefined as T
  return response.json() as Promise<T>
}
export const json = (data: unknown, method = 'POST'): RequestInit => ({
  method, headers: {'Content-Type':'application/json'}, body:JSON.stringify(data),
})
export async function runAnalysis(id: string, onProgress: (value: Summary) => void) {
  onProgress(await api<Summary>(`/contracts/${id}/analysis`, {method:'POST'}))
  for (let attempt = 0; attempt < 400; attempt++) {
    const state = await api<Summary>(`/contracts/${id}/progress`)
    onProgress(state)
    if (state.status === 'complete') return api<Analysis>(`/contracts/${id}/analysis`)
    if (state.status === 'failed') throw new Error(state.error || 'Analysis failed.')
    await new Promise(resolve => window.setTimeout(resolve, 700))
  }
  throw new Error('Analysis is taking longer than expected. You can reopen the contract from history.')
}
export async function sendFile(file: File, opts: Options) {
  const form = new FormData()
  form.append('file',file)
  Object.entries(opts).forEach(([key,value]) => form.append(key,value))
  return api<Summary>('/contracts', {method:'POST',body:form})
}

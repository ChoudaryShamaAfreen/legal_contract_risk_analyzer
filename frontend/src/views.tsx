import { useEffect, useMemo, useState } from 'react'
import {
  AlertTriangle, ArrowDownToLine, BookOpen, ChevronLeft, ChevronRight, CircleAlert, FileText,
  GitCompare, History, MessageSquareText, Send, ShieldCheck, Trash2,
} from 'lucide-react'
import { Bar, BarChart, CartesianGrid, Cell, Pie, PieChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from 'recharts'
import { Analysis, Chat, Clause, Comparison, Config, Coverage, DatasetSource, Evaluation, Finding, Options,
  Review, ReviewRecord, Severity, Summary, api, color, defaults, json, levels, readable, runAnalysis, sendFile } from './api'
import { ErrorBox, OptionsForm, PageTitle, Select, errorText } from './ui'

function Badge({level}: {level:Severity}) {
  return <span className={`badge ${level.toLowerCase()}`}>{level}</span>
}
function Downloads({id}: {id:string}) {
  return <details className="downloads"><summary className="secondary-button"><ArrowDownToLine size={17}/> Export report</summary><div>
    {['pdf','json','csv'].map(format=><a key={format} href={`/api/contracts/${id}/report?format=${format}`}>{format.toUpperCase()} report</a>)}
  </div></details>
}
function Nothing({children}: {children:React.ReactNode}) { return <p className="muted">{children}</p> }

export function Dashboard({analysis,id,config,onInspect,onChange,busy,error}: {
  analysis:Analysis;id:string;config:Config;onInspect:(id:string)=>void;onChange:(opts:Options)=>void;busy:boolean;error:string
}) {
  const [options,setOptions] = useState<Options>({role:analysis.role,contract_type:analysis.contract_type,jurisdiction:analysis.jurisdiction})
  const [editing,setEditing] = useState(false)
  const chart = levels.map(name=>({name,value:analysis.counts[name]}))
  return <>
    <PageTitle title="Risk dashboard" subtitle={analysis.name}><Downloads id={id}/></PageTitle>
    <ErrorBox message={error}/>
    <div className="card overview">
      <div className="overview-main"><div className="feature-icon"><ShieldCheck size={24}/></div><div><h2>Overall screening risk</h2><Badge level={analysis.overall}/></div></div>
      <div className="overview-meta"><span>{config.types[analysis.contract_type]}</span><span>{analysis.role} · {analysis.jurisdiction}</span><span>{analysis.classifier}</span><span>Risk engine · Contextual screening</span></div>
      <button className="secondary-button" onClick={()=>setEditing(!editing)}>{editing?'Close settings':'Edit review settings'}</button>
    </div>
    {editing && <form className="card content-card" onSubmit={e=>{e.preventDefault();onChange(options)}}>
      <OptionsForm value={options} onChange={setOptions} config={config}/>
      <button className="primary" disabled={busy} type="submit">{busy?'Analyzing…':'Update and reanalyze'}</button>
    </form>}
    <div className="stat-grid">{levels.map(value=><article className="card stat" key={value}><span>{value}</span><strong style={{color:color[value]}}>{analysis.counts[value]}</strong></article>)}</div>
    <div className="dash-grid">
      <section className="card content-card"><h2>Risk distribution</h2><p className="muted">Highest screening severity per clause</p>
        <div className="pie-zone"><ResponsiveContainer width="100%" height={225}><PieChart>
          <Pie data={chart} dataKey="value" nameKey="name" innerRadius={64} outerRadius={88} paddingAngle={3} isAnimationActive={false}>{chart.map(({name})=><Cell key={name} fill={color[name]}/>)}</Pie><Tooltip/>
        </PieChart></ResponsiveContainer><div className="pie-total"><strong>{analysis.clauses.length}</strong><span>clauses</span></div></div>
        <div className="legend">{chart.map(({name})=><span key={name}><i style={{background:color[name]}}/>{name}</span>)}</div>
      </section>
      <section className="card content-card"><h2>Contract summary</h2><p>{analysis.summary}</p>
        {analysis.parties.length>0 && <p><strong>Parties identified</strong><br/>{analysis.parties.join(' and ')}</p>}
        {analysis.warnings.map(warning=><div key={warning} className="notice"><CircleAlert size={17}/>{warning}</div>)}
        <h3>Negotiation priorities</h3>
        {analysis.findings.length ? <ul className="plain-list">{analysis.findings.slice(0,3).map(f=><li key={f.clause_id+f.rule+f.evidence.start}>{f.suggestion}</li>)}</ul> : <Nothing>No evidence-backed priorities surfaced.</Nothing>}
      </section>
    </div>
    <section className="card content-card"><h2>Important findings</h2>
      {analysis.findings.length ? analysis.findings.map(f=><button className="finding-link" onClick={()=>onInspect(f.clause_id)} key={f.clause_id+f.rule+f.evidence.start}>
        <Badge level={f.severity}/><span><strong>{f.title||readable(f.rule)}</strong><small>{f.explanation}</small></span><ChevronRight size={19}/></button>) : <Nothing>No configured rule identified a material issue.</Nothing>}
    </section>
    <div className="dash-grid">
      <section className="card content-card"><h2>Potentially missing protections</h2>{analysis.missing.length?analysis.missing.map(m=><div className="sub-item" key={m.title}><strong>{m.title}</strong><p>{m.suggestion}</p></div>):<Nothing>No gaps surfaced on the screening checklist.</Nothing>}</section>
      <section className="card content-card"><h2>Clauses for human review</h2>{analysis.clauses.some(c=>c.severity==='Uncertain')?analysis.clauses.filter(c=>c.severity==='Uncertain').map(c=><button className="text-button sub-item" key={c.id} onClick={()=>onInspect(c.id)}>{c.heading}<ChevronRight size={16}/></button>):<Nothing>No clause was marked uncertain.</Nothing>}</section>
    </div>
  </>
}

function EvidenceView({clause,findings}: {clause:Clause;findings:Finding[]}) {
  // Python offsets count Unicode code points. JavaScript string offsets count UTF-16 units.
  const chars = Array.from(clause.text)
  const evidence = findings.flatMap(f=>[
    ...(f.clause_id===clause.id?[f.evidence]:[]),
    ...(f.supporting_evidence??[]).filter(span=>span.clause_id===clause.id),
  ])
  const ranges = evidence.map(span=>[span.start-clause.start,span.end-clause.start])
    .sort((a,b)=>a[0]-b[0])
  const merged:number[][] = []
  ranges.forEach(([start,end])=>{
    const previous=merged.at(-1)
    if(previous && start<=previous[1]) previous[1]=Math.max(previous[1],end)
    else merged.push([start,end])
  })
  let position=0
  const parts=merged.map(([start,end])=>{
    const before=chars.slice(position,start).join('')
    position=end
    return <span key={start}>{before}<mark>{chars.slice(start,end).join('')}</mark></span>
  })
  return <div className="contract-text">{parts}{chars.slice(position).join('')}</div>
}
function clauseLabel(clause: Clause) {
  return clause.section ? `Clause ${clause.section}` : clause.id
}

function clauseLocation(clause: Clause) {
  if(clause.page) return clause.page_end && clause.page_end !== clause.page
    ? `Pages ${clause.page}–${clause.page_end}` : `Page ${clause.page}`
  if(clause.paragraph) return clause.paragraph_end && clause.paragraph_end !== clause.paragraph
    ? `Paragraphs ${clause.paragraph}–${clause.paragraph_end}` : `Paragraph ${clause.paragraph}`
  return clause.section ? `Section ${clause.section}` : ''
}

function FindingDetail({finding,clauses,onSelect}: {finding:Finding;clauses:Clause[];onSelect:(id:string)=>void}) {
  const spans=[{...finding.evidence,clause_id:finding.clause_id},...(finding.supporting_evidence??[])]
  const name=(id:string)=>{const clause=clauses.find(c=>c.id===id);return clause ? clauseLabel(clause) : id}
  return <div className="finding-detail">
    <div className="finding-head"><Badge level={finding.severity}/><span>{readable(finding.category)}</span></div>
    <h3>{finding.title||readable(finding.rule)}</h3><p>{finding.explanation}</p>
    <dl><dt>Why it was flagged</dt><dd>{finding.reason}</dd>
      <dt>Potential consequences</dt><dd>{finding.consequence}</dd>
      <dt>Affected party</dt><dd>{finding.affected_party}</dd>
      {!!finding.financial_exposure?.length&&<><dt>Amounts relevant to this finding</dt><dd>{finding.financial_exposure.join(' · ')}</dd></>}
      <dt>What to negotiate</dt><dd>{finding.suggestion}</dd>
      <dt>Suggested wording</dt><dd className="wording">{finding.alternative}</dd>
      {finding.uncertainty&&<><dt>Review needed</dt><dd>{finding.uncertainty}</dd></>}
      <dt>Explanation source</dt><dd>{finding.provenance==='ollama'
        ? `Ollama ${finding.explanation_model??''} · assembled from verified findings` : 'Deterministic screening'}</dd>
    </dl>
    <details className="finding-evidence"><summary>Supporting contract evidence</summary>
      <ul>{spans.map((span,index)=><li key={index}><button className="chip" onClick={()=>onSelect(span.clause_id)}>
        {name(span.clause_id)}</button> <q>{span.text}</q></li>)}</ul>
    </details>
    {!!finding.legal_sources?.length&&<details className="finding-evidence"><summary>Legal sources for review</summary>
      <ul>{finding.legal_sources.map(source=><li key={source.id}>
        <a href={source.url} target="_blank" rel="noreferrer">{source.title} · Section {source.section}</a>
      </li>)}</ul>
    </details>}
    {!!finding.related.length && <div className="related">Related clauses {finding.related.map(id=><button className="chip" key={id} onClick={()=>onSelect(id)}>{name(id)}</button>)}</div>}
  </div>
}

export function Clauses({id,analysis,selected,onSelect,localModel}:{
  id:string;analysis:Analysis;selected:string;onSelect:(id:string)=>void;localModel:boolean
}) {
  const [severity,setSeverity]=useState('')
  const [category,setCategory]=useState('')
  const [generated,setGenerated]=useState<Record<string,Finding[]>>({})
  const [working,setWorking]=useState(false)
  const [generationStatus,setGenerationStatus]=useState('')

  const categories=useMemo(()=>Array.from(new Set(analysis.clauses.flatMap(c=>c.categories))).sort(),[analysis])
  const results=analysis.clauses.filter(c=>(!severity||c.severity===severity)&&(!category||c.categories.includes(category)))
  const clause=results.find(c=>c.id===selected)||results[0]
  const open=(id:string)=>{setSeverity('');setCategory('');onSelect(id)}
  const findings=clause ? generated[clause.id]??clause.findings : []
  useEffect(()=>{setGenerationStatus('')},[clause?.id])
  async function explain() {
    if(!clause||working)return
    setWorking(true);setGenerationStatus('')
    try {
      const items=await api<Finding[]>(`/contracts/${id}/clauses/${clause.id}/explanation`,{method:'POST'})
      setGenerated(previous=>({...previous,[clause.id]:items}))
      if(items.every(item=>item.provenance!=='ollama'))setGenerationStatus('The local model did not return a validated explanation. Deterministic explanations are shown.')
    } catch(error) {
      setGenerationStatus(errorText(error))
    } finally {
      setWorking(false)
    }
  }
  return <>
    <PageTitle title="Clause analysis" subtitle={analysis.name}/>
    <div className="card filters"><label>Severity<Select value={severity} onChange={setSeverity}><option value="">All severities</option>{levels.map(l=><option key={l}>{l}</option>)}</Select></label>
      <label>Category<Select value={category} onChange={setCategory}><option value="">All categories</option>{categories.map(c=><option key={c} value={c}>{readable(c)}</option>)}</Select></label>
      <span>{results.length} clauses</span>
    </div>
    <div className="clause-layout">
      <nav className="card clause-nav" aria-label="Contract clauses">{results.map(c=><button key={c.id} style={c.parent_section?{paddingInlineStart:24}:undefined} className={c.id===clause?.id?'active':''} onClick={()=>onSelect(c.id)}>
        <small>{clauseLabel(c)}{clauseLocation(c) ? ` · ${clauseLocation(c)}` : ''}{c.parent_section ? ` · Under ${c.parent_section}` : ''}</small><strong>{c.heading}</strong><Badge level={c.severity}/>
      </button>)}{!results.length&&<Nothing>No clauses match these filters.</Nothing>}</nav>
      {clause&&<div className="clause-content">
        <section className="card content-card"><div className="inline-heading"><h2>{clause.heading}</h2><Badge level={clause.severity}/></div>
          <p className="muted">{[clauseLabel(clause),clauseLocation(clause),clause.classifier].filter(Boolean).join(' · ')}</p>
          {clause.classifier_categories&&<p className="muted">Classifier categories · {clause.classifier_categories.map(readable).join(', ')}</p>}
          <div className="chips">{clause.categories.map(c=><span className="chip" key={c}>{readable(c)}</span>)}</div><EvidenceView clause={clause} findings={analysis.findings}/>
          {!!clause.terms?.length&&<details className="finding-evidence"><summary>Amounts and timing</summary>
            <ul>{clause.terms.map(term=><li key={term.start}><strong>{term.text}</strong> · {term.context}</li>)}</ul>
          </details>}
        </section>
        <section className="card content-card"><h2>What this clause means</h2>
          {!findings.length&&<p>{clause.explanation}</p>}
          {clause.severity==='Low'&&<p className="muted">Low reflects the screening outcome. Legal verification is separate.</p>}
          {localModel&&!!findings.length&&findings.some(f=>f.provenance!=='ollama')&&
            <button className="secondary-button" onClick={explain} disabled={working}>{working?'Checking explanation…':'Generate with local model'}</button>}
          {generationStatus&&<p role="status" className="muted">{generationStatus}</p>}
          {findings.map(f=><FindingDetail key={f.rule+f.evidence.start} finding={f} clauses={analysis.clauses} onSelect={open}/>)}
          {!clause.findings.length&&clause.related.length>0&&<div className="related">Related clauses {clause.related.map(id=><button className="chip" key={id} onClick={()=>open(id)}>{id}</button>)}</div>}
        </section>
      </div>}
    </div>
  </>
}

const questions=['Is there any unlimited liability clause?','Can the client refuse to pay me?','Who owns my personal projects?','What happens if I leave early?','Which clauses should I negotiate?','What contractual protections are missing?']
export function ChatPage({id,config,onInspect}:{id:string;config:Config;onInspect:(id:string)=>void}) {
  const [entries,setEntries]=useState<Chat[]>([])
  const [question,setQuestion]=useState('')
  const [consent,setConsent]=useState(false)
  const [busy,setBusy]=useState(false)
  const [error,setError]=useState('')
  useEffect(()=>{api<Chat[]>(`/contracts/${id}/chat`).then(setEntries).catch(e=>setError(errorText(e)))},[id])
  async function send(value:string) {
    if(value.trim().length<2||busy)return
    setBusy(true);setError('');setQuestion('')
    try {
      const result=await api<Omit<Chat,'question'>>(`/contracts/${id}/chat`,json({question:value,external_consent:consent}))
      setEntries(items=>[...items,{...result,question:value}])
    } catch(e) {setError(errorText(e));setQuestion(value)}
    finally{setBusy(false);setConsent(false)}
  }
  return <>
    <PageTitle title="Contract assistant" subtitle="Ask about the agreement and inspect the text behind each answer."/>
    <div className="card chat">
      {entries.length===0&&<div className="chat-empty"><div className="feature-icon"><MessageSquareText size={26}/></div><h2>Ask a question about your contract</h2><div className="question-grid">{questions.map(q=><button key={q} className="secondary-button" disabled={busy} onClick={()=>send(q)}>{q}</button>)}</div></div>}
      <div className="messages" aria-live="polite">{entries.map((entry,index)=><article key={index}><div className="question">{entry.question}</div>
        <div className="answer"><div className="answer-meta"><BookOpen size={17}/>{entry.mode}{entry.uncertain&&<span className="badge uncertain">Review context</span>}</div><p>{entry.answer}</p>
          {entry.citations.map(c=><details className="citation" key={c.id}><summary>[{c.id}] {c.title}{c.section?` · § ${c.section}`:''}{c.page?` · Page ${c.page}`:''}</summary>
            <blockquote>{c.text}</blockquote>{c.clause_id&&<button className="text-button" onClick={()=>onInspect(c.clause_id!)}>View clause</button>}
            {c.url&&<a href={c.url} target="_blank" rel="noreferrer">Open source</a>}</details>)}
        </div></article>)}</div>
      <ErrorBox message={error}/>{busy&&<p className="muted" role="status">Retrieving evidence…</p>}
      <form className="composer" onSubmit={e=>{e.preventDefault();void send(question)}}>
        {config.external_provider&&<label className="consent"><input type="checkbox" checked={consent} onChange={e=>setConsent(e.target.checked)}/> Allow relevant excerpts and this question to be sent to {config.external_provider} for this answer.</label>}
        <div><input aria-label="Ask about the contract" value={question} maxLength={1200} placeholder="Ask about payment, ownership, or another clause" onChange={e=>setQuestion(e.target.value)}/><button className="primary" disabled={busy||question.trim().length<2}><Send size={17}/> Send</button></div>
      </form>
    </div>
  </>
}

export function ComparisonPage({config}:{config:Config}) {
  const [files,setFiles]=useState<(File|null)[]>([null,null])
  const [options,setOptions]=useState<Options>(defaults)
  const [state,setState]=useState('')
  const [error,setError]=useState('')
  const [result,setResult]=useState<Comparison|null>(null)
  async function run() {
    if(!files[0]||!files[1])return
    setError('');setResult(null)
    try {
      setState('Analyzing original…')
      const before=await sendFile(files[0],options)
      await runAnalysis(before.id,()=>{})
      setState('Analyzing revision…')
      const after=await sendFile(files[1],options)
      await runAnalysis(after.id,()=>{})
      setState('Comparing clauses…')
      setResult(await api<Comparison>('/comparison',json({original_id:before.id,revised_id:after.id})))
    } catch(e) {setError(errorText(e))}
    finally{setState('')}
  }
  return <>
    <PageTitle title="Compare versions" subtitle="See which terms changed, along with new and potentially resolved risks."/>
    <form className="card content-card" onSubmit={e=>{e.preventDefault();void run()}}>
      <div className="use-grid">{['Original agreement','Revised agreement'].map((title,i)=><label className="file-field" key={title}>{title}<input type="file" accept=".pdf,.docx,.txt" required onChange={e=>{const next=files.slice();next[i]=e.target.files?.[0]||null;setFiles(next)}}/></label>)}</div>
      <OptionsForm value={options} config={config} onChange={setOptions}/>
      <ErrorBox message={error}/>{state&&<p role="status">{state}</p>}
      <button type="submit" className="primary" disabled={!!state||!files.every(Boolean)}><GitCompare size={18}/> Compare contracts</button>
    </form>
    {result&&<section className="card content-card"><div className="inline-heading"><h2>{result.changes.length} changed clauses</h2><div className="chips"><Badge level={result.before_severity}/><span>to</span><Badge level={result.after_severity}/></div></div>
      <p className="muted">{result.original} → {result.revised}</p>
      {result.changes.length ? result.changes.map((c,i)=><details className="comparison" key={i}><summary><span className="chip">{c.kind}</span> {c.after?.heading||c.before?.heading}</summary>
        <div className="use-grid">{[c.before,c.after].map((item,index)=><div key={index}><h3>{index===0?'Original':'Revised'}</h3>{item?<><Badge level={item.severity}/><p className="contract-text">{item.text}</p></>:<Nothing>No corresponding clause</Nothing>}</div>)}</div>
        {c.introduced.length>0&&<p><strong>Introduced risks</strong> {c.introduced.map(readable).join(', ')}</p>}
        {c.potentially_resolved.length>0&&<p><strong>Potentially resolved</strong> {c.potentially_resolved.map(readable).join(', ')}</p>}</details>):<Nothing>There are no clause or severity changes.</Nothing>}
    </section>}
  </>
}

export function HistoryPage({onOpen,onDelete}:{onOpen:(item:Summary)=>void;onDelete:(id:string)=>void}) {
  const [rows,setRows]=useState<Summary[]>([])
  const [loading,setLoading]=useState(true)
  const [error,setError]=useState('')
  const [pending,setPending]=useState<string|null>(null)
  const [deleting,setDeleting]=useState(false)
  useEffect(()=>{api<Summary[]>('/contracts').then(setRows).catch(e=>setError(errorText(e))).finally(()=>setLoading(false))},[])
  async function remove(id:string) {
    setDeleting(true);setError('')
    try {await api(`/contracts/${id}`,{method:'DELETE'});setRows(items=>items.filter(item=>item.id!==id));onDelete(id);setPending(null)}
    catch(e){setError(errorText(e))}
    finally{setDeleting(false)}
  }
  return <>
    <PageTitle title="Contract history" subtitle="Reopen analyses, download your reports, or delete files from this workspace."/>
    <ErrorBox message={error}/>
    {loading?<p role="status">Loading history…</p>:rows.length?<section className="card table-wrap"><table><thead><tr><th>Contract</th><th>Uploaded</th><th>Screening</th><th>Actions</th></tr></thead><tbody>
      {rows.map(row=><tr key={row.id}><td><button className="text-button" onClick={()=>onOpen(row)}><FileText size={18}/>{row.name}</button>{row.duplicate_of&&<small className="muted">Previously uploaded file</small>}</td><td>{new Date(row.created).toLocaleDateString()}</td><td>{row.overall?<Badge level={row.overall}/>:readable(row.status)}</td><td><div className="table-actions">
        {row.status==='complete'&&<a className="icon-button" href={`/api/contracts/${row.id}/report`} title="Download report" aria-label="Download report"><ArrowDownToLine size={17}/></a>}
        {pending===row.id?<><button className="danger-button" disabled={deleting} onClick={()=>remove(row.id)}>Delete contract</button><button className="text-button" onClick={()=>setPending(null)}>Cancel</button></>:
          <button className="icon-button" aria-label={`Delete ${row.name}`} onClick={()=>setPending(row.id)}><Trash2 size={17}/></button>}
      </div></td></tr>)}</tbody></table></section>:<div className="card empty"><History size={32}/><h2>No contracts yet</h2><p>Uploaded and sample agreements will appear here after analysis.</p></div>}
  </>
}

export function Insights() {
  const [data,setData]=useState<{coverage:Coverage;benchmarks:DatasetSource[];sources:DatasetSource[]}|null>(null)
  const [models,setModels]=useState<{evaluations:Record<string,Evaluation>;clause_runtime?:{classifier:string;status:string};retrieval?:{
    assistant?:{question_count:number;contract_recall_at_2:number;knowledge_recall_at_2:number;citation_integrity:number;limit:string};
    contract_nli?:{documents:number;evidence_queries:number;lexical_hit_recall_at_5:number}
  }}|null>(null)
  const [name,setName]=useState('')
  const [origin,setOrigin]=useState('all')
  const [label,setLabel]=useState(0)
  const [error,setError]=useState('')
  useEffect(()=>{Promise.all([api<NonNullable<typeof data>>('/insights/datasets'),api<NonNullable<typeof models>>('/insights/models')])
    .then(([a,b])=>{setData(a);setModels(b);setName(Object.keys(b.evaluations)[0]||'')}).catch(e=>setError(errorText(e)))},[])
  const coverage=data?.coverage
  const model=models?.evaluations[name]
  const result=model?.results[origin]
  const retrieval=models?.retrieval
  const matrices = result?.confusion_matrix
  const multi = !!(matrices && Array.isArray(matrices[0]?.[0]))
  const matrix=multi?(matrices as number[][][])[label]:matrices as number[][]|undefined
  return <>
    <PageTitle title="Dataset & model insights" subtitle="Dataset provenance, annotation coverage, and measured evaluation results."/>
    <ErrorBox message={error}/>
    {!data&&!error&&<p role="status">Loading research results…</p>}
    {coverage&&<>
      <div className="stat-grid research-stats">{[['Synthetic agreements',coverage.documents?.synthetic],['Licensed templates',coverage.documents?.public_template],['SFCRD clause records',coverage.clause_records],['Held-out real NDAs',coverage.separate_real_nda_eval_documents]].map(([title,value])=><article key={title} className="card stat"><span>{title}</span><strong>{value??0}</strong></article>)}</div>
      <div className="dash-grid"><section className="card content-card"><h2>Risk label distribution</h2><div className="bar-zone"><ResponsiveContainer width="100%" height={250}><BarChart data={Object.entries(coverage.risk_levels||{}).map(([name,value])=>({name,value}))}><CartesianGrid strokeDasharray="4 4" vertical={false}/><XAxis dataKey="name" tick={{fontSize:12}}/><YAxis allowDecimals={false}/><Tooltip/><Bar dataKey="value" fill="#355caf" radius={[5,5,0,0]} isAnimationActive={false}/></BarChart></ResponsiveContainer></div></section>
      <section className="card content-card"><h2>Annotation review</h2><p>SFCRD records with a saved review <strong>{coverage.reviewed_records ?? 0}</strong></p>{Object.entries(coverage.review_status||{}).map(([key,value])=><div className="sub-item inline-heading" key={key}><span>{readable(key)}</span><strong>{value}</strong></div>)}<h3>Limitations</h3><ul className="plain-list">{(coverage.limitations||[]).map(item=><li key={item}>{item}</li>)}</ul></section></div>
      <section className="card content-card"><h2>Clause category coverage</h2><div className="coverage-grid">{Object.entries(coverage.clause_categories||{}).map(([key,value])=><div key={key}>{readable(key)} <strong>{value}</strong></div>)}</div>
        {!!coverage.unobserved_categories?.length&&<p className="muted">Unobserved categories · {coverage.unobserved_categories.map(readable).join(', ')}</p>}</section>
      <section className="card content-card"><h2>Dataset sources</h2><div className="table-wrap"><table><thead><tr><th>Source</th><th>Local records</th><th>Status</th><th>License or restriction</th></tr></thead><tbody>
        {[...(data?.benchmarks||[]),...(data?.sources||[])].map(row=><tr key={row.id}><td><a href={row.source_url} target="_blank" rel="noreferrer">{readable(row.title)}</a></td><td>{row.records.toLocaleString()}</td><td>{readable(row.status)}</td><td title={row.reason}>{row.license}</td></tr>)}</tbody></table></div></section>
    </>}
    <section className="card content-card"><h2>Measured model evaluations</h2><p className="muted">{models?.clause_runtime?.classifier ?? 'Clause runtime status unavailable'}{models?.clause_runtime?.status==='unavailable'?' · Checkpoint failed to load':''}</p>
      {models&&Object.keys(models.evaluations).length>0?<><div className="table-wrap"><table><thead><tr><th>Run</th><th>Task</th><th>Test records</th><th>Macro F1</th><th>Weighted F1</th></tr></thead><tbody>
        {Object.entries(models.evaluations).map(([id,m])=><tr key={id}><td><button className="text-button" onClick={()=>{setName(id);setOrigin('all');setLabel(0)}}>{id}</button></td><td>{m.task}</td><td>{m.results.all.records}</td><td>{m.results.all.macro_f1.toFixed(3)}</td><td>{m.results.all.weighted_f1.toFixed(3)}</td></tr>)}
      </tbody></table></div>
      {result&&<div className="eval-detail"><h3>{name}</h3><div className="filters"><label>Data origin<Select value={origin} onChange={value=>{setOrigin(value);setLabel(0)}}>{Object.keys(model.results).map(k=><option key={k} value={k}>{readable(k)}</option>)}</Select></label>
        {multi&&<label>Category<Select value={String(label)} onChange={value=>setLabel(Number(value))}>{result.labels.map((key,i)=><option key={key} value={i}>{readable(key)}</option>)}</Select></label>}</div>
        <p>{result.records} test records · accuracy {(result.accuracy*100).toFixed(1)}% · macro F1 {result.macro_f1.toFixed(3)}</p>
        {matrix&&<div className="table-wrap"><table className="matrix"><caption>Confusion matrix · rows actual, columns predicted</caption><thead><tr><th>Actual</th>{(multi?['Absent','Present']:result.labels).map(key=><th key={key}>{readable(key)}</th>)}</tr></thead><tbody>
          {matrix.map((row,i)=><tr key={i}><th>{readable((multi?['Absent','Present']:result.labels)[i])}</th>{row.map((value,j)=><td key={j}>{value}</td>)}</tr>)}</tbody></table></div>}</div>}
      </>:<Nothing>No evaluation reports have been generated.</Nothing>}
    </section>
    {retrieval?.assistant&&<section className="card content-card"><h2>Retrieval evaluation</h2>
      <p>On {retrieval.assistant.question_count} fictional sample questions, expected contract evidence surfaced in {(retrieval.assistant.contract_recall_at_2*100).toFixed(0)}% of top-two results. Exact citation integrity was {(retrieval.assistant.citation_integrity*100).toFixed(0)}%.</p>
      {retrieval.contract_nli&&<p>Lexical evidence hit recall at five was {(retrieval.contract_nli.lexical_hit_recall_at_5*100).toFixed(1)}% on {retrieval.contract_nli.evidence_queries.toLocaleString()} hypotheses from {retrieval.contract_nli.documents} held-out ContractNLI documents.</p>}
      <p className="muted">{retrieval.assistant.limit}</p>
    </section>}
  </>
}

function ReviewEditor({row,config}:{row:ReviewRecord;config:Config}) {
  const [review,setReview]=useState<Review>(row.review||{clause_category:row.clause_category,risk_level:row.risk_level,
    plain_english_explanation:row.plain_english_explanation||'',decision:'approved'})
  const [status,setStatus]=useState(row.review?'Reviewed':'Awaiting review')
  const [error,setError]=useState('')
  const [busy,setBusy]=useState(false)
  async function apply(decision:string) {
    setBusy(true);setError('')
    try {
      await api('/reviews/'+row.record_id,json({...review,decision},'PUT'))
      setReview({...review,decision});setStatus(decision==='approved'?'Approved':'Rejected')
    } catch(e) {setError(errorText(e))}
    finally{setBusy(false)}
  }
  return <details className="card content-card review"><summary><strong>{row.clause_heading}</strong><span>{row.record_id} · {status}</span></summary>
    <blockquote>{row.clause_text}</blockquote>{row.evidence_span&&<p><strong>Evidence</strong> <mark>{row.evidence_span}</mark></p>}
    <div className="options-grid"><label>Categories<select multiple value={review.clause_category} onChange={e=>setReview({...review,clause_category:Array.from(e.target.selectedOptions,o=>o.value)})}>
      {config.categories.map(c=><option key={c} value={c}>{readable(c)}</option>)}</select></label><label>Risk level<Select value={review.risk_level||''} onChange={v=>setReview({...review,risk_level:v as Severity||null})}>
        <option value="">Unlabeled</option>{levels.map(l=><option key={l}>{l}</option>)}</Select></label></div>
    <label>Plain-English explanation<textarea value={review.plain_english_explanation} onChange={e=>setReview({...review,plain_english_explanation:e.target.value})}/></label>
    <ErrorBox message={error}/><div className="chips"><button className="primary" disabled={busy||!review.clause_category.length} onClick={()=>apply('approved')}>Approve</button>
      <button className="secondary-button" disabled={busy||!review.clause_category.length} onClick={()=>apply('rejected')}>Reject</button></div>
  </details>
}
export function Reviews({config}:{config:Config}) {
  const [rows,setRows]=useState<ReviewRecord[]>([])
  const [error,setError]=useState('')
  const [offset,setOffset]=useState(0)
  const [more,setMore]=useState(false)
  const [loading,setLoading]=useState(true)
  useEffect(()=>{
    let current=true
    setLoading(true)
    api<{records:ReviewRecord[];has_more:boolean}>(`/reviews?offset=${offset}&limit=8`)
      .then(body=>{if(current){setRows(body.records);setMore(body.has_more);setError('')}})
      .catch(e=>{if(current)setError(errorText(e))}).finally(()=>{if(current)setLoading(false)})
    return ()=>{current=false}
  },[offset])
  return <>
    <PageTitle title="Annotation review" subtitle="Correct provisional synthetic labels and export the decisions from this session.">
      <a className="secondary-button" href="/api/reviews/export"><ArrowDownToLine size={17}/> Export reviewed records</a>
    </PageTitle>
    <ErrorBox message={error}/>
    {loading?<p role="status">Loading annotations…</p>:rows.length?<>{rows.map(row=><ReviewEditor row={row} config={config} key={row.record_id}/>)}
      <div className="paging"><button className="secondary-button" onClick={()=>setOffset(offset-8)} disabled={offset===0}><ChevronLeft size={17}/> Previous</button>
        <span>{offset+1}–{offset+rows.length}</span><button className="secondary-button" onClick={()=>setOffset(offset+8)} disabled={!more}>Next <ChevronRight size={17}/></button></div></>:<Nothing>No synthetic records are available.</Nothing>}
  </>
}

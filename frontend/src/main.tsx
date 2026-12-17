import React, { useEffect, useRef, useState } from 'react'
import { createRoot } from 'react-dom/client'
import {
  AlertTriangle, BarChart3, BookOpen, Check, ChevronDown, ClipboardCheck, Clock3,
  Download, FileCheck2, FileSearch, FileText, GitCompare, GraduationCap, LayoutDashboard,
  LockKeyhole, Menu, MessageSquareText, Plus, ScanLine, ShieldCheck, UploadCloud, X, BriefcaseBusiness,
} from 'lucide-react'
import { Analysis, Config, Options, Summary, api, defaults, json, runAnalysis, sendFile } from './api'
import { ChatPage, Clauses, ComparisonPage, Dashboard, HistoryPage, Insights, Reviews } from './views'
import './style.css'
import { ErrorBox, OptionsForm, PageTitle, errorText } from './ui'

const items = [
  { id:'home',label:'Overview',icon:LayoutDashboard },
  { id:'upload',label:'Upload contract',icon:UploadCloud },
  { id:'dashboard',label:'Risk dashboard',icon:ShieldCheck },
  { id:'clauses',label:'Clause analysis',icon:FileSearch },
  { id:'chat',label:'Contract assistant',icon:MessageSquareText },
  { id:'comparison',label:'Compare versions',icon:GitCompare },
  { id:'history',label:'Contract history',icon:Clock3 },
  { id:'insights',label:'Dataset & models',icon:BarChart3 },
  { id:'review',label:'Annotation review',icon:ClipboardCheck },
] as const
type Page = typeof items[number]['id']
const uses = [
  {title:'For students', description:'Review stipend, working hours, personal projects, and early exit terms in internships or training agreements.',icon:GraduationCap},
  {title:'For freelancers', description:'Check payment deadlines, revision limits, liability, and who owns the work you create.',icon:BriefcaseBusiness},
]
const samples = [
  {name:'Freelance service agreement',file:'freelance-risky.txt',role:'freelancer',kind:'freelance_service_agreement'},
  {name:'Internship agreement',file:'internship-risky.txt',role:'student',kind:'internship_agreement'},
]
function validPage(): Page {
  const candidate = window.location.hash.slice(1)
  return items.find(item => item.id === candidate)?.id || 'home'
}
function Home({go, trySample, busy}:{go:()=>void;trySample:(index:number)=>void;busy:boolean}) {
  return <>
    <section className="hero">
      <div className="hero-copy">
        <div className="hero-tag"><ShieldCheck size={16}/> CONTRACT SCREENING WORKSPACE</div>
        <h1>Know what you’re<br className="desktop"/> signing.</h1>
        <p>Review a contract before you commit. See risky terms in context, get plain-English explanations, and find language you can negotiate.</p>
        <div className="hero-actions"><button className="primary light" onClick={go}><Plus size={19}/> Upload a contract</button><button className="outline-light" onClick={()=>trySample(0)} disabled={busy}><BookOpen size={18}/> Try a sample</button></div>
        <div className="hero-note"><LockKeyhole size={15}/> Private by default</div>
      </div>
      <div className="hero-illustration" aria-hidden="true">
        <div className="paper back-paper"></div><div className="paper">
          <div className="paper-icon"><FileText size={21}/></div><div className="paper-title">Service Agreement</div>
          <div className="paper-meta">CLAUSE REVIEW</div>
          <div className="paper-line" style={{width:'92%'}}/><div className="paper-line" style={{width:'76%'}}/>
          <div className="paper-highlight"><span/><span/></div>
          <div className="paper-line" style={{width:'93%'}}/><div className="paper-line" style={{width:'62%'}}/>
          <div className="paper-line" style={{width:'81%'}}/><div className="paper-sign"><span/><span/></div>
        </div>
        <div className="floating-finding"><span><AlertTriangle size={18}/></span><div><strong>Uncapped liability</strong><small>Review the highlighted clause</small></div></div>
        <div className="floating-shield"><ShieldCheck size={27}/></div>
      </div>
    </section>
    <section className="home-section"><div className="section-heading"><h2>Built for independent work</h2></div>
      <div className="use-grid">{uses.map(({title,description,icon:Icon})=><article className="card use" key={title}><div className="feature-icon"><Icon size={23}/></div><div><h3>{title}</h3><p>{description}</p></div></article>)}</div>
    </section>
    <section className="home-section">
      <div className="section-heading"><h2>Explore a sample contract</h2></div>
      <div className="use-grid">{samples.map((item,i)=><button className="card sample" key={item.file} onClick={()=>trySample(i)} disabled={busy}>
        <div className="feature-icon"><FileCheck2 size={22}/></div><div><strong>{item.name}</strong><span>Fictional agreement · TXT</span></div><ScanLine size={20} className="sample-action"/></button>)}</div>
    </section>
  </>
}

function Upload({config, onStart, current, busy, error, initial}:{config:Config;onStart:(file:File, opts:Options)=>void;current:Summary|null;busy:boolean;error:string;initial?:Options}) {
  const [value,setValue] = useState(initial || defaults)
  const [file,setFile] = useState<File|null>(null)
  const [drag,setDrag] = useState(false)
  const [warning,setWarning] = useState('')
  const ref = useRef<HTMLInputElement>(null)
  function pick(chosen?: File) {
    if (!chosen) return
    if (!/\.(pdf|docx|txt)$/i.test(chosen.name) || !chosen.size || chosen.size > config.max_upload_mb*1024*1024) {
      setFile(null); setWarning(`Choose a nonempty PDF, DOCX or TXT up to ${config.max_upload_mb} MB.`); return
    }
    setWarning(''); setFile(chosen)
  }
  return <>
    <PageTitle title="Upload a contract" subtitle="Add an English-language agreement and choose the perspective you want to review."/>
    <div className="card upload-card">
      <form onSubmit={e=>{e.preventDefault(); if(file) onStart(file,value)}}>
        <button type="button" className={`drop ${drag?'drag':''}`} onClick={()=>ref.current?.click()} disabled={busy}
          onDragOver={e=>{e.preventDefault(); if(!busy) setDrag(true)}} onDragLeave={()=>setDrag(false)}
          onDrop={e=>{e.preventDefault();setDrag(false);if(!busy) pick(e.dataTransfer.files[0])}}>
          <span className="feature-icon">{file?<Check size={26}/>:<UploadCloud size={27}/>}</span>
          <strong>{file?.name || 'Drop your contract here'}</strong>
          <span>{file?`${(file.size/1024).toFixed(1)} KB · click to replace`:`or browse files · PDF, DOCX, TXT up to ${config.max_upload_mb} MB`}</span>
        </button>
        <input className="sr-only" aria-label="Choose contract file" ref={ref} type="file" accept=".pdf,.docx,.txt" onChange={e=>pick(e.target.files?.[0])} tabIndex={-1}/>
        <OptionsForm value={value} config={config} onChange={setValue}/>
        <div className="privacy"><LockKeyhole size={18}/><p>Your contract is saved in this browser session’s workspace. It is never used for training. You can delete it from history.</p></div>
        <ErrorBox message={warning || error}/>
        {busy && <div className="progress-box" role="status"><span>{current?.status === 'analyzing' ? 'Screening clauses…' : 'Preparing and extracting text…'}</span><progress max={100} value={current?.progress || 5}/></div>}
        <button className="primary" type="submit" disabled={busy || !file}><ScanLine size={19}/>{busy ? 'Analyzing contract' : 'Analyze contract'}</button>
      </form>
    </div>
  </>
}

function App() {
  const [page,setPage] = useState<Page>(validPage)
  const [open,setOpen] = useState(false)
  const [config,setConfig] = useState<Config|null>(null)
  const [current,setCurrent] = useState<Summary|null>(null)
  const [analysis,setAnalysis] = useState<Analysis|null>(null)
  const [clause,setClause] = useState('')
  const [error,setError] = useState('')
  const [busy,setBusy] = useState(false)
  const [ready,setReady] = useState(false)
  function go(next: Page) { setPage(next); window.location.hash = next; window.scrollTo(0,0); setOpen(false) }
  useEffect(()=>{
    const listener=()=>setPage(validPage())
    window.addEventListener('hashchange',listener)
    return ()=>window.removeEventListener('hashchange',listener)
  },[])
  useEffect(()=>{
    Promise.all([api('/session',{method:'POST'}),api<Config>('/config')]).then(async ([,settings])=>{
      setConfig(settings);setReady(true)
      const id = localStorage.getItem('contractguard-current')
      if (!id) return
      try {
        const row = await api<Summary>(`/contracts/${id}`)
        setCurrent(row)
        if(row.status==='complete') setAnalysis(await api<Analysis>(`/contracts/${id}/analysis`))
      } catch { localStorage.removeItem('contractguard-current') }
    }).catch(e=>setError(errorText(e)))
  },[])
  async function load(row: Summary) {
    setError('');setCurrent(row);setAnalysis(null);setClause('')
    localStorage.setItem('contractguard-current',row.id)
    try {
      if (row.status==='complete') setAnalysis(await api<Analysis>(`/contracts/${row.id}/analysis`))
      else setAnalysis(await runAnalysis(row.id,setCurrent))
      go('dashboard')
    } catch(e) { setError(errorText(e)) }
  }
  async function start(file: File, opts: Options) {
    setBusy(true);setCurrent(null);setAnalysis(null);setError('')
    go('upload')
    try { await load(await sendFile(file,opts)) }
    catch(e) {setError(errorText(e))}
    finally {setBusy(false)}
  }
  async function trySample(i:number) {
    setBusy(true);setError('');go('upload')
    const sample=samples[i]
    try {
      const response=await fetch('/sample-contracts/'+sample.file)
      if(!response.ok) throw new Error('The sample is unavailable.')
      await start(new File([await response.blob()],sample.file,{type:'text/plain'}),{role:sample.role,contract_type:sample.kind,jurisdiction:'Unconfirmed'})
    } catch(e) {setError(errorText(e));setBusy(false)}
  }
  async function change(opts: Options) {
    if(!current)return
    setBusy(true);setError('')
    try {await load(await api<Summary>(`/contracts/${current.id}/options`,json(opts,'PATCH')))}
    catch(e){setError(errorText(e))}
    finally{setBusy(false)}
  }
  function inspect(id:string) {setClause(id);go('clauses')}
  const context = items.find(item=>item.id===page)
  const contractPages = ['dashboard','clauses','chat']
  return <div className="layout">
    <a href="#main-content" className="skip">Skip to content</a>
    {open && <button className="scrim" onClick={()=>setOpen(false)} aria-label="Close navigation"/>}
    <aside className={`sidebar ${open?'is-open':''}`}>
      <button className="brand" onClick={()=>go('home')}><span className="brand-icon"><ShieldCheck size={24}/></span><span><strong>ContractGuard <em>AI</em></strong><small>Contract workspace</small></span></button>
      <nav aria-label="Workspace"><span className="menu-label">WORKSPACE</span>
        {items.slice(0,7).map(({id,label,icon:Icon})=><button key={id} aria-current={page===id?'page':undefined} className={page===id?'active':''} onClick={()=>{setError('');go(id)}}><Icon size={19}/>{label}</button>)}
        <span className="menu-label secondary">RESEARCH</span>
        {items.slice(7).map(({id,label,icon:Icon})=><button key={id} aria-current={page===id?'page':undefined} className={page===id?'active':''} onClick={()=>{setError('');go(id)}}><Icon size={19}/>{label}</button>)}
      </nav>
      <div className="sidebar-footer"><LockKeyhole size={17}/><span><strong>Private workspace</strong><small>Session-based access</small></span></div>
    </aside>
    <div className="body">
      <div className="topbar"><button className="icon-button mobile-menu" onClick={()=>setOpen(!open)} aria-label="Toggle navigation">{open?<X/>:<Menu/>}</button>
        <span className="breadcrumb">Workspace <span>/</span> <strong>{context?.label}</strong></span>
        <button className="primary top-upload" onClick={()=>go('upload')}><Plus size={17}/> New analysis</button>
      </div>
      <main id="main-content" tabIndex={-1}>
        {!ready && (error ? <ErrorBox message={error}/> : <p role="status">Connecting to the workspace…</p>)}
        {ready && config && <>
          {page==='home' && <Home go={()=>go('upload')} trySample={trySample} busy={busy}/>}
          {page==='upload' && <Upload config={config} onStart={start} current={current} busy={busy} error={error}/>}
          {contractPages.includes(page) && (!analysis || !current) && <>
            <PageTitle title={context?.label || 'Contract analysis'} subtitle="Analyze or reopen a contract to use this view."/>
            <ErrorBox message={error}/>
            <div className="card empty"><FileSearch size={34}/><h2>{busy?'Analysis in progress':'No active analysis'}</h2><button className="primary" onClick={()=>go('upload')}>Open upload</button><button className="secondary-button" onClick={()=>go('history')}>View history</button></div>
          </>}
          {page==='dashboard' && analysis && current && <Dashboard analysis={analysis} id={current.id} config={config} onInspect={inspect} onChange={change} busy={busy} error={error}/>}
          {page==='clauses' && analysis && current && <Clauses key={current.id} id={current.id} analysis={analysis} selected={clause} onSelect={setClause} localModel={config.local_explanations===true}/>}
          {page==='chat' && analysis && current && <ChatPage key={current.id} id={current.id} config={config} onInspect={inspect}/>}
          {page==='comparison' && <ComparisonPage config={config}/>}
          {page==='history' && <HistoryPage onOpen={load} onDelete={id=>{if(id===current?.id){setCurrent(null);setAnalysis(null); localStorage.removeItem('contractguard-current')}}}/>}
          {page==='insights' && <Insights/>}
          {page==='review' && <Reviews config={config}/>}
          <footer className="disclaimer"><ShieldCheck size={16}/>{config.disclaimer}</footer>
        </>}
      </main>
    </div>
  </div>
}

createRoot(document.getElementById('root')!).render(<App/>)

import React from 'react'
import { AlertTriangle, ChevronDown } from 'lucide-react'
import { Config, Options } from './api'

export const errorText = (e: unknown) => e instanceof Error ? e.message : 'Something went wrong.'

export function PageTitle({ title, subtitle, children }: {title: string; subtitle?: string; children?: React.ReactNode}) {
  return <header className="page-title"><div><h1>{title}</h1>{subtitle && <p>{subtitle}</p>}</div>{children}</header>
}
export function ErrorBox({message}:{message:string}) {
  return message ? <div className="error" role="alert"><AlertTriangle size={18}/>{message}</div> : null
}
export function OptionsForm({ value, config, onChange }: {value: Options; config: Config; onChange: (value: Options)=>void}) {
  return <div className="options-grid">
    <label>Your role<Select value={value.role} onChange={role => onChange({...value,role})}>
      {config.roles.map(role => <option key={role} value={role}>{role.charAt(0).toUpperCase()+role.slice(1)}</option>)}</Select></label>
    <label>Agreement type<Select value={value.contract_type} onChange={contract_type=>onChange({...value,contract_type})}>
      <option value="auto">Detect automatically</option>{Object.entries(config.types).map(([key,name])=><option key={key} value={key}>{name}</option>)}</Select></label>
    <label>Governing jurisdiction<Select value={value.jurisdiction} onChange={jurisdiction=>onChange({...value,jurisdiction})}>
      {config.jurisdictions.map(item=><option key={item} value={item}>{item === 'India' ? 'India · confirmed' : item}</option>)}</Select></label>
  </div>
}
export function Select({ value, onChange, children }: {value: string; onChange:(value:string)=>void; children:React.ReactNode}) {
  return <span className="select-wrap"><select value={value} onChange={e=>onChange(e.target.value)}>{children}</select><ChevronDown size={16} aria-hidden /></span>
}


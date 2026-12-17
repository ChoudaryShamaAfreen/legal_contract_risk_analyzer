import fs from 'node:fs/promises'
import os from 'node:os'
import path from 'node:path'
import { createRequire } from 'node:module'
import { pathToFileURL } from 'node:url'

const root = path.resolve(process.argv[2] ?? '.')
const output = path.resolve(process.argv[3] ?? 'outputs/contractguard/dataset-coverage.xlsx')
const require = createRequire(import.meta.url)
const runtime = process.env.CG_ARTIFACT_NODE_MODULES ??
  path.join(os.homedir(), '.cache/codex-runtimes/codex-primary-runtime/dependencies/node/node_modules')
const library = require.resolve('@oai/artifact-tool', {paths: [runtime, path.dirname(runtime)]})
const { Workbook, SpreadsheetFile } = await import(pathToFileURL(library).href)
const read = file => fs.readFile(path.join(root, 'data/manifests', file), 'utf8').then(JSON.parse)
const [coverage, benchmarks, templates, audit] = await Promise.all([
  read('coverage.json'), read('benchmarks.json'), read('templates.json'), read('benchmark-audit.json'),
])
const challengeCount = (await fs.readFile(path.join(root,'data/evaluation/independent-risk-v3.jsonl'),'utf8'))
  .trim().split('\n').length
const screening = JSON.parse(await fs.readFile(path.join(root,'reports/final-screening-evaluation.json'),'utf8'))
const reviewCount = (await fs.readFile(path.join(root,'reports/legal-review-sample.jsonl'),'utf8')).trim().split('\n').length
const workbook = Workbook.create()
const font = 'Helvetica Neue'
const theme = { dark: '#233B50', blue: '#336B87', line: '#B8CEDA', pale: '#E8F1F6' }
const names = {cuad:'CUAD',ledgar:'LexGLUE LEDGAR',unfair_tos:'LexGLUE UNFAIR-ToS',
  contract_nli:'ContractNLI',legalbench_contract_qa:'LegalBench contract_qa'}
const friendly = value => value.replaceAll('_',' ').replace(/^./, char=>char.toUpperCase())
const summary = create('Overview', 'ContractGuard AI dataset coverage', [42,16,75], 36)
const distributions = create('Distributions','SFCRD distributions', [26,39,15], 105)
const sources = create('Sources', 'Benchmark and template provenance', [36,14,15,15,33,48,29], 44)

function create(name, title, widths, end) {
  const sheet = workbook.worksheets.add(name)
  sheet.showGridLines = false
  const used = sheet.getRangeByIndexes(1,1,end-1,widths.length)
  used.format.font = {name:font,size:10,color:'#1E2D3D'}
  used.format.verticalAlignment = 'center'
  used.format.rowHeight = 14
  sheet.getRange('A:A').format.columnWidth = 2.83203125
  widths.forEach((width,index)=>sheet.getRangeByIndexes(1,index+1,1,1).format.columnWidth=width)
  sheet.getRange('B2:B3').values = [[title],[name]]
  sheet.getRange('B2').format.font = {name:font,size:14,bold:true,color:theme.dark}
  sheet.getRange('B2').format.rowHeight = 23
  sheet.getRange('B3').format.font = {name:font,size:10,color:theme.blue}
  sheet.getRangeByIndexes(1,1,1,widths.length).format.borders = {bottom:{style:'thin',color:theme.line}}
  return sheet
}

function heading(sheet, row, values) {
  const range = sheet.getRangeByIndexes(row-1,1,1,values.length)
  range.values = [values]
  range.format.fill = theme.dark
  range.format.font = {name:font,size:10,bold:true,color:'#FFFFFF'}
  range.format.horizontalAlignment = 'center'
  range.format.rowHeight = 14
  sheet.getRange(`A${row}`).values = [['x']]
  sheet.getRange(`A${row}`).format.font = {name:font,size:10,color:'#9AB1C0'}
}

const records = [
  ...Object.entries(coverage.origin).map(([key,value])=>['Clause origin',friendly(key),value]),
  ...('real_public' in coverage.origin ? [] : [['Clause origin','Real public',0]]),
  ...Object.entries(coverage.documents).map(([key,value])=>['Documents',friendly(key),value]),
  ['Held-out benchmark','ContractNLI NDA documents',coverage.separate_real_nda_eval_documents],
  ['Held-out benchmark','Mapped NDA evidence spans',coverage.real_nda_test_evidence_spans],
  ['Held-out challenge','Independently worded fictional clauses',challengeCount],
  ['Held-out benchmark','SEC file-derived NDAs',coverage.held_out_sec_nda_documents ?? 0],
  ...Object.entries(coverage.split).map(([key,value])=>['Clause split',friendly(key),value]),
  ...Object.entries(coverage.contract_types).map(([key,value])=>['Contract type',friendly(key),value]),
  ...Object.entries(coverage.contract_documents_by_type ?? {}).map(([key,value])=>['Agreements by type',friendly(key),value]),
  ...Object.entries(coverage.clause_categories).map(([key,value])=>['Clause category',friendly(key),value]),
  ...Object.entries(coverage.risk_levels).map(([key,value])=>['Risk level',key,value]),
  ...Object.entries(coverage.review_status).map(([key,value])=>['Review status',friendly(key),value]),
  ...coverage.unobserved_categories.map(key=>['Unobserved category',friendly(key),0]),
  ['Final evaluation','New fictional mechanism cases',screening.new_challenge.records],
  ['Final evaluation','Development regression cases',screening.development_regressions.records],
  ['Independent legal review','Items awaiting review',reviewCount],
]
heading(distributions,5,['Breakdown','Group','Records'])
distributions.getRangeByIndexes(5,1,records.length,3).values = records
distributions.getRange(`D6:D${records.length+5}`).setNumberFormat('#,##0')
distributions.getRange(`D6:D${records.length+5}`).format.horizontalAlignment = 'right'
distributions.freezePanes.freezeRows(5)

heading(summary,5,['Measure','Count','Basis'])
const link = (group,key) => '=Distributions!D' + (records.findIndex(row=>row[0]===group && row[1]===key)+6)
const overview = [
  ['Synthetic agreements',null,'Fictional contracts generated from the recorded seed and scenario families.'],
  ['Licensed templates',null,'Publisher templates with extraction and license metadata.'],
  ['Usable SFCRD clause records',null,'Exact and near-duplicate examples removed.'],
  ['Synthetic clause records',null,'Severity annotations are provisional where present.'],
  ['Template clause records',null,'Examples have no assigned severity.'],
  ['Real public SFCRD clause records',null,'ContractNLI train/dev evidence. Severity labels are unavailable.'],
  ['Held-out ContractNLI NDAs',null,'Official test split. Includes filings and web documents.'],
  ['SEC file-derived NDAs',null,'Subset of the ContractNLI test split.'],
  ['Duplicates removed',coverage.duplicate_rows_removed,'Removed from the combined raw clause records.'],
  ['Unobserved clause categories',coverage.unobserved_categories.length,'Counts use multi-label categories.'],
  ['Real public SFCRD agreements',null,'Official ContractNLI train and development documents after deduplication.'],
  ['SFCRD agreements',null,'Fictional agreements, licensed templates and real public agreements.'],
  ['Held-out NDA evidence spans',null,'Separate official test partition with category labels.'],
  ['Frozen fictional challenge clauses',null,'Separately authored risk cases excluded from every training run.'],
]
summary.getRange('B6:D19').values = overview
summary.getRange('C6:C13').formulas = [
  [link('Documents','Synthetic')],[link('Documents','Public template')],['=SUM(C9:C11)'],
  [link('Clause origin','Synthetic')],[link('Clause origin','Public template')],[link('Clause origin','Real public')],
  [link('Held-out benchmark','ContractNLI NDA documents')],[link('Held-out benchmark','SEC file-derived NDAs')],
]
summary.getRange('C16:C19').formulas = [
  [link('Documents','Real public')],['=SUM(C6:C7,C16)'],[link('Held-out benchmark','Mapped NDA evidence spans')],
  [link('Held-out challenge','Independently worded fictional clauses')],
]
summary.getRange('C6:C19').setNumberFormat('#,##0')
summary.getRange('C6:C19').format.horizontalAlignment = 'right'
summary.getRange('B8:D8').format.fill = theme.pale
summary.getRange('B8:D8').format.font = {name:font,size:10,bold:true,color:theme.dark}
heading(summary,21,['Evidence and coverage limits','',''])
const notes = [...coverage.limitations,'Recurring template mechanisms inflate synthetic held-out performance.']
notes.forEach((value,i)=> {
  const note = summary.getRange(`D${22+i}`)
  note.values = [[value]]
  note.format.wrapText = true
  if (value.length > 95) note.format.rowHeight = 28
})
heading(summary,31,['Final evaluation coverage','Count','Basis'])
summary.getRange('B32:D34').values = [
  ['New fictional mechanism cases',null,'Checksum frozen before the updated engine was run. Provisional severity and evidence.'],
  ['Development regression cases',null,'Known scholarship failure and a linked evidence offset case.'],
  ['Items awaiting independent legal review',null,'Blinded packet includes student, freelancer, NDA and linked evidence excerpts.'],
]
summary.getRange('C32:C34').formulas = [
  [link('Final evaluation','New fictional mechanism cases')],
  [link('Final evaluation','Development regression cases')],
  [link('Independent legal review','Items awaiting review')],
]
summary.getRange('C32:C34').setNumberFormat('#,##0')
summary.getRange('C32:C34').format.horizontalAlignment = 'right'
summary.getRange('D32:D34').format.wrapText = true
summary.getRange('D32:D34').format.rowHeight = 28

const allSources = [...benchmarks,...templates]
heading(sources,5,['Source','Status','Raw records','Usable records','License or restriction','Notes','Source URL'])
sources.getRangeByIndexes(5,1,allSources.length,7).values = allSources.map(item=>[
  names[item.id] ?? item.title,
  friendly(item.status),
  item.records,
  item.id === 'contract_nli' ? coverage.origin.real_public + coverage.real_nda_test_evidence_spans :
    (audit[item.id]?.projected_units ?? (item.status === 'downloaded' && item.data_origin === 'public_template' ? item.records : null)),
  item.license,
  item.reason ?? ({cuad:'Source units are question records. Prepared units are validated positive spans.',
    ledgar:'All provisions are cached. 15,787 map to categories in the target taxonomy.',
    unfair_tos:'All sentences are cached. 850 map to categories in the target taxonomy.',
    contract_nli:'Raw count is agreements. Usable count is train/dev and held-out evidence spans.',
    legalbench_contract_qa:'Single CC BY 4.0 evaluation task.'}[item.id] ?? ''),
  new URL(item.source_url).hostname,
])
const lastSource = allSources.length+5
sources.getRange(`D6:E${lastSource}`).setNumberFormat('#,##0')
sources.getRange(`D6:E${lastSource}`).format.horizontalAlignment = 'right'
sources.getRange(`B6:H${lastSource}`).format.wrapText = true
sources.getRange(`B6:H${lastSource}`).format.rowHeight = 36
sources.getRange(`H6:H${lastSource}`).format.font = {name:font,size:10,color:'#215E86',underline:'single'}
sources.freezePanes.freezeRows(5)
workbook.recalculate()
const actual = summary.getRange('C8').values[0][0]
if (actual !== coverage.clause_records) throw new Error(`Count mismatch: ${actual} != ${coverage.clause_records}`)
await fs.mkdir(path.dirname(output),{recursive:true})
await (await SpreadsheetFile.exportXlsx(workbook)).save(output)
if (process.env.CG_WORKBOOK_PREVIEW) {
  await fs.mkdir(process.env.CG_WORKBOOK_PREVIEW,{recursive:true})
  for (const [sheet,range] of [[summary,'A1:D35'],[distributions,'A1:D24'],[sources,`A1:H${lastSource}`]]) {
    const png = await workbook.render({sheetName:sheet.name,range,scale:1,format:'png'})
    await fs.writeFile(path.join(process.env.CG_WORKBOOK_PREVIEW,sheet.name+'.png'),new Uint8Array(await png.arrayBuffer()))
  }
}
console.log(output)

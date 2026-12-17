// Browser verification uses a disposable local application database.
import assert from 'node:assert/strict';
import {mkdir,readFile,writeFile} from 'node:fs/promises';
import {createRequire} from 'node:module';
import {resolve} from 'node:path';

const require = createRequire(import.meta.url);
const {chromium} = require(process.env.PLAYWRIGHT_MODULE || 'playwright');
const base = new URL(process.env.CG_BROWSER_URL || 'http://127.0.0.1:8001');
assert(['127.0.0.1','localhost','[::1]'].includes(base.hostname), 'Use a disposable localhost server.');
const artifacts = resolve(process.env.CG_BROWSER_ARTIFACTS || 'outputs/contractguard/browser');
const reportPath = process.env.CG_BROWSER_REPORT || 'reports/browser-verification.json';
const expectedModel = process.env.CG_BROWSER_EXPECT_MODEL;
await mkdir(artifacts,{recursive:true});
const launch = process.env.CG_CHROME_PATH ? {executablePath:process.env.CG_CHROME_PATH} : {};
const browser = await chromium.launch({headless:true,...launch});
const context = await browser.newContext({baseURL:base.href,viewport:{width:1440,height:960},acceptDownloads:true});
const page = await context.newPage();
page.setDefaultTimeout(14000);
const errors = [];
page.on('pageerror',error=>errors.push(error.message));
const checks = [];
const heading = label=>page.getByRole('heading',{name:label,exact:true});
const go = async label=>page.getByRole('navigation',{name:'Workspace',exact:true})
  .getByRole('button',{name:label,exact:true}).click();
const shot = async name=>page.screenshot({path:resolve(artifacts,name+'.png'),animations:'disabled'});
const sample = name=>resolve('sample_contracts',name);
const visible = async (target,label)=>{
  await target.waitFor({state:'visible'});
  checks.push(label);
};

try {
  let releaseConfig;
  const configGate = new Promise(resolve=>{releaseConfig=resolve});
  await page.route('**/api/config',async route=>{await configGate; await route.continue()});
  await page.goto(base.href,{waitUntil:'domcontentloaded'});
  await visible(page.getByRole('status').getByText('Connecting to the workspace…'),'initial loading');
  releaseConfig();
  await visible(page.getByRole('heading',{name:/Know what you’re.*signing/}), 'landing page');
  await shot('01-landing');

  await go('Upload contract');
  const input = page.getByLabel('Choose contract file');
  await input.setInputFiles({name:'invalid.bin',mimeType:'application/octet-stream',buffer:Buffer.from('not a contract')});
  await visible(page.getByRole('alert').getByText(/Choose a nonempty PDF/),'invalid upload error');
  await input.setInputFiles(sample('internship-risky.txt'));
  await page.getByLabel('Your role').selectOption('student');
  await page.getByLabel('Agreement type').selectOption('internship_agreement');
  await page.getByLabel('Governing jurisdiction').selectOption('India');
  let releaseAnalysis;
  const uploadGate = new Promise(resolve=>{releaseAnalysis=resolve});
  await page.route(/\/api\/contracts\/?$/,async route=>{
    if(route.request().method()==='POST') await uploadGate;
    await route.continue();
  });
  await page.getByRole('button',{name:'Analyze contract',exact:true}).click();
  await visible(page.getByRole('status').getByText(/Preparing and extracting text/),'analysis loading');
  releaseAnalysis();
  await visible(heading('Risk dashboard'),'student upload and analysis dashboard');
  await visible(page.getByText('student · India'),'student role persisted');
  if (expectedModel) await visible(page.getByText(expectedModel,{exact:true}),'active clause model');
  await shot('02-student-dashboard');

  await go('Upload contract');
  await input.setInputFiles(sample('freelance-risky.txt'));
  await page.getByLabel('Your role').selectOption('freelancer');
  await page.getByLabel('Agreement type').selectOption('freelance_service_agreement');
  await page.getByLabel('Governing jurisdiction').selectOption('India');
  await page.getByRole('button',{name:'Analyze contract',exact:true}).click();
  await visible(page.getByText('freelancer · India'),'freelancer upload and role');
  await page.getByText('Export report',{exact:true}).click();
  for(const format of ['PDF','JSON','CSV']){
    const event=page.waitForEvent('download');
    await page.getByRole('link',{name:format+' report',exact:true}).click();
    const download=await event;
    assert(download.suggestedFilename().endsWith('.'+format.toLowerCase()));
    const payload=await readFile(await download.path());
    assert(payload.length>40);
    if(format==='PDF') assert(payload.subarray(0,5).toString()==='%PDF-');
    if(format==='JSON') assert.equal(JSON.parse(payload).role,'freelancer');
    if(format==='CSV') assert(payload.toString().includes('Severity'));
    checks.push(format+' browser download');
  }

  await go('Clause analysis');
  await page.getByLabel('Severity').selectOption('Critical');
  await visible(page.getByRole('navigation',{name:'Contract clauses'}).getByText('Critical',{exact:true}).first(),'severity filter');
  await page.getByLabel('Category').selectOption('liability');
  await visible(page.locator('.contract-text mark').first(),'category filter and exact text highlight');
  assert((await page.locator('.contract-text mark').first().innerText()).trim().length>4);
  await shot('03-highlighted-evidence');

  await go('Contract assistant');
  await page.getByLabel('Ask about the contract').fill('What does section 74 of the Indian Contract Act say about an exit penalty?');
  await page.getByRole('button',{name:'Send',exact:true}).click();
  await visible(page.getByRole('status').getByText('Retrieving evidence…'),'chat loading');
  await visible(page.locator('.citation summary').filter({hasText:'IN-ICA74'}),'chat cites relevant statute');
  const mode=await page.locator('.answer-meta').first().innerText();
  assert.match(mode,/FAISS/);
  await page.locator('.citation summary').filter({hasText:'IN-ICA74'}).click();
  await shot('04-grounded-chat');

  await go('Upload contract');
  const linkedTerms = expectedModel ? await readFile(sample('final_demo/contractor-linked.txt'), 'utf8') : [
    '1. Loss Allocation',
    'The contractor must pay all third-party losses with no monetary limit, subject to Section 2.',
    '',
    '2. Maximum Exposure',
    "The contractor's liability is capped at the project fees.",
  ].join('\n');
  await input.setInputFiles({name:'linked-evidence.txt',mimeType:'text/plain',buffer:Buffer.from(linkedTerms)});
  await page.getByLabel('Your role').selectOption('freelancer');
  await page.getByRole('button',{name:'Analyze contract',exact:true}).click();
  await page.getByRole('button',{name:/linked exposure review/i}).click();
  const finding=page.locator('.finding-detail').filter({hasText:/linked exposure review/i});
  await finding.locator('.related').getByRole('button').first().click();
  await visible(page.locator('.contract-text mark').getByText(/capped at the project fees/i),'linked exception highlights its actual source');
  await shot('08-linked-cap-evidence');
  if (expectedModel) {
    await go('Contract assistant');
    await page.getByLabel('Ask about the contract').fill('Rewrite the invoice deadline as a balanced alternative clause.');
    await page.getByRole('button',{name:'Send',exact:true}).click();
    await visible(page.getByText('Proposed wording for discussion',{exact:false}),'Ollama generated negotiation wording');
    await shot('09-negotiation');
  }

  await go('Compare versions');
  const before=await readFile(sample('freelance-risky.txt'));
  const after=await readFile(sample('freelance-balanced.txt'));
  await page.getByLabel('Original agreement').setInputFiles({name:'compare-before.txt',mimeType:'text/plain',buffer:before});
  await page.getByLabel('Revised agreement').setInputFiles({name:'compare-after.txt',mimeType:'text/plain',buffer:after});
  await page.getByLabel('Your role').selectOption('freelancer');
  await page.getByRole('button',{name:'Compare contracts',exact:true}).click();
  await visible(page.getByRole('heading',{name:/[1-9]\d* changed clauses/}),'comparison');
  await shot('05-comparison');

  await go('Dataset & models');
  await visible(heading('Dataset & model insights'),'dataset dashboard');
  await visible(page.getByRole('heading',{name:'Retrieval evaluation',exact:true}),'model and retrieval dashboard');
  await go('Annotation review');
  const editor=page.locator('details.review').first();
  await editor.locator('summary').click();
  await editor.getByLabel('Plain-English explanation').fill('Browser verification annotation');
  await editor.getByRole('button',{name:'Approve',exact:true}).click();
  await visible(editor.locator('summary').getByText(/· Approved/),'annotation review save');
  const exported=page.waitForEvent('download');
  await page.getByRole('link',{name:'Export reviewed records'}).click();
  assert((await readFile(await (await exported).path(),'utf8')).includes('Browser verification annotation'));
  checks.push('annotation export');
  await shot('06-annotation-review');

  await go('Contract history');
  await visible(page.getByRole('button',{name:'internship-risky.txt',exact:true}),'history lists uploads');
  await page.getByRole('button',{name:'internship-risky.txt',exact:true}).click();
  await visible(page.getByText('student · India'),'history reopens analysis');
  await go('Contract history');
  const disposable=page.getByRole('row').filter({hasText:'compare-after.txt'});
  await disposable.getByRole('button',{name:'Delete compare-after.txt'}).click();
  await disposable.getByRole('button',{name:'Delete contract',exact:true}).click();
  await disposable.waitFor({state:'detached'});
  checks.push('delete disposable contract via confirmation');

  const mobile=await browser.newPage({viewport:{width:390,height:844},isMobile:true,deviceScaleFactor:1,hasTouch:true});
  await mobile.goto(base.href);
  await mobile.getByRole('heading',{name:/Know what you’re.*signing/}).waitFor();
  assert(await mobile.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
  await mobile.getByRole('button',{name:'Toggle navigation'}).click();
  await mobile.getByRole('navigation',{name:'Workspace',exact:true}).getByRole('button',{name:'Upload contract',exact:true}).click();
  await mobile.getByRole('heading',{name:'Upload a contract',exact:true}).waitFor();
  assert(await mobile.evaluate(()=>document.documentElement.scrollWidth<=window.innerWidth));
  await mobile.screenshot({path:resolve(artifacts,'07-mobile-upload.png'),animations:'disabled'});
  checks.push('mobile layout and navigation');
  assert.deepEqual(errors,[]);
  if (process.env.CG_BROWSER_AGREEMENT) {
    await go('Upload contract');
    await input.setInputFiles(resolve(process.env.CG_BROWSER_AGREEMENT));
    await page.getByLabel('Your role').selectOption('freelancer');
    await page.getByLabel('Governing jurisdiction').selectOption('India');
    await page.getByRole('button',{name:'Analyze contract',exact:true}).click();
    await page.getByRole('button',{name:/Ownership of unrelated projects/i}).waitFor();
    const id=await page.evaluate(()=>localStorage.getItem('contractguard-current'));
    assert(id);
    const url=`/api/contracts/${id}`;
    const fallback=await (await context.request.get(url+'/analysis')).json();
    assert.match(fallback.classifier,/LegalBERT.*legalbert-clause-v3/);
    assert.deepEqual(fallback.clauses.map(c=>c.section),Array.from({length:12},(_,i)=>String(i+1)));
    assert.equal(fallback.metadata.length,6);
    assert(fallback.clauses.every(c=>c.page===null&&c.paragraph));
    assert(fallback.findings.every(f=>f.provenance==='deterministic'));
    for (const finding of fallback.findings) {
      for (const span of [finding.evidence,...finding.supporting_evidence]) {
        assert.equal(Array.from(fallback.text).slice(span.start,span.end).join(''),span.text);
      }
    }
    await writeFile(resolve(artifacts,'analysis-deterministic.json'),JSON.stringify(fallback,null,2)+'\n');
    await shot('10-agreement-dashboard');
    await go('Clause analysis');
    const clauseNav=page.getByRole('navigation',{name:'Contract clauses'});
    await clauseNav.getByRole('button',{name:/Clause 4 · Paragraphs.*Intellectual property/}).click();
    assert.equal(await page.locator('.finding-detail').count(),6);
    const marks=await page.locator('.contract-text mark').allTextContents();
    for(const text of ['unrelated personal projects','pre-existing reusable software libraries',
                       'immediately','regardless of whether payment']) {
      assert(marks.some(mark=>mark.includes(text)),text);
    }
    await shot('11-ip-evidence-deterministic');
    const ipPayment=page.locator('.finding-detail').filter({hasText:'Ownership can transfer before full payment'});
    await ipPayment.getByText('Supporting contract evidence',{exact:true}).click();
    await ipPayment.scrollIntoViewIfNeeded();
    await shot('12-ip-payment-link');
    await ipPayment.locator('.related').getByRole('button',{name:'Clause 2',exact:true}).click();
    await visible(heading('Fees and payment'),'IP finding links to the investor-funded balance');
    await shot('13-payment-finding');
    await clauseNav.getByRole('button',{name:/Clause 6 · Paragraphs.*Limitation of liability/}).click();
    await visible(page.locator('.finding-detail').getByText(/linked reimbursement has no monetary limit/).first(),'cap exception explains uncapped reimbursement');
    await shot('14-liability-cap-exception');
    await clauseNav.getByRole('button',{name:/Clause 4 · Paragraphs.*Intellectual property/}).click();
    const generation=page.waitForResponse(response=>response.url().endsWith('/C004/explanation'),{timeout:35000});
    await page.getByRole('button',{name:'Generate with local model',exact:true}).click();
    const generatedResponse=await generation;
    assert(generatedResponse.ok());
    const generated=await generatedResponse.json();
    assert.equal(generated.length,6);
    assert(generated.every(f=>f.provenance==='ollama'),JSON.stringify(generated.map(f=>f.provenance)));
    await visible(page.getByText(/Ollama qwen2.5:1.5b/).first(),'Ollama verified explanation with provenance');
    await shot('15-ip-ollama');
    const cached=await (await context.request.get(url+'/analysis')).json();
    assert.equal(cached.clauses[3].findings[0].provenance,'ollama');
    await go('Contract assistant');
    await page.getByLabel('Ask about the contract').fill('What is the maximum liability and does the cap cover indemnification?');
    await page.getByRole('button',{name:'Send',exact:true}).click();
    await visible(page.getByText('Linked contract screening',{exact:false}),'chat explains linked cap with both supporting clauses');
    await shot('16-linked-cap-chat');
    await go('Risk dashboard');
    await page.getByText('Export report',{exact:true}).click();
    for (const format of ['PDF','JSON','CSV']) {
      const event=page.waitForEvent('download');
      await page.getByRole('link',{name:format+' report',exact:true}).click();
      const path=resolve(artifacts,'agreement-report.'+format.toLowerCase());
      await (await event).saveAs(path);
      const content=await readFile(path);
      if (format==='JSON') assert.equal(JSON.parse(content).clauses[3].findings[0].provenance,'ollama');
      if (format==='CSV') assert(content.includes('Supporting evidence')&&content.includes('INR 30,000'));
      if (format==='PDF') assert(content.subarray(0,5).toString()==='%PDF-');
      checks.push('supplied DOCX '+format+' report');
    }
  }
  assert.deepEqual(errors,[]);
  const report={status:'passed',browser:browser.version(),checks,chat_mode:mode,page_errors:errors,screenshots:artifacts};
  await writeFile(reportPath,JSON.stringify(report,null,2)+'\n');
  console.log(report);
} catch(error) {
  await shot('failure');
  console.error({checks,error:String(error).split('\n')[0]});
  throw error;
} finally {
  await browser.close();
}

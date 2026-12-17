"""Production Next.js + live queue in Chromium with synthetic fixtures only."""
import os,re,tempfile,time
from pathlib import Path
from playwright.sync_api import sync_playwright,expect
from tests.fixtures import pdf,xlsx,draw,VALUES

def main():
 with tempfile.TemporaryDirectory() as tmp, sync_playwright() as pw:
  p=Path(tmp);a=p/'walkthrough-invoice.pdf';b=p/'walkthrough-reference.xlsx'
  values={**VALUES,'invoice_number':'BROWSER-'+str(time.time_ns())[-7:]}
  pdf(a,values);xlsx(b,{**values,'total':'109.00'})
  browser=pw.chromium.launch(executable_path=os.getenv('CHROME_PATH') or None,headless=True,
               args=['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server','--disable-gpu'])
  recording=os.getenv('RECORD_DEMO')=='1'
  evidence=Path(os.getenv('ASSESSMENT_EVIDENCE_DIR','evidence'));evidence.mkdir(parents=True,exist_ok=True)
  options={'viewport':{'width':1440,'height':980},'device_scale_factor':1}
  if recording:options.update(record_video_dir=str(evidence/'recording'),record_video_size={'width':1440,'height':980})
  ctx=browser.new_context(**options)
  page=ctx.new_page()
  def chapter(text,ms=4500):
   if not recording:return
   page.evaluate("""text => { let e=document.getElementById('demo-caption'); if (!e) {e=document.createElement('aside'); e.id='demo-caption';e.style.cssText='position:fixed;bottom:20px;left:50%;transform:translateX(-50%);z-index:1000;color:white;background:#10372d;border:1px solid #85b09b;border-radius:11px;min-width:400px;max-width:90vw;padding:12px 18px;font:600 17px system-ui;text-align:center;box-shadow:0 3px 15px #0003;pointer-events:none';document.body.appendChild(e)} e.textContent=text; }""",text)
   page.wait_for_timeout(ms)
  
  failures=[]
  page.on('pageerror',lambda error:failures.append(str(error)))
  page.goto(os.getenv('ASSESSMENT_TEST_WEB','http://127.0.0.1:8782/'),wait_until='networkidle')
  expect(page.get_by_role('heading',name='Open AI-Powered Document Intelligence System')).to_be_visible()
  chapter('01 · AI-Powered Document Intelligence System')
  page.get_by_label('Workspace access key').fill('wrong-key')
  page.get_by_role('button',name='Unlock workspace').click()
  expect(page.get_by_text('Access key not accepted',exact=False)).to_be_visible()
  page.get_by_label('Workspace access key').fill(os.getenv('DOC_API_TOKEN') or Path('.run/token.secret').read_text().strip())
  page.get_by_role('button',name='Unlock workspace').click()
  expect(page.get_by_role('heading',name='Invoice workspace')).to_be_visible(timeout=12000)
  page.screenshot(path=str(evidence/'01-workspace.png'))
  chapter('02 · Upload a synthetic invoice PDF and an Excel reference')
  page.locator('input[type=file]').set_input_files([a,b])
  page.get_by_role('button',name='Process batch').click()
  expect(page.get_by_role('status')).to_have_text('2 document(s) queued')
  expect(page.get_by_text('Total: 105.00 vs 109.00',exact=True)).to_be_visible(timeout=18000)
  expect(page.get_by_text('Cross document mismatch · Invoice number')).to_be_visible()
  page.get_by_text('Total: 105.00 vs 109.00',exact=True).scroll_into_view_if_needed()
  page.screenshot(path=str(evidence/'02-cross-check.png'))
  chapter('03 · Cross-check: PDF total 105.00 and Excel total 109.00')
  page.get_by_role('button',name=b.name,exact=True).click()
  expect(page.get_by_text('Total mismatch · Total (105.00 expected, 109.00 found)')).to_be_visible(timeout=10000)
  page.get_by_role('button',name='Correct invoice').click()
  page.get_by_label('Total',exact=True).fill('105.00')
  page.get_by_label('Reason for correction').fill('Checked the synthetic PDF against the reference.')
  page.get_by_role('button',name='Save correction').click()
  expect(page.get_by_role('status')).to_have_text('Correction saved and revalidated')
  expect(page.get_by_text('Cross document mismatch · Invoice number')).to_have_count(0)
  expect(page.get_by_text('Match',exact=True)).to_be_visible()
  page.get_by_text('Match',exact=True).scroll_into_view_if_needed()
  page.screenshot(path=str(evidence/'03-correction.png'))
  chapter('04 · Save a correction with a reason, then revalidate the comparison')
  page.get_by_label('Search query').fill(values['invoice_number'])
  page.get_by_role('button',name='Search',exact=True).click()
  expect(page.get_by_text('2 result(s) · keyword',exact=True)).to_be_visible()
  page.get_by_label('Search query').fill('office stationery')
  page.get_by_label('Search mode').select_option('semantic')
  page.get_by_role('button',name='Search',exact=True).click()
  expect(page.get_by_text(re.compile(r'result\(s\) · semantic · bge-small-v1.5'))).to_be_visible(timeout=15000)
  page.get_by_role('heading',name='Find an invoice').scroll_into_view_if_needed()
  page.screenshot(path=str(evidence/'04-semantic-search.png'))
  chapter('05 · Find “Paper” using the semantic query “office stationery”')
  jpg=p/'walkthrough-ocr.jpg'
  draw({**VALUES,'invoice_number':'REVIEW-J347'}).save(jpg,quality=95)
  page.locator('input[type=file]').set_input_files(jpg)
  page.get_by_role('button',name='Process batch').click()
  expect(page.get_by_text('Check OCR against the source · Invoice number')).to_be_visible(timeout=30000)
  chapter('06 · An OCR invoice number or supplier must be confirmed from the original')
  page.get_by_role('button',name='Correct invoice').click()
  page.get_by_label('I checked the invoice number and supplier against the original.').check()
  page.get_by_label('Reason for correction').fill('Confirmed both identity fields against the synthetic image.')
  page.get_by_role('button',name='Save correction').click()
  expect(page.get_by_text('Check OCR against the source · Invoice number')).to_have_count(0,timeout=15000)
  expect(page.get_by_text('Clear',exact=True)).to_be_visible(timeout=15000)
  chapter('07 · Confirmation clears the OCR identity review with an audit reason',2800)
  page.set_viewport_size({'width':390,'height':844})
  expect(page.get_by_role('heading',name='Invoice workspace')).to_be_visible()
  assert page.evaluate("document.documentElement.scrollWidth <= window.innerWidth"),'mobile layout overflows'
  page.screenshot(path=str(evidence/'05-mobile.png'))
  page.get_by_role('button',name='Lock',exact=True).click()
  expect(page.get_by_role('heading',name='Open AI-Powered Document Intelligence System')).to_be_visible()
  assert not failures,failures
  print('Chromium desktop + 390px mobile. Expected: wrong key denied; live upload and cross-check; correction clears mismatch; keyword results 2; semantic BGE results; OCR confirmation; lock. Actual: all checks passed.')
  video=page.video
  ctx.close()
  if video:
   import subprocess
   subprocess.run(['ffmpeg','-hide_banner','-loglevel','error','-y','-i',video.path(),'-c:v','libx264','-preset','fast','-crf','24','-pix_fmt','yuv420p','-movflags','+faststart',str(evidence/'Document-Intelligence-Walkthrough.mp4')],check=True)
  browser.close()
if __name__=='__main__':main()

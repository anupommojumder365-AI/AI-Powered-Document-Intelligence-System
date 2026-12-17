"""Browser regression for protected workspace error messages and polling; API deliberately mocked."""
import os
from playwright.sync_api import expect,sync_playwright


def main():
 key='a-local-synthetic-test-workspace-key'
 calls={'lists':0,'uploads':0}
 with sync_playwright() as p:
  browser=p.chromium.launch(headless=True,executable_path=os.getenv('CHROME_PATH','/usr/bin/chromium'),
      args=['--no-sandbox','--disable-dev-shm-usage','--no-proxy-server','--disable-gpu'])
  page=browser.new_page()
  errors=[]
  page.on('pageerror',lambda e:errors.append(str(e)))
  def route(r):
   request=r.request
   if request.method=='POST':
    calls['uploads']+=1
    r.fulfill(status=413,content_type='text/html',body='Payload too large')
   elif request.headers.get('authorization')!='Bearer '+key:
    r.fulfill(status=401,json={'detail':'Access key required'})
   elif 'limit=1&' in request.url or request.url.endswith('?limit=1'):
    r.fulfill(status=200,json={'documents':[]})
   else:
    calls['lists']+=1
    if calls['lists']==1:
     r.fulfill(status=503,content_type='text/html',body='temporarily unavailable')
    else:r.fulfill(status=200,json={'documents':[]})
  page.route('**/api/documents**',route)
  page.goto(os.environ['ASSESSMENT_TEST_WEB'])
  page.get_by_label('Workspace access key').fill('wrong-key')
  page.get_by_role('button',name='Unlock workspace').click()
  expect(page.locator('main [role=alert]')).to_contain_text('Access key not accepted')
  page.get_by_label('Workspace access key').fill(key)
  page.get_by_role('button',name='Unlock workspace').click()
  expect(page.locator('main [role=alert]')).to_contain_text('temporarily unavailable')
  page.get_by_role('button',name='Refresh',exact=True).click()
  expect(page.locator('main [role=alert]')).to_have_count(0)
  uploads=page.locator('input[type=file]')
  uploads.set_input_files({'name':'large.pdf','mimeType':'application/pdf','buffer':b'x'*(3*1024*1024+1)})
  expect(page.locator('main [role=alert]')).to_contain_text('3 MiB file limit')
  expect(page.get_by_role('button',name='Process batch')).to_be_disabled()
  assert calls['uploads']==0
  uploads.set_input_files({'name':'sample.pdf','mimeType':'application/pdf','buffer':b'%PDF synthetic'})
  page.get_by_role('button',name='Process batch').click()
  expect(page.locator('main [role=alert]')).to_contain_text('upload exceeds the size limit')
  assert calls['uploads']==1
  count=calls['lists']
  page.wait_for_timeout(4200)
  assert calls['lists']==count,'idle queue repeatedly refreshed'
  assert not errors,errors
  browser.close()
 print('Browser: wrong key, refresh recovery, oversize blocked before upload, Vercel-style HTML 413, idle polling. PASS.')

if __name__=='__main__':
 main()

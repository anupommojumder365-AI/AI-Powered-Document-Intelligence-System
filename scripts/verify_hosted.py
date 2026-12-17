"""Five separate uploads. Run only against the approved synthetic staging app."""
import csv,json,os,secrets,time,tempfile
from pathlib import Path
import httpx
from engine.extract import FIELDS,LINE_FIELDS
from tests.fixtures import VALUES,pdf,xlsx,draw

def main():
 base=os.environ['ASSESSMENT_API_URL'].rstrip('/')
 route=os.environ.get('ASSESSMENT_WEB_URL','')
 headers={'Authorization':'Bearer '+os.environ['DOC_API_TOKEN']}
 if os.getenv('VERCEL_AUTOMATION_BYPASS_SECRET'):
  headers['x-vercel-protection-bypass']=os.environ['VERCEL_AUTOMATION_BYPASS_SECRET']
 start=time.monotonic()
 with tempfile.TemporaryDirectory() as tmp, httpx.Client(base_url=base,timeout=25,trust_env=base.startswith("https://")) as api:
  blocked=api.get('/documents',headers={k:v for k,v in headers.items() if k!='Authorization'})
  assert blocked.status_code==401,blocked.status_code
  wrong=api.get('/documents',headers={**headers,'Authorization':'Bearer intentionally-wrong-token'})
  assert wrong.status_code==401,wrong.status_code
  if route:
   page=api.get(route,headers={k:v for k,v in headers.items() if k!='Authorization'})
   assert page.status_code==200 and 'AI-Powered Document Intelligence System' in page.text,page.status_code
  report=[]
  for ext in ('pdf','jpg','png','xlsx','csv'):
   t=time.monotonic()
   # Keep the routine plumbing check independent of visually ambiguous OCR glyphs (O/0, I/1).
   suffix=''.join(secrets.choice('ACDEFGHJKMNPQRTUVWXY34679') for _ in range(8))
   fields={**VALUES,'invoice_number':f'QA-{ext.upper()}-{suffix}'}
   f=Path(tmp)/f'synthetic-hosted-{ext}.{ext}'
   if ext=='pdf':pdf(f,fields)
   elif ext in ('jpg','png'):draw(fields).save(f)
   elif ext=='xlsx':xlsx(f,fields)
   else:
    with f.open('w',newline='') as stream:
     c=csv.writer(stream);c.writerow([*FIELDS,*LINE_FIELDS]);c.writerow([*[fields[k] for k in FIELDS],'Paper','2','50.00','100.00'])
   with f.open('rb') as data:
    r=api.post('/documents',headers=headers,files={'files':(f.name,data)})
   assert r.status_code==202,(ext,r.status_code)
   id=r.json()['documents'][0]['id']; status=None
   while time.monotonic()-t<90:
    d=api.get('/documents/'+id,headers=headers);d.raise_for_status();status=d.json()['state']
    if status in ('completed','failed'):break
    time.sleep(.55)
   assert status=='completed',(ext,status)
   z=api.get('/documents/'+id+'/invoices',headers=headers);z.raise_for_status()
   [invoice]=z.json()['invoices']
   assert invoice['result']['fields']==fields,(ext,invoice['result']['fields'],fields)
   assert len(invoice['result']['lines'])==1,(ext,invoice['issues'])
   if ext in ('jpg','png'):
    assert 'OCR' in invoice['result']['locations'][0]
    assert {(e['code'],e['field']) for e in invoice['issues']}=={('ocr_identity_review','invoice_number'),('ocr_identity_review','supplier')},invoice['issues']
    assert invoice['review_required']
   else:
    assert not invoice['issues'],(ext,invoice['issues'])
   report.append({'type':ext,'upload_status':202,'job':status,'job_id':id,'expected_invoice':fields['invoice_number'],'observed_invoice':invoice['result']['fields']['invoice_number'],'expected_total':fields['total'],'observed_total':invoice['result']['fields']['total'],'matched_fields':len(fields),'validation_issues':sum(e['code']!='ocr_identity_review' for e in invoice['issues']),'review_flags':len(invoice['issues']),'seconds':round(time.monotonic()-t,3)})
  print(json.dumps({'expected_denied':401,'anonymous':blocked.status_code,'wrong_key':wrong.status_code,'results':report,'total_seconds':round(time.monotonic()-start,3)},indent=2))
if __name__=='__main__':main()

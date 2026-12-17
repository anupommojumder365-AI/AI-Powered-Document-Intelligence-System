"""Synthetic-only audit regression via HTTP. May write only its own generated demo records."""
import io,json,os,secrets,tempfile,time
from pathlib import Path
import fitz,httpx
from openpyxl import Workbook
from tests.fixtures import VALUES,pdf,draw
from engine.extract import FIELDS,LINE_FIELDS

def main():
 base=os.environ['ASSESSMENT_API_URL'].rstrip('/')
 allowed=('http://127.0.0.1:', 'https://ai-powered-document-intelligence-sy-rust.vercel.app/api')
 assert base.startswith(allowed),'This regression is limited to loopback and the designated assessment'
 prefix='REG-'+''.join(secrets.choice('ACDEFGHJKMNPQRTUVWXY34679') for _ in range(8))
 headers={'Authorization':'Bearer '+os.environ['DOC_API_TOKEN']}
 if os.environ.get('VERCEL_AUTOMATION_BYPASS_SECRET'):
  headers['x-vercel-protection-bypass']=os.environ['VERCEL_AUTOMATION_BYPASS_SECRET']
 start=time.monotonic()
 with tempfile.TemporaryDirectory() as folder,httpx.Client(base_url=base,headers=headers,timeout=35,trust_env=base.startswith('https://')) as client:
  p=Path(folder)
  anonymous=dict(headers);anonymous['Authorization']='Bearer deliberately-wrong'
  assert client.get('/ops/health',headers=anonymous).status_code==401
  ok=client.get('/ops/health');ok.raise_for_status()
  assert {'queued','processing','warnings','source_bytes'} <= set(ok.json())
  def upload(*paths):
   r=client.post('/documents',files=[('files',(f.name,f.read_bytes())) for f in paths]);assert r.status_code==202,r.text
   return {x['name']:x['id'] for x in r.json()['documents']}
  def results(id):
   for _ in range(145):
    r=client.get('/documents/'+id);r.raise_for_status();d=r.json()
    if d['state'] in ('completed','failed'):break
    time.sleep(.45)
   assert d['state']=='completed',(d['state'],d.get('error'))
   r=client.get('/documents/'+id+'/invoices');r.raise_for_status()
   return d,r.json()['invoices']
  mixed=p/f'{prefix}-mixed.pdf'; f={**VALUES,'invoice_number':prefix+'-MIX'}
  with fitz.open() as doc:
   page=doc.new_page()
   page.insert_text((25,22),'Synthetic letterhead and registration information',fontsize=9)
   page.insert_text((25,37),'Invoice Number: '+f['invoice_number'],fontsize=9)
   buf=io.BytesIO();draw(f).save(buf,'PNG')
   page.insert_image(fitz.Rect(20,59,570,530),stream=buf.getvalue())
   doc.save(mixed,deflate=True)
  workbook=p/f'{prefix}-banner.xlsx';w=Workbook();s=w.active
  s.append(['Synthetic export title']);s.append((*FIELDS,*LINE_FIELDS))
  for suffix,total in [('/347','105.00'),('-347','109.00')]:
   v={**VALUES,'invoice_number':prefix+suffix,'total':total}
   s.append([*[v[k] for k in FIELDS],'Paper',2,50,100])
  w.save(workbook)
  slash=p/f'{prefix}-slash.pdf';pdf(slash,{**VALUES,'invoice_number':prefix+'/347'})
  jpg=p/f'{prefix}-ocr.jpg';printed=prefix+'-0EAA7B4A'
  draw({**VALUES,'invoice_number':printed}).save(jpg,quality=95)
  ids=upload(mixed,workbook,slash,jpg)
  _,[m]=results(ids[mixed.name])
  assert m['result']['fields']==f,m['result']['fields']
  assert m['result']['evidence']['invoice_number']['source']=='page 1 · text'
  assert m['result']['evidence']['supplier']['source']=='page 1 · OCR'
  x,rows=results(ids[workbook.name])
  assert x['pages_processed']==2,x
  assert [r['result']['fields']['invoice_number'] for r in rows]==[prefix+'/347',prefix+'-347']
  _,[left]=results(ids[slash.name])
  assert len(left['comparisons'])==1 and left['comparisons'][0]['status']=='match',left['comparisons']
  assert rows[1]['comparisons']==[],rows[1]['comparisons']
  _,[ocr]=results(ids[jpg.name])
  flags={(i['code'],i['field']) for i in ocr['issues']}
  assert ocr['review_required'] and {('ocr_identity_review','invoice_number'),('ocr_identity_review','supplier')}<=flags
  assert not ocr['comparisons']
  reference=p/f'{prefix}-ocr-reference.pdf';pdf(reference,{**VALUES,'invoice_number':printed})
  peer=upload(reference)[reference.name]
  _,[peer_before]=results(peer)
  assert not peer_before['comparisons'],peer_before['comparisons']
  rr=client.patch('/invoices/'+str(ocr['id']),json={'revision':ocr['revision'],
    'reason':'Checked the invoice number and supplier against this synthetic original.',
    'fields':{'invoice_number':printed,'supplier':VALUES['supplier']}})
  rr.raise_for_status(); correct=rr.json()
  assert correct['comparisons'][0]['status']=='match' and {i['code'] for i in correct['issues']}=={'possible_duplicate'},correct
  d,_=results(ids[jpg.name]);assert d['history'][0]['kind']=='corrected'
  large=None
  if os.getenv('ASSESSMENT_LOCAL_LOAD')=='1':
   assert base.startswith('http://127.0.0.1:')
   a=p/'audit-digital-1000.pdf';pdf(a,count=1000)
   uid=upload(a)[a.name];d,_=results(uid)
   r=client.get('/documents/'+uid+'/invoices?limit=1');r.raise_for_status()
   assert d['pages_processed']==r.json()['total']==1000
   large={'pages':d['pages_processed'],'invoices':r.json()['total'],'bytes':a.stat().st_size}
  print(json.dumps({'mixed_pdf':'8/8 fields; digital and OCR evidence retained','banner_xlsx':'2 rows, 2 distinct IDs',
   'reconciliation':'literal slash ID matches; dash ID remains separate','ocr_observed':ocr['result']['fields']['invoice_number'],
   'ocr_printed':printed,'ocr_review_then_correction':'flagged, held from comparison, confirmed, match and audited',
   'ops_probe':'authorized 200, wrong key 401', 'large_local_only':large,'elapsed_seconds':round(time.monotonic()-start,2)},indent=2))
if __name__=='__main__':main()

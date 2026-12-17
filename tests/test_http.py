import os,time,tempfile,unittest
from pathlib import Path
import httpx
from tests.fixtures import pdf,xlsx,VALUES
BASE=os.environ.get('TEST_API','http://127.0.0.1:8783')
TOKEN=os.environ.get('DOC_API_TOKEN') or Path('.run/token.secret').read_text().strip()
class API(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory();self.addCleanup(self.tmp.cleanup)
  self.p=Path(self.tmp.name);self.c=httpx.Client(base_url=BASE,headers={'Authorization':'Bearer '+TOKEN},timeout=12,trust_env=False)
  self.addCleanup(self.c.close)
 def upload(self,*files):
  kwargs=[('files',(x.name,x.read_bytes(),'application/octet-stream')) for x in files]
  res=self.c.post('/documents',files=kwargs)
  self.assertEqual(res.status_code,202,res.text)
  return [x['id'] for x in res.json()['documents']]
 def poll(self,id,state):
  for _ in range(135):
   res=self.c.get('/documents/'+id);self.assertEqual(res.status_code,200,res.text); data=res.json()
   if data['state']==state:return data
   if data['state']=='failed' and state!='failed':self.fail(str(data))
   time.sleep(.2)
  self.fail(f'Expected {state}; actual {data}')
 def rows(self,id):
  res=self.c.get(f'/documents/{id}/invoices')
  self.assertEqual(res.status_code,200,res.text)
  return res.json()['invoices']
 def test_a_auth_and_upload_validation(self):
  anon=httpx.get(BASE+'/documents',trust_env=False)
  self.assertEqual(anon.status_code,401)
  self.assertEqual(self.c.get('/documents',headers={'Authorization':'Bearer not-the-key'}).status_code,401)
  self.assertEqual(self.c.post('/documents',files={'files':('a.exe',b'a')}).status_code,415)
  self.assertEqual(self.c.post('/documents',files={'files':('a.pdf',b'')}).status_code,422)
  print('Expected unauthenticated 401 / wrong token 401 / unsupported 415 / empty 422; matched')
 def test_b_full_http(self):
  l,r,d,b=[self.p/f for f in ['invoice.pdf','reference.xlsx','duplicate.pdf','unreadable.pdf']]
  fields={**VALUES,'invoice_number':'CGQA-'+str(time.time_ns())[-10:]}
  pdf(l,fields);xlsx(r,{**fields,'total':'109.00'});d.write_bytes(l.read_bytes());b.write_bytes(b'not a PDF')
  il,ir,idu,ib=self.upload(l,r,d,b)
  for id in (il,ir,idu):self.poll(id,'completed')
  bad=self.poll(ib,'failed')
  self.assertTrue(bad['error'])
  out,=self.rows(il)
  self.assertEqual(out['result']['fields'],fields)
  self.assertTrue(any(x['code']=='possible_duplicate' and x['same_file_hash'] for x in out['issues']))
  diff=next(x for x in out['comparisons'] if x['document_id']==ir)
  self.assertEqual(diff['differences']['total'],{'left':'105.00','right':'109.00'})
  self.assertTrue(any(x['format']=='pdf' and x['status']=='match' for x in out['comparisons']))
  old,=self.rows(ir);url='/invoices/'+str(old['id'])
  patch={'revision':old['revision'],'reason':'Verified synthetic total','fields':{'total':'105.00'}}
  correction=self.c.patch(url,json=patch);self.assertEqual(correction.status_code,200,correction.text)
  self.assertFalse(correction.json()['issues'])
  self.assertEqual(self.c.patch(url,json=patch).status_code,409)
  self.assertTrue(all(x['status']=='match' for x in self.rows(ir)[0]['comparisons']))
  history=self.c.get('/documents/'+ir).json()['history']
  self.assertEqual(history[0]['kind'],'corrected')
  self.assertEqual(history[0]['detail']['before']['total']['value'],'109.00')
  text=self.c.get(f'/documents/{il}/text').json()['text'];self.assertIn(fields['invoice_number'],text)
  match=self.c.get('/search',params={'q':fields['invoice_number'],'currency':'USD'})
  self.assertEqual(match.status_code,200,match.text)
  self.assertEqual(len(match.json()['results']),3)
  no=self.c.get('/search',params={'q':fields['invoice_number'],'currency':'GBP'}).json()['results']
  self.assertEqual(no,[])
  sem=self.c.get('/search',params={'q':'office stationery','mode':'semantic'})
  self.assertEqual(sem.status_code,200,sem.text)
  self.assertTrue(sem.json()['results']);self.assertGreater(sem.json()['results'][0]['similarity'],.30)
  self.assertEqual(self.c.post('/documents/'+il+'/reprocess').status_code,409)
  self.assertEqual(self.c.post('/documents/'+ib+'/reprocess').status_code,202)
  again=self.poll(ib,'failed')
  self.assertEqual([x['kind'] for x in again['history']][:5],['failed','processing','requeued','failed','processing'])
  print('Expected worker 3 completed and 1 failed, 105.00 vs 109.00 mismatch, duplicate and PDF match; actual matched')
  print('Expected correction clears cross-check, stale edit 409, failure requeue 202 then fails again; actual matched')
  print('Expected exact keyword/currency 3 results and distinct-word semantic match; actual',sem.json()['embedding'],round(sem.json()['results'][0]['similarity'],3))

"""Time live HTTP -> DB-backed worker -> results. Synthetic labels are defined before upload."""
from pathlib import Path
from decimal import Decimal
from tempfile import TemporaryDirectory
import csv,json,os,statistics,time,uuid
import httpx,xlwt
from tests.fixtures import pdf,xlsx,draw,VALUES
from engine.extract import FIELDS,LINE_FIELDS,normalize
from concurrent.futures import ThreadPoolExecutor

def agrees(k, actual, expected):
 a,b=normalize(k,actual),normalize(k,expected)
 if a is None or b is None:return a is b
 if k in {'subtotal','tax','total','quantity','unit_price','line_total'}:
  return Decimal(a)==Decimal(b)
 return a==b

def main():
 token=os.environ.get('DOC_API_TOKEN') or Path('.run/token.secret').read_text().strip()
 headers={'Authorization':'Bearer '+token}
 url=os.getenv('TEST_API','http://127.0.0.1:8783')
 with TemporaryDirectory() as temp, httpx.Client(base_url=url,headers=headers,timeout=30,trust_env=False) as client:
  p=Path(temp); ids=[f'EVAL-{i:03}' for i in range(1,10)]
  digits=['125.00','100.00','105.00','105.00','105.00','105.00','105.00','105.00','105.00']
  base=[{**VALUES,'invoice_number':x,'total':val} for x,val in zip(ids,digits)]
  base[2]['customer']=None
  files={p/'digital.pdf':[base[0]],p/'scan.pdf':[base[1]],p/'scan-dark.jpg':[base[2]],p/'image.png':[base[3]],p/'multipage.tiff':[base[4],base[5]],
         p/'report.xlsx':[base[6]],p/'old.xls':[base[7]],p/'export.csv':[base[8]],p/'damaged.pdf':[]}
  line=['Paper',2,50,100]
  for f,recs in files.items():
   if not recs:f.write_bytes(b'malformed PDF');continue
   v=recs[0];ext=f.suffix
   if ext=='.pdf':pdf(f,v,scan=f.stem=='scan')
   elif ext=='.jpg':
    from PIL import ImageEnhance
    ImageEnhance.Contrast(draw(v)).enhance(.49).save(f,quality=42)
   elif ext=='.png':draw(v).save(f)
   elif ext=='.tiff':draw(v).save(f,save_all=True,append_images=[draw(recs[1])])
   elif ext=='.xlsx':xlsx(f,v)
   else:
    rows=[[*FIELDS,*LINE_FIELDS],[*(v[k] for k in FIELDS),*line]]
    if ext=='.csv':
     with f.open('w',newline='') as h:csv.writer(h).writerows(rows)
    else:
     w=xlwt.Workbook();s=w.add_sheet('Evaluation')
     for i,row in enumerate(rows):
      for j,value in enumerate(row):s.write(i,j,value)
     w.save(str(f))
  def upload(paths):
   start=time.monotonic()
   res=client.post('/documents',files=[('files',(f.name,f.read_bytes())) for f in paths]);res.raise_for_status()
   return start,res.json()['documents']
  start,docs=upload(files)
  complete={}
  while len(complete)<len(docs) and time.monotonic()-start<100:
   for d in docs:
    if d['id'] in complete:continue
    job=client.get('/documents/'+d['id']);job.raise_for_status();j=job.json()
    if j['state'] in ('completed','failed'):complete[d['id']]=(j,round(time.monotonic()-start,3))
   time.sleep(.10)
  assert len(complete)==len(docs),complete
  correct=total=line_correct=line_total=0; failures=0; rows=[]
  for f,d in zip(files,docs):
   job,duration=complete[d['id']]
   r=client.get('/documents/'+d['id']+'/invoices');r.raise_for_status()
   found=r.json()['invoices']; expected=files[f]
   if job['state']=='failed':failures+=1
   stage=next((h['detail']['processing_ms'] for h in job['history'] if h['kind']=='completed'),None)
   rows.append({'file':f.name,'expected_state':'completed' if expected else 'failed','actual_state':job['state'],
                'expected_invoices':len(expected),'actual_invoices':len(found),'worker_ms':stage,'wall_s':duration})
   for i,fields in enumerate(expected):
    got=found[i]['result'] if i<len(found) else {'fields':{},'lines':[]}
    for k,v in fields.items():
     total+=1; correct+=agrees(k,got['fields'].get(k),v)
    vals=got['lines'][0] if got['lines'] else {}
    for k,v in zip(LINE_FIELDS,line):
     line_total+=1;line_correct+=agrees(k,vals.get(k),v)
  large=p/'benchmark-1000-pages.pdf';pdf(large,count=1000)
  begin,batch=upload([large]);handle=batch[0]['id']
  while time.monotonic()-begin<200:
   res=client.get('/documents/'+handle);res.raise_for_status();job=res.json()
   if job['state'] in ('completed','failed'):break
   time.sleep(.45)
  result=client.get('/documents/'+handle+'/invoices?limit=1');result.raise_for_status()
  big={'expected_pages':1000,'actual_pages':job['pages_processed'],'expected_records':1000,'actual_records':result.json()['total'],
       'state':job['state'],'bytes':large.stat().st_size,'wall_s':round(time.monotonic()-begin,3),
       'worker_ms':next((h['detail']['processing_ms'] for h in job['history'] if h['kind']=='completed'),None)}
  report={'dataset':'synthetic, labels fixed before upload; exact normalized value match; numerics compared as Decimal values; no real invoices',
   'invoice_fields':{'correct':correct,'eligible':total,'percent':round(100*correct/total,2)},
   'line_fields':{'correct':line_correct,'eligible':line_total,'percent':round(100*line_correct/line_total,2)},
   'documents':{'total':len(docs),'completed':len(docs)-failures,'failed':failures,
                'success_percent':round(100*(len(docs)-failures)/len(docs),2),'failure_percent':round(100*failures/len(docs),2),
                'expected_outcome_matches':sum(x['expected_state']==x['actual_state'] for x in rows),
                'median_worker_ms_completed':statistics.median(x['worker_ms'] for x in rows if x['worker_ms'] is not None)},
   'cases':rows,'large_digital_pdf':big}
  print(json.dumps(report,indent=2))
  Path('evidence/evaluation.json').write_text(json.dumps(report,indent=2)+'\n')
  assert report['documents']['expected_outcome_matches']==len(docs),report
  assert correct/total>=.95 and line_correct/line_total>=.85,report
  assert (big['actual_pages'],big['actual_records'],big['state'])==(1000,1000,'completed'),big
if __name__=='__main__':main()

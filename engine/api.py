from contextlib import asynccontextmanager
from pathlib import Path
import hashlib, hmac, os, re, uuid
from typing import Literal
from fastapi import Depends, FastAPI, File, Header, HTTPException, Query, Request, UploadFile
from pydantic import BaseModel, ConfigDict, Field
from psycopg.types.json import Jsonb
from starlette.responses import JSONResponse
from .db import PUBLIC,connect,event,identity,init,invoice_text,record,root
from .extract import FIELDS,LINE_FIELDS,compare,identity_review,normalize,validate
from .storage import database_sources,source_exists
from .semantic import vectors,literal,mode as embedding_mode

MAX_FILE=(3 if database_sources() else 64)*1024*1024
MAX_BATCH=(3 if database_sources() else 160)*1024*1024
EXT={'pdf','jpg','jpeg','png','tif','tiff','xls','xlsx','csv'}

@asynccontextmanager
async def lifespan(app):
 if len(os.getenv('DOC_API_TOKEN',''))<24:raise RuntimeError('DOC_API_TOKEN must have at least 24 characters')
 init()
 yield
app=FastAPI(title='Care Guide · Document Intelligence',version='1.0',lifespan=lifespan,docs_url=None,redoc_url=None,openapi_url=None)
def authenticate(authorization:str=Header(default='')):
 key=os.environ['DOC_API_TOKEN']
 if not hmac.compare_digest(authorization.encode(),('Bearer '+key).encode()):
  raise HTTPException(401,'Access key required',headers={'WWW-Authenticate':'Bearer'})
secured=[Depends(authenticate)]

class UploadLimit:
 def __init__(self,app):self.app=app
 async def __call__(self,scope,receive,send):
  if scope['type']!='http' or scope['method']!='POST':
   return await self.app(scope,receive,send)
  path,root_path=scope['path'],scope.get('root_path','')
  if root_path and path.startswith(root_path+'/'):
   path=path[len(root_path):]
  if path!='/documents':
   return await self.app(scope,receive,send)
  hdr=dict(scope['headers'])
  expected=('Bearer '+os.environ['DOC_API_TOKEN']).encode()
  if not hmac.compare_digest(hdr.get(b'authorization',b''),expected):
   return await JSONResponse({'detail':'Access key required'},status_code=401,
                             headers={'WWW-Authenticate':'Bearer','Cache-Control':'no-store'})(scope,receive,send)
  header=hdr.get(b'content-length',b'')
  if header.isdigit() and int(header)>MAX_BATCH+1024*1024:
   return await JSONResponse({'detail':'Batch exceeds upload limits'},status_code=413)(scope,receive,send)
  total=0
  async def limited():
   nonlocal total
   m=await receive();total+=len(m.get('body',b''))
   if total>MAX_BATCH+1024*1024:
    raise HTTPException(413,'Batch exceeds upload limits')
   return m
  return await self.app(scope,limited,send)
app.add_middleware(UploadLimit)

@app.middleware('http')
async def headers(request:Request,call_next):
 r=await call_next(request)
 r.headers['Cache-Control']='no-store'
 r.headers['X-Content-Type-Options']='nosniff'
 return r

@app.get('/health')
def health():
 with connect() as db:db.execute('SELECT 1').fetchone()
 return {'status':'ok','embedding':embedding_mode()}

@app.get('/ops/health',dependencies=secured)
def queue_health():
 # Read-only, authenticated counters. This route never returns filenames or document content.
 with connect() as db:
  q=db.execute("""SELECT count(*) FILTER(WHERE state='queued') AS queued,
   count(*) FILTER(WHERE state='processing') AS processing,
   count(*) FILTER(WHERE state='processing' AND lease_until<now()) AS expired_leases,
   count(*) FILTER(WHERE state='failed' AND updated_at>now()-interval '24 hours') AS failed_last_day,
   coalesce(extract(epoch FROM now()-min(updated_at) FILTER(WHERE state='queued'))::bigint,0) AS oldest_queued_seconds
   FROM documents""").fetchone()
  if database_sources():
   used=db.execute("SELECT coalesce(sum(octet_length(payload)),0) AS bytes FROM document_sources").fetchone()['bytes']
  else:used=None
 limit=96*1024*1024 if used is not None else None
 flags=[]
 if q['expired_leases']:flags.append('expired_leases')
 if q['oldest_queued_seconds']>120:flags.append('queue_wait_over_two_minutes')
 if used is not None and used>=limit*.8:flags.append('source_capacity_over_80_percent')
 return {**q,'source_bytes':used,'source_limit_bytes':limit,'warnings':flags}

@app.post('/documents',status_code=202,dependencies=secured)
def upload(files:list[UploadFile]=File(...)):
 if not 1<=len(files)<=16:raise HTTPException(422,'Upload between 1 and 16 files')
 batch=uuid.uuid4();staged=[];chunks=0
 try:
  infos=[]; files_db=[]
  for uf in files:
   name=(uf.filename or '').replace('\\','/').rsplit('/',1)[-1][:240]
   name=''.join(c for c in name if c.isprintable())
   ext=Path(name).suffix.lower().lstrip('.')
   if ext not in EXT:raise HTTPException(415,'Unsupported upload extension')
   id=uuid.uuid4();p=root()/str(id);s=0;digest=hashlib.sha256()
   with p.open('xb') as dest:
    staged.append(p);os.chmod(p,0o600)
    while (chunk:=uf.file.read(1<<20)):
     s+=len(chunk);chunks+=len(chunk)
     if s>MAX_FILE or chunks>MAX_BATCH:raise HTTPException(413,'Document or batch exceeds upload limits')
     digest.update(chunk);dest.write(chunk)
    if s==0:raise HTTPException(422,'Empty document')
   infos.append((id,batch,name,ext,digest.hexdigest(),s))
   if database_sources():files_db.append((id,p.read_bytes()))
  with connect() as db:
   for row in infos:
    db.execute('INSERT INTO documents(id,batch_id,name,ext,digest,size_bytes) VALUES(%s,%s,%s,%s,%s,%s)',row)
    event(db,row[0],'queued')
   if database_sources():
    db.execute('SELECT pg_advisory_xact_lock(87836028)')
    count=db.execute('SELECT coalesce(sum(octet_length(payload)),0) AS total FROM document_sources').fetchone()['total']
    if count+chunks>96*1024*1024:raise HTTPException(507,'Assessment file storage is full')
    with db.cursor() as c:c.executemany('INSERT INTO document_sources(document_id,payload) VALUES(%s,%s)',files_db)
  if database_sources():
   for p in staged:p.unlink(missing_ok=True)
  return {'batch_id':batch,'documents':[{'id':r[0],'name':r[2],'state':'queued'} for r in infos]}
 except Exception:
  for p in staged:p.unlink(missing_ok=True)
  raise

@app.get('/documents',dependencies=secured)
def list_docs(limit:int=Query(30,ge=1,le=100),batch:uuid.UUID|None=None,offset:int=Query(0,ge=0,le=100000)):
 with connect() as db:
  return {'documents':db.execute(f"""SELECT {PUBLIC},(SELECT count(*) FROM invoices i WHERE i.document_id=documents.id) AS invoice_count
       FROM documents WHERE (%s::uuid IS NULL OR batch_id=%s) ORDER BY created_at DESC,id DESC LIMIT %s OFFSET %s""",
       (batch,batch,limit,offset)).fetchall()}

@app.get('/documents/{id}',dependencies=secured)
def details(id:uuid.UUID):
 with connect() as db:
  r=record(db,id)
  if not r:raise HTTPException(404,'Document not found')
  r['history']=db.execute('SELECT kind,detail,happened_at FROM events WHERE document_id=%s ORDER BY id DESC LIMIT 30',(id,)).fetchall()
 return r

@app.get('/documents/{id}/text',dependencies=secured)
def source_text(id:uuid.UUID,offset:int=Query(0,ge=0,le=12_000_000),limit:int=Query(4000,ge=1,le=20000)):
 with connect() as db:
  x=db.execute('SELECT substring(extracted_text FROM %s FOR %s) AS text FROM documents WHERE id=%s',(offset+1,limit,id)).fetchone()
  if x is None:raise HTTPException(404,'Document not found')
 return x

def comparisons(db,row,cur_doc):
 if row['identity'] is None or identity_review(row['result']):
  dupe=db.execute("SELECT id FROM documents WHERE digest=%s AND id<>%s AND state='completed' LIMIT 1",
                   (cur_doc['digest'],cur_doc['id'])).fetchone()
  return [],([{'code':'possible_duplicate','field':'source','same_file_hash':True}] if dupe else [])
 peers=db.execute("""SELECT i.id,i.document_id,i.result,d.ext,d.name,d.digest
     FROM invoices i JOIN documents d ON d.id=i.document_id
     WHERE i.identity=%s AND i.id<>%s AND d.state='completed'
     ORDER BY (d.id=%s),d.created_at DESC,i.id LIMIT 26""",(row['identity'],row['id'],cur_doc['id'])).fetchall()
 issue=[]; links=[]
 if len(peers)>25:issue.append({'code':'comparison_limit','field':'invoice_number'})
 for peer in peers[:25]:
  compared=compare(row['result'],peer['result'])
  if not compared:continue
  a,b=cur_doc['ext'],peer['ext']
  same_binary=cur_doc['digest']==peer['digest'] and cur_doc['id']!=peer['document_id']
  cross_sheet=(a in {'xls','xlsx','csv'})!=(b in {'xls','xlsx','csv'})
  if same_binary or (not cross_sheet and compared['status']=='match'):
   issue.append({'code':'possible_duplicate','field':'invoice_number','peer_invoice_id':peer['id'],'same_file_hash':same_binary})
  if compared['status']!='match':
   issue.append({'code':'cross_document_'+compared['status'],'field':'invoice_number','peer_invoice_id':peer['id']})
  links.append({**compared,'invoice_id':peer['id'],'document_id':peer['document_id'],'document_name':peer['name'],'format':b})
 return links,issue

@app.get('/documents/{id}/invoices',dependencies=secured)
def invoices(id:uuid.UUID,limit:int=Query(20,ge=1,le=100),offset:int=Query(0,ge=0,le=30000)):
 with connect() as db:
  cur=record(db,id)
  if cur is None:raise HTTPException(404,'Document not found')
  data=db.execute('SELECT id,sequence,identity,revision,result,issues FROM invoices WHERE document_id=%s ORDER BY sequence LIMIT %s OFFSET %s',(id,limit,offset)).fetchall()
  for row in data:
   row['comparisons'],more=comparisons(db,row,cur);row['issues']=validate(row['result'])+more
   row['review_required']=bool(row['issues']);row.pop('identity')
  count=db.execute('SELECT count(*) AS n FROM invoices WHERE document_id=%s',(id,)).fetchone()['n']
 return {'invoices':data,'total':count}

class Correction(BaseModel):
 model_config=ConfigDict(extra='forbid')
 revision:int=Field(ge=0)
 reason:str=Field(min_length=3,max_length=240)
 fields:dict[str,str|None]=Field(default_factory=dict,max_length=8)
 lines:list[dict[str,str|None]]|None=Field(default=None,max_length=500)

@app.patch('/invoices/{id}',dependencies=secured)
def correct(id:int,payload:Correction):
 if any(k not in FIELDS for k in payload.fields):raise HTTPException(422,'Unknown invoice field')
 if not payload.fields and payload.lines is None:raise HTTPException(422,'At least one change is required')
 if not payload.reason.strip() or '\x00' in payload.reason:raise HTTPException(422,'Invalid correction reason')
 with connect() as db:
  row=db.execute('SELECT * FROM invoices WHERE id=%s FOR UPDATE',(id,)).fetchone()
  if not row:raise HTTPException(404,'Invoice not found')
  if row['revision']!=payload.revision:raise HTTPException(409,'Invoice was edited; reload before saving')
  result=row['result']; before={};prev_lines=None
  for f,v in payload.fields.items():
   if v is not None and ('\x00' in v or len(v)>500):raise HTTPException(422,f'Invalid {f}')
   norm=normalize(f,v)
   if v is not None and norm is None:raise HTTPException(422,f'Invalid {f}')
   before[f]={'value':result['fields'][f],'evidence':result['evidence'].get(f)}
   result['fields'][f]=norm; result['evidence'][f]={'source':'manual correction','value':norm}
  if payload.lines is not None:
   prev_lines=result['lines']; lines=[]
   for line in payload.lines:
    if any(k not in LINE_FIELDS for k in line):raise HTTPException(422,'Unknown line-item field')
    clean={}
    for key in LINE_FIELDS:
     v=line.get(key); n=normalize(key,v)
     if v is not None and ('\x00' in v or len(v)>500 or n is None):raise HTTPException(422,f'Invalid line {key}')
     clean[key]=n
    lines.append({**clean,'source':'manual correction'})
   result['lines']=lines
  result['warnings']=[x for x in result['warnings'] if x.get('field') not in payload.fields]
  issues=validate(result); txt=invoice_text(result); embed=literal(vectors([txt])[0])
  db.execute("""UPDATE invoices SET result=%s,issues=%s,revision=revision+1,identity=%s,search_text=%s,embedding=%s::vector WHERE id=%s""",
            (Jsonb(result),Jsonb(issues),identity(result),txt,embed,id))
  detail={'invoice_id':id,'reason':payload.reason,'before':before,'after':payload.fields}
  if prev_lines is not None:detail.update(previous_lines=prev_lines,updated_lines=result['lines'])
  event(db,row['document_id'],'corrected',detail)
  cur=record(db,row['document_id']); row.update(result=result,identity=identity(result))
  links,more=comparisons(db,row,cur)
 return {'id':id,'revision':payload.revision+1,'result':result,'issues':issues+more,'comparisons':links}

@app.post('/documents/{id}/reprocess',status_code=202,dependencies=secured)
def retry(id:uuid.UUID):
 with connect() as db:
  row=db.execute('SELECT state FROM documents WHERE id=%s FOR UPDATE',(id,)).fetchone()
  if not row:raise HTTPException(404,'Document not found')
  if row['state']!='failed':raise HTTPException(409,'Only failed jobs can be reprocessed')
  if not source_exists(db,id):raise HTTPException(410,'Source file no longer available')
  db.execute("UPDATE documents SET state='queued',error=NULL,attempts=0,pages_processed=0,updated_at=now() WHERE id=%s",(id,))
  event(db,id,'requeued')
 return {'id':id,'state':'queued'}

@app.get('/search',dependencies=secured)
def search(q:str=Query(min_length=1,max_length=200),mode:Literal['keyword','semantic']='keyword',
           currency:str|None=Query(default=None,pattern='^[A-Z]{3}$'),limit:int=Query(25,ge=1,le=100)):
 q=q.strip()
 if not q or '\x00' in q:raise HTTPException(422,'Query cannot be empty')
 with connect() as db:
  base="""SELECT i.id,i.document_id,i.result->'fields' AS fields,d.name,
         CASE WHEN jsonb_array_length(i.issues)>0 THEN true ELSE false END AS pipeline_review_required"""
  frm=""" FROM invoices i JOIN documents d ON d.id=i.document_id
          WHERE d.state='completed' AND (%s::text IS NULL OR i.result->'fields'->>'currency'=%s)"""
  if mode=='keyword':
   data=db.execute(base+frm+" AND i.search_vector @@ websearch_to_tsquery('simple',%s) ORDER BY i.id DESC LIMIT %s",
                   (currency,currency,q,limit)).fetchall()
  else:
   vec=literal(vectors([q],query=True)[0])
   data=db.execute(base+',1-(i.embedding <=> %s::vector) AS similarity'+frm+
                   ' ORDER BY i.embedding <=> %s::vector LIMIT %s',(vec,currency,currency,vec,limit)).fetchall()
 return {'mode':mode,'embedding':embedding_mode() if mode=='semantic' else None,'results':data}

from pathlib import Path
import os, uuid
from urllib.parse import urlsplit
import psycopg
from psycopg.rows import dict_row
from psycopg.types.json import Jsonb
from .extract import label
from .semantic import mode

def connect():
 dsn=os.environ.get('DATABASE_URL_UNPOOLED') or os.environ.get('POSTGRES_URL_NON_POOLING') or os.environ['DATABASE_URL']
 hosted=os.environ.get('DOC_SOURCE_STORAGE')=='postgres'
 loopback_test=(os.environ.get('DOC_ALLOW_TEST_LOOPBACK')=='1' and urlsplit(dsn).hostname in {'127.0.0.1','localhost','::1'})
 db=psycopg.connect(dsn,row_factory=dict_row,connect_timeout=8,autocommit=True,
                     **({'sslmode':'require'} if hosted and not loopback_test else {}))
 try:
  db.execute("SELECT set_config('statement_timeout','45000',false),set_config('idle_in_transaction_session_timeout','45000',false)")
  if hosted:
   db.execute('SET search_path TO doc_intelligence, extensions')
  db.autocommit=False
  return db
 except BaseException:
  db.close()
  raise
def root():
 p=Path(os.environ.get('DOC_DATA_DIR','.run/data')).resolve()
 p.mkdir(parents=True,exist_ok=True,mode=0o700)
 return p
def identity(result):
 f=result['fields']
 if f.get('invoice_number') and f.get('supplier'):
  return label(f['supplier'])+'\x1f'+label(f['invoice_number'])
 return None
def event(db,id,kind,detail=None):
 db.execute('INSERT INTO events(document_id,kind,detail) VALUES (%s,%s,%s)',(id,kind,Jsonb(detail or {})))
def init():
 with connect() as db:
  db.execute('SELECT pg_advisory_xact_lock(413772213)')
  if os.environ.get('DOC_SOURCE_STORAGE')=='postgres':
   if os.environ.get('DOC_ALLOW_TEST_LOOPBACK') == '1' and db.execute('SELECT to_regnamespace(%s) IS NULL AS missing',('doc_intelligence',)).fetchone()['missing']:
    db.execute('CREATE SCHEMA IF NOT EXISTS doc_intelligence')
    db.execute('REVOKE ALL ON SCHEMA doc_intelligence FROM PUBLIC')
   if db.execute('SELECT current_schema() AS name').fetchone()['name'] != 'doc_intelligence':
    raise RuntimeError('The dedicated doc_intelligence schema must be provisioned before startup')
  db.execute(Path(__file__).with_name('schema.sql').read_text())
  db.execute('CREATE TABLE IF NOT EXISTS settings (name text PRIMARY KEY,value text NOT NULL)')
  if os.environ.get('DOC_SOURCE_STORAGE')=='postgres':
   for table in ('documents','document_sources','invoices','events','settings'):
    db.execute(f'ALTER TABLE {table} ENABLE ROW LEVEL SECURITY')
  db.execute("INSERT INTO settings VALUES ('embedding',%s) ON CONFLICT DO NOTHING",(mode(),))
  if db.execute("SELECT value FROM settings WHERE name='embedding'").fetchone()['value']!=mode():
   raise RuntimeError('Embedding configuration differs from database; migrate/reindex before switching')
def invoice_text(result):
 return ' '.join([*(str(v) for v in result['fields'].values() if v is not None),
                  *(l['description'] or '' for l in result['lines'])])[:24_000]
PUBLIC='id,batch_id,name,ext,digest,size_bytes,state,pages_processed,attempts,error,created_at,updated_at'
def record(db,id):
 return db.execute(f'SELECT {PUBLIC} FROM documents WHERE id=%s',(id,)).fetchone()
def job(db):
 lease=uuid.uuid4()
 for row in db.execute("""UPDATE documents SET state='failed',error='Worker lease expired after two attempts',
 lease=NULL,lease_until=NULL,updated_at=now()
 WHERE state='processing' AND lease_until<now() AND attempts>=2 RETURNING id""").fetchall():
  event(db,row['id'],'failed',{'reason':'lease_exhausted'})
 row=db.execute("""WITH job AS (
  SELECT id FROM documents WHERE state='queued' OR (state='processing' AND lease_until<now() AND attempts<2)
  ORDER BY created_at FOR UPDATE SKIP LOCKED LIMIT 1
 ) UPDATE documents d SET state='processing',lease=%s,lease_until=now()+interval '120 seconds',
 attempts=attempts+1,pages_processed=0,updated_at=now()
 FROM job WHERE d.id=job.id RETURNING d.id,d.ext,d.lease,d.attempts""",(lease,)).fetchone()
 if row:event(db,row['id'],'processing',{'attempt':row['attempts']})
 return row

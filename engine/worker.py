"""Run one or more workers with a shared PostgreSQL database and private upload volume."""
import logging, time, threading, os
from psycopg.types.json import Jsonb
from .db import connect, root, job, event, init, identity, invoice_text
from .extract import extract,validate
from .storage import open_source
from .semantic import vectors,literal

log=logging.getLogger('invoice.worker')
def once():
 with connect() as db:r=job(db)
 if not r:return False
 id,lease=r['id'],r['lease']
 stop=threading.Event()
 lost=threading.Event()
 def heartbeat():
  while not stop.wait(15):
   try:
    with connect() as db:
     cur=db.execute("""UPDATE documents SET lease_until=now()+interval '120 seconds'
          WHERE id=%s AND lease=%s AND state='processing'""",(id,lease))
     if cur.rowcount!=1:lost.set();return
   except Exception:log.exception('Heartbeat failed for %s',id)
 thread=threading.Thread(target=heartbeat,daemon=True);thread.start()
 start=time.monotonic(); pages=0
 def progress(n):
  nonlocal pages
  if lost.is_set():raise RuntimeError('worker lease lost')
  pages=n
  if n==1 or n%(250 if r['ext'] in {'xls','xlsx','csv'} else 20)==0:
   with connect() as db:db.execute("UPDATE documents SET pages_processed=%s WHERE id=%s AND lease=%s",(n,id,lease))
 try:
  with open_source(id) as source:
   raw,results=extract(source,r['ext'],progress)
  if len(results)>30000:raise ValueError('invoice count exceeds per-document limit')
  texts=[invoice_text(x) for x in results]
  # Bounded batches for the local model.
  embeds=[]
  for x in range(0,len(texts),64):embeds.extend(vectors(texts[x:x+64]))
  with connect() as db:
   cur=db.execute("""UPDATE documents SET state='completed',lease=NULL,lease_until=NULL,error=NULL,
     extracted_text=%s,pages_processed=%s,updated_at=now() WHERE id=%s AND lease=%s""",
     (raw.replace('\x00',''),pages,id,lease))
   if cur.rowcount!=1:return True
   db.execute('DELETE FROM invoices WHERE document_id=%s',(id,))
   with db.cursor() as c:
    c.executemany("""INSERT INTO invoices(document_id,sequence,identity,result,issues,search_text,embedding)
                   VALUES (%s,%s,%s,%s,%s,%s,%s::vector)""",
      [(id,i,identity(row),Jsonb(row),Jsonb(validate(row)),texts[i-1],literal(embeds[i-1])) for i,row in enumerate(results,1)])
   event(db,id,'completed',{'records':len(results),'pages':pages,'processing_ms':round((time.monotonic()-start)*1000)})
 except Exception as exc:
  log.warning('Document %s processing failed: %s',id,type(exc).__name__)
  safe=str(exc) if isinstance(exc,ValueError) and type(exc) is ValueError else 'Unreadable or unsupported document, or processing error'
  with connect() as db:
   cur=db.execute("""UPDATE documents SET state='failed',lease=NULL,lease_until=NULL,error=%s,updated_at=now()
    WHERE id=%s AND lease=%s""",(safe[:300],id,lease))
   if cur.rowcount:event(db,id,'failed',{'error':safe[:300],'type':type(exc).__name__})
 finally:
  stop.set();thread.join(timeout=1)
 return True

def main():
 logging.basicConfig(level=logging.INFO)
 init()
 while True:
  try:
   if not once():time.sleep(float(os.environ.get('DOC_POLL_SECONDS','.35')))
  except Exception:
   log.exception('Worker loop error');time.sleep(2)
if __name__=='__main__':main()

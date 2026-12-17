"""Local semantic vectors. Model selection is explicit and stored per database."""
import os,re,math,hashlib
from functools import lru_cache

CONCEPTS=[
 'paper stationery office supplies copy sheets notepad',
 'transport delivery shipping freight courier logistics postage',
 'software subscription license saas hosting cloud',
 'consulting advisory professional services consultancy',
 'computer technology laptop electronics equipment hardware',
 'cleaning sanitation hygiene janitorial housekeeping',
 'food catering meal refreshments beverage',
 'furniture chairs desk furnishings seating',
 'tax vat gst duty levy',
 'refund credit reimbursement repayment',
 'rent lease property premises tenancy',
 'design graphics branding artwork visual',
 'care healthcare clinic nursing medical',
]
@lru_cache(maxsize=1)
def encoder():
 from fastembed import TextEmbedding
 return TextEmbedding('BAAI/bge-small-en-v1.5',cache_dir=os.getenv('DOC_MODEL_CACHE','.run/model'),threads=2,
                      local_files_only=os.getenv('DOC_EMBED_OFFLINE','1')=='1')
def mode():return os.getenv('DOC_EMBEDDING','bge-small-v1.5')
def domain(text):
 words=re.findall(r'[a-z0-9]+',text.casefold())
 vec=[0.0]*384
 for w in set(words):
  j=int.from_bytes(hashlib.blake2s(w.encode(),digest_size=4).digest(),'big')
  vec[len(CONCEPTS)+j%(384-len(CONCEPTS))]+=.24
  for i,terms in enumerate(CONCEPTS):
   if w in terms.split():vec[i]=3.0
 if not any(vec):vec[-1]=1.0
 norm=math.sqrt(sum(x*x for x in vec))
 return [x/norm for x in vec]
def vectors(texts,query=False):
 if not texts:return []
 if mode()=='domain-v1':return [domain(x) for x in texts]
 if mode()!='bge-small-v1.5':raise ValueError('unknown embedding mode')
 model=encoder()
 contents=(model.query_embed(texts) if query else model.passage_embed(texts))
 return [v.tolist() for v in contents]
def literal(vec):return '['+','.join(f'{float(x):.8g}' for x in vec)+']'

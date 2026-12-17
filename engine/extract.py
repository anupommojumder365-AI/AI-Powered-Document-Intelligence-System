"""Conservative invoice extraction. Unknown values stay null, with source evidence."""
import csv, io, re, subprocess, unicodedata, zipfile
from collections import Counter
from datetime import date, datetime
from decimal import Decimal, InvalidOperation
from pathlib import Path

import fitz
import openpyxl
from .assist import field_guess
import xlrd
from PIL import Image, ImageOps, ImageSequence

FIELD_ALIASES = {
 'invoice_number':['invoice number','invoice no','invoice id','invoice #','receipt number','receipt no'],
 'invoice_date':['invoice date','date issued','issue date','date'],
 'supplier':['supplier name','supplier','vendor name','vendor','seller','sold by','from'],
 'customer':['customer name','customer','bill to','buyer','sold to'],
 'subtotal':['net amount','sub total','subtotal'],
 'tax':['tax amount','sales tax','vat','gst','tax'],
 'total':['amount due','balance due','grand total','invoice total','total'],
 'currency':['currency','currency code'],
 'description':['line description','item description','description','item','product'],
 'quantity':['quantity','qty'],
 'unit_price':['unit price','price per unit','rate'],
 'line_total':['line total','line amount','amount','extended price'],
}
FIELDS = tuple(FIELD_ALIASES)[:8]
LINE_FIELDS = ('description','quantity','unit_price','line_total')
CURRENCIES=set('BDT USD GBP EUR INR CAD AUD JPY CNY AED SAR SGD MYR CHF HKD NZD SEK NOK DKK IDR PKR NPR LKR THB KRW BRL MXN ZAR PLN'.split())
MAX_PAGES=1500
MAX_ROWS=100000
Image.MAX_IMAGE_PIXELS=28_000_000
def label(v):
 return re.sub(r'[^a-z0-9#]+',' ',unicodedata.normalize('NFKC',str(v)).casefold()).strip()
def exact_reference(v):
 # A relaxed label is useful for candidate lookup, never proof of invoice identity.
 return ' '.join(unicodedata.normalize('NFKC',str(v)).casefold().split())
def identity_review(result):
 issues=[]
 for f in ('invoice_number','supplier'):
  evidence=result.get('evidence',{}).get(f,{})
  source=evidence.get('source','')
  if result['fields'].get(f) and (' · OCR' in source or evidence.get('method')=='local_ml_label'):
   code='ocr_identity_review' if ' · OCR' in source else 'uncertain_identity_review'
   issues.append({'code':code,'field':f,'source':source})
 return issues
ALIASES={label(a):f for f, names in FIELD_ALIASES.items() for a in names}
def normalize(f,v):
 if v is None or str(v).strip()=='': return None
 if f=='invoice_date':
  if isinstance(v,(date,datetime)): return v.strftime('%Y-%m-%d')
  for fmt in ('%Y-%m-%d','%d %b %Y','%b %d, %Y','%d %B %Y','%Y/%m/%d'):
   try:return datetime.strptime(str(v).strip(),fmt).date().isoformat()
   except ValueError:pass
  return None
 if f=='currency':
  v=str(v).strip().upper()
  return v if v in CURRENCIES else None
 if f in ('subtotal','tax','total','quantity','unit_price','line_total'):
  x=str(v).strip()
  x=re.sub(r'^(?:[£€৳$]|[A-Z]{3}\s*)|\s*[A-Z]{3}$','',x).strip()
  if re.fullmatch(r'\(.*\)',x): x='-'+x[1:-1]
  if not re.fullmatch(r'-?(?:\d{1,15}|\d{1,3}(?:,\d{3}){1,4})(?:\.\d{1,6})?',x):return None
  try:return format(Decimal(x.replace(',','')),'f')
  except InvalidOperation:return None
 return str(v).strip()[:500]

def blank(loc):
 return {'fields':dict.fromkeys(FIELDS),'lines':[],'evidence':{},'warnings':[],'locations':[loc]}
def set_field(out,f,v,loc):
 n=normalize(f,v)
 if n is None:
  if str(v or '').strip(): out['warnings'].append({'code':'invalid_format','field':f,'source':loc})
  return
 if out['fields'][f] is not None and out['fields'][f]!=n:
  out['warnings'].append({'code':'conflicting_values','field':f,'source':loc})
  return
 out['fields'][f]=n
 out['evidence'].setdefault(f,{'source':loc,'value':n})

PATTERN=re.compile(r'^\s*('+'|'.join(re.escape(a) for a in sorted((a for f in FIELDS for a in FIELD_ALIASES[f]),key=len,reverse=True))+r')\s*(?:[:=]\s*|\s{2,}|\s+(?=\S))(.+?)\s*$',re.I)
ITEM_RE=re.compile(r'^(.+?)\s*(?:\||\s{2,})\s*([\d.,]+)\s*(?:\||\s{2,})\s*([\d.,]+)\s*(?:\||\s{2,})\s*([\d.,]+)\s*$')
def parse_page(text,loc):
 out=blank(loc)
 for line in text.splitlines():
  match=PATTERN.match(line)
  if match:
   f=ALIASES[label(match[1])]
   value=match[2]
   if f=='total' and label(match[1]) in {'balance due','amount due'} and out['fields']['total'] is not None:continue
   set_field(out,f,value,loc)
   if f in {'subtotal','tax','total'} and out['fields']['currency'] is None:
    curr=re.match(r'^([A-Z]{3})\s+',value) or re.search(r'\s+([A-Z]{3})$',value)
    if curr and curr[1] in CURRENCIES:set_field(out,'currency',curr[1],loc)
   continue
  if ':' in line:
   k,v=line.split(':',1)
   guess=field_guess(label(k))
   if guess and out['fields'][guess[0]] is None:
    f,score=guess
    set_field(out,f,v,loc)
    if out['fields'][f] is not None:
     out['evidence'][f].update(method='local_ml_label',label=k.strip(),score=round(score,3))
     out['warnings'].append({'code':'ml_label_review','field':f,'source':loc})
    continue
  item=ITEM_RE.match(line)
  if item:out['lines'].append({**{f:normalize(f,v) for f,v in zip(LINE_FIELDS,item.groups())},'source':loc})
 return out

def image_text(im):
 if im.width*im.height>28_000_000: raise ValueError('image pixel limit exceeded')
 im=ImageOps.autocontrast(ImageOps.exif_transpose(im).convert('L'))
 if im.width < 1200: im=im.resize((im.width*2,im.height*2))
 png=io.BytesIO(); im.save(png,'PNG')
 result=subprocess.run(['tesseract','stdin','stdout','-l','eng','--psm','6','-c','preserve_interword_spaces=1'],
                       input=png.getvalue(),capture_output=True,timeout=35,check=True)
 return result.stdout.decode('utf-8',errors='replace')
def raster_page(p):
 scale=min(2.4,(20_000_000/max(1,p.rect.width*p.rect.height))**0.5)
 px=p.get_pixmap(matrix=fitz.Matrix(scale,scale),colorspace=fitz.csGRAY,alpha=False)
 return image_text(Image.frombytes('L',[px.width,px.height],px.samples))

def page_iter(path,ext):
 if ext=='pdf':
  with fitz.open(path,filetype='pdf') as doc:
   if doc.needs_pass:raise ValueError('encrypted PDF')
   if not 1<=len(doc)<=MAX_PAGES:raise ValueError('PDF page limit or empty document')
   for i,p in enumerate(doc,1):
    txt=p.get_text(sort=True)
    if len(re.sub(r'\W','',txt))>=35:
     loc=f'page {i} · text'; parsed=parse_page(txt,loc)
     missing=any(parsed['fields'][k] is None for k in ('invoice_number','supplier','total')) or not parsed['lines']
     if missing and p.get_image_info():
      oloc=f'page {i} · OCR'
      try:
       otext=raster_page(p)
       if len(otext)>200_000:raise ValueError('page OCR text limit exceeded')
       fallback=parse_page(otext,oloc)
      except (ValueError,subprocess.SubprocessError,OSError):
       fallback=blank(oloc);otext=''
       fallback['warnings'].append({'code':'ocr_fallback_failed','source':oloc})
      parsed['locations'].append(oloc)
      for f,v in fallback['fields'].items():
       if v is None:continue
       if parsed['fields'][f] is None:
        parsed['fields'][f]=v;parsed['evidence'][f]=fallback['evidence'][f]
       elif parsed['fields'][f]!=v and (f not in ('subtotal','tax','total') or Decimal(parsed['fields'][f])!=Decimal(v)):
        parsed['warnings'].append({'code':'text_ocr_conflict','field':f,'source':oloc})
      if not parsed['lines']:parsed['lines']=fallback['lines']
      parsed['warnings']+=fallback['warnings']
      if otext:txt+='\n'+otext
     yield loc,txt,parsed
    else:
     loc=f'page {i} · OCR';txt=raster_page(p)
     yield loc,txt,None
 else:
  with Image.open(path) as im:
   for i,frame in enumerate(ImageSequence.Iterator(im),1):
    if i>MAX_PAGES:raise ValueError('image frame limit exceeded')
    yield f'frame {i} · OCR',image_text(frame),None

def sheet_iter(path,ext):
 if ext=='csv':
  with open(path,encoding='utf-8-sig',newline='') as f:
   yield 'CSV',csv.reader(f)
 elif ext=='xlsx':
  with zipfile.ZipFile(path) as z:
   if len(z.infolist())>5000 or sum(i.file_size for i in z.infolist())>128*1024*1024: raise ValueError('expanded workbook limit exceeded')
  with open(path,'rb') as f:
   w=openpyxl.load_workbook(f,read_only=True,data_only=True,keep_links=False)
   try:
    for sheet in w:
     if (sheet.max_column or 0)>256 or (sheet.max_row or 0)>MAX_ROWS:raise ValueError('sheet dimensions exceed limit')
     yield sheet.title,sheet.values
   finally:w.close()
 else:
  w=xlrd.open_workbook(path,on_demand=True)
  def rows(s):
   for i in range(s.nrows):
    yield [xlrd.xldate_as_datetime(c.value,w.datemode) if c.ctype==xlrd.XL_CELL_DATE else c.value for c in s.row(i)]
  try:
   for i in range(w.nsheets):
    s=w.sheet_by_index(i)
    yield s.name,rows(s)
    w.unload_sheet(i)
  finally:w.release_resources()

def parse_sheet(path,ext,progress):
 records=[]; text=[]; rows_seen=0; processed=0
 for name,rows in sheet_iter(path,ext):
  columns=None; grouped={}; header_candidates=0
  for i,row in enumerate(rows,1):
   rows_seen+=1
   if rows_seen>MAX_ROWS or len(row)>256:raise ValueError('spreadsheet dimensions exceed limit')
   if not any(v not in ('',None) for v in row):continue
   if columns is None:
    candidate={n:ALIASES[label(v)] for n,v in enumerate(row) if label(v) in ALIASES}
    found=set(candidate.values()) & set(FIELDS)
    header_candidates+=1
    if len(found)>=2 and found & {'invoice_number','supplier','total'}:
     columns=candidate
    elif header_candidates>=25:break
    continue
   values={f:row[n] for n,f in columns.items() if n<len(row)}
   loc=f'{name}!row {i}'
   key=(exact_reference(values.get('invoice_number') or ''),exact_reference(values.get('supplier') or ''))
   if not key[0]:key=(loc,'')
   out=grouped.setdefault(key,blank(loc))
   for f in FIELDS:
    if f in values:set_field(out,f,values[f],loc)
   if any(values.get(f) not in (None,'') for f in LINE_FIELDS):
    out['lines'].append({**{f:normalize(f,values.get(f)) for f in LINE_FIELDS},'source':loc})
   processed+=1;progress(processed)
   text.append(loc+' '+' '.join(f'{k}: {str(v)[:500]}' for k,v in values.items() if v not in (None,'') ))
  records.extend(grouped.values())
 return records,text

def extract(path,ext,progress=lambda *_:None):
 if ext in {'xlsx','xls','csv'}:
  records,text=parse_sheet(path,ext,progress)
  if not records:raise ValueError('no supported invoice columns and data rows')
 else:
  records=[]; text=[]; active=None
  for i,(loc,txt,parsed) in enumerate(page_iter(path,ext),1):
   progress(i)
   if len(txt)>200_000:raise ValueError('page text limit exceeded')
   text.append(txt)
   nxt=parsed if parsed is not None else parse_page(txt,loc)
   ident=nxt['fields']['invoice_number']
   if not txt.strip(): nxt['warnings'].append({'code':'unreadable_page','source':loc})
   if active and (not ident or (ident==active['fields']['invoice_number'] and
       nxt['fields']['supplier'] in (None,active['fields']['supplier']))):
    active['locations'].extend(nxt['locations'])
    active['lines']+=nxt['lines']
    active['warnings']+=nxt['warnings']
    for f,v in nxt['fields'].items():
     if v is not None:
      missing=active['fields'][f] is None
      set_field(active,f,v,nxt['evidence'].get(f,{}).get('source',loc))
      if missing:active['evidence'][f]=nxt['evidence'].get(f,active['evidence'][f])
   else:
    active=nxt
    records.append(active)
 if sum(len(x) for x in text)>12_000_000:raise ValueError('extracted text limit exceeded')
 return '\n'.join(text),records

def validate(result):
 issues=list(result['warnings'])+identity_review(result)
 def issue(code,field,**kw):issues.append({'code':code,'field':field,**kw})
 f=result['fields']
 for k in FIELDS:
  if f[k] is None:issue('missing',k)
 def get(obj,key): return Decimal(obj[key]) if obj.get(key) is not None else None
 def diff(a,b):return abs(a-b)>(Decimal('0') if f['currency'] in ('JPY','KRW') else Decimal('0.01'))
 for key in ('subtotal','tax','total'):
  if (v:=get(f,key)) is not None and v<0:issue('negative_amount',key)
 s,t,a=(get(f,k) for k in ('subtotal','tax','total'))
 if all(v is not None for v in (s,t,a)) and diff(s+t,a):
  issue('total_mismatch','total',expected=str(s+t),actual=str(a))
 totals=[]
 if not result['lines']:issue('missing','line_items')
 for i,line in enumerate(result['lines'],1):
  q,u,l=(get(line,k) for k in ('quantity','unit_price','line_total'))
  for k in LINE_FIELDS:
   if line.get(k) is None: issue('missing',k,line=i)
  for k,v in zip(('quantity','unit_price','line_total'),(q,u,l)):
   if v is not None and v<0:issue('negative_amount',k,line=i)
  if all(v is not None for v in (q,u,l)) and diff(q*u,l):
   issue('line_total_mismatch','line_total',line=i,expected=str(q*u),actual=str(l))
  if l is not None:totals.append(l)
 if totals and len(totals)==len(result['lines']) and s is not None and diff(sum(totals),s):
  issue('subtotal_mismatch','subtotal',expected=str(sum(totals)),actual=str(s))
 return issues

def compare(left,right):
 a,b=left['fields'],right['fields']
 if identity_review(left) or identity_review(right) or not all(a[f] and b[f] and exact_reference(a[f])==exact_reference(b[f]) for f in ('invoice_number','supplier')):
  return None
 mismatch={}
 missing=[]
 for f in ('invoice_date','customer','currency','subtotal','tax','total'):
  x,y=a[f],b[f]
  if x is None or y is None: missing.append(f);continue
  same=Decimal(x)==Decimal(y) if f in {'subtotal','tax','total'} else label(x)==label(y)
  if not same:mismatch[f]={'left':x,'right':y}
 def canonical_lines(doc):
  if not doc['lines'] or any(l.get(k) is None for l in doc['lines'] for k in LINE_FIELDS):return None
  return Counter(tuple([label(l['description']),*(str(Decimal(l[k]).normalize()) for k in LINE_FIELDS[1:])])
                 for l in doc['lines'])
 la,lb=canonical_lines(left),canonical_lines(right)
 if la is None or lb is None:missing.append('line_items')
 elif la!=lb:
  mismatch['line_items']={'left':f'{sum((la-lb).values())} unmatched line(s)',
                          'right':f'{sum((lb-la).values())} unmatched line(s)'}
 return {'status':'mismatch' if mismatch else 'incomplete' if missing else 'match','differences':mismatch,'missing':missing}

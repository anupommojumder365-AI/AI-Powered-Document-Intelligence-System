from pathlib import Path
from openpyxl import Workbook
from PIL import Image,ImageDraw,ImageFont
import fitz
from engine.extract import FIELDS,LINE_FIELDS
VALUES={'invoice_number':'INV-2026-001','invoice_date':'2026-12-01','supplier':'Synthetic Supply Ltd','customer':'Demo Buyer Ltd','subtotal':'100.00','tax':'5.00','total':'105.00','currency':'USD'}
def invoice_text(fields):
 names={'invoice_number':'Invoice Number','invoice_date':'Invoice Date'}
 return '\n'.join(['INVOICE',*[f'{names.get(k,k.title())}: {v}' for k,v in fields.items() if v is not None],'Paper | 2 | 50.00 | 100.00'])
def pdf(path, fields=None,count=1, scan=False):
 with fitz.open() as d:
  for i in range(count):
   values=dict(fields or VALUES)
   if count>1: values['invoice_number']=f'LARGE-{i+1:04}'
   p=d.new_page()
   if scan:
    import io
    img=draw(values); b=io.BytesIO();img.save(b,'PNG')
    p.insert_image(p.rect,stream=b.getvalue())
   else:p.insert_text((44,52),invoice_text(values),fontname='cour',fontsize=12)
  d.save(path)
def draw(values):
 im=Image.new('RGB',(1500,1250),'white')
 font=ImageFont.truetype('/usr/share/fonts/truetype/dejavu/DejaVuSansMono.ttf',33)
 ImageDraw.Draw(im).multiline_text((55,95),invoice_text(values),font=font,fill='black',spacing=15)
 return im
def xlsx(path,fields=None):
 w=Workbook();s=w.active;s.title='Invoices';s.append((*FIELDS,*LINE_FIELDS));v=fields or VALUES
 s.append([*[v[f] for f in FIELDS],'Paper',2,50,100]);w.save(path)

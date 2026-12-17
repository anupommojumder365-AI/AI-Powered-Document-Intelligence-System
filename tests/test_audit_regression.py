import io, tempfile, unittest
from pathlib import Path

import fitz
from openpyxl import Workbook
from engine.extract import compare,extract,validate,identity_review,FIELDS,LINE_FIELDS
from tests.fixtures import VALUES,draw,pdf

class AuditRegression(unittest.TestCase):
 def setUp(self):
  d=tempfile.TemporaryDirectory();self.addCleanup(d.cleanup);self.p=Path(d.name)
 def test_mixed_page_keeps_digital_identity_and_reads_raster_invoice(self):
  f=self.p/'mixed.pdf'
  with fitz.open() as doc:
   p=doc.new_page()
   p.insert_text((31,25),'Synthetic letterhead for payment and registration information.',fontsize=9)
   p.insert_text((31,38),'Invoice Number: MIXED-A347',fontsize=9)
   buf=io.BytesIO();draw({**VALUES,'invoice_number':'MIXED-A347'}).save(buf,'PNG')
   p.insert_image(fitz.Rect(20,60,570,530),stream=buf.getvalue())
   doc.save(f,deflate=True)
  _,[x]=extract(f,'pdf')
  self.assertEqual(x['fields'],{**VALUES,'invoice_number':'MIXED-A347'})
  self.assertEqual(len(x['lines']),1)
  self.assertEqual(x['evidence']['invoice_number']['source'],'page 1 · text')
  self.assertEqual(x['evidence']['supplier']['source'],'page 1 · OCR')
  self.assertIn('ocr_identity_review',{i['code'] for i in validate(x)})
 def test_banner_row_distinct_invoices_and_progress(self):
  f=self.p/'banner.xlsx';w=Workbook();s=w.active
  s.append(['Synthetic month-end export'])
  s.append((*FIELDS,*LINE_FIELDS))
  for ref,total in [('AUDIT-A/347','105.00'),('AUDIT-A-347','109.00')]:
   v={**VALUES,'invoice_number':ref,'total':total}
   s.append([*[v[k] for k in FIELDS],'Paper',2,50,100])
  w.save(f); progress=[]
  _,rows=extract(f,'xlsx',progress.append)
  self.assertEqual(progress,[1,2])
  self.assertEqual([r['fields']['invoice_number'] for r in rows],['AUDIT-A/347','AUDIT-A-347'])
  self.assertIsNone(compare(*rows))
  a,b=self.p/'slash.pdf',self.p/'dash.pdf'
  pdf(a,{**VALUES,'invoice_number':'AUDIT-A/347'})
  pdf(b,{**VALUES,'invoice_number':'AUDIT-A-347','total':'109.00'})
  self.assertIsNone(compare(extract(a,'pdf')[1][0],extract(b,'pdf')[1][0]))
 def test_ambiguous_ocr_does_not_autoreconcile_even_if_read_matches(self):
  f=self.p/'scan.jpg';draw({**VALUES,'invoice_number':'QA-JPG-0EAA7B4A'}).save(f)
  _,[x]=extract(f,'jpg')
  self.assertTrue(x['fields']['invoice_number'].startswith('QA-JPG-'))
  self.assertEqual({(i['code'],i['field']) for i in identity_review(x)},
                   {('ocr_identity_review','invoice_number'),('ocr_identity_review','supplier')})
  b=self.p/'peer.pdf';pdf(b,{**VALUES,'invoice_number':x['fields']['invoice_number']})
  _,[peer]=extract(b,'pdf');self.assertIsNone(compare(x,peer))
  for field in ('invoice_number','supplier'):
   x['evidence'][field]={'source':'manual correction','value':x['fields'][field]}
  self.assertFalse(identity_review(x));self.assertEqual(compare(x,peer)['status'],'match')

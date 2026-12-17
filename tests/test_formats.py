import csv, tempfile, unittest
from pathlib import Path
import openpyxl
import xlwt
from engine.extract import extract,parse_page,validate,FIELDS,LINE_FIELDS
from tests.fixtures import pdf,draw,VALUES
class Formats(unittest.TestCase):
 def setUp(self):
  self.tmp=tempfile.TemporaryDirectory(); self.addCleanup(self.tmp.cleanup); self.p=Path(self.tmp.name)
 def test_scan(self):
  f=self.p/'scanned.pdf';pdf(f,scan=True)
  _,[out]=extract(f,'pdf')
  self.assertEqual(out['fields'],VALUES);self.assertIn('OCR',out['locations'][0])
 def test_images(self):
  for ext in ('jpg','png','tiff'):
   with self.subTest(ext=ext):
    a=draw(VALUES);f=self.p/('frame.'+ext)
    if ext=='tiff':a.save(f,save_all=True,append_images=[draw({**VALUES,'invoice_number':'INV-2026-002'})])
    else:a.save(f,quality=85)
    _,out=extract(f,ext)
    self.assertEqual(out[0]['fields'],VALUES)
    self.assertEqual(len(out),2 if ext=='tiff' else 1)
 def test_sheets(self):
  hdr=[*FIELDS,*LINE_FIELDS]
  rows=[[*(VALUES[f] for f in FIELDS),'Paper',2,50,100]]
  for ext in ('csv','xls','xlsx'):
   with self.subTest(ext=ext):
    f=self.p/('sheet.'+ext)
    if ext=='csv':
     with f.open('w') as fd:csv.writer(fd).writerows([hdr,*rows])
    elif ext=='xls':
     w=xlwt.Workbook()
     for name in ('First','Second'):
      s=w.add_sheet(name)
      for i,row in enumerate([hdr,*rows]):
       for j,val in enumerate(row):s.write(i,j,val)
     w.save(str(f))
    else:
     w=openpyxl.Workbook()
     for s in (w.active,w.create_sheet('Second')):
      for row in [hdr,*rows]:s.append(row)
     w.save(f)
    _,out=extract(f,ext)
    self.assertEqual(out[0]['fields'],VALUES)
    self.assertEqual(len(out),1 if ext=='csv' else 2)
 def test_missing_and_ambiguous(self):
  o=parse_page('Date: 01/02/26\nTotal: 100.00\nCurrency: bananas\nGrand total: 111.00','p1')
  self.assertIsNone(o['fields']['invoice_date']);self.assertIsNone(o['fields']['currency'])
  self.assertEqual(o['fields']['total'],'100.00')
  self.assertIn('conflicting_values',[x['code'] for x in validate(o)])
 def test_ml_uncertain_label_is_flagged(self):
  o=parse_page('Invioce Number: A-101\nFavorite Color: blue','p1')
  self.assertEqual(o['fields']['invoice_number'],'A-101')
  self.assertEqual(o['evidence']['invoice_number']['method'],'local_ml_label')
  self.assertTrue(any(i['code']=='ml_label_review' for i in validate(o)))
 def test_corrupt(self):
  for ext in ('pdf','xlsx','jpg'):
   with self.subTest(ext=ext):
    f=self.p/('bad.'+ext);f.write_bytes(b'corrupt')
    with self.assertRaises(Exception):extract(f,ext)

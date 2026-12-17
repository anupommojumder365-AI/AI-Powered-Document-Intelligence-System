from pathlib import Path
from tempfile import TemporaryDirectory
import unittest
from tests.fixtures import pdf,xlsx,VALUES
from engine.extract import extract, validate, compare
class Smoke(unittest.TestCase):
 def test_pdf_excel_mismatch(self):
  with TemporaryDirectory() as tmp:
   a,b=Path(tmp)/'invoice.pdf',Path(tmp)/'reference.xlsx'
   pdf(a);xlsx(b,{**VALUES,'total':'109.00'})
   _,[actual]=extract(a,'pdf');_,[reference]=extract(b,'xlsx')
   self.assertEqual(actual['fields'],VALUES)
   self.assertEqual(validate(actual),[])
   self.assertEqual(validate(reference)[0]['code'],'total_mismatch')
   out=compare(actual,reference)
   self.assertEqual(out,{'status':'mismatch','differences':{'total':{'left':'105.00','right':'109.00'}},'missing':[]})
   print('Expected PDF 105.00 / Excel 109.00 / mismatch; actual:',out)
 def test_pdf_pdf_line_disagreement(self):
  from engine.extract import parse_page
  from tests.fixtures import invoice_text
  left=parse_page(invoice_text(VALUES),'page 1')
  right=parse_page(invoice_text(VALUES).replace('Paper |','Toner |'),'page 1')
  self.assertEqual(compare(left,right)['differences']['line_items'],
                   {'left':'1 unmatched line(s)','right':'1 unmatched line(s)'})

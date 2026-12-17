from pathlib import Path
import sys
from tests.fixtures import pdf,xlsx,VALUES
if __name__=='__main__':
 destino=Path(sys.argv[1] if len(sys.argv)>1 else 'demo-data')
 destino.mkdir(exist_ok=True,parents=True)
 pdf(destino/'synthetic-invoice.pdf')
 pdf(destino/'synthetic-pdf-reference.pdf',{**VALUES,'total':'106.00'})
 xlsx(destino/'synthetic-excel-reference.xlsx',{**VALUES,'total':'109.00'})
 pdf(destino/'synthetic-scanned-invoice.pdf',{**VALUES,'invoice_number':'SCAN-2026-001'},scan=True)
 (destino/'synthetic-corrupt.pdf').write_bytes(b'Synthetic invalid PDF for error handling demo')
 print(f'Created 5 synthetic fixtures in {destino}')

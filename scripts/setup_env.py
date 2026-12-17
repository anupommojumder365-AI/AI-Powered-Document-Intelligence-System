"""Generate URL-safe local secrets without printing them."""
from pathlib import Path
from secrets import token_urlsafe
import os

if __name__=='__main__':
 path=Path('.env')
 try:
  fd=os.open(path,os.O_WRONLY|os.O_CREAT|os.O_EXCL,0o600)
 except FileExistsError:
  raise SystemExit('.env already exists; refusing to overwrite it')
 with os.fdopen(fd,'w') as f:
  f.write(f'POSTGRES_PASSWORD={token_urlsafe(32)}\nDOC_API_TOKEN={token_urlsafe(36)}\n')
 print('Created .env. Read DOC_API_TOKEN locally to unlock the workspace.')

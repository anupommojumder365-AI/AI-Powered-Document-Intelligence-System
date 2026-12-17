"""Persist uploaded documents across independently hosted API and worker instances."""
from contextlib import contextmanager
from pathlib import Path
import os
from tempfile import TemporaryDirectory
from .db import connect,root

def database_sources():
 return os.environ.get('DOC_SOURCE_STORAGE','disk')=='postgres'

def source_exists(db,document_id):
 if not database_sources():return (root()/str(document_id)).is_file()
 return db.execute('SELECT 1 FROM document_sources WHERE document_id=%s',(document_id,)).fetchone() is not None

@contextmanager
def open_source(document_id):
 if not database_sources():
  yield root()/str(document_id)
  return
 with connect() as db:
  raw=db.execute('SELECT payload FROM document_sources WHERE document_id=%s',(document_id,)).fetchone()
 if not raw:raise ValueError('Source file no longer available')
 with TemporaryDirectory(prefix='document-',dir=root()) as tmp:
  p=Path(tmp)/'source'
  p.write_bytes(raw['payload'])
  yield p

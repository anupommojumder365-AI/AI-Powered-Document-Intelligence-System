'use client';
import React,{useCallback,useEffect,useState} from 'react';
import {isPending,responseMessage,validateFiles,progressText} from './workspace.mjs';
const FIELDS=['invoice_number','invoice_date','supplier','customer','subtotal','tax','total','currency'];
const LINES=['description','quantity','unit_price','line_total'];
const label=k=>k.replaceAll('_',' ').replace(/^./,c=>c.toUpperCase());
const stamp=s=>s?new Date(s).toLocaleString(undefined,{dateStyle:'medium',timeStyle:'short'}):'—';
const PAGE_SIZE=20;
const EMPTY={documents:[]};
function Badge({value}){return <span className={'badge b-'+value}>{label(value)}</span>;}
export default function Home(){
 const [key,setKey]=useState(''),[entry,setEntry]=useState(''),[docs,setDocs]=useState(EMPTY),[files,setFiles]=useState([]);
 const [selected,setSelected]=useState(''),[doc,setDoc]=useState(null),[rows,setRows]=useState([]),[count,setCount]=useState(0),[page,setPage]=useState(0),[docPage,setDocPage]=useState(0);
 const [working,setWorking]=useState(false),[message,setMessage]=useState(''),[error,setError]=useState(''),[refreshError,setRefreshError]=useState('');
 const [q,setQ]=useState(''),[currency,setCurrency]=useState(''),[mode,setMode]=useState('keyword'),[hits,setHits]=useState(null);
 const [editing,setEditing]=useState(null),[draft,setDraft]=useState({}),[lines,setLines]=useState([]),[reason,setReason]=useState(''),[confirmIdentity,setConfirmIdentity]=useState(false);
 const hosted=process.env.NEXT_PUBLIC_DOC_UPLOAD_PROFILE==='vercel';
 const uploadLimit=hosted?'3 MiB maximum per batch':'64 MiB max per file';
 const fileError=files.length?validateFiles(files,hosted):'';
 const [raw,setRaw]=useState(null),[rawPage,setRawPage]=useState(0),[refresh,setRefresh]=useState(0);
 const api=useCallback(async (route,options={},token=key)=>{
   let resp;
   try{resp=await fetch('/api'+route,{...options,cache:'no-store',redirect:'manual',headers:{...options.headers,Authorization:'Bearer '+token}});}
   catch(e){if(e.name==='AbortError')throw e;throw Error('Cannot reach the service. Check your connection and try again.');}
   if(resp.type==='opaqueredirect'||(resp.status>=300&&resp.status<400))throw Error(responseMessage(resp.status,null,true));
   const data=await resp.json().catch(()=>null);
   if(!resp.ok)throw Error(responseMessage(resp.status,data));
   if(!data)throw Error('The service returned an unreadable response. Reload and try again.');
   return data;
 },[key]);
 useEffect(()=>{
   if(!key)return;
   const controller=new AbortController();
   let timer,running=false,closed=false;
   const schedule=ms=>{if(!closed&&!document.hidden)timer=setTimeout(poll,ms);};
   async function poll(){
    if(running||closed||document.hidden)return;
    running=true;
    let delay=30000;
    try{
     const options={signal:controller.signal};
     const d=await api('/documents?limit=20&offset='+docPage*20,options);
     if(closed)return;
     setDocs(d);
     if(d.documents.some(row=>isPending(row.state)))delay=3500;
     if(selected){
      const info=await api('/documents/'+selected,options);
      // Only fetch invoice rows after processing completes.
      const result=info.state==='completed'?await api('/documents/'+selected+'/invoices?limit='+PAGE_SIZE+'&offset='+page*PAGE_SIZE,options):{invoices:[],total:0};
      if(closed)return;
      setDoc(info);setRows(result.invoices);setCount(result.total);
      if(isPending(info.state))delay=3500;
     }
     setRefreshError('');
    }catch(e){if(!closed&&e.name!=='AbortError')setRefreshError(e.message);}
    finally{running=false;schedule(delay);}
   }
   function onVisibility(){clearTimeout(timer);if(!document.hidden)poll();}
   document.addEventListener('visibilitychange',onVisibility);
   poll();
   return ()=>{closed=true;controller.abort();clearTimeout(timer);document.removeEventListener('visibilitychange',onVisibility);};
 },[api,key,selected,page,docPage,refresh]);
 const activate=id=>{setSelected(id);setDoc(null);setRows([]);setPage(0);setEditing(null);setRaw(null);setRawPage(0);};
 const logout=()=>{setKey('');setEntry('');setSelected('');setDocs(EMPTY);setDoc(null);setRows([]);setHits(null);setFiles([]);setEditing(null);setDocPage(0);setMessage('');setError('');setRefreshError('');};
 async function attempt(work){
   setError('');setMessage('');setWorking(true);
   try{await work()}catch(e){setError(e.message)}finally{setWorking(false)}
 }
 async function login(e){
   e.preventDefault();
   await attempt(async()=>{await api('/documents?limit=1',{},entry.trim());setKey(entry.trim());setEntry('');});
 }
 async function upload(e){
   e.preventDefault();const form=e.currentTarget;
   const issue=validateFiles(files,hosted);if(issue){setError(issue);return;}
   await attempt(async()=>{const body=new FormData();for(const f of files)body.append('files',f);
    const d=await api('/documents',{method:'POST',body});
    setMessage(d.documents.length+' document(s) queued');setFiles([]);form.reset();setDocPage(0);
    activate(d.documents[0].id);
   });
 }
 async function search(e){
   e.preventDefault();
   await attempt(async()=>{const query=new URLSearchParams({q:q.trim(),mode});if(currency)query.set('currency',currency.toUpperCase());setHits(await api('/search?'+query))});
 }
 async function save(e){
   e.preventDefault();
   await attempt(async()=>{
    const changed=Object.fromEntries(FIELDS.filter(f=>(draft[f]||'')!==(editing.result.fields[f]||'')).map(f=>[f,draft[f]?.trim()||null]));
    if(confirmIdentity)for(const f of ['invoice_number','supplier']){
     if(draft[f]?.trim())changed[f]=draft[f].trim();
    }
    const clean=lines.map(line=>Object.fromEntries(LINES.map(f=>[f,line[f]?.trim()||null])));
    const original=editing.result.lines.map(line=>Object.fromEntries(LINES.map(f=>[f,line[f]??null])));
    const body={fields:changed,reason:reason.trim(),revision:editing.revision};
    if(JSON.stringify(clean)!==JSON.stringify(original))body.lines=clean;
    await api('/invoices/'+editing.id,{method:'PATCH',headers:{'Content-Type':'application/json'},body:JSON.stringify(body)});
    setEditing(null);setMessage('Correction saved and revalidated');setRefresh(v=>v+1);
   });
 }
 async function showSource(p){
  await attempt(async()=>{const r=await api('/documents/'+selected+'/text?limit=4000&offset='+p*4000);setRaw(r.text??'');setRawPage(p);});
 }
 return <><header className="sitehead"><div className="sitein"><div className="brand"><span className="mark" aria-hidden="true">▧</span><div>AI-Powered Document Intelligence System <small>DOCUMENT INTELLIGENCE</small></div></div>
 <div className="headerend"><span className="env"><i/> Assessment workspace</span>{key&&<button className="outline" onClick={logout}>Lock</button>}</div></div></header>
 <main>{!key?<section className="login card"><span className="eyebrow">PRIVATE WORKSPACE</span><h1>Open AI-Powered Document Intelligence System</h1><p>Enter the workspace key to access synthetic invoices and review results.</p>
 <form onSubmit={login}><label htmlFor="access">Workspace access key</label><input id="access" type="password" autoComplete="off" value={entry} onChange={e=>setEntry(e.target.value)} required/><button disabled={working}>Unlock workspace</button></form>{error&&<p role="alert" className="alert">{error}</p>}</section>:<>
 <div className="hero"><div><div className="eyebrow">FINANCE OPERATIONS / REVIEW</div><h1>Invoice workspace</h1><p>Extract, reconcile, and verify invoice data in one place.</p></div><span className="tag">Synthetic data only</span></div>
 {(error||refreshError)&&<p role="alert" className="alert">{error||refreshError}</p>}{message&&<p role="status" className="success">{message}</p>}
 <div className="workspace"><aside>
 <section className="card panel"><div className="sectionhead"><h2>Upload batch</h2><span className="dot">01</span></div><p>PDF, JPG, PNG, TIFF, Excel, or CSV. Up to 16 files.</p>
 <form onSubmit={upload}><label className="drop" htmlFor="files"><b>{files.length?files.length+' file(s) selected':'Choose documents'}</b><span>{uploadLimit}</span></label>
 <input className="file" id="files" type="file" multiple accept=".pdf,.png,.jpg,.jpeg,.tif,.tiff,.xls,.xlsx,.csv" onChange={e=>{setError('');setFiles(Array.from(e.target.files));}}/>
 {files.length>0&&<ul className="filelist">{files.map((f,i)=><li key={i}>{f.name}</li>)}</ul>}
 {fileError&&<p className="alert" role="alert">{fileError}</p>}
 <button className="full" disabled={!files.length||!!fileError||working}>Process batch</button></form></section>
 <section className="card panel docs"><div className="sectionhead"><h2>Recent documents</h2><button type="button" className="outline" onClick={()=>setRefresh(v=>v+1)}>Refresh</button></div>
 {docs.documents.length===0&&<p>No documents on this page.</p>}
 <ul>{docs.documents.map(d=><li key={d.id}><button className={'docrow '+(selected===d.id?'active':'')} onClick={()=>activate(d.id)}><span><b>{d.name}</b><small>{d.ext.toUpperCase()} · {d.invoice_count} invoice(s){d.state==='processing'?' · '+progressText(d):''}</small></span><Badge value={d.state}/></button></li>)}</ul>
 <div className="pager"><button className="outline" disabled={!docPage} onClick={()=>setDocPage(docPage-1)}>Previous</button><button className="outline" disabled={docs.documents.length<20} onClick={()=>setDocPage(docPage+1)}>Next</button></div></section>
 </aside><div>
 <section className="card panel"><div className="sectionhead"><h2>Find an invoice</h2><span className="dot">03</span></div>
 <form className="search" onSubmit={search}><label className="sr" htmlFor="query">Search query</label><input id="query" placeholder="Invoice ID, supplier, or a concept…" value={q} onChange={e=>setQ(e.target.value)} required maxLength={200}/>
 <label className="sr" htmlFor="mode">Search mode</label><select id="mode" value={mode} onChange={e=>setMode(e.target.value)}><option value="keyword">Keyword</option><option value="semantic">Semantic</option></select>
 <label className="sr" htmlFor="curr">Currency filter</label><input id="curr" placeholder="USD" maxLength={3} value={currency} onChange={e=>setCurrency(e.target.value)}/><button disabled={working}>Search</button></form>
 {hits&&<div className="results"><p>{hits.results.length} result(s) · {hits.mode}{hits.embedding?' · '+hits.embedding:''}</p>{hits.results.map(hit=><button key={hit.id} className="result" onClick={()=>activate(hit.document_id)}><b>{hit.fields.invoice_number||'Unidentified invoice'}</b><span>{hit.fields.supplier||'Unknown supplier'} · {hit.name}</span></button>)}</div>}</section>
 <section className="card panel review"><div className="sectionhead"><h2>Document review</h2><span className="dot">04</span></div>
 {!doc?<div className="empty"><div aria-hidden="true">▧</div><b>{selected?'Loading document…':'No document selected'}</b><p>Upload a batch or open a file to see extraction and validation.</p></div>:<>
 <div className="doc-title"><div><h3>{doc.name}</h3><p>{stamp(doc.created_at)} · {progressText(doc)} · {count} invoice(s)</p></div><Badge value={doc.state}/></div>
 {doc.error&&<div className="alert">{doc.error} <button disabled={working} onClick={()=>attempt(async()=>{await api('/documents/'+selected+'/reprocess',{method:'POST'});setRefresh(v=>v+1);setMessage('Reprocessing queued')})}>Retry failed job</button></div>}
 {doc.state==='completed'&&<><button className="outline raw" onClick={()=>raw===null?showSource(0):setRaw(null)}>{raw===null?'View source text':'Hide source text'}</button>{raw!==null&&<><pre>{raw||'No text available.'}</pre><div className="pager"><button className="outline" disabled={!rawPage} onClick={()=>showSource(rawPage-1)}>Previous text</button><button className="outline" disabled={raw.length<4000} onClick={()=>showSource(rawPage+1)}>Next text</button></div></>}</>}
 {rows.map(row=><article className="invoice" key={row.id}>
 <div className="sectionhead"><div><span className="eyebrow">INVOICE {row.sequence}</span><h3>{row.result.fields.invoice_number||'Number missing'}</h3></div><Badge value={row.review_required?'needs_review':'clear'}/></div>
 <dl>{FIELDS.map(f=><div key={f}><dt>{label(f)}</dt><dd>{row.result.fields[f]??'—'}</dd>{row.result.evidence[f]&&<small>{row.result.evidence[f].source}</small>}</div>)}</dl>
 {row.result.lines.length>0&&<div className="tablewrap"><table><caption>Line items</caption><thead><tr>{LINES.map(f=><th key={f}>{label(f)}</th>)}</tr></thead><tbody>{row.result.lines.map((line,i)=><tr key={i}>{LINES.map(f=><td key={f}>{line[f]??'—'}</td>)}</tr>)}</tbody></table></div>}
 {row.issues.length>0&&<ul className="issues">{row.issues.map((v,i)=><li key={i}>{v.code==='ocr_identity_review'?'Check OCR against the source':v.code==='uncertain_identity_review'?'Confirm extracted identity':label(v.code)} · {label(v.field||'source')} {v.expected&&<>({v.expected} expected, {v.actual} found)</>}</li>)}</ul>}
 {row.comparisons.length>0&&<div className="compare"><b>Cross-document checks</b>{row.comparisons.map((v,i)=><div key={i}><button className="link" onClick={()=>activate(v.document_id)}>{v.document_name}</button> <Badge value={v.status}/>{Object.entries(v.differences).map(([f,d])=><span className="delta" key={f}>{label(f)}: {d.left} vs {d.right}</span>)}</div>)}</div>}
 {editing?.id===row.id?<form className="edit" onSubmit={save}><h4>Correct invoice</h4><div className="editgrid">{FIELDS.map(f=><label key={f}>{label(f)}<input value={draft[f]??''} onChange={e=>setDraft({...draft,[f]:e.target.value})}/></label>)}</div>
 <div className="editlines">{lines.map((line,i)=><div key={i} className="editline">{LINES.map(f=><label key={f}>{label(f)}<input value={line[f]??''} onChange={e=>setLines(lines.map((current,n)=>n===i?{...current,[f]:e.target.value}:current))}/></label>)}<button type="button" className="outline" onClick={()=>setLines(lines.filter((_,n)=>n!==i))}>Remove</button></div>)}</div>
 <button type="button" className="outline" onClick={()=>setLines([...lines,{}])}>Add line</button>
  {row.issues.some(v=>['ocr_identity_review','uncertain_identity_review'].includes(v.code))&&<label className="identity-confirm"><input type="checkbox" checked={confirmIdentity} onChange={e=>setConfirmIdentity(e.target.checked)}/> I checked the invoice number and supplier against the original.</label>}
 <label htmlFor="reason">Reason for correction</label><input id="reason" value={reason} minLength={3} maxLength={240} onChange={e=>setReason(e.target.value)} required/>
 <div className="actions"><button disabled={working}>Save correction</button><button type="button" className="outline" onClick={()=>setEditing(null)}>Cancel</button></div>
 </form>:<button className="outline" onClick={()=>{setEditing(row);setDraft({...row.result.fields});setLines(row.result.lines);setReason('');setConfirmIdentity(false)}}>Correct invoice</button>}
 </article>)}
 {count>PAGE_SIZE&&<div className="pager"><button className="outline" disabled={!page} onClick={()=>{setPage(page-1);setEditing(null)}}>Previous invoices</button><span>Page {page+1} / {Math.ceil(count/PAGE_SIZE)}</span><button className="outline" disabled={(page+1)*PAGE_SIZE>=count} onClick={()=>{setPage(page+1);setEditing(null)}}>Next invoices</button></div>}
 {doc.history?.length>0&&<details><summary>Processing history ({doc.history.length})</summary><ul>{doc.history.map((x,i)=><li key={i}>{label(x.kind)} · {stamp(x.happened_at)}</li>)}</ul></details>}
 </>}</section></div></div></>}</main><footer>AI-Powered Document Intelligence System <span>Care Guide BD · AI Engineer Assessment</span></footer></>;
}

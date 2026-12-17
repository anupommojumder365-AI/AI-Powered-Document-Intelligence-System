const MIB=1024*1024;
const TYPES=new Set(['pdf','png','jpg','jpeg','tif','tiff','xls','xlsx','csv']);
export const isPending=state=>state==='queued'||state==='processing';
export function validateFiles(files,hosted){
 if(!files.length)return 'Choose at least one document.';
 if(files.length>16)return 'Choose up to 16 documents per batch.';
 const max=(hosted?3:64)*MIB, batch=(hosted?3:160)*MIB;
 let bytes=0;
 for(const file of files){
  const name=String(file.name);
  const ext=name.includes('.')?name.split('.').pop().toLowerCase():'';
  if(!TYPES.has(ext))return name+': unsupported file type. Choose PDF, JPG, PNG, TIFF, Excel, or CSV.';
  if(!file.size)return name+' is empty.';
  if(file.size>max)return name+' exceeds the '+(hosted?'3':'64')+' MiB file limit.';
  bytes+=file.size;
 }
 if(bytes>batch)return 'This batch exceeds '+(hosted?'3':'160')+' MiB. Split it into smaller batches.';
 return '';
}
export function responseMessage(status,data,redirect=false){
 if(redirect)return 'Your Vercel session expired. Reload this page and sign in again.';
 if(status===401)return data?.detail==='Access key required'?'Access key not accepted. Use the workspace key, not your Vercel password.':'Access denied. Reload and sign in to Vercel again.';
 if(status===413)return 'The upload exceeds the size limit. Use a smaller file or split the batch.';
 if(typeof data?.detail==='string'&&status<500)return data.detail;
 if(Array.isArray(data?.detail)&&status===422){
  const first=data.detail.find(x=>typeof x?.msg==='string');
  if(first)return first.msg.replace(/^Value error,\s*/,'');
 }
 if(status===429)return 'Too many requests. Please wait a moment and retry.';
 if(status===507)return 'This workspace reached its storage limit. Contact the workspace owner.';
 if(status>=500)return 'The service is temporarily unavailable. Please try again shortly.';
 return 'Request failed ('+status+'). Please try again.';
}

export function progressText(doc){
 const n=doc.pages_processed??0;
 const sheet=['xls','xlsx','csv'].includes(doc.ext);
 if(sheet&&n===0)return doc.state==='completed'?'Spreadsheet completed':'Reading spreadsheet';
 const unit=sheet?'row':['jpg','jpeg','png','tif','tiff'].includes(doc.ext)?'image':'page';
 return n+' '+unit+(n===1?'':'s')+' processed';
}

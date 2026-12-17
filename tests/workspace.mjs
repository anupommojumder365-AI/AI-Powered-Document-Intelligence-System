import assert from 'node:assert/strict';
import test from 'node:test';
import {isPending,validateFiles,responseMessage} from '../web/app/workspace.mjs';
const MiB=1024*1024;
test('hosted upload enforces exact three MiB limit on input and total',()=>{
 assert.equal(validateFiles([{name:'x.PDF',size:3*MiB}],true),'');
 assert.match(validateFiles([{name:'x.pdf',size:3*MiB+1}],true),/exceeds/);
 assert.match(validateFiles([{name:'x.pdf',size:2*MiB},{name:'x.jpg',size:2*MiB}],true),/Split/);
});
test('invalid inputs are blocked before any upload',()=>{
 assert.match(validateFiles([{name:'x.exe',size:5}],true),/unsupported/);
 assert.match(validateFiles([{name:'x.pdf',size:0}],true),/empty/);
 assert.match(validateFiles(Array(17).fill({name:'x.pdf',size:1}),true),/up to 16/);
});
test('error messages distinguish SSO, workspace key, size and structured API errors',()=>{
 assert.match(responseMessage(0,null,true),/sign in/);
 assert.match(responseMessage(401,{detail:'Access key required'}),/workspace key/);
 assert.match(responseMessage(413),/size limit/);
 assert.equal(responseMessage(422,{detail:[{msg:'Value error, use a supported type'}]}),'use a supported type');
});
test('only queued and processing states use frequent polling',()=>{
 assert.equal(isPending('queued'),true);assert.equal(isPending('processing'),true);
 assert.equal(isPending('completed'),false);assert.equal(isPending('failed'),false);
});
test('progress labels spreadsheet rows, legacy spreadsheets and document pages correctly',async()=>{
 const {progressText}=await import('../web/app/workspace.mjs');
 assert.equal(progressText({ext:'xlsx',state:'completed',pages_processed:2}),'2 rows processed');
 assert.equal(progressText({ext:'xlsx',state:'completed',pages_processed:0}),'Spreadsheet completed');
 assert.equal(progressText({ext:'pdf',state:'completed',pages_processed:1}),'1 page processed');
 assert.equal(progressText({ext:'jpg',state:'completed',pages_processed:1}),'1 image processed');
});

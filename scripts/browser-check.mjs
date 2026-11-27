// Optional browser verification: npm install --no-save playwright-core in a temp folder,
// then set PLAYWRIGHT_MODULE to its absolute index.mjs. No production dependency.
import fs from 'node:fs/promises';
import path from 'node:path';
import {pathToFileURL} from 'node:url';
const modulePath=process.env.PLAYWRIGHT_MODULE;
if(!modulePath)throw new Error('Set PLAYWRIGHT_MODULE to installed playwright-core/index.mjs');
const {chromium}=await import(pathToFileURL(modulePath));
const root=path.resolve(import.meta.dirname,'..');
const browser=await chromium.launch({executablePath:process.env.CHROME_PATH||'/Applications/Google Chrome.app/Contents/MacOS/Google Chrome',headless:true});
try{
 const context=await browser.newContext();
 await context.route('http://agntid.test/**',async route=>{
  const pathname=new URL(route.request().url()).pathname;
  const file={'/':'index.html','/app.js':'app.js','/style.css':'style.css'}[pathname];
  if(file)return route.fulfill({status:200,contentType:{'/':'text/html','/app.js':'text/javascript','/style.css':'text/css'}[pathname],body:await fs.readFile(path.join(root,'web',file))});
  if(pathname==='/api/session')return route.fulfill({json:{identity:'operator',gateway:'local'}});
  if(pathname==='/api/snapshot')return route.fulfill({json:{cases:[],transactions:[],profiles:[],entries:[],approvals:[],receipts:[],events:[],audit_valid:true}});
  return route.fulfill({status:404,json:{error:'Test fixture endpoint not available'}});
 });
 const page=await context.newPage(); const errors=[];page.on('pageerror',e=>errors.push(e.message));
 const output=path.join(root,'.runtime','browser-check');await fs.mkdir(output,{recursive:true});
 for(const width of [1440,390]){
  await page.setViewportSize({width,height:900});await page.goto('http://agntid.test');
  await page.locator('#token').fill('browser-test-fixture');await page.locator('#login-form button').click();await page.locator('#workspace').waitFor({state:'visible'});
  const size=await page.evaluate(()=>({scroll:document.documentElement.scrollWidth,viewport:innerWidth}));
  if(size.scroll>size.viewport)throw new Error('Horizontal overflow: '+JSON.stringify(size));
  await page.screenshot({path:path.join(output,'dashboard-'+width+'.png'),fullPage:true});
  await page.locator('[data-tab="boundary"]').click();await page.locator('#boundary-tab').waitFor({state:'visible'});
  await page.screenshot({path:path.join(output,'boundary-'+width+'.png'),fullPage:true});
  console.log('PASS: dashboard and boundary tab, '+width+'px, no horizontal overflow.');
 }
 if(errors.length)throw new Error(errors.join('\n'));
 console.log('PASS: no browser JS errors. Screenshots saved in .runtime/browser-check. Network/model responses were fixtures.');
}finally{await browser.close()}

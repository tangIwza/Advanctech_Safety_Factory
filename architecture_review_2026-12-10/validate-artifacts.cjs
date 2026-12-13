const fs = require('node:fs');
const path = require('node:path');
const {pathToFileURL} = require('node:url');
const runtime='C:/Program Files/WindowsApps/OpenAI.CodexPrimaryRuntime.v26-1130-87-0_26.1130.87.0_x64__3k8sg7r9htsxt/dependencies/node/node_modules';
const sharp=require(runtime+'/sharp');
const {chromium}=require(runtime+'/playwright');
const root=__dirname;
async function main(){
  const html=fs.readFileSync(path.join(root,'architecture-review.html'),'utf8');
  const links=[...html.matchAll(/(?:href|src)="([^"]+)"/g)].map(m=>m[1]);
  const broken=links.filter(s=>!/^https?:|^#/.test(s)&&!fs.existsSync(path.join(root,s)));
  if(broken.length)throw Error('Missing relative links: '+broken.join(', '));
  const pngs=['01-ai-architecture','02-system-architecture'];
  for(const name of pngs){const m=await sharp(path.join(root,name+'.png')).metadata();if(m.width!==3840||m.height!==2160)throw Error('Incorrect PNG size');}
  const browser=await chromium.launch({headless:true,executablePath:'C:/Users/DELL/AppData/Local/ms-playwright/chromium_headless_shell-1255/chrome-headless-shell-win64/chrome-headless-shell.exe'});
  try{
    const page=await browser.newPage({viewport:{width:1440,height:1080},deviceScaleFactor:1});
    await page.goto(pathToFileURL(path.join(root,'architecture-review.html')).href);
    await page.screenshot({path:path.join(root,'report-preview.png')});
    const desktop=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth,images:[...document.images].map(i=>({loaded:i.complete&&i.naturalWidth>0,src:i.getAttribute('src')}))}));
    await page.setViewportSize({width:390,height:844});
    const mobile=await page.evaluate(()=>({overflow:document.documentElement.scrollWidth>innerWidth}));
    if(desktop.overflow||mobile.overflow||desktop.images.some(i=>!i.loaded))throw Error('Layout/image validation failed: '+JSON.stringify({desktop,mobile}));
    console.log(JSON.stringify({relativeLinks:links.filter(s=>!s.startsWith('http')).length,githubSourceLinks:links.filter(s=>s.startsWith('http')).length,pngSize:'3840x2160',desktop,mobile}));
  }finally{await browser.close();}
}
main().catch(e=>{console.error(e);process.exitCode=1;});

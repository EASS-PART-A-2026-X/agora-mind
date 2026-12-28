import { chromium } from 'playwright';
import { execFileSync } from 'node:child_process';
import { mkdirSync, writeFileSync } from 'node:fs';
const c=JSON.parse(execFileSync('docker',['inspect','agora-e2e-backend-1'],{encoding:'utf8'}))[0];
if(c.Config.Labels['com.docker.compose.project']!=='agora-e2e'||!c.Mounts.some(m=>m.Type==='tmpfs'&&m.Destination==='/app/data'))throw Error('Isolated stack required');
mkdirSync('test-results/design',{recursive:true});
const browser=await chromium.launch();
for(const width of [1440,390]){
 const page=await browser.newPage({viewport:{width,height:1000}});
 await page.goto('http://localhost:8601');
 await page.getByRole('button',{name:'Start practising',exact:true}).waitFor({timeout:60000});
 await page.evaluate(()=>document.fonts.ready);
 await page.locator('.hero-athena').evaluate(i=>i.decode());
 await page.screenshot({path:`test-results/design/reference-home-${width}.png`,fullPage:true});
 const metrics=await page.evaluate(()=>{let out={};for(const sel of ['.st-key-top-nav','.brand-wordmark','.st-key-overview-header','.hero-title','.hero-athena','.st-key-practice-1','.st-key-more-examples','h2','.st-key-home-copy','.st-key-home-actions']){const el=document.querySelector(sel);if(!el)continue;const s=getComputedStyle(el),b=el.getBoundingClientRect();out[sel]={x:b.x,y:b.y,width:b.width,height:b.height,font:s.font,fontSize:s.fontSize,color:s.color,background:s.backgroundColor,padding:s.padding,margin:s.margin,lineHeight:s.lineHeight};}return out;});
 writeFileSync(`test-results/design/reference-home-${width}.json`,JSON.stringify(metrics,null,2));
 console.log(width,JSON.stringify(metrics));
 await page.close();
}
await browser.close();

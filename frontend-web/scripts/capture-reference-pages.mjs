import {chromium,request} from 'playwright';
import {execFileSync} from 'node:child_process';
import {mkdirSync} from 'node:fs';
const c=JSON.parse(execFileSync('docker',['inspect','agora-e2e-backend-1'],{encoding:'utf8'}))[0];
if(c.Config.Labels['com.docker.compose.project']!=='agora-e2e'||!c.Mounts.some(m=>m.Type==='tmpfs'&&m.Destination==='/app/data'))throw Error('Isolated stack required');
const api=await request.newContext({baseURL:'http://localhost:8100'});
const browser=await chromium.launch();mkdirSync('test-results/design',{recursive:true});let sid,aid;
const shot=async(p,name,width)=>{await p.evaluate(()=>document.fonts.ready);await p.locator('[data-testid=stStatusWidget]').waitFor({state:'hidden',timeout:30000}).catch(()=>{});await p.screenshot({path:`test-results/design/${name}-${width}.png`,fullPage:true});};
const nav=async(p,name,width)=>{if(width<=700)await p.getByRole('button',{name:'Navigation',exact:true}).click();await p.getByRole('button',{name,exact:true}).click();};
try{
 const r=await api.post('/scenarios',{data:{title:'Design reference',counterpart:'my manager',kind:'JOB_TERMS',items:[{name:'Salary',unit:'CURRENCY',direction:'MORE',start_value:18000,walk_away_value:19000,target_value:21000}]}});if(r.status()!==201)throw Error('create failed');sid=(await r.json()).id;
 await api.post(`/scenarios/${sid}/arguments`,{data:{text:'I delivered the new project ahead of schedule.',priority:'LEAD'}});
 const tr=await api.post(`/scenarios/${sid}/attempts`);aid=(await tr.json()).id;
 for(const width of [1440,390]){
  const old=await browser.newPage({viewport:{width,height:1000}});await old.goto('http://localhost:8601');await old.getByRole('button',{name:'Start practising',exact:true}).waitFor({timeout:60000});
  await old.locator('.st-key-practice-2').click();await old.getByRole('textbox',{name:'Title',exact:true}).waitFor();await shot(old,'reference-review',width);await old.getByRole('button',{name:'Discard',exact:true}).click();await old.getByRole('dialog').getByRole('button',{name:'Discard',exact:true}).click();
  await nav(old,'My negotiations',width);await old.locator(`.st-key-neg_action_${sid} button`).waitFor();await shot(old,'reference-list',width);await old.locator(`.st-key-neg_action_${sid} button`).click();
  // The list opens the existing active attempt. Enter its before-start screen.
  if(await old.getByRole('button',{name:'Enter practice chat',exact:true}).waitFor({timeout:30000}).then(()=>true).catch(()=>false)){await shot(old,'reference-intro',width);await old.getByRole('button',{name:'Enter practice chat',exact:true}).click();}
  await old.locator('.st-key-dialogue').waitFor();await shot(old,'reference-practice',width);
  await old.locator(`.st-key-back_${aid} button`).click();await old.getByRole('button',{name:'Start practice chat',exact:true}).waitFor();await old.locator(`.st-key-box-tries-${sid}`).waitFor();await shot(old,'reference-room',width);
  const web=await browser.newPage({viewport:{width,height:1000}});await web.goto(`http://localhost:8603/scenario/${sid}`);await web.getByRole('button',{name:'Start practice chat',exact:true}).waitFor();await shot(web,'react-room',width);await web.goto(`http://localhost:8603/attempt/${aid}`);await web.locator('.dialogue').waitFor();await shot(web,'react-practice',width);await old.close();await web.close();
 }
 await api.post(`/attempts/${aid}/close`,{data:{outcome:'NO_DEAL'}});
}finally{
 if(aid)await api.delete(`/attempts/${aid}`);if(sid)await api.delete(`/scenarios/${sid}`);await api.delete('/draft');console.log(`Deleted reference scenario ${sid} and attempt ${aid}.`);await browser.close();await api.dispose();
}

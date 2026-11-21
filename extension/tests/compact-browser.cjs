const {chromium}=require('../../.browser-check/node_modules/playwright');
const assert=require('node:assert/strict'), fs=require('node:fs'), path=require('node:path'), vm=require('node:vm');
const root=path.resolve(__dirname,'..');
(async()=>{
 const browser=await chromium.launch({channel:'chrome',headless:true});
 try {
  const context=await browser.newContext();
  const errors=[], store={}, requests=[];
  let bgListener, offscreen, popup, outcome='success', release, heldResolve;
  const page=await context.newPage();
  const dispatch=(message,sender={id:'test',url:'chrome-extension://test/control.html'})=>new Promise(resolve=>bgListener(message,sender,resolve));
  const contentSend=message=>page.evaluate(message=>sendRhythm(message),message);
  const chrome={runtime:{id:'test',getURL:file=>'chrome-extension://test/'+file,getContexts:async()=>offscreen?[{}]:[],onMessage:{addListener:fn=>bgListener=fn},sendMessage:message=>offscreen.evaluate(message=>engineMessage(message),message)},
   offscreen:{createDocument:async()=>{
    offscreen=await context.newPage();
    await offscreen.exposeFunction('toBackground',message=>dispatch(message,{id:'test',url:'chrome-extension://test/offscreen.html'}));
    await offscreen.addInitScript(()=>{globalThis.chrome={runtime:{id:'test',sendMessage:message=>toBackground(message),onMessage:{addListener:fn=>globalThis.engineMessage=message=>new Promise(resolve=>fn(message,{id:'test'},resolve))}}};});
    await offscreen.goto('https://rhythm.test/offscreen.html');
   }},
   storage:{local:{get:async defaults=>typeof defaults==='string'?{[defaults]:store[defaults]}:{...defaults,...store},set:async value=>Object.assign(store,value)}},
   tabs:{get:async()=>({id:1,url:page.url()}),sendMessage:async(_id,message)=>contentSend(message),onRemoved:{addListener:()=>{}}},
   scripting:{executeScript:async()=>{}}
  };
  const sandbox=vm.createContext({chrome,crypto:require('node:crypto').webcrypto,console,URL});
  sandbox.importScripts=file=>vm.runInContext(fs.readFileSync(path.join(root,file),'utf8'),sandbox);
  vm.runInContext(fs.readFileSync(path.join(root,'background.js'),'utf8'),sandbox);
  await context.route('https://rhythm.test/**',route=>{const file=path.basename(new URL(route.request().url()).pathname);return route.fulfill({contentType:file.endsWith('.html')?'text/html':file.endsWith('.css')?'text/css':'text/javascript',body:fs.readFileSync(path.join(root,file))});});
  await context.route('https://www.youtube.com/**',route=>route.fulfill({contentType:'text/html',body:'<div id="movie_player" style="position:relative;width:960px;height:540px"><video class="html5-main-video" style="width:100%;height:100%"></video></div>'}));
  await context.route('http://localhost:8080/api/v1/beatmaps',async route=>{
   const headers={'access-control-allow-origin':'*','access-control-allow-methods':'POST, OPTIONS','access-control-allow-headers':'Content-Type'};
   if(route.request().method()==='OPTIONS')return route.fulfill({status:204,headers});
   const data=route.request().postDataJSON();requests.push(data);
   const mode=outcome;
   if(mode==='pending'){heldResolve?.();await new Promise(resolve=>release=resolve);}
   if(mode==='network')return route.abort();
   if(mode==='busy'){outcome='success';return route.fulfill({status:503,headers,body:'{}'});}
   await route.fulfill({status:200,headers,contentType:'application/json',body:JSON.stringify({video_id:data.video_id,duration_seconds:30,notes:[{time_seconds:3,lane:0}]})}).catch(()=>{});
  });
  await page.exposeFunction('contentBackground',message=>dispatch(message,{id:'test',tab:{id:1},frameId:0,documentId:'doc'}));
  await page.goto('https://www.youtube.com/watch?v=dQw4w9WgXcQ');
  await page.evaluate(()=>{const listeners=[];globalThis.chrome={runtime:{id:'test',sendMessage:message=>contentBackground(message),onMessage:{addListener:fn=>listeners.push(fn)}}};globalThis.sendRhythm=message=>new Promise(resolve=>listeners.forEach(fn=>fn(message,{id:'test'},resolve)));});
  for(const file of ['timing.js','sound.js','content.js'])await page.addScriptTag({path:path.join(root,file)});
  async function openPopup(){
   popup=await context.newPage();popup.on('pageerror',e=>errors.push(e.message));
   await popup.exposeFunction('popupSend',message=>dispatch(message));
   await popup.exposeFunction('tabInfo',()=>({id:1,url:page.url()}));
   await popup.exposeFunction('storageGet',key=>chrome.storage.local.get(key));
   await popup.addInitScript(()=>{globalThis.chrome={runtime:{sendMessage:message=>popupSend(message)},tabs:{query:async()=>[await tabInfo()]},storage:{local:{get:key=>storageGet(key)}}};});
   await popup.goto('https://rhythm.test/control.html');
   await popup.waitForFunction(()=>!document.querySelector('#start').disabled);
  }
  store.gap=.05;assert.equal((await dispatch({target:'background',type:'STATE',tabId:1})).gap,.1);
  store.gap=.4;assert.equal((await dispatch({target:'background',type:'STATE',tabId:1})).gap,.45);
  assert.equal(store.gap,.45);store.gap=.1;
  await openPopup();assert.equal(await popup.locator('[data-gap]').count(),3);assert.equal(await popup.locator('#autostart').isChecked(),false);assert.equal(requests.length,0);
  for(const gap of [.1,.25,.45]){
   await popup.locator(`[data-gap="${gap}"]`).click();
   await popup.waitForFunction(gap=>document.querySelector(`[data-gap="${gap}"]`).getAttribute('aria-checked')==='true',gap);
   await popup.locator('#start').click();
   await popup.locator('#status').filter({hasText:'1 notes'}).waitFor();
   assert.equal(requests.at(-1).min_note_gap_seconds,gap);
  }
  await popup.locator('#stop').click();await page.waitForFunction(()=>!document.querySelector('#rhythm-overlay'));
  outcome='pending';const held=new Promise(resolve=>heldResolve=resolve);
  await popup.locator('#start').click();await held;await popup.close();
  outcome='success';release();await page.waitForFunction(()=>document.querySelector('#rhythm-overlay'));
  await openPopup();await popup.locator('#status').filter({hasText:'1 notes'}).waitFor();
  assert.equal((await contentSend({type:'RHYTHM_STATUS'})).hitWindowMs,150);
  await popup.locator('#autostart').check();await popup.waitForTimeout(50);await popup.close();
  async function navigate(id){await page.evaluate(id=>{document.dispatchEvent(new Event('yt-navigate-start'));history.pushState({},'', '/watch?v='+id);document.dispatchEvent(new Event('yt-navigate-finish'));},id);}
  await navigate('aaaaaaaaaaa');await page.waitForFunction(()=>document.querySelector('#rhythm-overlay'));
  assert.equal(requests.at(-1).video_id,'aaaaaaaaaaa');
  const before=requests.length;await page.evaluate(()=>document.dispatchEvent(new Event('yt-navigate-finish')));await page.waitForTimeout(100);assert.equal(requests.length,before);
  await openPopup();assert.equal(await popup.locator('#autostart').isChecked(),true);
  await popup.screenshot({path:'.browser-check/popup-preview.png'});
  await popup.locator('#stop').click();await page.waitForFunction(()=>!document.querySelector('#rhythm-overlay'));
  await page.evaluate(()=>document.querySelector('video').dispatchEvent(new Event('loadedmetadata',{bubbles:true})));await page.waitForTimeout(100);assert.equal(requests.length,before);
  outcome='busy';await navigate('bbbbbbbbbbb');await page.waitForFunction(()=>document.querySelector('#rhythm-overlay'));assert.equal(requests.at(-1).video_id,'bbbbbbbbbbb');
  await popup.locator('#autostart').uncheck();await popup.waitForTimeout(50);await navigate('ccccccccccc');await page.waitForTimeout(100);assert.equal(await page.locator('#rhythm-overlay').count(),0);
  outcome='pending';const held2=new Promise(resolve=>heldResolve=resolve);await popup.locator('#start').click();await held2;
  await popup.locator('#stop').click();outcome='success';release();await popup.waitForTimeout(100);assert.equal(await page.locator('#rhythm-overlay').count(),0);
  await popup.locator('#autostart').check();await popup.waitForTimeout(50);
  outcome='pending';const held3=new Promise(resolve=>heldResolve=resolve);await navigate('ddddddddddd');await held3;
  outcome='success';await navigate('eeeeeeeeeee');release();await page.waitForFunction(()=>document.querySelector('#rhythm-overlay'));
  assert.equal(requests.at(-1).video_id,'eeeeeeeeeee');
  await popup.locator('#status').filter({hasText:'1 notes'}).waitFor();
  outcome='network';await popup.locator('#start').click();await popup.locator('#status').filter({hasText:'Start the compact backend'}).waitFor();
  assert.deepEqual(errors,[]);
  console.log('Popup lifecycle, dismissal during generation, remembered preferences, three difficulties, autostart, duplicate navigation, Stop suppression, busy retry and network error passed.');
 }finally{await browser.close();}
})().catch(error=>{console.error(error);process.exitCode=1;});

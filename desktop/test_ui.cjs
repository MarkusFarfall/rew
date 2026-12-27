// Run from the repository root after building both frontends. Requires playwright-core and Edge.
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const path = require("node:path");

async function check(browser) {
  const page = await browser.newPage({viewport:{width:900,height:640}});
  page.setDefaultTimeout(15000);
  const errors = [];
  const requests = [];
  page.on("pageerror", e => errors.push(e.message));
  // Local fixtures only. No desktop commands or external API calls.
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if(url.hostname==="api.nyxos.shop" && route.request().method()==="POST"){
      const req=route.request(), payload=req.postDataJSON();
      requests.push([url.pathname,payload.model,req.headers()["authorization"]==="Bearer mock-planner-new"]);
      if(payload.model==="claude-haiku-5-5"){
        return route.fulfill({status:403,json:{error:{message:"Specific routing is not available at this time. request_id: private"}}});
      }
      return route.fulfill({json:{choices:[{message:{content:JSON.stringify({editor:"blender",mode:"create",skills:["blender-modeler"],plan:{goal:"Самолёт"}})}}]}});
    }
    const root = {"studio.test":"desktop/web", "web.test":"dist"}[url.hostname];
    if (!root || url.protocol !== "http:") return route.abort();
    return route.fulfill({path:path.resolve(root, url.pathname.slice(1) || "index.html")});
  });
  await page.addInitScript(() => {
    if (location.hostname !== "studio.test") return;
    const project = "sample";
    const tasks = [{project, title:"Тест", rev:1, state:"active", ts:Date.now()*1e6}];
    window.__TAURI__ = {event:{listen:async()=>()=>{}},core:{invoke:async(_,{query:q})=>{
      switch(q.action) {
        case "status": return {
          active:true,address:"http://localhost",uv:true,port:7111,events:[],
          options:{tunnel:"none",port:7111,unity:5452,blender:8322,auto:false},
          editors:{blender:{status:"ready",count:2},unity:{status:"offline",count:0}},
          monitor:{events:[],runs:[]}
        };
        case "projects": case "activity": return tasks;
        case "dialog": return {
          id:project, data:{state:"active",task:"Тест",spec:{history:true}},
          timeline:[],pending:[],messages:[1,2].map(seq=>({
            seq,kind:"image",body:"renders/view"+seq+".png",created:Date.now()/1000
          }))
        };
        case "preview": return {image:"data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="};
        case "updates": return {portable:true,state:"current"};
        case "nyx_read": return window.sharedKey||"mock-planner-original";
        case "find_history": return [{path:"D:/Old/Workspace",count:2,title:"Восстановление",modified:1700000000000}];
        case "skills": return ["unity-ui","blender-camera-framing"];
        case "pick": return ["D:/first.png","D:/second.png"];
        case "import": window.added=q; return [];
        case "task": window.copied=q.text; return true;
        default: return [];
      }
    }}};
  });
  const click = (name, root=page) => root.getByRole("button",{name,exact:true}).click();
  const nav = name => click(name,page.locator("aside"));
  const text = page.getByLabel("Задача",{exact:true});
  await page.goto("http://studio.test/");
  await nav("Новая задача");
  await text.fill("Модель самолёта");
  await page.locator(".nt-clear").click();
  await click("Вернуть текст");
  assert.equal(await text.inputValue(),"Модель самолёта");
  const box = await page.locator(".nt-actions button").first().boundingBox();
  assert(box && box.y + box.height <= 640,"Copy is below the fold");
  await text.press("Control+Enter");
  await page.waitForFunction(()=>window.copied?.includes("Модель самолёта"));
  await click("Haiku 5.5");
  await click("Подобрать через ИИ");
  await page.getByText(/Nyxos не может направить запрос/).waitFor();
  assert.equal(requests.length,1);
  await click("Продолжить без ИИ");
  await click("GLM 5.3 Flash");
  await page.evaluate(()=>window.sharedKey="mock-planner-new");
  await click("Подобрать через ИИ");
  await page.getByText("Подбор завершён",{exact:true}).waitFor();
  assert.deepEqual(requests[1],["/v1/chat/completions","glm-5.3-flash",true]);
  await nav("Мои работы");
  await click("Найти прежние работы");
  await page.locator(".history-choices button").first().click();
  await page.getByText(/Для переключения остановите мост/).waitFor();
  await nav("Диалог");
  await page.locator(".dm-thumb").first().click();
  await page.keyboard.press("ArrowRight");
  await page.locator('.dm-viewer img[alt*="view2"]').waitFor();
  await page.keyboard.press("Escape");
  await page.locator(".dm-viewer").waitFor({state:"detached"});
  await nav("Файлы");
  await click("Выбрать файлы");
  await page.locator(".import-names button").first().click();
  await page.locator(".import-review select").selectOption("assets");
  await click("Добавить");
  await page.waitForFunction(()=>!!window.added);
  const added=await page.evaluate(()=>window.added);
  assert.deepEqual(added.paths,["D:/second.png"]);
  assert.equal(added.group,"assets");
  assert.equal(added.unique,true);
  await nav("Скиллы");
  await click("Unity");
  assert.equal(await page.locator(".list button").count(),1);
  await nav("Настройки");
  await click("Хранение и вид",page.locator(".pref-switch"));
  await click("Светлое");
  await page.locator('html[data-theme="light"]').waitFor();
  await click("Обновления",page.locator(".pref-switch"));
  await page.locator(".studio-update").waitFor();
  await page.goto("http://web.test/");
  await page.setViewportSize({width:360,height:720});
  await text.fill("Тест");
  await page.locator("#nt-connect").fill("https://example.test#abcdefghijklmnop12345");
  await click("Просмотр");
  assert(!(await page.locator(".nt-preview pre").innerText()).includes("abcdefghijklmnop"));
  await page.keyboard.press("Escape");
  await click("Выбрать профиль");
  for (const width of [320,360,540,700,880,1024,1180,1440]) {
    await page.setViewportSize({width,height:800});
    assert(await page.locator(".topbar").evaluate(el=>el.scrollWidth<=el.clientWidth+1),"Header width "+width);
  }
  await click("← К задаче");
  assert.equal(await text.inputValue(),"Тест");
  assert.deepEqual(errors,[]);
  console.log("Studio and web UI smoke OK");
}

(async()=>{
  const browser = await chromium.launch({channel:process.env.UI_BROWSER || "msedge"});
  try { await check(browser) } finally { await browser.close() }
})().catch(error=>{console.error(error);process.exitCode=1});

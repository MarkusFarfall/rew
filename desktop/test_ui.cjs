// Run from the repository root after building both frontends. Requires playwright-core and Edge.
const {chromium} = require("playwright-core");
const assert = require("node:assert/strict");
const path = require("node:path");
const air=process.env.STUDIO_AIR_URL
if(air)assert(/^http:\/\/127\.0\.0\.1:\d{4,5}$/.test(air))

async function check(browser) {
  const page = await browser.newPage({viewport:{width:900,height:640}});
  page.setDefaultTimeout(15000);
  const errors = [];
  const requests = [];
  page.on("pageerror", e => {console.error(e.message);errors.push(e.message)});
  // Local fixtures only. No desktop commands or external API calls.
  await page.route("**/*", route => {
    const url = new URL(route.request().url());
    if(url.hostname==="api.nyxos.shop"){
      requests.push(url.pathname);
      return route.abort();
    }
    if(air&&url.origin===air)return route.continue()
    if(url.origin==="http://127.0.0.1:49123")return route.fulfill({contentType:"text/html",body:'<button onclick="this.textContent=42">Demo</button>'})
    const root = {"studio.test":process.env.STUDIO_UI_TEST_ROOT||"desktop/web", "web.test":"dist"}[url.hostname];
    if (!root || url.protocol !== "http:") return route.abort();
    return route.fulfill({path:path.resolve(root, url.pathname.slice(1) || "index.html")});
  });
  await page.addInitScript((air) => {
    if (location.hostname !== "studio.test") return;
    // A truncated preference used to unmount the entire application on startup.
    localStorage.setItem("seenTasks","{");
    const save=Storage.prototype.setItem;
    Storage.prototype.setItem=function(key,value){
      if(key==="seenTasks")throw new DOMException("Full","QuotaExceededError");
      return save.call(this,key,value);
    };
    const project = "sample";
    const tasks = [{project, title:"Тест", rev:1, state:"active", ts:Date.now()*1e6}];
    window.__TAURI__ = {event:{listen:async()=>()=>{}},core:{invoke:async(_,{query:q})=>{
      switch(q.action) {
        case "status":
          if(window.invalidCard===false)window.receivedHealthyStatus=true;
          return {
          storageError:window.invalidCard?{broken:true}:null,
          active:!window.mockStopped,address:"http://localhost",uv:true,port:7111,events:[],
          options:{tunnel:"none",port:7111,unity:5452,blender:8322,auto:false},
          editors:{blender:{status:"ready",count:2},unity:{status:"offline",count:0}},
          monitor:{detached:window.boundAgain?[]:['Blender'],events:[{id:12,title:"Истёкшее сообщение",kind:"reply",at:Date.now()/1000-150}],renders:window.render?[{id:"job-0123456789abcdef",state:"running",total:17,done:8,camera:"Side"}]:[],runs:window.quiet?[{task:project,seconds:540,busy:false,warning:"quiet",warningAge:240}]:[{task:project,seconds:6800,busy:false,warning:""}]}
        };
        case "files": return [{group:"renders/Кадры/Ночь",name:"nested.png",modified:Date.now()/1000,size:400}];
        case "executor":
          if(q.op==="history")return [window.executorJob]
          if(q.op==="start"){
            window.executorStart=q
            window.executorJob={id:"local",task:q.task,model:q.model,state:"question",note:"Какой цвет?",used:1,limit:q.limit,spent:220,held:0,checks:[]}
          }
          if(q.op==="resume")window.executorJob={...window.executorJob,state:"done",note:"Проверено",checks:[{width:390,ok:true}]}
          return {models:["claude-haiku-5-5"],busy:false,reserve:6000,job:window.executorJob}
        case "web":
          if(q.op==="grants")return window.deskTest?[{root:"D:/PRIVATE_WEB_TEST/project",edit:true,id:"web1",url:""}]:[]
          if(["liveStatus","start","liveStop"].includes(q.op))return {key:q.op}
          if(q.op==="poll"&&q.key==="start"){window.liveDemo=true;return {value:air||"http://127.0.0.1:49123"}}
          if(q.op==="poll"&&q.key==="liveStop"){window.liveDemo=false;return {value:true}}
          if(q.op==="poll"&&q.key==="liveStatus")return {value:{kind:"static",owned:!!window.liveDemo,url:window.liveDemo?(air||"http://127.0.0.1:49123"):""}}
          if(q.op==="timeline"||q.op==="undo"||q.op==="snapshot"||q.op==="preview")return {key:q.op}
          if(q.op==="poll"&&q.key==="timeline")return {value:[{id:"screen1",ts:1770000000,kind:"check",shot:true,viewport:[1440,900],state:"done",ok:true,files:[]},{id:"fix1",ts:1770000000,kind:"apply",files:["src/main.js"],state:"done"}]}
          if(q.op==="poll"&&q.key==="undo"){window.undone=true;return {value:{restored:true}}}
          if(q.op==="poll"&&["preview","snapshot"].includes(q.key))return {value:{image:window.qaShots?.[q.key]||"iVBORw0KGgoAAAANSUhEUgAAAAEAAAABCAQAAAC1HAwCAAAAC0lEQVR42mP8/x8AAwMCAO+/a3cAAAAASUVORK5CYII=",report:{viewport:q.key==="snapshot"?[1440,900]:[390,844],issues:[],performance:{scene:{triangles:36500,calls:45}}}}}
          if(q.op==="new"||q.op==="empty")return {key:q.op}
          if(q.op==="poll")return {value:{root:"D:/PRIVATE_WEB_TEST/project",stack:["HTML"]}}
          throw Error("Unexpected Web request")
        case "pick_babylon":return "D:/Пример/project.bjseditor";
        case "babylon_configure":window.connector=q;return q.path;
        case "alerts": window.alarm=q;return true;
        case "tone_preview":window.preview=q.tone;return true;
        case "signals":return {items:{},durations:{}};
        case "import_bytes":return "references/clipboard.png";
        case "copy":window.copied=q.text;return true;
        case "continuation":
        case "load":return {rev:1,data:{task:"Проверка",state:"active",files:[],next:"Проверь экспорт",spec:{engine:"blender",task:"Проверка",mode:"edit",history:true,hints:{skills:[]},guides:[]}}};
        case "history":return [{rev:1,ts:Date.now()*1e6,state:"active"}];
        case "rename_work":window.renamed=q.title;return q.title;
        case "projects": case "activity": return tasks;
        case "summary": return {recovery:{scans:{unity:{at:Date.now()*1e6,checked:4,total:1,partial:["scroll-view"],inspect:[[1,"ui-outside","ShopBuy","ShopCanvas",42]]}},files:[{path:"D:\\Work\\StudioRecovery\\auto-after-example.blend",bytes:1200,modified:Date.now()*1e6},{path:"D:\\Work\\scene.blend",bytes:1024,modified:Date.now()*1e6}], render_ids:["job-0123456789abcdef"]}};
        case "critic": {
          if(q.op==="applyDefaults"){
            if(window.rejectSave)throw Error("Сохранение отменено");
            window.lastApply=q;
            if(q.include){window.reviewPrefs=q.options;window.linked=true}
            return 1;
          }
          if(q.check)window.retryRequest=q;
          if(q.focusNote!==undefined)window.focusNote=q.focusNote;
          if(q.prefs)window.reviewPrefs=q.prefs;
          if(q.do==="reopen")window.reopened=q.remark;
          const frames=Array.from({length:24},(_,n)=>({name:"renders/frame"+n+".png",role:"result",selected:true,remarks:[]}));
          return {linked:!!window.linked,technical:{unity:{scene:"Shop",revision:3,mode:"Edit",objects:9,checked:2,total:2,partial:["scroll-view"],review:[{index:1,id:"qa_unity_3_1",addressed:false}],delta:{added:1,repeated:1,absent:2},findings:[[2,"animator","Decor","",1],[1,"ui-outside","Buy","Shop",220]]},blender:{scene:"Test",revision:3,objects:22,checked:17,total:1,partial:["dense-pair"],findings:[[0,"contour","Rear panel","",7]],section:{axis:"X",at:1.5,objects:["Panel","Tire"],a:[[-50,-20,50,20]],b:[[-30,30,30,-30]]}}},focus:{profile:"Автомобили",rule:"Сверить узлы",note:window.focusNote||""},evidence:{features:["Посадка запаски"]},prefs:{mode:"auto",model:"glm-5.3-flash",budget:100000,auto_send:true,...window.reviewPrefs},active:true,
            coverage:{stage:"v6",rev:24,expected:17,submitted:8,matching:8,described:8,missing:9},selected:24,references:0,spent:2000,idle:null,remarks:[],frames,
            status:{busy:false,text:"Проверка не удалась · кадров в запросе 16",error:"Ошибка сети",new:0},
            history:[{id:123,state:"error",created:Date.now()/1000,stage:"Финал",frames:16,names:frames.slice(8).map(f=>f.name),cost:2000,summary:"",note:"Ошибка сети",answer:""}]};
        }
        case "dialog":
          if(q.binding)window.portBinding=q.binding;
          return {
          bindings:[], changes:{files:[],images:0,jobs:[{id:"job-test",tool:"blender.read",status:"returned"}]},
          id:project, data:{state:"active",task:"Тест",spec:{history:true}},
          critic:{open:0,disputed:window.reopened?0:1,busy:false,disputes:window.reopened?[]:[{id:7,text:"Щель в столе",reason:"Проверено снизу"}]},
          renders:[{state:"running",age:2,camera:"Стол",done:2,total:5,id:"job-123456789abcdef0"}],
          continuity:{plan_review:[{id:"transition",title:"После загрузки",test:"Сверить баланс до нового ввода"}],criteria:[
              {id:"transition",title:"Загрузка",test:"Сохранение",state:"open",comparisons:[{label:"Баланс",expected:80,actual:60,match:false}]},{id:"behavior",title:"Поведение",test:"Проверить повторный вход",state:"open",evidence:"Первая попытка"},
              {id:"ui",title:"Интерфейс",test:"Сверить окно",state:"open",evidence:"Обрезка при 950 px"}],
              rethink:["ui"],attempts:[{id:"ui",previous:"Обрезка при 900 px",current:"Обрезка при 950 px"}],
              similar:"v1 → v2 → v3",total:3,done:1,open:["Открывание двери"],blocked:[],removed:[],no_evidence:[],repeated:false,
              unanswered:[],uncertain:[],verified:"Модель готова",next:"Проверить открывание двери",unlinked:[{id:"r2",text:"Проверить окно"}]},
          timeline:[],pending:[],messages:[1,2].map(seq=>({
            seq,kind:"image",body:"renders/view"+seq+".png",created:Date.now()/1000
          }))
        };
        case "preview": return {image:"data:image/gif;base64,R0lGODlhAQABAAD/ACwAAAAAAQABAAACADs="};
        case "updates": return {portable:true,state:"current",current:"7.4.1",rollback:"6.9.2"};
        case "upgrade": window.rollbackTest=q;throw new Error("Тест остановки отката");
        case "quality_memory":return {tasks:1,calls:3,topics:{"Свет":2}};
        case "nyx_api": {
          if(q.op==="diagnose")return {ticket:"probe"};
          if(q.op==="poll"&&q.ticket==="probe")return {data:{report:"Windows — Доступен (401 без ключа)"}};
          if(q.op==="plan"){window.plan=q.body;return {ticket:"ticket"}}
          if(q.op==="poll")return window.plan.model==="claude-haiku-5-5"
            ? {error:"Nyxos не может направить запрос к модели (HTTP 403)."}
            : {data:{route:"v3",content:[{type:"text",text:JSON.stringify({editor:"blender",mode:"create",skills:["blender-modeler"],production:{text:"Verify the aircraft profile before detailing. ".repeat(4),checks:"Compare silhouette against side and front references."},plan:{goal:"Самолёт",checks:"Проверить силуэт"}})}]}};
          if(q.op==="configure")window.configured=q;
          if(localStorage.getItem("fakeOffline"))return {slots:{v2:"empty",v3:"empty",legacy:"empty"},backup:false,events:[],routes:{}};
          return {slots:{v2:"saved",v3:"session",legacy:"empty"},backup:!!window.configured?.backup,events:[],
            routes:{"claude-haiku-5-5":["v2"],"glm-5.3-flash":["v3"]}};
        }
        case "find_history": return [{path:"D:/Old/Workspace",count:2,title:"Восстановление",modified:1700000000000}];
        case "skills": return ["unity-ui","blender-camera-framing"];
        case "pick": return ["D:/first.png","D:/second.png"];
        case "import": window.added=q; return [];
        case "task_preview": return "Проверка плана\n";
        case "task": window.taskSpec=q.spec;window.criticDefaults=q.criticDefaults; window.copied=q.text; return true;
        default: return [];
      }
    }}};
  },air);
  const click = (name, root=page) => root.getByRole("button",{name,exact:true}).click();
  const nav = name => click(name,page.locator("aside"));
  const text = page.getByLabel("Задача",{exact:true});
  await page.goto("http://studio.test/");
  const detached = page.getByText("Blender · Запросы вне истории",{exact:true});
  await detached.waitFor();
  // A render failure must leave navigation mounted and allow an in-place retry.
  await page.evaluate(()=>{window.invalidCard=true});
  const retry=page.getByRole("button",{name:"Повторить загрузку",exact:true});
  await retry.waitFor();
  assert.equal(await page.locator("aside").count(),1);
  await page.evaluate(()=>{window.invalidCard=false});
  await page.waitForFunction(()=>window.receivedHealthyStatus);
  await retry.click();
  await detached.waitFor();
  await page.evaluate(()=>{ window.boundAgain=true; });
  await detached.waitFor({state:"detached"});
  await nav("Новая задача");
  await text.fill("Создай стол в Blender")
  const commit=page.locator(".nt-commit").getByRole("button",{name:"Скопировать задание",exact:true})
  await commit.click()
  await page.waitForFunction(()=>window.taskSpec&&!window.taskSpec.webProject)
  await click("Web и Three.js",page.locator(".task-mode"))
  assert.equal(await text.inputValue(),"")
  await text.fill("Создай сайт")
  assert(await commit.isDisabled())
  await text.press("Control+Enter")
  assert(!await page.evaluate(()=>window.taskSpec.webProject))
  const wp=page.locator(".wp")
  await click("Новый проект для агента",wp)
  await wp.getByLabel("Автономная разработка").waitFor()
  assert(await wp.getByLabel("Автономная разработка").isChecked())
  await text.fill("")
  const shelf=page.locator(".guide-shelf")
  await shelf.locator(":scope > summary").click()
  await shelf.getByText("Сжатие текстур для мобильных GPU",{exact:false}).last().click()
  await click("Вставить пример",shelf)
  assert((await text.inputValue()).includes("KTX2"))
  await commit.click()
  await page.waitForFunction(()=>window.taskSpec?.guides?.includes("web-ktx2")&&window.copied.includes("транскодеру"))
  await text.fill("")
  await shelf.getByText("Сжатие текстур для мобильных GPU",{exact:false}).last().click()
  await shelf.getByText("3D-конфигуратор товара",{exact:false}).last().click()
  await click("Вставить пример",shelf)
  assert((await text.inputValue()).includes("React Three Fiber"))
  await commit.click()
  await page.waitForFunction(()=>window.taskSpec?.webProject?.environment && window.taskSpec.webProject.commands && window.taskSpec.guides.includes("web-fiber-config"))
  assert(await page.evaluate(()=>window.taskSpec.webProject.build&&window.taskSpec.webProject.input&&window.taskSpec.guides.includes("web-fiber-config")&&window.copied.includes("web deps")&&window.copied.includes("Изолируй материалы")))
  await page.evaluate(()=>window.liveDemo=true)
  const automatic=page.frameLocator(".wp iframe")
  if(air){
    await automatic.locator('#view[data-progress="0"]').waitFor()
    await automatic.locator("#on").click()
    await automatic.locator('#view[data-power="true"]').waitFor()
    console.log("AirLab automatic preview OK")
  }else{
    await automatic.getByText("Demo").click()
    await automatic.getByText("42").waitFor()
  }
  await click("Скрыть сайт",wp)
  await page.evaluate(()=>window.liveDemo=false)
  assert((await shelf.locator(":scope > summary").innerText()).includes("Авто"))
  await shelf.getByRole("button",{name:"Закрепить",exact:true}).click()
  await text.fill("мне надо веб проект лютый красивый с анимациями и т.д. , так же надо сделать уникальный дизайн, интегрировать три джс, и использовать блендер для создания реалитсичных моделей.  так же сделай модель в блендере очень реалистичную кондиционера, и сделай ему анимации и взрыв схему, и реальные звуки. так же интегрируй в три джс это все чтобы отлично работало и добавь персонажа анимировано тудаже.")
  const outcomes=page.locator(".nt-requirements")
  await outcomes.getByText("В задании · 7 из 8 требований").waitFor()
  await outcomes.getByRole("button",{name:"Подключить Blender к задаче"}).click()
  await outcomes.getByText("В задании · 8 из 8 требований").waitFor()
  const explode=shelf.getByLabel("Взрыв-схема и обратная сборка",{exact:true})
  assert(await explode.isChecked())
  await explode.uncheck()
  assert(!await explode.isChecked())
  await click("Сбросить выбор",shelf)
  assert(await explode.isChecked())
  await click("Только выбранные",shelf)
  await wp.getByLabel(/Создать или доработать модели/).uncheck()
  assert.equal(await explode.count(),0)
  await wp.getByLabel(/Создать или доработать модели/).check()
  assert(await explode.isChecked())
  await click("Авто",shelf)
  await commit.click()
  await page.waitForFunction(()=>window.taskSpec?.outcomes?.length===8)
  assert(await page.evaluate(()=>window.copied.includes("project-air")&&window.copied.includes("Verify recording sources")&&window.taskSpec.guides.includes("explode")))
  await wp.getByLabel(/Создать или доработать модели/).uncheck()
  await shelf.locator(":scope > summary").click()
  await click("Отсоединить",wp)
  await click("Новый HTML",wp)
  await wp.getByText("D:/PRIVATE_WEB_TEST/project").waitFor()
  await wp.getByLabel(/Создать или доработать модели/).check()
  await text.fill("Сделай сайт с моделью из Blender")
  await page.locator(".nt-commit").getByRole("button",{name:"Скопировать задание",exact:true}).click()
  await page.waitForFunction(()=>window.taskSpec?.webProject?.blender&&window.taskSpec.task==="Сделай сайт с моделью из Blender")
  const webText=await page.evaluate(()=>window.copied)
  const kit="mcp-agent-v12.28.zip"
  const kitBytes=require("node:fs").readFileSync(path.join(__dirname,"binaries","agent",kit))
  const digest=require("node:crypto").createHash("sha256").update(kitBytes).digest("hex")
  assert(webText.includes(digest) && webText.includes("studio-v7.4.1/"+kit),"Web prompt release URL and digest")
  assert(webText.includes("web overview") && webText.includes("mcp-agent-v12.28.zip") && !webText.includes("PRIVATE_WEB_TEST") && !webText.includes("__STUDIO_WEB_SHA__"))
  assert.equal(await page.evaluate(()=>document.documentElement.scrollWidth<=innerWidth),true)
  const shots=process.env.STUDIO_WEB_SHOTS
  await page.evaluate(images=>{window.deskTest=true;window.qaShots=images},shots?Object.fromEntries(["snapshot","preview"].map(k=>[k,require("node:fs").readFileSync(path.join(shots,k+".png")).toString("base64")])):null)
  await nav("Web-проекты")
  const runner=page.locator("details.wp").filter({hasText:"Встроенный исполнитель"})
  await runner.locator(":scope > summary").click()
  await runner.getByLabel("Задание исполнителю").fill("Сайт для теста")
  await runner.getByLabel("Модель исполнителя").selectOption("claude-haiku-5-5")
  const createSite=runner.getByRole("button",{name:"Создать и проверить сайт"})
  assert(await createSite.isDisabled())
  await runner.getByRole("checkbox").check()
  await createSite.click()
  await runner.getByPlaceholder("Ваш ответ без секретов").fill("синий")
  await click("Продолжить",runner)
  await runner.getByText(/390 px ✓/).waitFor()
  assert(await page.evaluate(()=>window.executorStart.consent&&window.executorStart.limit===3))
  await click("История запусков",runner)
  await runner.getByLabel("Диалог для отчёта").waitFor()
  await click("Скрыть историю",runner)
  await runner.getByRole("combobox",{name:/Режим/}).selectOption("web")
  await runner.getByLabel("Файл проекта").waitFor()
  await runner.getByRole("combobox",{name:/Режим/}).selectOption("blender")
  await runner.getByRole("button",{name:"Проверить сцену"}).waitFor()
  await runner.locator(":scope > summary").click()
  await page.locator(".wd-stats").waitFor()
  await click("Запустить сервер",page.locator(".wl"))
  const liveFrame=page.frameLocator('iframe[title="Живой сайт"]')
  if(air){
    await liveFrame.locator('#view[data-progress="0"]').waitFor()
    await liveFrame.locator("#open").click()
    await liveFrame.locator('#view[data-progress="100"]').waitFor()
    console.log("AirLab interaction inside Studio iframe OK")
  }else{
    await liveFrame.getByText("Demo").click()
    await liveFrame.getByText("42").waitFor()
  }
  await click("Развернуть сайт",page.locator(".wl"))
  await click("Свернуть сайт",page.locator(".wl"))
  await click("Остановить сервер",page.locator(".wl"))
  await page.locator(".wd-stats").waitFor()
  await click("Сравнить с другим кадром")
  assert.equal(await page.locator(".wd-pane .wd-gallery img").count(),1)
  await click("1440 × 900 · screen1")
  await page.locator(".wd-tools button[title='390 × 844']:enabled").waitFor()
  assert.equal(await page.locator(".wd-pane .wd-gallery img").count(),1)
  await click("390",page.locator(".wd"))
  await page.getByText(/Локально ·/).first().waitFor()
  await click("Развернуть снимки")
  assert.equal(await page.locator("dialog.wd-modal img").count(),2)
  await page.keyboard.press("Escape")
  for(const width of [900,1180,1920]){
    await page.setViewportSize({width,height:width===900?640:900})
    assert(await page.locator(".wd").evaluate(el=>el.scrollWidth<=el.clientWidth+1))
    await page.locator(".wd").evaluate(el=>el.scrollIntoView({block:"start"}))
    if(shots)await page.screenshot({path:path.join(shots,"webdesk-"+width+".png")})
  }
  await page.setViewportSize({width:900,height:640})
  await click("Отменить правку")
  await click("Отмена",page.locator(".wd-confirm"))
  assert(!await page.evaluate(()=>window.undone))
  await click("Отменить правку")
  await click("Откатить")
  await page.waitForFunction(()=>window.undone)
  await page.evaluate(()=>window.deskTest=false)
  await nav("Диалог")
  await nav("Новая задача")
  assert.equal(await text.inputValue(),"Создай стол в Blender")
  await page.getByLabel("Редакторы",{exact:true}).selectOption("blender")
  await commit.click()
  await page.waitForFunction(()=>window.taskSpec.engine==="blender"&&!window.taskSpec.webProject)
  assert(await page.evaluate(()=>window.copied.includes("Создай стол")&&!window.copied.includes("MCP-WEB-V1")&&!window.copied.includes("web overview")))
  await page.getByLabel("Редакторы",{exact:true}).selectOption("auto")
  await click("Web и Three.js",page.locator(".task-mode"))
  assert.equal(await text.inputValue(),"Сделай сайт с моделью из Blender")
  await click("Отсоединить",wp)
  await click("Редакторы",page.locator(".task-mode"))
  await text.fill("")
  const defaults = page.locator(".review-defaults");
  const hint=page.locator(".rd-hint");
  await hint.getByText(/Критик · авто · до .0.10/).waitFor();
  await text.fill("Черновик для критика");
  await hint.click();
  assert.equal(await defaults.getByRole("button",{name:"Авто",exact:true}).getAttribute("aria-pressed"),"true");
  await defaults.getByRole("button",{name:/GLM/}).click();
  await defaults.getByLabel("Лимит на задачу").fill("11");
  assert(await defaults.getByText("Сохранить",{exact:true}).isDisabled());
  await defaults.getByLabel("Лимит на задачу").fill("0,05");
  await defaults.getByText("Дополнительные параметры").click();
  for(const name of ["Принимать референсы агента","Подбирать кадры из папки renders","Сравнивать версии","Передавать замечания агенту"])
    assert(await defaults.getByLabel(name,{exact:true}).isChecked());
  assert(!(await defaults.getByLabel("Разрешить платный повтор",{exact:true}).isChecked()));
  await click("Выкл",defaults);
  await click("Сохранить",defaults);
  await click("К созданию задачи",defaults);
  assert.equal(await text.inputValue(),"Черновик для критика");
  await page.reload();
  await nav("Новая задача");
  await hint.getByText(/Критик · выключен/).click();
  await click("Авто",defaults);
  await click("Сохранить",defaults);
  await click("К созданию задачи",defaults);
  await hint.getByText(/Критик · авто · до .0.05/).waitFor();
  await text.fill("Текст из буфера");
  await text.press("Control+a");
  await text.press("Control+c");
  await text.fill("");
  await text.press("Control+v");
  await page.waitForFunction(()=>document.querySelector('textarea[aria-label="Задача"]').value==="Текст из буфера");
  await text.fill("");
  await text.evaluate(el=>{
    const data=new DataTransfer();
    data.items.add(new File(["pixels"],"clipboard.png",{type:"image/png"}));
    el.dispatchEvent(new ClipboardEvent("paste",{clipboardData:data,bubbles:true,cancelable:true}));
  });
  await page.getByLabel("Убрать references/clipboard.png").click();
  const webSearch = page.getByLabel("Поиск референсов в сети");
  assert.equal(await webSearch.isChecked(),true);
  await page.locator("details").filter({has:webSearch}).locator("summary").click();
  await webSearch.uncheck();
  await page.reload();
  await nav("Новая задача");
  assert.equal(await webSearch.isChecked(),false);
  const advanced = page.locator("details").filter({has:webSearch}).locator("summary");
  await advanced.click();
  await webSearch.check();
  await advanced.click();
  await page.locator(".guide-shelf > summary").click();
  await page.getByLabel("Поиск промтов").fill("локти");

  await page.getByLabel("Ремонт деформаций").check();
  await page.locator(".guide-tools").getByText("Авто",{exact:true}).click();
  await page.getByLabel("Поиск промтов").fill("");
  await page.locator(".guide-shelf > summary").click();
  await text.fill("Модель самолёта");
  await page.locator(".nt-clear").click();
  await click("Вернуть текст");
  assert.equal(await text.inputValue(),"Модель самолёта");
  const box = await page.locator(".nt-actions button").first().boundingBox();
  assert(box && box.y + box.height <= 640,"Copy is below the fold");
  await text.press("Control+Enter");
  await page.waitForFunction(()=>window.copied?.includes("Модель самолёта"));
  const copySpec=async()=>{
    await page.evaluate(()=>window.copied="");
    await text.press("Control+Enter");
    await page.waitForFunction(()=>!!window.copied);
    const prompt=await page.evaluate(()=>window.copied);
    const spec=JSON.parse(prompt.split("\nTASK\n").at(-1));
    return {prompt,spec};
  };
  await advanced.click();
  const mode=page.getByLabel("Режим",{exact:true});
  await mode.selectOption("edit");
  await page.getByLabel("Самостоятельность",{exact:true}).selectOption("strict");
  await page.getByLabel("Проработка",{exact:true}).selectOption("maximum");
  await page.getByLabel("Платные сервисы для агента").check();
  const edit=await copySpec();
  for(const part of ["Strict scope","Maximum craftsmanship","recoverable backup","Paid tools allowed","External research is permitted","session begin"])
    assert(edit.prompt.includes(part),part);
  assert.equal(edit.spec.mode,"edit");
  await page.getByLabel("Сохранить результат").uncheck();
  assert.equal(await hint.count(),0);
  const memory=await copySpec();
  assert(!memory.spec.backup&&!memory.spec.save&&memory.spec.history);
  assert(!memory.prompt.includes("recoverable backup"));
  await webSearch.uncheck();
  await page.getByLabel("История и диалог").uncheck();
  const privatePass=await copySpec();
  assert(!privatePass.spec.web && !privatePass.spec.history);
  assert(privatePass.prompt.includes("No external research") && privatePass.prompt.includes("session off"));
  await webSearch.check();
  await page.getByLabel("История и диалог").check();
  await mode.selectOption("audit");
  const audit=await copySpec();
  assert(audit.prompt.includes("ТОЛЬКО АУДИТ")&&audit.prompt.includes("session off"));
  assert(!audit.spec.history&&!audit.spec.backup&&!audit.spec.save&&!audit.spec.paid);
  await mode.selectOption("auto");
  await text.fill("Только анализ проекта Unity. Ничего не изменяй.");
  assert.equal((await copySpec()).spec.mode,"audit");
  await text.fill("Модель самолёта");
  await page.getByLabel("Проработка",{exact:true}).selectOption("standard");
  await page.getByLabel("Самостоятельность",{exact:true}).selectOption("balanced");
  await page.getByLabel("Сохранить результат").check();
  await page.getByLabel("Платные сервисы для агента").uncheck();
  await advanced.click();
  await page.getByLabel("Редакторы",{exact:true}).selectOption("babylon");
  await page.getByLabel("Модели из Blender",{exact:true}).check();
  await text.press("Control+Enter");
  await page.waitForFunction(()=>window.copied?.includes('"engine":"babylon-blender"'));
  assert.deepEqual([...new Set((await page.evaluate(()=>window.copied)).match(/mcp-agent-v[\d.]+\.zip/g))],require("node:fs").readdirSync(path.join(__dirname,"binaries","agent")).filter(name=>/^mcp-agent-v[\d.]+\.zip$/.test(name)));
  assert.deepEqual(await page.evaluate(()=>window.criticDefaults),{enabled:true,model:"glm-5.3-flash",budget:50000,references:true,discover:true,compare:true,mode:"auto",auto_send:true,retry_paid:false,cadence:"balanced",role:"Авто",level:"Обычный"});
  await page.getByLabel("Также Unity").check();
  await text.press("Control+Enter");
  await page.waitForFunction(()=>window.copied?.includes('"engine":"babylon-blender-unity"'));
  await page.getByLabel("Редакторы",{exact:true}).selectOption("auto");
  await click("Haiku 5.5");
  await click("Подобрать через ИИ");
  await page.getByText(/Nyxos не может направить запрос/).waitFor();
  assert.equal(requests.length,0);
  await click("Продолжить без ИИ");
  await click("GLM 5.3 Flash");
  assert.equal(await page.locator("input[type=password]:visible").count(),0);
  await click("Подобрать через ИИ");
  const inlineCopy=page.locator(".nt-planner").getByRole("button",{name:"Скопировать задание",exact:true});
  await inlineCopy.waitFor();
  await page.evaluate(()=>window.copied="");
  await inlineCopy.click();
  await page.waitForFunction(()=>window.copied?.includes("Verify the aircraft profile"));
  const inlinePrompt=await page.evaluate(()=>window.copied);
  assert.equal(await page.evaluate(()=>window.plan.model),"glm-5.3-flash");
  const planned=await copySpec();
  assert.equal(inlinePrompt,planned.prompt);
  await click("Просмотр");
  const preview=page.locator(".nt-preview pre").filter({hasText:"Проверка плана"});
  await preview.waitFor();
  assert.equal(await preview.textContent(),"Проверка плана\n"+planned.prompt.replace("{{BRIDGE_CONNECT}}","•••"));
  assert.deepEqual(await page.evaluate(()=>JSON.parse(JSON.stringify(window.taskSpec))),planned.spec);
  await page.keyboard.press("Escape");
  assert.equal(planned.spec.mode,"create");
  assert(planned.prompt.includes("Create a separate result from scratch"));
  assert(planned.prompt.includes("Recheck its unauthenticated /health"));
  assert(planned.spec.hints.production.text.includes("Verify the aircraft profile"));
  assert.equal(requests.length,0);
  await page.evaluate(()=>window.render=true);
  const render=page.getByRole("progressbar",{name:"Кадры job-0123456789abcdef"});
  await render.waitFor();
  assert.equal(await render.getAttribute("value"),"8");
  assert.equal(await render.getAttribute("max"),"17");
  await page.evaluate(()=>window.render=false);
  await nav("Обзор");
  await render.waitFor({state:"detached"});
  assert.equal(await page.getByText("Истёкшее сообщение").count(),0);
  assert.equal(await page.getByText(/Последний запрос.*113/).count(),0);
  await nav("Новая задача");
  await click("Настроить API ↗",page.locator(".nt-planner"));
  await page.locator(".api-page").waitFor();
  assert(!/GLM 5\.4|GPT-6 Luna|GLM 5\.3(?! Flash)/.test(await page.locator(".api-page").innerText()));
  await page.getByLabel("Умный резерв").check();
  await page.waitForFunction(()=>window.configured?.backup);
  await click("Проверить сеть без ключа");
  await page.getByText("Windows — Доступен (401 без ключа)").waitFor();
  await click("Заменить",page.locator(".api-pair section").first());
  await page.getByLabel("Ключ AUTO-V2",{exact:true}).fill("placeholder-test-only");
  await click("Отмена",page.locator(".api-pair section").first());
  for(const width of [900,1280,1920]){
    await page.setViewportSize({width,height:720});
    assert(await page.locator(".api-page").evaluate(e=>e.scrollWidth<=e.clientWidth+1));
  }
  await page.setViewportSize({width:900,height:640});
  await page.keyboard.press("Control+k");
  const jump=page.getByRole("combobox",{name:"Найти в Studio"});
  await jump.fill("нет совпадений xyz");
  await page.getByText(/Совпадений нет. Попробуйте/).waitFor();
  await jump.fill("sample");
  await page.locator("#jump-items [aria-selected=true]").filter({hasText:"Тест"}).waitFor();
  await jump.press("Escape");
  await click("Быстрый поиск");
  await jump.fill("работы");
  await jump.press("Enter");
  await page.getByRole("heading",{name:"Мои работы",exact:true}).waitFor();
  await page.locator(".work-entry button").first().click();
  await click("Продолжить в чате",page.locator(".backdrop"));
  await page.getByText("Что передано следующему агенту").waitFor();
  const resumeText=await page.evaluate(()=>window.copied);
  assert(resumeText.includes("Проверь экспорт")&&resumeText.includes("session resume sample"));
  assert.equal(JSON.parse(resumeText.split("\nTASK\n").at(-1)).paid,false);
  await click("Переименовать");
  await page.getByLabel("Название работы").fill("Вагон метро");
  await click("Сохранить",page.locator("form"));
  await page.waitForFunction(()=>window.renamed==="Вагон метро");
  await page.locator(".backdrop button[title=Закрыть]").first().click();
  await click("Найти прежние работы");
  await page.locator(".history-choices button").first().click();
  await page.getByText(/Для переключения остановите мост/).waitFor();
  await page.evaluate(()=>window.quiet=true);
  await nav("Диалог");
  await click("ИИ-задание");
  const dp=page.locator(".dp-modal");
  await dp.locator("textarea").first().fill("Поправь свет в Blender");
  await dp.getByText(/Память качества/).click();
  await click("Добавить сводку в контекст ИИ",dp);
  await click("GLM 5.3 Flash",dp);
  await click("Подобрать через ИИ",dp);
  await dp.getByText("Подбор завершён").waitFor();
  assert((await page.evaluate(()=>JSON.parse(window.plan.messages[0].content).context)).includes("пересветы"));
  await click("Вставить в диалог",dp);
  assert((await page.locator(".dm-row").locator("..").locator("textarea").first().inputValue()).includes("Поправь свет"));
  await click("ИИ-задание");
  await page.keyboard.press("Escape");
  await dp.waitFor({state:"detached"});
  assert(!await page.locator(".dm-tabs").isVisible())
  await click("Команды",page.locator(".dm-actions"))
  await page.getByLabel("Отправлять по Enter").check()
  await page.keyboard.press("Escape")
  const conversation=page.getByLabel("Сообщение агенту")
  await conversation.fill("первая")
  await conversation.press("Shift+Enter")
  assert.equal(await conversation.inputValue(),"первая\n")
  await click("Сведения о задаче")
  await page.getByText("Пауза · проверьте состояние агента",{exact:true}).waitFor();
  await page.getByText("2/5 Стол").waitFor();
  await page.getByText(/Возражение агента · #7/).click();
  await click("Вернуть в работу");
  await page.waitForFunction(()=>window.reopened===7);
  const visible=await page.locator(".continuity-actions").evaluate(el=>el.getBoundingClientRect().bottom<=el.parentElement.getBoundingClientRect().bottom);
  assert(visible,"Continuation buttons clipped");
  await click("Этапы",page.locator(".dm-tabs"));
  await page.locator(".review-boundaries summary").click();
  await page.getByText("Сверить баланс до нового ввода",{exact:false}).first().waitFor();
  await page.locator(".observed").getByText("Баланс").waitFor();
  assert((await page.locator(".observed").innerText()).includes("60"));
  await page.locator(".review-criteria summary").filter({hasText:"Поведение"}).click();
  await page.getByText("Проверить повторный вход",{exact:true}).waitFor();
  await page.locator(".review-criteria").getByText("Сменить подход").waitFor();
  await page.getByText("Раньше · Обрезка при 900 px").waitFor();
  await page.getByText("Сейчас · Обрезка при 950 px").waitFor();
  await page.getByText("v1 → v2 → v3").waitFor();
  for(const width of [900,1280,1920]){
    await page.setViewportSize({width,height:720});
    assert(await page.locator(".review-criteria").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
  }
  await page.setViewportSize({width:900,height:640});
  await click("Диагностика",page.locator(".dm-tabs"));
  await page.getByText(/Закрепить редактор за задачей/).click();
  await page.locator(".binding-row input[type=number]").first().fill("8099");
  await page.locator(".binding-row button").first().click();
  await page.waitForFunction(()=>window.portBinding?.port===8099);
  await page.getByText(/После отметки · файлов/).click();
  await page.getByText(/job-test · Получен ответ/).waitFor();
  await click("Файлы", page.locator(".dm-tabs"));
  await page.locator(".saved-progress summary").click();
  const recoveryPanel=page.locator(".saved-progress");
  await recoveryPanel.getByText(/Unity · Автопроверка/).waitFor();
  await recoveryPanel.getByText(/ShopBuy ↔ ShopCanvas/).waitFor();
  await recoveryPanel.getByText(/Страховочная копия · auto-after-example/).waitFor();
  assert(await recoveryPanel.evaluate(e=>e.scrollWidth<=e.clientWidth+2));
  await page.getByText("D:\\Work\\scene.blend",{exact:true}).waitFor();
  await page.locator(".saved-progress").getByText("scene.blend",{exact:true}).waitFor();
  await page.locator(".dm-tabs").getByRole("button",{name:/^Критик/}).click();
  await page.locator('.cr-state[data-failed="true"]').waitFor();
  const local=page.locator(".qa-local").last();
  assert.equal(await page.locator(".cr select, .cr .model-switch").count(),0);
  assert(!(await local.locator(".qa-cut").isVisible()));
  await page.getByRole("button",{name:"Настройки критика",exact:true}).click();
  await defaults.getByText(/Критерии профиля/).click();
  await defaults.getByLabel("Особые критерии").fill("Сравнить арки");
  await click("Сохранить критерии",defaults);
  await page.waitForFunction(()=>window.focusNote==="Сравнить арки");
  await click("Сохранить и подключить задачу",defaults);
  await page.waitForFunction(()=>window.lastApply?.include==="sample");
  await click("К задаче",defaults);
  const shop=local.locator("details").filter({hasText:"Unity"});
  await shop.locator("summary").click();
  await shop.getByText(/Кнопка за пределами Canvas/).waitFor();
  assert.match(await shop.locator(".qa-row").first().innerText(),/Buy/);
  assert.match(await shop.innerText(),/повторились 1/);
  await shop.locator("summary").click();
  await local.locator("summary").filter({hasText:"Blender"}).click();
  await local.getByText(/Самопересечение контура/).waitFor();
  const zoom=local.locator(".qa-cut");
  await zoom.click();
  assert.equal(await zoom.getAttribute("aria-pressed"),"true");
  assert(await local.evaluate(e=>e.scrollWidth<=e.clientWidth+2));
  await page.locator(".cr-fold>summary").filter({hasText:"Критерии и этапы"}).click();
  await page.getByText("Описано 8 из 17").waitFor();
  await page.locator(".cr-fold>summary").filter({hasText:"Кадры и референсы"}).click();
  await page.getByRole("button",{name:/Проверить этап · 8/}).waitFor();
  await page.getByRole("button",{name:/Весь выбор · 24/}).waitFor();
  await page.getByText("Посадка запаски",{exact:true}).waitFor();
  await page.getByText(/Ваши критерии · Сравнить арки/).waitFor();
  await page.getByText(/Оригинала нет|Ждём фото от агента/).waitFor();

  await page.waitForFunction(()=>window.reviewPrefs?.cadence==="balanced");

  for(const width of [900,1280,1920]){
    await page.setViewportSize({width,height:740});
    assert(await page.locator(".cr").first().evaluate(e=>e.scrollWidth<=e.clientWidth+1),"Critic overflow "+width);
  }
  await page.setViewportSize({width:900,height:640});
  await click("Повторить оставшиеся · 16 · платно");
  assert.equal(await page.evaluate(()=>window.retryRequest?.retry),123);
  await click("Диалог",page.locator(".dm-tabs"));
  if(!await page.locator(".dm-tabs").isVisible())await click("Сведения о задаче")
  await click("Сверить пункты");
  await page.getByText("r2 · Проверить окно",{exact:true}).waitFor();
  await click("Диалог",page.locator(".dm-tabs"));
  await page.getByLabel("Скрыть сводку").click();
  await page.locator(".dm-thumb").first().click();
  await page.keyboard.press("ArrowRight");
  await page.locator('.dm-viewer img[alt*="view2"]').waitFor();
  await page.keyboard.press("Escape");
  await page.locator(".dm-viewer").waitFor({state:"detached"});
  await nav("Файлы");
  await click("Рендеры");
  await page.getByText("nested.png",{exact:true}).waitFor();
  await click("Обновить · все папки");
  assert(await page.getByRole("button",{name:"Рендеры",exact:true}).evaluate(el=>el.classList.contains("chosen")));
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
  await click("Подключение",page.locator(".pref-switch"));
  await page.locator(".hub-card").filter({hasText:"Babylon.js Editor"}).locator("select").selectOption("read");
  await click("Выбрать проект",page.locator(".bjs-connect"));
  await click("Установить плагин",page.locator(".bjs-connect"));
  await page.getByText(/Плагин установлен/).waitFor();
  assert.equal(await page.evaluate(()=>window.connector.path),"D:/Пример/project.bjseditor");
  assert(await page.locator(".bjs-connect").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
  await click("Уведомления",page.locator(".pref-switch"));
  for(const width of [900,1280,1920]){
    await page.setViewportSize({width,height:900});
    await page.locator(".ntf-row").first().waitFor();
    assert.equal(await page.locator(".ntf-row").count(),12);
    assert(await page.locator(".ntf").evaluate(el=>el.scrollWidth<=el.clientWidth+1));
    if(process.env.QA_SCREEN)await page.waitForTimeout(350);
    if(process.env.QA_SCREEN)await page.screenshot({path:process.env.QA_SCREEN+width+".png"});
  }
  await page.getByRole("switch",{name:"Агент молчит"}).click();
  await page.waitForFunction(()=>window.alarm.disabled.includes("quiet"));
  await page.getByRole("switch",{name:"Агент молчит"}).click();
  await page.locator(".ntf-tabs button").nth(1).click();
  assert.equal(await page.locator(".ntf-pack button").count(),8);
  await page.locator(".ntf-pack button").first().click();
  await page.waitForFunction(()=>window.preview==="relay");
  await page.locator(".ntf-tabs button").nth(2).click();
  await page.locator(".ntf-log").waitFor();
  await click("Хранение и вид",page.locator(".pref-switch"));
  await click("Светлое");
  await page.locator('html[data-theme="light"]').waitFor();
  await click("Обновления",page.locator(".pref-switch"));
  const updates=page.locator(".studio-update")
  await updates.waitFor()
  const back=updates.getByRole("button",{name:"Вернуться к 6.9.2"})
  await back.waitFor()
  assert(await back.isDisabled())
  await page.evaluate(()=>{window.mockStopped=true;window.dispatchEvent(new Event("focus"))})
  await back.click()
  await click("Отмена",updates)
  assert(!await page.evaluate(()=>window.rollbackTest))
  await back.click()
  await click("Закрыть и откатить",updates)
  await updates.getByText(/Тест остановки отката/).waitFor()
  assert.deepEqual(await page.evaluate(()=>window.rollbackTest),{action:"upgrade",rollback:"6.9.2",confirm:true})
  await page.evaluate(()=>{
    localStorage.setItem("studio.critic.defaults.v1",JSON.stringify({enabled:false,references:false,budget:20000}));
  });
  await page.reload();
  await nav("Новая задача");
  await hint.getByText(/Критик · выключен/).click();
  await click("Авто",defaults);
  await defaults.getByText("Дополнительные параметры").click();
  assert(!(await defaults.getByLabel("Принимать референсы агента",{exact:true}).isChecked()));
  assert.equal(await defaults.getByLabel("Лимит на задачу").inputValue(),"0.02");
  await page.evaluate(()=>window.rejectSave=true);
  await click("Сохранить",defaults);
  await defaults.getByRole("alert").filter({hasText:"Сохранение отменено"}).waitFor();
  assert.equal(await page.evaluate(()=>JSON.parse(localStorage.getItem("studio.critic.defaults.v1")).enabled),false);
  await page.evaluate(()=>{
    localStorage.removeItem("studio.critic.defaults.v1");
    localStorage.setItem("fakeOffline","1");
  });
  await page.reload();
  await nav("Новая задача");
  await hint.getByText(/Критик · нужен ключ/).click();
  assert(await defaults.getByText("Сохранить",{exact:true}).isDisabled());
  await click("Выкл",defaults);
  assert(await defaults.getByText("Сохранить",{exact:true}).isEnabled());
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

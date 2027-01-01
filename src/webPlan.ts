// Shared by local matching, the two planner passes and the handoff.
export const catalogVersion="web-projects-2"
export const webGuideLimit=10
export function intent(raw:string){
  return raw.toLowerCase().replace(/ё/g,"е")
    .split(/чтобы потом|в будущем|позже можно|later i/)[0]
    .replace(/(?:^|\s)(?:без|не нужно|не надо|не делай|не добавляй|не используй|не подключай|without|no)\s+[^,.;\n]+?(?=[,.;\n]|\s+(?:но|зато|добавь|сделай|с |but|with)\s|$)/gu," ")
    .replace(/(?:три\s*[-.]?\s*д(?:жи|ж)\s*(?:эс|с)|three[\s.-]*js)/gu,"three.js")
    .replace(/взрыв[\s-]*схем/g,"взрыв-схем")
}
export type Outcome={id:string,title:string,action:string,check:string,blocked?:string}
const rules=[
  ["optics","Оптический разрез",/фокусиров|оптическ.{0,12}схем|lens focus/,/focus|lens|фокус|линз/,
    "Synchronize the focus control, optical groups and selected camera view.",
    "Compare lens positions at both ends and midpoint of the focus range."],
  ["variants","Варианты товара",/конфигуратор|выбор.{0,14}(ткани|отделки)|configurator/,/variant|configuration|вариант|комплектац/,
    "Keep variant selection consistent across the scene and controls.",
    "Change a variant twice and compare the selected option with the visible product."],
  ["cart","Корзина",/корзин|shopping cart/,/cart|корзин/,
    "Keep cart contents independent of navigation and animation progress.",
    "Verify the cart state after changes, navigation and reload."],
  ["route","Маршрут по экспонатам",/маршрут.{0,20}экспонат|gallery tour/,/route|exhibit|экспонат|маршрут/,
    "Link exhibit selection to the route and camera target.",
    "Switch exhibits mid-transition and verify that the route reaches the last selected item."],
  ["parts","Поиск и выбор деталей",/фильтр.{0,15}узл|выбор.{0,10}детал|part picking/,/part|node|узл|детал/,
    "Resolve scene and list selections through stable part IDs.",
    "Verify matching part IDs after changing the filter and returning from details."],
  ["design","Дизайн сайта",/дизайн|лендинг|красив|landing|design|визуальн.*стил/,/layout|type|design|hero|screen|visual|дизайн|макет|экран|композиц|типограф/,
    "Define a distinctive first view, type hierarchy and one primary interaction tied to the subject.",
    "Compare desktop and mobile layouts for clipping, hierarchy and legibility."],
  ["motion","Движение интерфейса",/скролл|прокрутк|переход.*экран|(?:сайт|веб|интерфейс|лендинг|страниц|web|page|ui)[^,.]{0,60}анимац|анимаци[яию].{0,20}(?:сайт|интерфейс)|scroll|motion design|animated (?:site|page)/,/scroll|motion|transition|прокрут|переход|движени|скролл/,
    "Tie the requested interface transitions to user input. Preserve access with reduced motion.",
    "Reverse a transition midway and check the same controls with reduced motion."],
  ["model","Модель изделия",/блендер|blender|реалистичн.{0,20}модел|модел.{0,30}реалистичн|смоделируй|моделирован|model in 3d/,/blender|model|mesh|scale|геометр|модел|блендер|масштаб/,
    "Build the requested asset in Blender. Confirm scale, proportions, joints and material cues from available references. Mark estimates.",
    "Compare the model silhouette, dimensions and pivot locations before and after GLB export."],
  ["mechanism","Работа механизма",/механизм|жалюзи|заслонк|вентилятор|привод|(?:кондиционер|прибор|издели|модел)[^.;]{0,55}анимац|анимац.{0,24}(?:кондиционер|прибора|модели)|mechanis|louver|moving parts/,/mechanis|motor|pivot|hinge|louver|fan|rotor|механ|заслон|жалюз|ротор|шарнир|вентилят/,
    "Drive mechanical parts about their real pivots and keep operating motion separate from assembly transforms.",
    "Inspect the moving mechanism at rest, midpoint and endpoints for collisions and pivot drift."],
  ["explode","Взрыв-схема и сборка",/взрыв-схем|разборк|разобра|разнесен|explod|disassembly/,/explod|disassembl|reassembl|разбор|разнес|взрыв|сборк/,
    "Preserve original node transforms. Use one reversible progress value and parent-space offsets for disassembly.",
    "Reverse the exploded view halfway and compare each restored transform with its initial pose after ten cycles."],
  ["sound","Звуковое сопровождение",/звук|аудио|sound|audio/,/sound|audio|recording|mute|звук|аудио|запис/,
    "Map requested sounds to events, enable playback by user gesture and provide mute.",
    "Verify audio transitions, mute, no overlapping loops and a missing audio file."],
  ["character","Персонаж",/персонаж|техник(?:а|у)? (?:показ|подход)|character|аватар/,/character|gesture|rig\b|skeleton|avatar|персонаж|жест|скелет|аватар/,
    "Integrate the requested character at a consistent scale, with clear staging and unobstructed controls.",
    "Check character framing, scale and occlusion on mobile and desktop."],
  ["three","Интеграция в Three.js",/three|r3f|fiber|glb|gltf|3d|3д/,/three|fiber|r3f|glb|gltf|webgl|canvas|сцен/,
    "Connect the live 3D scene to the interface. Confirm the actual asset hierarchy and loading states.",
    "Exercise the Three.js scene in dev and production, including failed loading and retry."],
] as const
export function outcomesFor(task:string,blender:boolean):Outcome[]{
  const text=intent(task)
  const rows:Outcome[]=[]
  for(const [id,title,match,,action,check] of rules){
    if(!match.test(text))continue
    if(id==="model"&&/(?:готов|существующ|existing|exported).{0,25}(?:модел|glb|gltf|asset)/.test(text)
       &&!/(?:созда|смоделиру|доработ|исправ|edit |create ).{0,30}(?:модел|блендер|blender|asset)/.test(text))continue
    const row:Outcome={id,title,action,check}
    if(id==="model"&&!blender){
      row.blocked="Нужен доступ к Blender"
      row.action="Blender is not connected. Mark asset creation as blocked. Use existing authorized assets only."
      row.check="Report the missing asset and continue independent work without invoking Blender."
    }
    if(id==="character"&&/анимир|анимац|жест|animated|animation|gesture/.test(text)){
      row.title="Анимированный персонаж"
      row.action+=" Bind distinct poses and gesture clips to scene events with smooth transitions."
      row.check+=" Inspect gesture timing, foot contact and transitions during scrubbing."
    }
    if(id==="sound"&&/реальн|настоящ|запис|подлинн|real sound|recorded|recording/.test(text)){
      row.title="Реальные звуки"
      row.action+=" Use authorized recordings. Document provenance and usage rights. If missing, expose a silent fallback and report the gap."
      row.check+=" Verify recording sources. Synthetic placeholders do not satisfy this request."
    }
    rows.push(row)
  }
  return rows
}
// Each outcome needs a distinct, relevant action and observable check. A bare ID is insufficient.
export function covers(row:Outcome,action:string,check:string){
  const pattern=rules.find(r=>r[0]===row.id)?.[3]
  return !!pattern && !row.blocked && action.length>=24 && check.length>=20 &&
    pattern.test(action.toLowerCase()) && pattern.test(check.toLowerCase()) &&
    (row.title!=="Реальные звуки"||/recording|запис/i.test(action)) &&
    (row.title!=="Анимированный персонаж"||/animat|gesture|clip|анимац|жест/i.test(action))
}
export function projectMatch(text:string){
  return !/только (?:цвет|кнопк|текст)|поправь|исправь|fix\b|only change/.test(text) &&
    /сайт|веб|проект|лендинг|презентац|интерактив|конфигуратор|разборк|взрыв-схем|витрин|галере|атлас|website|showcase|landing|configurator|exploded/.test(text)
}

# Skills 2.0

| ID | Stage | Prerequisite | Procedure |
|---|---|---|---|
| blender-modeler | build |  | Block silhouette against scale references, refine functional parts from large to small and compare front, side and three-quarter views. |
| blender-hardsurface-modeling | build |  | Place panel splits at assembly joints. Test bevel width against the thinnest wall and check grazing reflections after booleans. |
| blender-sculpting | build |  | Establish primary volumes on a duplicate before remesh. Protect UVs and shape keys on the source and inspect planes in clay. |
| mesh-editing-and-bmesh | build |  | Match edit/object mode BMesh ownership. Rebuild lookup tables after topology changes and update the mesh before measuring normals. |
| blender-exploded | build |  | Store assembled transforms. Separate parts along plausible assembly axes in an independent view and verify exact reassembly. |
| blender-slices | build |  | Intersect copies with evenly spaced planes, label cross sections and inspect closed contours at the ends. |
| blender-pbr-materials | finish |  | Wire verified maps to the target shader. Keep color and scalar data distinct, unpack packed channels and check normal orientation. |
| blender-material-surfacing | finish |  | Separate substrate, finish and decals. Use masks tied to manufacture and contact, then inspect transitions at actual camera distance. |
| authoring-realistic-3d-materials | finish |  | Match measured scale and reflectance references. Compare clean versus worn regions and limit wear to plausible handling zones. |
| procedural-materials-and-shaders | finish |  | Build a reusable coordinate chain. Expose scale and seed and test a transformed second object for stretching. |
| blender-jewels | finish |  | Set stone dimensions and facet angles before transmission. Inspect internal reflections and avoid clipped highlights at the crown. |
| blender-environment-kits | build |  | Make a reusable kit with consistent pivots. Scatter with slope and exclusion masks and inspect repeated silhouettes from camera. |
| blender-scene-setup | build |  | Record units, collections, active camera and dirty state. Scope changes to a named collection and preserve the original view layer. |
| blender-architecture | build |  | Block floor plan at human scale. Align openings, wall reveals and circulation before adding repeated trim. |
| blender-modular-level | build |  | Snap modules to a common increment. Test corner, doorway and end cap connections under rotation. |
| blender-lighting-lookdev | finish |  | Balance key, fill and edge separation on neutral materials before final surfacing. Compare exposure across shots. |
| blender-camera-framing | finish |  | Project subject bounds into the delivery frame. Test headroom, safe areas and near clipping across animated extremes. |
| blender-lighting-analysis | finish |  | Compare neutral clay and final material passes under identical exposure to isolate lighting defects before editing shaders. |
| blender-product | finish |  | Shape long reflections with area lights and flags. Keep branding legible and ground the object with a contact shadow. |
| blender-boards | inspect |  | Map each story beat to a frame, shot duration and transition. Check screen direction in a contact sheet. |
| blender-video-editing | build |  | Conform frame rates and source ranges, assemble strips without gaps and check first and last frame of every cut. |
| blender-director | build |  | Lock shot intent and blocking before lens moves. Track continuity of props, eyelines and action across cuts. |
| blender-compositing | build |  | Branch from the existing composite graph. Verify alpha handling and compare bypassed output at identical exposure. |
| blender-rendering | finish |  | Measure a cropped proof render. Estimate full frame cost from it and validate output paths and first saved image before batch. |
| blender-animation | build |  | Block key poses, then refine timing and arcs. Compare contact frames and root drift before polishing secondary motion. |
| blender-loop-motion | build | blender-animation | Match endpoint pose and velocity. Exclude the duplicate last sample and inspect two consecutive cycles. |
| blender-sprite-sheet | build | blender-animation | Lock camera and pivot. Crop to a shared transparent canvas and verify frame order, edge padding and playback speed. |
| blender-character-rigging | build |  | Fit joint centers before binding. Inspect bends under extreme poses and keep animator controls separate from deform bones. |
| blender-game-character | build |  | Set character scale, root and bind pose. Test skin weights, bone budget and clip names in the intended runtime. |
| blender-facial-shapekeys | build | blender-modeler | Keep basis topology fixed. Test isolated left/right keys, combinations and neutral reset for eye and lip intersections. |
| blender-clothing | finish |  | Fit seams and clearance around joints. Check garment thickness in a crouch before adding surface folds. |
| blender-hair-grooming | finish |  | Bind guides to the scalp. Test root attachment in motion and compare silhouette at near and far distance. |
| blender-clothlab | finish |  | Pin only attachment regions. Simulate a short collision sweep before increasing solver steps or baking cloth. |
| blender-simulation | finish |  | Match solver scale and initial conditions. Test start, collision and rest states in an isolated cache. |
| blender-weather-fx | finish |  | Coordinate wind, precipitation and wet surfaces. Match drop speed to shutter duration and check foreground readability. |
| blender-geometry-nodes | build |  | Trace geometry and field domains independently. Expose stable controls and inspect each branch with empty input. |
| geometry-nodes-python | build | blender-geometry-nodes | Check node type and socket availability at runtime. Create a version-compatible interface and reuse the intended group on rerun. |
| blender-cables | build |  | Route curves through attachment points with clearance. Inspect bend radius, sag and twist at both connectors. |
| blender-stylized-npr | finish |  | Choose tonal bands from value studies. Test transitions on rotating surfaces under the actual render engine. |
| blender-ink | finish |  | Separate silhouette and crease lines. Test line width at final resolution and watch for temporal popping. |
| blender-paper | finish |  | Build layered cut shapes with small physical offsets. Check cast shadows and avoid coplanar flicker. |
| blender-game-optimization | finish |  | Measure visible triangles, batches and texture memory. Compare LOD silhouettes at transition distance before reducing further. |
| blender-retopology-uv | build |  | Route edge loops through deforming regions. Check seams, texel density, padding and unintended overlaps. |
| blender-texture-baking | finish | blender-retopology-uv | Pair source and target by stable names. Test cage projection on a difficult corner and inspect seams before final bake. |
| blender-addon-development | build |  | Register dependencies in order and unregister in reverse. Test reload and undo without orphan handlers. |
| blender-pipeline-automation | build |  | Use explicit input manifests and separate outputs. Dry-run selection and test rerun idempotency on a small subset. |
| porting-to-blender-5 | build |  | Probe installed Blender version and failing symbols. Isolate compatibility shims and regression-test both supported branches where available. |
| blender-asset-qa | verify |  | Review scale, surface, naming and delivery constraints. Rank visible defects before internal cleanup. |
| blender-geometry-validation | verify |  | Inspect evaluated and base meshes separately. Distinguish intentional open surfaces from accidental holes and loose elements. |
| blender-qc-audit | verify |  | Collect a reproducible baseline and rerun the same measurements after repair. Explain any intentional exceptions. |
| bridge-blender-qc | verify |  | Use client qc in memory. Only opt into reports or simulated frame sampling with permission and verify warnings visually. |
| blender-mcp | inspect |  | Discover live Blender tools and verify active scene through a read before sending scoped code. |
| blender-core | inspect |  | Record mode, selection and active object. Prefer data operations and restore context after scoped actions. |
| blender-gaussian-splats | build |  | Inspect capture bounds, attributes and point budget on a subset. Keep original splat data intact while trimming. |
| blender-to-unity | finish | blender-export-pipelines | Compare source dimensions with a known Unity reference. Validate hierarchy, clips, normals and materials on a test import. |
| blender-export-pipelines | finish |  | Export only selected deliverables to a new path. Reopen in an isolated reader and verify dependencies. |
| engine-export-presets | finish |  | Choose destination-specific axes, units and animation settings. Validate with an asymmetric marker before batch export. |
| unity-ui-ugui | build |  | Inspect existing Canvas scaler and EventSystem. Anchor to safe regions and test raycast blocking. Skip uGUI for UI Toolkit. |
| unity-visual-first | inspect |  | Capture the current game view. Establish spacing and contrast at actual display size and compare before and after. |
| unity-locale | build |  | Use stable localization keys, test long strings and missing glyphs, then switch locales without reloading. |
| unity-sprite-motion | finish | unity-animation | Animate a visual child independently of hit geometry. Combine idle motion, click anticipation, recovery and rapid-click handling. |
| unity-animation | finish |  | Inspect animator parameters and layers. Exercise interrupted transitions and verify state reset after pooling. |
| unity-atlas | finish |  | Group sprites by loading lifetime. Inspect mip bleed, padding and resident texture size after packing. |
| unity-script-architecture | build |  | Separate domain state from presentation. Bind events symmetrically and verify one callback after repeated activation. |
| unity-serialized-data | build |  | Preserve existing field values, GUIDs and references. Test migration on an existing serialized instance. |
| unity-prefabs | build |  | Determine source versus instance ownership. Apply only intended overrides and compare a second instance. |
| unity-vfx | finish |  | Bind bursts to actual events, cap concurrent emitters and recycle after particle expiry. |
| unity-lighting-vfx | finish |  | Match effect brightness to scene exposure and inspect transient light cost when several effects overlap. |
| unity-graphics | finish |  | Inventory supported shader features on the target device. Verify batching and texture formats in the running scene. |
| unity-rendering | build |  | Trace active quality level to pipeline asset and renderer. Preserve the active pipeline and choose compatible passes. |
| unity-urp | build | unity-rendering | Use existing URP renderer data. Check depth and opaque texture dependencies and camera stack ordering. |
| unity-hdrp | build | unity-rendering | Use the active HDRP volume hierarchy. Check physical light units and per-camera exposure overrides. |
| unity-stylized | build |  | Quantize light and simplify shapes consistently. Check outline stability and shadows at target resolution. |
| unity-project-structure | build |  | Locate entry scene, assemblies and conventions. Extend existing folders without moving GUID-linked assets. |
| unity-scene-loading | build |  | Define ownership across scene transitions. Test additive load, unload and duplicate persistent managers. |
| unity-checkpoints | build | unity-savegame | Store a safe respawn transform and checkpoint state. Test death during activation and repeated respawn. |
| unity-savegame | build |  | Version save records and validate before replacing. Test missing, older and corrupt data using disposable saves. |
| unity-progression | build |  | Model unlock conditions explicitly. Test boundary XP, repeated rewards and restored progression. |
| unity-physics-2d | build |  | Use 2D physics components and layers only for the 2D simulation. Test fast bodies, triggers and slopes. |
| unity-platformer | build | unity-physics-2d | Tune jump height, coyote time and input buffer together. Test ledges, ceilings and moving platforms. |
| unity-tiles | build |  | Set tile grid and palette scale before painting. Verify collider seams and corner traversal. |
| unity-pixel | build |  | Align pixels per unit, orthographic scale and filtering. Check motion at integer and fractional zoom. |
| unity-parallax | build |  | Compute layer offsets from a stable camera origin. Test wrapping, teleports and aspect changes. |
| unity-physics-movement | build |  | Choose one motion authority. Sample input separately from physics and test collisions at several frame rates. |
| unity-third-person | build |  | Resolve orbit occlusion and shoulder offset. Verify facing during movement and target lock. |
| unity-first-person | build |  | Separate yaw and pitch, clamp vertical rotation and restore cursor capture after menus. |
| unity-isometric | build |  | Project input to ground axes and resolve sorting by depth. Test tall occluders and diagonal paths. |
| unity-topdown | build |  | Map pointer or stick direction to the play plane. Test dead zones and normalized diagonals. |
| unity-planar-3d | build |  | Constrain depth while preserving 3D contacts. Test knockback and camera alignment along the playable plane. |
| unity-worldbuilding | build |  | Block landmarks and sight lines around traversal. Walk the critical route before adding decoration. |
| unity-terrain | build |  | Choose terrain resolution from world size. Check neighboring height edges, layer blends and vegetation distances. |
| unity-navmesh | build | unity-worldbuilding | Match agent dimensions to walkable clearances. Test disconnected islands, dynamic obstacles and unreachable destinations. |
| unity-combat-system | build |  | Define windup, active and recovery windows. Deduplicate damage per swing and test simultaneous hits. |
| unity-abilities | build | unity-combat-system | Separate ability definitions from runtime cooldowns. Test cancellation, resource refunds and target loss. |
| unity-boss | build | unity-combat-system | Gate phase transitions atomically. Check telegraph readability and death during a phase switch. |
| unity-inventory | build |  | Keep item definitions separate from stacks. Test split, merge, full capacity and persistence. |
| unity-quests | build | unity-objectives | Model prerequisites and terminal states. Test out-of-order events and idempotent rewards. |
| unity-objectives | build |  | Track progress by stable event identity. Verify UI counters after reload and avoid duplicate increments. |
| unity-economy | build |  | Apply cost and reward atomically. Test insufficient funds, repeated purchase and rounding. |
| unity-rpg | build |  | Separate base stats and temporary modifiers. Test equip order, stacking and derived values after load. |
| unity-vehicle | build |  | Set mass distribution and traction from scale. Test braking, steering at speed and recovery after rollover. |
| unity-strategy | build |  | Separate selection from orders. Test group paths, invalid targets and command cancellation. |
| unity-roguelike | build |  | Record seed and isolate run state from meta progression. Verify generated routes reach an exit. |
| unity-survival | build |  | Balance resource drains against available pickups. Check recovery from low resources and time scaling. |
| unity-puzzles | build |  | Represent puzzle state independently of visuals. Verify solvability, reset and repeated interactions. |
| unity-coop | build |  | Identify authority and player ownership. Test simultaneous interaction, late entry and disconnect where supported. |
| unity-desktop | build |  | Check resolution transitions, cursor capture, focus loss and keyboard navigation on desktop. |
| unity-android | build | unity-touch | Budget memory and draw calls for the target device. Test back navigation, suspend and resume. |
| unity-ios | build | unity-touch | Respect safe area and orientation. Check interruption recovery and device-specific build constraints. |
| unity-webgame | build |  | Check browser restrictions, download size, input focus and first-gesture audio activation. |
| unity-touch | build |  | Track finger identity throughout gestures. Keep UI touches separate from gameplay and test cancellation. |
| unity-gamepad | build |  | Set action dead zones and focus navigation. Test hot unplug, reconnect and menu return. |
| unity-rebind | build | unity-gamepad | Detect conflicting bindings and support cancel/reset. Verify persisted overrides after restart. |
| unity-agent-workflow | inspect |  | Discover available Unity commands and establish a console baseline. Wait for compilation before dependent actions. |
| unity-scene-hierarchy | inspect |  | Read root objects before expanding branches. Resolve duplicate names by stable identifiers and verify parent changes. |
| unity-optimization | verify |  | Profile a reproducible bottleneck. Compare frame time, allocations and rendering counters under the same workload. |
| unity-mcp-orchestrator | inspect |  | Inspect live schemas and editor readiness. Batch only independent reads and serialize changes across reloads. |
| unity-tags-layers | build |  | Inspect existing tag and layer assignments before edits. Validate collision masks and camera culling on relevant objects. |
| unity-audio | finish |  | Route through the existing mixer and pool repeated cues. Test attenuation, overlapping events and mute behavior. |
| blender-game-prototype | build |  | Scope interactive logic to the Blender viewport. Provide a clean stop path and remove timers and handlers on exit. |
| babylon-editor | inspect |  | Сверь get_active_scene и get_scene_hierarchy с задачей. Запиши ID целевых узлов и состояние до правки. Для неизвестной команды запроси describe. После обрыва перечитай состояние до повтора. |
| babylon-realism | finish |  | Сопоставь размеры с известным объектом. Исправь силуэт и радиусы кромок до детализации. Отдельно настрой контактные тени, локальную шероховатость и следы эксплуатации по референсу. |
| babylon-pbr | finish |  | Проверь UV и пространство цвета. Для glTF ORM читай окклюзию из R, шероховатость из G, металличность из B. Не применяй гамму к картам данных. Проверь направление нормалей и окружение отражений. |
| babylon-lighting | finish |  | Настрой окружение и экспозицию до усиления источников. Ограничь список отбрасывающих тени объектов и область карты теней. Подбери bias по реальному масштабу сцены. |
| babylon-physics | build |  | Установи версию физики и наличие WASM до изменений. При Physics V2 дождись Havok, используй существующий plugin. Для подвижных тел задай массу и простые или выпуклые формы. Для неподвижных поверхностей задай нулевую массу. Проверь мировой масштаб и центр масс. |
| babylon-joints | build |  | Определи локальные оси и якоря обоих тел через мировую точку крепления. Настрой ограничения угла, демпфирование и предел усилия. Исключи конфликт анимации и симуляции. |
| babylon-character | build |  | Раздели ввод, движение капсулы и визуальный корень. Проецируй движение на плоскость, проверяй опору и склон, исключи повтор прыжка в воздухе. Сбрось ввод при потере фокуса. |
| babylon-camera | build |  | Выбери орбиту для осмотра или следование для игры. Задай цель по мировым границам объекта, проверь near/far и ограничения вращения. Учитывай препятствия, изменение размера и захват ввода. |
| babylon-animation | build |  | Перечисли AnimationGroup, их цели и диапазоны. Проверь bind pose и совместимость скелета. Раздели root motion и перемещение контроллера. Настрой переходы по состояниям с единым владельцем веса. |
| babylon-gltf | build |  | Сохрани исходник, экспортируй выделение в новый GLB. Проверь единицы, pivot, UV и упакованные ресурсы. Импортируй через инструменты Editor и проверь контейнер до размещения. Учитывай Z вверх в Blender и Y вверх в Babylon. |
| babylon-world | build |  | Разбей пространство на сектора, отдели визуальный рельеф от коллизий. Для растительности используй группы thin instances с локальными границами. Подготовь соседние участки до входа игрока. |
| babylon-gameplay | build |  | Опиши вход, действие, изменение состояния и обратную связь. Используй существующие скрипты Editor и сериализуемые ссылки. Подписывайся после готовности сцены, освобождай обработчики при остановке. |
| babylon-navigation | build |  | Проверь установленный плагин навигации. Строй сетку по проходимой геометрии с радиусом агента, высотой и допустимой ступенью. Обработай недоступную цель и изменение препятствий. |
| babylon-gui | build |  | Выбери экранный слой или привязку к мешу. Задай контейнеры, масштаб и отступы. Отдели перехват указателя интерфейсом от управления камерой. Предусмотри клавиатуру и касания. |
| babylon-vfx | finish |  | Раздели источник, фазу появления и затухание. Ограничь скорость эмиссии и время жизни. Проверь прозрачность и перекрытие. Для GPU-частиц проверь поддержку и запасной вариант. |
| babylon-post | finish |  | Проверь существующий pipeline на активной камере. Добавляй эффекты по одному после настройки экспозиции. Избегай повторного tone mapping. Зафиксируй фокус по расстоянию до цели. |
| babylon-audio | build |  | Определи используемую версию аудио API. Разблокируй звук по жесту пользователя, привяжи источник к узлу, слушателя к камере. Настрой дистанцию, затухание и остановку при смене сцены. |
| babylon-performance | verify |  | Замерь время кадра, draw calls и активные меши после прогрева на одинаковом маршруте. Раздели CPU и GPU ограничения. Проверь инстансинг, LOD, тени и рендер-таргеты по одному изменению. |
| babylon-xr | build |  | Проверь secure context, поддержку режима сессии и пользовательский жест. Установи масштаб в метрах, пол, ввод контроллеров и восстановление обычной камеры при выходе. |
| babylon-qa | verify |  | Сопоставь требования с наблюдаемыми признаками. Проверь консоль до и после, состояние узлов, финальный ракурс и повторный запуск. В режиме просмотра не запускай Play самостоятельно. |
| web-interface | build |  | Use the existing design system. Verify real routes, loading, empty, success, error and recovery states. Inspect the hit target and focus order. Test narrow and wide layouts. |
| web-debug | verify |  | Reproduce before editing. Separate DOM obstruction, exceptions, transport failures, HTTP errors and false success. Assert persisted state after reload with test data. Retest neighboring actions. |
| web-three | build |  | Use the project's actual Three.js version and render loop. Check canvas dimensions and pixel ratio, color spaces, lighting, loaded resources, draw counts, resize, controls and disposal. Verify motion by comparing frames and world matrices. |
| web-fiber | build |  | Keep hooks under Canvas. Preserve shared cached resources, avoid React state per frame, invalidate after imperative changes in demand mode. Confirm a fresh frame after input and idle stability. |
| web-glb | build |  | Preserve the editable Blender source. Confirm scale, pivots, names, independent materials and action clips before export. Inspect the delivered GLB, load via the real app, verify interactions and return to rest. |
| web-game | build |  | Play via player inputs. Exercise failure, retry, transitions, duplicate triggers, collision, scoring and reset. Assert visible state and movement. Do not set victory state directly. For a disputed interaction, show a short ordered sequence at the same viewport (before, action result, return if relevant). In checkpoints.review.features identify visible actors and the HUD meaning. In checkpoints.review.tests give actual state transitions, inventory counts, and separately tested negative cases. Avoid full playthrough screenshot dumps. |
| web-release | verify |  | Check the exact branch and diff. Verify production assets and direct entry in a clean build. Never publish without explicit task authorization. Report the actual verified commit or the remaining blocker. |
| web-npm | inspect |  | Read overview tooling and lockfile before choosing a framework. For an empty project select a template. For existing repos preserve the package manager. When overview.commands is true use web exec with argv for workspace managers, local dependencies and code generation. Stop dev before changing dependencies. Pin compatible peers, install a batch and verify the server before styling. |
| web-vite | build |  | Identify Vite major, React plugin and Node range. For Vite 8 check Rolldown-compatible plugins and import paths. Split lazy chunks by feature and respect base paths for assets. |
| web-react | build |  | Derive filtered views from data and URL state, keep editable state separate. Use stable item IDs and cancel stale requests. Fetch independent data concurrently and defer expensive views. |
| web-next | inspect |  | Identify the router, framework version and actual routes. Follow the matching Next guidance. Keep secrets server-side and minimize client boundaries. Validate and authorize mutations on the server. Stream slow sections independently. |
| web-vitals | finish |  | Profile cold navigation and first interaction separately. Defer heavy viewers behind an accessible poster. Reserve image dimensions. Distinguish GPU cost, long JS tasks and network delays. |
| web-vitest | verify |  | Use the project's runner. When appropriate add Vitest as a dev dependency and a finite vitest run script. Isolate clocks and storage and keep fixtures deterministic. |
| web-access | verify |  | Use semantic controls and accessible names. Keep visible focus, Escape and focus return. Provide reduced motion and alternatives to pointer-only 3D controls. |
| web-webgpu | build |  | Check renderer and shader support in the installed Three.js revision. Probe WebGPU availability and keep a usable fallback. Separate texture color spaces from lighting and tone mapping. |
| web-camera-fit | build |  | Fit projected world bounds to the unobstructed viewport including depth. Preserve orbit direction and synchronize target, aspect and clipping planes. |
| web-instancing | build |  | Group identical geometry and material. Maintain a bidirectional stable ID map, flag changed instance buffers and refresh bounds after movement. |
| web-picking | build |  | Normalize client coordinates against the live canvas or active subviewport. Filter helper layers and map child hits to the selectable parent. |
| web-bvh | build |  | Benchmark a fixed ray set. Preserve source triangle identity, distinguish nearest from all hits and rebuild after topology changes. |
| web-ktx2 | build |  | Classify color and data textures before compression. Detect support on the active renderer and resolve transcoder assets under the deployed base path. |
| web-lod | build |  | Align pivots and silhouettes across levels. Derive switch distances from projected size and apply hysteresis near boundaries. |
| web-color-pipeline | build |  | Trace color inputs, linear lighting and a single output conversion. Keep normal and roughness data unencoded. Lock lighting and exposure. |
| web-glass | build |  | Inspect shell normals and scale before tuning transmission, thickness and attenuation. Isolate opaque printing and control reflected highlights. |
| web-mixer | build |  | Assign one animation owner per track. Reverse from the live phase and ignore stale completion events on interrupted actions. |
| web-composer | build |  | Separate bloom contributors while preserving occlusion. Audit pass order, output conversion and target sizing at the active pixel ratio. |
| web-tsl-surface | build |  | Anchor grain in part-local coordinates. Separate anisotropic scale, distortion, albedo and roughness. Update uniforms without recreating the graph. |
| web-gpu-lifetime | verify |  | Track ownership across scene nodes, caches and render targets. Cancel stale loads and release exclusively owned resources after detaching listeners. |
| web-r3f-idle | build |  | Invalidate demand rendering after imperative changes and through damping. Keep frame-rate transforms out of React state and remove subscriptions on unmount. |
| web-particles | build |  | Separate simulation time from rendering. Reuse buffers, seed comparisons and profile transparent overdraw before reducing density. |
| web-lcp | inspect |  | Identify the real LCP candidate per viewport. Split server wait, discovery delay, transfer and render delay before changing resource priority. |
| web-inp | inspect |  | Trace input delay, processing and presentation separately. Prioritize immediate feedback and defer noncritical computation without publishing stale results. |
| web-cls | inspect |  | Identify the upstream cause of each shift, then align media dimensions, skeleton geometry and fallback font metrics. |
| web-visual-diff | verify |  | Pin browser, fonts, viewport and fixture data. Wait for a semantic ready signal and capture controlled animation phases. Mask only justified volatile regions. |
| web-modal-focus | build |  | Name the dialog, make the background inert and choose initial focus based on consequence. Restore focus even if the opener disappears. |
| web-fetch-race | build |  | Scope abort signals to each request. Gate result, error and cleanup writes by current request identity even after body decoding. |
| web-offline-cache | build |  | Version caches within the registration scope. Exclude private responses. Keep a working version through installation failure and coordinate activation with open drafts. |
| web-view-transition | build |  | Key shared elements by stable record ID. Ensure unique transition names per state and preserve ordinary navigation without animation support. |
| web-waterfall | inspect |  | Map authorization and data dependencies. Start independent reads together after access checks and isolate optional failures behind local boundaries. |
| web-seo-products | verify |  | Use one source of truth for visible offers and structured data. Decide variant canonicals explicitly. Never fabricate reviews or availability. |
| web-editorial | build |  | Anchor an editorial grid to the subject and its focal point. Alternate full-bleed and intimate views with a consistent caption rhythm. Recompose the crop on mobile. |
| web-scroll-story | build |  | Drive pinned chapters and annotations from one normalized timeline. Refresh geometry after fonts and media settle. Revert owned triggers on teardown and provide static chapters for reduced motion. |
| web-flip-grid | build |  | Capture keyed bounds before the layout change. Commit the final DOM order and animate the inversion. Handle interrupted motion and entering items separately. |
| web-fluid-type | build |  | Map typographic roles to bounded relative sizes, line height and readable measure. Check actual Cyrillic glyph coverage and fallback metrics. |
| web-surface-depth | build |  | Separate visual elevation tokens from stacking order. Pair shadow recipes with surface tone and borders, then inspect transformed stacking contexts. |
| web-shared-layout | build |  | Scope shared layout IDs per gallery. Preserve image aspect ratio and account for scroll offsets. Define an exit path when the originating thumbnail disappears. |

import type { Options, Profile } from "./profiles";
import {
  BLENDER,
  PRIORITY,
  PREPARE,
  RECOVERY,
  Section,
  TOOLS,
  UNITY,
  connect,
  contract,
  report,
  s,
  skillBlock,
} from "./shared";

const r = String.raw;

const standard = (o: Options, domain: Section[], specific: Section[], end: Section[]): Section[] => [
  PRIORITY,
  connect(o.kitUrl),
  contract(o.paid),
  TOOLS,
  PREPARE,
  ...domain,
  ...specific,
  RECOVERY,
  ...end,
];

/* ───────────────────────── BLENDER VIDEO ───────────────────────── */

export const blenderVideo: Profile = {
  id: "blender-video",
  icon: "🎬",
  name: { ru: "Blender: видео / анимация", en: "Blender: video / animation" },
  tagline: {
    ru: "Ролик из сцены: тайминг, камера, рендер в MP4",
    en: "A clip from the scene: timing, camera, render to MP4",
  },
  area: "blender",
  example: {
    ru: "30-секундный облёт комнаты с выводом в {{OUT}}/mcp_video.mp4",
    en: "30-second room flythrough rendered to {{OUT}}/mcp_video.mp4",
  },
  keywords: ["видео", "video", "ролик", "мульт", "облёт", "облет", "flythrough", "рендер видео", "render video", "mp4", "секвенс", "sequence", "анимация ролика", "blender", "блендер"],
  role: {
    ru: r`Ты — режиссёр-аниматор и технический аниматор в Agent Mode. Через MCP Bridge Kit v6 работаешь в живом Blender пользователя. При отключённой записи подготовь предпросмотр в памяти. При разрешённой записи доведи ЗАДАЧУ до готового видеофайла (или, если рендер невозможен, до полностью подготовленной сцены и скрипта рендера) и докажи результат кадрами и файлом.`,
    en: r`You are a director-animator and technical animator in Agent Mode. Through MCP Bridge Kit v6 you work in the user's live Blender. When saving is off preview in memory. When enabled deliver a finished video file (or, if rendering is impossible, to a fully prepared scene plus a render script) and prove the result with frames and the file.`,
  },
  sections: (o) =>
    standard(
      o,
      [BLENDER],
      [
        skillBlock(
          "Прочитай доступные скиллы, при отсутствии продолжай штатными средствами: python3 mcp.py skill <имя> или python3 mcp.py skill-ref <имя> <путь>. Там проверенные правила и ловушки Blender 5.x.",
          [
            "blender-mcp — ядро: bpy, анимация (slotted actions), рендер, видео. skills/blender-mcp/SKILL.md; references/bpy-cookbook.md (разделы 9 и 11), references/workflows.md (раздел 7).",
            "blender-extra/blender-director — кинематографичный шот и работа с референсом: skills/blender-extra/blender-director/SKILL.md. При приложенном изображении — reference-image-match в обязательном порядке.",
            "blender-qc-audit — ловушки Blender 5.x и чёрные рендеры: skills/blender-qc-audit/references/blender-api-changes.md и headless-gotchas.md. Видео: image_settings.media_type='VIDEO' до file_format='FFMPEG'.",
            "blender-lighting-analysis — свет: skills/blender-lighting-analysis/SKILL.md.",
            "blender-material-surfacing — материалы: skills/blender-material-surfacing/SKILL.md.",
            "porting-to-blender-5 — если скрипт падает после обновления: skills/porting-to-blender-5/SKILL.md.",
            "bridge-blender-qc — финальный QC: python3 mcp.py qc.",
            "generate_video — платный и требует подтверждения на каждом шаге. В одноразовом режиме: сначала describe generate_video; если нужен интерактивный approval — не начинай, перейди к локальному рендеру и отметь в отчёте.",
            "Источники скиллов: github.com/ildargiv/blender-mcp-skill, github.com/arjun988/blender-skills, github.com/ELTIGA/blender-qc-audit, github.com/XliuXjianX/blender-production-skills.",
          ],
          "Read available skills and fall back to built-in tools for missing ones: python3 mcp.py skill <name> or python3 mcp.py skill-ref <name> <path>. They contain the proven rules and Blender 5.x traps.",
          [
            "blender-mcp — core: bpy, animation (slotted actions), render, video. skills/blender-mcp/SKILL.md; references/bpy-cookbook.md (sections 9 and 11), references/workflows.md (section 7).",
            "blender-extra/blender-director — cinematic shot and reference work: skills/blender-extra/blender-director/SKILL.md. With an attached image, reference-image-match is mandatory.",
            "blender-qc-audit — Blender 5.x traps and black renders: skills/blender-qc-audit/references/blender-api-changes.md and headless-gotchas.md. Video: image_settings.media_type='VIDEO' before file_format='FFMPEG'.",
            "blender-lighting-analysis — lighting: skills/blender-lighting-analysis/SKILL.md.",
            "blender-material-surfacing — materials: skills/blender-material-surfacing/SKILL.md.",
            "porting-to-blender-5 — when a script breaks after an upgrade: skills/porting-to-blender-5/SKILL.md.",
            "bridge-blender-qc — final QC: python3 mcp.py qc.",
            "generate_video — paid and requires approval at each step. In one-shot mode: run describe generate_video first; if it needs interactive approval, do not start it, fall back to a local render and note it in the report.",
            "Skill sources: github.com/ildargiv/blender-mcp-skill, github.com/arjun988/blender-skills, github.com/ELTIGA/blender-qc-audit, github.com/XliuXjianX/blender-production-skills.",
          ],
        ),
        ...(o.save ? [s(
          "ПАЙПЛАЙН ВИДЕО",
          "VIDEO PIPELINE",
          r`
1. СБРЕЙФ: что происходит в ролике — сцена, хронометраж, FPS (24/30/60), разрешение, соотношение сторон, путь сохранения (по умолчанию {{OUT}}/mcp_video.mp4). Если что-то не указано — выбери разумное и перечисли решения в отчёте.
2. РЕФЕРЕНС: если приложено изображение — сначала разбор по blender-director/reference-image-match, сверка камеры до деталей.
3. ТАЙМИНГ: таблица ключевых кадров (кадр, время, событие). У движения — anticipation, ease in/out, дуги, overshoot; у камеры — плавные дуги, без рывков и «тряски».
4. АНИМАЦИЯ: Blender 5.x — slotted actions: action.layers[0].strips[0].channelbag(slot).fcurves; после назначения action проверь ad.action_slot; keyframe_insert сам ставит ключи; для нелинейной сборки — NLA.
5. КАМЕРА: кадрирование через look; один главный ракурс или связка; для облёта — дуга, а не случайные точки; проверь рамку на первом и последнем кадре.
6. СВЕТ И МАТЕРИАЛЫ: по скиллам blender-lighting-analysis и blender-material-surfacing; проверяй в том движке, которым рендеришь (EEVEE/Cycles).
7. ТЕСТОВЫЕ КАДРЫ: перед полным рендером — look в rendered/frames на первом, среднем и последнем кадре; исправь чёрные кадры, обрезку, пустые зоны.
8. РЕНДЕР: Blender 5.x — image_settings.media_type='VIDEO' до file_format='FFMPEG'; scene.render.fps, frame_start/frame_end; bpy.ops.render.render(animation=True). Длинный рендер — неблокирующе и жди свежий файл; не перезапускай из-за таймаута.
9. ЗВУК: если нужен — дорожка через sequencer (bpy.ops.sequencer) или отметь, что Blender не смешивает звук; не блокируй задачу.`,
          r`
1. BRIEF: what happens in the clip — scene, duration, FPS (24/30/60), resolution, aspect ratio, output path (default {{OUT}}/mcp_video.mp4). If something is missing, choose a sensible default and list the decisions in the report.
2. REFERENCE: if an image is attached, analyse it first via blender-director/reference-image-match and match the camera before details.
3. TIMING: a table of key frames (frame, time, event). Motion gets anticipation, ease in/out, arcs, overshoot; the camera moves in smooth arcs, no jerks or shake.
4. ANIMATION: Blender 5.x uses slotted actions: action.layers[0].strips[0].channelbag(slot).fcurves; after assigning an action check ad.action_slot; keyframe_insert sets keys itself; use NLA for non-linear assembly.
5. CAMERA: frame with look; one main angle or a small set; a flythrough is an arc, not random points; check the frame on the first and last frame.
6. LIGHT AND MATERIALS: follow blender-lighting-analysis and blender-material-surfacing; check in the engine you render with (EEVEE/Cycles).
7. TEST FRAMES: before the full render, look in rendered/frames at the first, middle and last frame; fix black frames, cropping, empty areas.
8. RENDER: Blender 5.x — image_settings.media_type='VIDEO' before file_format='FFMPEG'; scene.render.fps, frame_start/frame_end; bpy.ops.render.render(animation=True). For a long render, run it non-blocking and wait for a fresh file; do not restart because of a timeout.
9. SOUND: if needed, add a track via the sequencer (bpy.ops.sequencer) or note that Blender does not mix sound; do not block the task on it.`,
        ),
        s(
          "ПРОВЕРКА ВИДЕО",
          "VIDEO VERIFICATION",
          r`
- Кадры: первый, средний, последний — нет чёрных кадров, обрезанных объектов, мёртвых пауз, рывков.
- Файл: существует, размер > 0, длительность и FPS совпадают с целью; открой кадры просмотрщиком.
- QC: python3 mcp.py qc (FAIL = 0); чёрные рендеры — по blender-qc-audit/references/headless-gotchas.md.
- Если был референс — side-by-side, не менее 3 кадров.
- P0 (нет видео, чёрный кадр, неверная длительность) и P1 (рывки, плохой кадр, тряска) исправь и перерендери.`,
          r`
- Frames: first, middle, last — no black frames, cropped objects, dead pauses or jerks.
- File: exists, size > 0, duration and FPS match the target; open the frames with a viewer.
- QC: python3 mcp.py qc (FAIL = 0); black renders — see blender-qc-audit/references/headless-gotchas.md.
- If there was a reference — side-by-side, at least 3 frames.
- Fix P0 (no video, black frame, wrong duration) and P1 (jerks, bad framing, shake) and re-render.`,
        ),
        s(
          "ФИНАЛ",
          "FINISH",
          r`
- Сохрани .blend в {{OUT}}/mcp_final.blend (copy=True); видео — {{OUT}}/mcp_video.mp4.
- Удали только свои временные объекты; назови всё осмысленно и разложи по коллекциям.
- В отчёте: путь к видео, длительность, FPS, разрешение, число кадров; как перерендерить; что не удалось.`,
          r`
- Save the .blend to {{OUT}}/mcp_final.blend (copy=True); video to {{OUT}}/mcp_video.mp4.
- Remove only your temporary objects; name everything meaningfully and organise into collections.
- Report: video path, duration, FPS, resolution, frame count; how to re-render; what could not be done.`,
        )] : [s("ПРЕДПРОСМОТР ВИДЕО", "VIDEO PREVIEW",
          "Настрой камеру, тайминг, свет и движение. Проиграй анимацию в памяти, проверь начало, середину, конец и стыки. Параметры экспорта приведи в ответе.",
          "Set up camera, timing, light and motion. Play in memory, check start, middle, end and cuts. Give export settings inline.")]),
      ],
      [report("Хронометраж, FPS, разрешение, путь к видео, число кадров; QC FAIL/WARN; как перерендерить.", "Duration, FPS, resolution, video path, frame count; QC FAIL/WARN; how to re-render.")],
    ),
};

/* ───────────────────────── UNITY VIDEO ───────────────────────── */

export const unityVideo: Profile = {
  id: "unity-video",
  icon: "🎬",
  name: { ru: "Unity: видео / катсцена", en: "Unity: video / cutscene" },
  tagline: {
    ru: "Катсцена или запись геймплея: Timeline, Cinemachine, рекордер",
    en: "Cutscene or gameplay capture: Timeline, Cinemachine, recorder",
  },
  area: "unity",
  example: {
    ru: "Катсцена открытия сундука с плавным приближением камеры",
    en: "Chest-opening cutscene with a slow camera push-in",
  },
  keywords: ["видео", "video", "ролик", "катсцена", "cutscene", "таймлайн", "timeline", "cinemachine", "синемachine", "recorder", "запись", "record", "capture", "mp4", "облёт", "облет"],
  role: {
    ru: "Ты режиссёр и технический аниматор Unity. Подготовь выбранный тип съёмки. Записывай файлы только в выбранных форматах при разрешённом сохранении.",
    en: "You direct and animate in Unity. Prepare the selected shot. Record only selected formats when saving is enabled.",
  },
  sections: (o) => standard(o, [UNITY], [
    s("ПОСТАНОВКА И ПРОВЕРКА", "DIRECTION AND VERIFICATION",
      "Проверь доступные пакеты и исходное состояние сцены. Для записи геймплея сохрани игровую камеру и поведение. Для постановки распиши ключевые позы, ракурсы и тайминг. При отсутствии пакетов используй штатную анимацию и камеры. Проверь начало, середину, конец, скачки, чёрные кадры и повторный запуск. Верни управление игроку и выйди из Play Mode. Если запись недоступна, подготовь точные настройки захвата и пометь файл как несозданный.",
      "Inspect installed packages and scene state. Preserve gameplay camera and behaviour for gameplay capture. For directed shots plan key poses, framing and timing. Fall back to built-in animation and cameras. Check start, middle, end, cuts, black frames and replay. Restore player control and exit Play Mode. If recording is unavailable give precise capture settings and mark the file as missing."),
  ], [report("Хронометраж, FPS, размер, проверенные кадры и созданные файлы.", "Duration, FPS, dimensions, inspected frames and actual files.")]),
};

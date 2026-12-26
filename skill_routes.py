"""Produce a shared, reviewed routing table and a compact inventory audit."""

from pathlib import Path
import json, re, zipfile, collections

routes = """
b|Форма и конструкция|модел|самол[её]т|airplane|aircraft|корабл|машин|автомоб|транспорт|техник|model|vehicle|предмет|объект|оружи|мебел|стул|робот|3d.model: modeler hardsurface-modeling sculpting mesh-editing-and-bmesh exploded slices
b|Поверхности и материалы|реализ[м]|реалист|фотореал|материал|pbr|realism|realistic|texture|текстур|краск|металл|шейдер: pbr-materials material-surfacing authoring-realistic-3d-materials procedural-materials-and-shaders jewels
b|Окружение|окружен|сцен|пейзаж|интерьер|архитектур|аэродром|город|локаци|environment|scene|terrain|level|world|лес|замок: environment-kits scene-setup architecture modular-level
b|Свет и композиция|красив|свет|рендер|сцен|lighting|render|реалист|фото|film|кино|фильм|видео: lighting-lookdev camera-framing lighting-analysis product
b|Кино и монтаж|фильм|видео|кино|ролик|синемат|монтаж|film|video|cinematic|трейлер: boards video-editing director compositing
b|Рендер|рендер|кадр|видео|фильм|film|render|video|изображени: rendering
b|Движение|аним|ожив|движен|пол[её]т|взл[её]т|летит|фильм|animation|animate|motion|film|rigging: animation loop-motion sprite-sheet
b|Персонаж и риг|персонаж|ригг|скелет|character|лицо|мимик|кости|rig\\b: character-rigging game-character facial-shapekeys
b|Одежда и волосы|одежд|волос|мех\\b|шерст|ткани|cloth|hair: clothing hair-grooming clothlab
b|Симуляции|симуляц|погод|жидкост|огонь|дожд|облак|частиц|smoke|simulation|weather: simulation weather-fx
b|Процедурная геометрия|нод|процедур|кабел|geometry nodes|procedural: geometry-nodes geometry-nodes-python cables
b|Стилизация|стилиз|мульт|бумаг|чернил|toon|stylized: stylized-npr ink paper
b|Подготовка игрового ассета|запек|ретопол|разв[её]рт|для игр|для unity|game.ready|bake|low.poly: game-optimization retopology-uv texture-baking
b|Инструменты Blender|аддон|скрипт|плагин|bpy|автоматизац|addon|python: addon-development pipeline-automation porting-to-blender-5
b|Проверка модели|провер|аудит|исправ|audit|оптимиз|ошиб|поправ|fix: asset-qa geometry-validation qc-audit bridge-blender-qc
b|Осмотр Blender|блендер|blender|сплат|splat: mcp core gaussian-splats
x|Перенос между редакторами|перене|перенос|экспорт|импорт|из blender|в unity из|fbx|glb|export|import: blender-to-unity blender-export-pipelines engine-export-presets
u|Интерфейс|интерфейс|меню|кноп|канвас|hud|\\bui\\b|ugui|canvas|interface|экран: ui-ugui visual-first locale
u|Движение спрайта|статич|изображен|спрайт|ожив|аним|ворон|sprite|animate|animation: sprite-motion animation atlas
u|События и логика|логику|клик|нажат|скрипт|логик|код|программ|click|code|input|интерактив: script-architecture serialized-data prefabs
u|Эффекты и свет|эффект|частиц|свет|vfx|шейдер|свечен|effects|lighting: vfx lighting-vfx graphics
u|Графика и пайплайн|график|материал|рендер|urp|hdrp|render|стилиз: rendering urp hdrp stylized
u|Игровой цикл|игр[ауые]|game|геймпле|прототип|уровень|игров: project-structure scene-loading checkpoints savegame progression
u|Двумерная игра|2d|2д|платформ|пиксел|тайл|platformer|pixel: physics-2d platformer tiles pixel parallax
u|Камера и управление|камер|управлен|первого лица|третьего лица|изометр|сверху|2\\.5|3d|3д|camera|third.person: physics-movement third-person first-person isometric topdown planar-3d
u|Мир и навигация|мир|terrain|окружен|ландшафт|навигац|противни|враг|navmesh|локаци: worldbuilding terrain navmesh
u|Сражения|(?:^| )бо[ейя]|способност|босс|combat|boss|стрельб: combat-system abilities boss
u|Предметы и задания|экономик|предмет|инвентар|магазин|квест|задани|quest|rpg: inventory quests objectives economy rpg
u|Жанровые механики|стратег|рогал|выживан|головолом|кооп|гонк|автомоб|машин|vehicle|puzzle|survival|rogue: vehicle strategy roguelike survival puzzles coop
u|Платформа и ввод|мобил|телефон|android|ios|webgl|геймпад|клавиш|пк\\b|touch|gamepad: desktop android ios webgame touch gamepad rebind
u|Диагностика Unity|юнити|unity|ошиб|исправ|п[оа]прав|сцен|аудит|оптимиз|audit|fix: agent-workflow scene-hierarchy optimization mcp-orchestrator tags-layers
u|Звук|музык|звук|sound|music|audio: audio
b|Прототип во вьюпорте|прототип|игр[ауые]|game: game-prototype
"""


def build():
    with zipfile.ZipFile("mcp-agent-v7.0.zip") as z:
        docs = {
            n.split("/")[-2]: z.read(n).decode("utf8", "replace")
            for n in z.namelist()
            if n.endswith("/SKILL.md")
        }
    docs["unity-mcp-orchestrator"] = docs.pop("unity-mcp")
    found = set()
    table = []
    for line in routes.strip().splitlines():
        tags, names = line.split(": ")
        editor, title, pattern = tags.split("|", 2)
        keys = [
            n if n in docs else {"u": "unity-", "b": "blender-"}[editor] + n
            for n in names.split()
        ]
        assert not found.intersection(keys)
        found.update(keys)
        table.append(
            dict(
                engine={"b": "blender", "u": "unity", "x": "transfer"}[editor],
                title=title,
                pattern=pattern.replace("\\\\", "\\"),
                skills=keys,
            )
        )
    assert found == docs.keys(), (found - docs.keys(), docs.keys() - found)
    Path("src/routes.json").write_text(
        json.dumps(table, ensure_ascii=False, indent=2) + "\n", encoding="utf8"
    )
    repeated = collections.Counter()
    for doc in docs.values():
        repeated.update(set(l.strip() for l in doc.splitlines() if len(l) > 80))
    words = {k: set(re.findall(r"\w{5,}", v.lower())) for k, v in docs.items()}
    audit = []
    for k in sorted(docs):
        similarity, neighbor = max(
            (len(words[k] & w) / max(len(words[k] | w), 1), n)
            for n, w in words.items()
            if n != k
        )
        audit.append(f"| {k} | {len(docs[k])} | {neighbor} | {similarity:.2f} |")
    Path("SKILL_AUDIT.md").write_text(
        "# Инвентаризация справочников\n\nБлижайший по лексике сосед по доле общих уникальных слов длиной от пяти символов. Сходство не доказывает взаимозаменяемость. Справочники сохранены для выборочного чтения.\n\n| Скилл | Символов | Сосед | Жаккар |\n|---|---:|---|---:|\n"
        + "\n".join(audit)
        + "\n",
        encoding="utf8",
    )
    print(len(table), len(found), len([x for x in repeated.values() if x >= 3]))


if __name__ == "__main__":
    build()

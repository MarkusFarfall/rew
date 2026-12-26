import notice from "./references/MIT.txt?raw";

const images = import.meta.glob<string>("./references/*.webp", {eager:true, import:"default", query:"?inline"});
const gallery = [
  {"key":"x3_1","title":"Свет и глубина в пейзаже EEVEE","ids":"blender lookdev architecture blender-architecture blender-video blender-rendering blender-lighting-lookdev blender-compositing blender-director","source":"https://docs.blender.org/manual/en/4.5/render/eevee/introduction.html"},
  {"key":"x1","title":"Библиотека поз и выражений лица","ids":"face animation blender-facial-shapekeys blender-animation","source":"https://docs.blender.org/manual/en/4.5/animation/armatures/posing/editing/pose_library.html"},
  {"key":"x6","title":"Монтажная шкала и просмотр ролика","ids":"blender-video-editing boards blender-boards","source":"https://docs.blender.org/manual/en/4.5/video_editing/introduction.html"},
  {"key":"x5_3","title":"Как шероховатость меняет отражения","ids":"authoring-realistic-3d-materials blender-material-surfacing blender-pbr-materials product blender-product","source":"https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html"},
  {"key":"x8_5","title":"Механическая цепь из повторяющихся звеньев","ids":"blender-hardsurface-modeling blender-modeler","source":"https://docs.blender.org/manual/en/4.5/modeling/modifiers/generate/array.html"},
  {"key":"b4","title":"Персонаж, нарисованный в Grease Pencil","ids":"ink blender-ink","source":"https://docs.blender.org/manual/en/latest/grease_pencil/introduction.html"},
  {"key":"b5_1","title":"Симуляция ткани на примере флага","ids":"clothlab blender-clothlab blender-clothing","source":"https://docs.blender.org/manual/en/latest/physics/cloth/examples.html"},
  {"key":"b8_6","title":"Объёмный профиль вдоль кривой","ids":"cables blender-cables","source":"https://docs.blender.org/manual/en/latest/modeling/curves/properties/geometry.html"},
  {"key":"b10_4","title":"Конус света и граница тени","ids":"blender-lighting-analysis","source":"https://docs.blender.org/manual/en/latest/render/lights/light_object.html"},
  {"key":"b14_1","title":"Преломление света в стекле","ids":"jewels blender-jewels","source":"https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/glass.html"},
  {"key":"b17_1","title":"Слои и силуэты в стилизованной сцене","ids":"paper blender-paper","source":"https://docs.blender.org/manual/en/latest/render/freestyle/introduction.html"},
  {"key":"b24","title":"Перспектива и точка схода","ids":"blender-camera-framing","source":"https://docs.blender.org/manual/en/latest/render/cameras.html"},
  {"key":"b25","title":"Привязка сетки к костям","ids":"blender-character-rigging","source":"https://docs.blender.org/manual/en/latest/animation/armatures/skinning/parenting.html"},
  {"key":"b26","title":"Поверхность жидкости при столкновении","ids":"blender-simulation","source":"https://docs.blender.org/manual/en/latest/physics/fluid/introduction.html"},
  {"key":"b29_1","title":"Рельеф и плотность сетки","ids":"mesh-editing-and-bmesh","source":"https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/wireframe.html"},
  {"key":"b30","title":"Плоскость разреза и UV-развёртка","ids":"slices blender-slices blender-retopology-uv","source":"https://docs.blender.org/manual/en/latest/modeling/meshes/editing/mesh/bisect.html"},
  {"key":"b32_1","title":"Варианты процедурного узора","ids":"procedural-materials-and-shaders","source":"https://docs.blender.org/manual/en/latest/render/shader_nodes/textures/wave.html"},
  {"key":"b34_1","title":"Цвет и блики на волосах","ids":"blender-hair-grooming","source":"https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/hair_principled.html"},
  {"key":"g0","title":"Пиксельный платформер","ids":"pixel unity-pixel game","source":"https://github.com/godotengine/godot-demo-projects/tree/master/2d/platformer"},
  {"key":"g1","title":"Изометрическая тайловая карта","ids":"tiles unity-tiles","source":"https://github.com/godotengine/godot-demo-projects/tree/master/2d/isometric"},
  {"key":"g2","title":"Интерфейс пошагового боя","ids":"combat-system unity-combat-system","source":"https://github.com/godotengine/godot-demo-projects/tree/master/2d/role_playing_game"},
  {"key":"g4","title":"Навигационная сетка и путь агента","ids":"navmesh unity-navmesh ai","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/navigation"},
  {"key":"g5","title":"Вспышка частиц с дымом","ids":"vfx unity-vfx","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/particles"},
  {"key":"g6","title":"Машина на тестовой трассе","ids":"vehicle unity-vehicle","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/truck_town"},
  {"key":"g7","title":"Проверка видимости объектов и детализации","ids":"optimization unity-optimization","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/occlusion_culling_mesh_lod"},
  {"key":"g8","title":"Непрямое освещение помещения","ids":"unity-lighting-vfx","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/global_illumination"},
  {"key":"g9","title":"Управление позой робота через IK","ids":"unity-animation character","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/ik"},
  {"key":"g12","title":"Объёмный туман и цветные источники света","ids":"weather blender-weather-fx","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/volumetric_fog"},
  {"key":"g13","title":"Настройки графики и сцена предпросмотра","ids":"unity-graphics unity-rendering","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/graphics_settings"},
  {"key":"g14","title":"Герой на трёхмерном уровне","ids":"world unity-worldbuilding unity-physics-movement","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/platformer"},
  {"key":"g15","title":"Светящийся след движущегося объекта","ids":"unity-video","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/trails"},
  {"key":"g16","title":"Визуализация спектра аудиосигнала","ids":"sound unity-audio","source":"https://github.com/godotengine/godot-demo-projects/tree/master/audio/spectrum"},
  {"key":"g17","title":"Переключение языка интерфейса","ids":"locale unity-locale","source":"https://github.com/godotengine/godot-demo-projects/tree/master/gui/translation"},
  {"key":"g18","title":"Перетаскивание элементов по ячейкам","ids":"inventory unity-inventory","source":"https://github.com/godotengine/godot-demo-projects/tree/master/gui/drag_and_drop"},
  {"key":"g19","title":"Элементы управления игрового интерфейса","ids":"unity-ui unity-ui-ugui unity-visual-first","source":"https://github.com/godotengine/godot-demo-projects/tree/master/gui/control_gallery"},
  {"key":"g20","title":"Динамическое разделение экрана для двух игроков","ids":"coop unity-coop","source":"https://github.com/godotengine/godot-demo-projects/tree/master/viewport/dynamic_split_screen"},
  {"key":"g21","title":"Карта высот и рельеф","ids":"terrain unity-terrain","source":"https://github.com/godotengine/godot-demo-projects/tree/master/compute/heightmap"},
  {"key":"g22","title":"Воксельная застройка с высоты","ids":"city","source":"https://github.com/godotengine/godot-demo-projects/tree/master/3d/voxel"},
  {"key":"b17","title":"Контурная визуализация сборки автомобиля","ids":"blender-stylized-npr","source":"https://docs.blender.org/manual/en/latest/render/freestyle/introduction.html"},
];
const byId = new Map(gallery.flatMap(item => item.ids.split(" ").map(id => [id, item] as const)));

export function Reference({ id, exclude }: { id: string; exclude?: string }) {
  const item = byId.get(id);
  if (!item || (exclude && item === byId.get(exclude))) return null;
  const godot = item.key.startsWith("g");
  return <figure className="visual-ref">
    <img src={images["./references/" + item.key + ".webp"]} alt={item.title} loading="lazy" />
    <figcaption>
      <strong>{item.title}</strong>
      <span>{godot ? "Аналог в Godot" : "Иллюстрация Blender"} · <a href={item.source} target="_blank" rel="noopener noreferrer">{godot ? "Godot Demo Projects" : "Blender Documentation Team"} ↗</a></span>
      {godot ? <details><summary>Лицензия MIT</summary><pre>{notice}</pre></details> :
        <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0 · копия в WebP</a>}
    </figcaption>
  </figure>;
}

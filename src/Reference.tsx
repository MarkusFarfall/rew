import { useState } from "react";
import licenses from "./references/licenses.json";

const images = import.meta.glob<string>("./references/*.webp", {eager:true, import:"default", query:"?inline"});
const gallery = [
  {"key":"x3_1","title":"Свет и глубина в пейзаже EEVEE","ids":"blender lookdev blender-rendering blender-lighting-lookdev blender-compositing blender-director","source":"https://docs.blender.org/manual/en/4.5/render/eevee/introduction.html"},
  {"key":"x1","title":"Библиотека поз и выражений лица","ids":"face animation blender-facial-shapekeys blender-animation","source":"https://docs.blender.org/manual/en/4.5/animation/armatures/posing/editing/pose_library.html"},
  {"key":"x6","title":"Монтажная шкала и просмотр ролика","ids":"blender-video blender-video-editing","source":"https://docs.blender.org/manual/en/4.5/video_editing/introduction.html"},
  {"key":"x5_3","title":"Как шероховатость меняет отражения","ids":"authoring-realistic-3d-materials blender-material-surfacing blender-pbr-materials product blender-product lookdev blender","source":"https://docs.blender.org/manual/en/4.5/render/shader_nodes/shader/principled.html"},
  {"key":"x8_5","title":"Механическая цепь из повторяющихся звеньев","ids":"blender-hardsurface-modeling blender-modeler","source":"https://docs.blender.org/manual/en/4.5/modeling/modifiers/generate/array.html"},
  {"key":"b4","title":"Персонаж, нарисованный в Grease Pencil","ids":"ink blender-ink","source":"https://docs.blender.org/manual/en/latest/grease_pencil/introduction.html"},
  {"key":"b5_1","title":"Симуляция ткани на примере флага","ids":"clothlab blender-clothlab blender-clothing","source":"https://docs.blender.org/manual/en/latest/physics/cloth/examples.html"},
  {"key":"b8_6","title":"Объёмный профиль вдоль кривой","ids":"cables blender-cables","source":"https://docs.blender.org/manual/en/latest/modeling/curves/properties/geometry.html"},
  {"key":"b10_4","title":"Конус света и граница тени","ids":"blender-lighting-analysis lookdev","source":"https://docs.blender.org/manual/en/latest/render/lights/light_object.html"},
  {"key":"b14_1","title":"Преломление света в стекле","ids":"blender-pbr-materials","source":"https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/glass.html"},
  {"key":"b17_1","title":"Слои и силуэты в стилизованной сцене","ids":"blender-stylized-npr","source":"https://docs.blender.org/manual/en/latest/render/freestyle/introduction.html"},
  {"key":"b24","title":"Перспектива и точка схода","ids":"blender-camera-framing","source":"https://docs.blender.org/manual/en/latest/render/cameras.html"},
  {"key":"b25","title":"Привязка сетки к костям","ids":"blender-character-rigging animation character","source":"https://docs.blender.org/manual/en/latest/animation/armatures/skinning/parenting.html"},
  {"key":"b26","title":"Поверхность жидкости при столкновении","ids":"blender-simulation","source":"https://docs.blender.org/manual/en/latest/physics/fluid/introduction.html"},
  {"key":"b29_1","title":"Рельеф и плотность сетки","ids":"mesh-editing-and-bmesh","source":"https://docs.blender.org/manual/en/latest/modeling/modifiers/generate/wireframe.html"},
  {"key":"b30","title":"Плоскость разреза и UV-развёртка","ids":"slices blender-slices blender-retopology-uv","source":"https://docs.blender.org/manual/en/latest/modeling/meshes/editing/mesh/bisect.html"},
  {"key":"b32_1","title":"Варианты процедурного узора","ids":"procedural-materials-and-shaders","source":"https://docs.blender.org/manual/en/latest/render/shader_nodes/textures/wave.html"},
  {"key":"b34_1","title":"Цвет и блики на волосах","ids":"blender-hair-grooming","source":"https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/hair_principled.html"},
  {"key":"b17","title":"Контурная визуализация сборки автомобиля","ids":"blender-stylized-npr","source":"https://docs.blender.org/manual/en/latest/render/freestyle/introduction.html"},
  {"key":"b3_2","title":"Маркеры поз на шкале времени","ids":"animation blender-animation","source":"https://docs.blender.org/manual/en/latest/animation/markers.html"},
  {"key":"b5","title":"Деформация ткани при контакте","ids":"clothlab blender-clothlab","source":"https://docs.blender.org/manual/en/latest/physics/cloth/examples.html"},
  {"key":"b15_1","title":"Объёмный материал","ids":"blender blender-pbr-materials","source":"https://docs.blender.org/manual/en/latest/render/shader_nodes/shader/volume_principled.html"},
  {"key":"b17_2","title":"Контуры персонажей","ids":"blender-stylized-npr","source":"https://docs.blender.org/manual/en/latest/render/freestyle/introduction.html"},
  {"key":"v4_0","title":"Процедурная анимация объектов · 1","ids":"animation unity-animation","source":"https://github.com/keijiro/ProceduralMotion"},
  {"key":"v4_1","title":"Процедурная анимация объектов · 2","ids":"animation unity-animation","source":"https://github.com/keijiro/ProceduralMotion"},
  {"key":"v4_2","title":"Процедурная анимация объектов · 3","ids":"animation unity-animation","source":"https://github.com/keijiro/ProceduralMotion"},
  {"key":"v112_0","title":"Частицы на движущейся модели · 1","ids":"vfx unity-vfx unity-lighting-vfx","source":"https://github.com/keijiro/Smrvfx"},
  {"key":"v112_1","title":"Частицы на движущейся модели · 2","ids":"vfx unity-vfx unity-lighting-vfx","source":"https://github.com/keijiro/Smrvfx"},
  {"key":"v112_2","title":"Частицы на движущейся модели · 3","ids":"vfx unity-vfx unity-lighting-vfx","source":"https://github.com/keijiro/Smrvfx"},
  {"key":"v14_0","title":"След частиц при движении · 1","ids":"vfx unity-vfx","source":"https://github.com/keijiro/Skinner"},
  {"key":"v14_1","title":"След частиц при движении · 2","ids":"vfx unity-vfx","source":"https://github.com/keijiro/Skinner"},
  {"key":"v14_2","title":"След частиц при движении · 3","ids":"vfx unity-vfx","source":"https://github.com/keijiro/Skinner"},
  {"key":"v11_0","title":"Освещение сцены HDRP · 1","ids":"lookdev unity-rendering unity-graphics","source":"https://github.com/keijiro/TestbedHDRP"},
  {"key":"v11_1","title":"Освещение сцены HDRP · 2","ids":"lookdev unity-rendering unity-graphics","source":"https://github.com/keijiro/TestbedHDRP"},
  {"key":"v11_2","title":"Освещение сцены HDRP · 3","ids":"lookdev unity-rendering unity-graphics","source":"https://github.com/keijiro/TestbedHDRP"},
  {"key":"v113_0","title":"Реакция материала на аудиосигнал · 1","ids":"sound unity-audio","source":"https://github.com/keijiro/Lasp"},
  {"key":"v113_1","title":"Реакция материала на аудиосигнал · 2","ids":"sound unity-audio","source":"https://github.com/keijiro/Lasp"},
  {"key":"v113_2","title":"Реакция материала на аудиосигнал · 3","ids":"sound unity-audio","source":"https://github.com/keijiro/Lasp"},
  {"key":"r0","title":"Red Runner · игровой процесс · 1","ids":"game unity-physics-movement","source":"https://github.com/BayatGames/RedRunner"},
  {"key":"r2","title":"Red Runner · игровой процесс · 2","ids":"game unity-physics-movement","source":"https://github.com/BayatGames/RedRunner"},
  {"key":"r3","title":"Red Runner · игровой процесс · 3","ids":"game unity-physics-movement","source":"https://github.com/BayatGames/RedRunner"},
].map(item => ({ ...item, ids:item.ids.split(" "), unity:item.source.startsWith("https://github.com/") }));

export function Reference({ id, exclude, engine }: { id: string; exclude?: string; engine?: string }) {
  const [index, setIndex] = useState(0);
  const items = gallery.filter(item => item.ids.includes(id) && !(exclude && item.ids.includes(exclude)) &&
    (engine !== "unity" || item.unity) && (engine !== "blender" || !item.unity));
  const item = items[index] ?? items[0];
  if (!item) return null;
  const license = licenses[item.source as keyof typeof licenses];
  return <figure className="visual-ref">
    <img src={images["./references/" + item.key + ".webp"]} alt={item.title} loading="lazy" />
    {items.length > 1 && <div className="frames" aria-label="Примеры">
      {items.map((entry,i) => <button key={entry.key} aria-label={entry.title} aria-pressed={entry === item} onClick={() => setIndex(i)}>
        <img src={images["./references/" + entry.key + ".webp"]} alt="" loading="lazy"/>
      </button>)}
    </div>}
    <figcaption>
      <strong>{item.title}</strong>
      <span>{item.unity ? "Unity" : "Blender"} · <a href={item.source} target="_blank" rel="noopener noreferrer">{item.unity ? item.source.split("/").slice(-2).join("/") : "Blender Documentation Team"} ↗</a></span>
      {license ? <details><summary>Лицензия проекта</summary><pre>{license}</pre></details> :
        <a href="https://creativecommons.org/licenses/by-sa/4.0/" target="_blank" rel="noopener noreferrer">CC BY-SA 4.0 · копия в WebP</a>}
    </figcaption>
  </figure>;
}

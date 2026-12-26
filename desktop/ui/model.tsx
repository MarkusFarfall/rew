import { useEffect, useRef, useState } from "react";
import * as T from "three";
import { GLTFLoader } from "three/addons/loaders/GLTFLoader.js";
import { OrbitControls } from "three/addons/controls/OrbitControls.js";
import { RoomEnvironment } from "three/addons/environments/RoomEnvironment.js";

function dispose(obj: T.Object3D) {
  obj.traverse((mesh) => {
    if (!(mesh instanceof T.Mesh)) return;
    mesh.geometry.dispose();
    for (const mat of [mesh.material].flat()) {
      for (const prop of Object.values(mat))
        if (prop instanceof T.Texture) {
          prop.dispose();
          prop.image?.close?.();
        }
      mat.dispose();
    }
  });
}

export default function Model({ data }: { data: string }) {
  const ref = useRef<HTMLDivElement>(null),
    [info, set] = useState("Загрузка модели…");
  useEffect(() => {
    const frame = ref.current!;
    let alive = true,
      renderer: T.WebGLRenderer;
    try {
      renderer = new T.WebGLRenderer({ antialias: true });
    } catch {
      set("Не удалось запустить WebGL");
      return;
    }
    frame.appendChild(renderer.domElement);
    const scene = new T.Scene(),
      camera = new T.PerspectiveCamera(36, 1, 0.01, 1000);
    scene.background = new T.Color("#222330");
    const room = new RoomEnvironment(),
      gen = new T.PMREMGenerator(renderer);
    const env = gen.fromScene(room, 0.04);
    scene.environment = env.texture;
    room.dispose();
    gen.dispose();
    const controls = new OrbitControls(camera, renderer.domElement);
    function draw() {
      if (alive) renderer.render(scene, camera);
    }
    const resize = new ResizeObserver(() => {
      if (!frame.clientHeight) return;
      camera.aspect = frame.clientWidth / frame.clientHeight;
      camera.updateProjectionMatrix();
      renderer.setSize(frame.clientWidth, frame.clientHeight);
      draw();
    });
    resize.observe(frame);
    controls.addEventListener("change", draw);
    const manager = new T.LoadingManager();
    manager.setURLModifier((url) => {
      if (!/^(blob:|data:)/i.test(url)) throw Error("External resource");
      return url;
    });
    const bytes = Uint8Array.from(atob(data), (c) => c.charCodeAt(0));
    new GLTFLoader(manager)
      .parseAsync(bytes.buffer, "")
      .then((asset) => {
        if (!alive) {
          dispose(asset.scene);
          return;
        }
        const obj = asset.scene;
        scene.add(obj);
        const sphere = new T.Box3()
          .setFromObject(obj)
          .getBoundingSphere(new T.Sphere());
        const r = sphere.radius;
        if (!Number.isFinite(r) || r <= 0) throw Error();
        const center = sphere.center;
        camera.position
          .copy(center)
          .addScaledVector(new T.Vector3(1, 0.6, 1).normalize(), r * 3.65);
        camera.near = r / 200;
        camera.far = r * 100;
        camera.updateProjectionMatrix();
        controls.target.copy(center);
        controls.update();
        draw();
        set(
          "Треугольников — " +
            renderer.info.render.triangles.toLocaleString("ru") +
            " · Вращайте мышью, приближайте колесом",
        );
      })
      .catch(() => {
        if (alive)
          set(
            "Не удалось прочитать модель. Используйте GLB со встроенными ресурсами без сжатия.",
          );
      });
    return () => {
      alive = false;
      resize.disconnect();
      controls.dispose();
      dispose(scene);
      env.dispose();
      renderer.dispose();
      renderer.domElement.remove();
    };
  }, [data]);
  return (
    <>
      <div ref={ref} style={{ height: "52vh" }} />
      <p>{info}</p>
    </>
  );
}

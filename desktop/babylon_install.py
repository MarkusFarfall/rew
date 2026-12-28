"""Local Studio action only. Never exposed through the bridge."""
from pathlib import Path
import json
import os
import tempfile


def atomic(path, data, expected=None):
    with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as out:
        tmp = Path(out.name)
        out.write(data)
    try:
        if expected is not None and path.read_bytes() != expected:
            raise ValueError("Проект изменился. Закройте редактор и повторите.")
        os.replace(tmp, path)
    finally:
        tmp.unlink(missing_ok=True)


def configure(root, filename, remove=False):
    project = Path(filename)
    if (not project.is_absolute() or project.name.lower() != "project.bjseditor"
            or not project.is_file() or project.resolve() != project.absolute()
            or project.stat().st_size > 4_000_000):
        raise ValueError("Выберите локальный project.bjseditor без ссылок")
    raw = project.read_bytes()
    config = json.loads(raw.decode("utf-8-sig"))
    plugins = config.setdefault("plugins", [])
    if not isinstance(plugins, list) or not all(isinstance(item,dict) for item in plugins):
        raise ValueError("Неизвестный формат списка плагинов")
    folder = root / "BabylonConnector"
    folder.mkdir(exist_ok=True)
    if folder.resolve() != folder.absolute():
        raise ValueError("Папка коннектора недоступна")
    plugin = folder / "index.cjs"
    selected = [item for item in plugins if Path(item.get("nameOrPath","")) == plugin]
    if remove:
        if not selected:
            raise ValueError("В этом проекте нет коннектора текущей Studio")
        plugins[:] = [item for item in plugins if item not in selected]
    else:
        atomic(plugin, (Path(__file__).parent / "connector/index.cjs").read_bytes())
        if selected:
            return str(project)
        plugins.append({"nameOrPath":plugin.as_posix()})
    with tempfile.NamedTemporaryFile(dir=folder, prefix="project-",suffix=".bak",delete=False) as backup:
        backup.write(raw)
    atomic(project,(json.dumps(config,ensure_ascii=False,indent=2)+"\n").encode(),raw)
    return str(project)

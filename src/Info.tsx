const STEPS: [string, string][] = [
  ["Открой редакторы", "Blender с включённым MCP-аддоном и/или Unity с установленным MCP for Unity."],
  ["Запусти мост", "В Bridge Studio нажми «Запустить мост», затем «Скопировать подключение». Если скачал комплект с START.bat, запусти этот файл."],
  ["Собери промт здесь", "Опиши задачу и вставь MCP-CONNECT в поле «Подключение». Для готовых настроек открой «Выбрать профиль»."],
  ["Новый чат с агентом", "Вставь промт со строкой MCP-CONNECT. Если агент без доступа к загрузкам, сразу приложи mcp-agent-v12.0.zip."],
  ["После работы", "Останови мост кнопкой питания в Studio или закрой окно START.bat. Передавай ключ только доверенному агенту. Он даёт доступ к компьютеру."],
];

export function Guide() {
  return (
    <div className="steps-list">
      {STEPS.map(([title, text], i) => (
        <div className="step-item" key={title}>
          <span className="step-num">{String(i + 1).padStart(2, "0")}</span>
          <div className="step-body">
            <strong>{title}</strong>
            <p>{text}</p>
          </div>
        </div>
      ))}
      <p className="step-desc">Если сомневаетесь, выберите «Универсальный». Этот профиль работает и без подключения к редактору.</p>
    </div>
  );
}

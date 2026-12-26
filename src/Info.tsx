const STEPS: [string, string][] = [
  ["Открой редакторы", "Blender с включённым MCP-аддоном и/или Unity с установленным MCP for Unity."],
  ["Запусти START.bat", "Строка MCP-CONNECT скопируется в буфер обмена."],
  ["Собери промт здесь", "Выбери профиль и язык, впиши задачу, при желании вставь строку подключения."],
  ["Новый чат с агентом", "Вставь промт со строкой MCP-CONNECT. Если агент без доступа к загрузкам, сразу приложи mcp-agent-v11.1.zip."],
  ["После работы", "Закрой окно моста. Если строка куда-то утекла, запусти NEW_TOKEN.bat: она даёт полный доступ к компьютеру."],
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

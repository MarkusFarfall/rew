const STEPS: [string, string][] = [
  ["Открой редакторы", "Blender с включённым MCP-аддоном и/или Unity с установленным MCP for Unity."],
  ["Запусти START.bat", "Строка MCP-CONNECT скопируется в буфер обмена."],
  ["Собери промт здесь", "Выбери профиль и язык, впиши задачу, при желании вставь строку подключения."],
  ["Новый чат с агентом", "Приложи mcp-bridge-kit-v6.zip и вставь промт целиком."],
  ["После работы", "Закрой окно моста. Если строка куда-то утекла, запусти NEW_TOKEN.bat: она даёт полный доступ к компьютеру."],
];

export function Guide() {
  return (
    <section className="rounded-2xl border border-stone-300 bg-white p-4 sm:p-6">
      <h2 className="font-display text-lg font-semibold">Как запускать</h2>
      <ol className="mt-4 space-y-4">
        {STEPS.map(([title, text], i) => (
          <li key={title} className="flex gap-4">
            <span className="grid size-8 shrink-0 place-items-center rounded-full bg-stone-900 font-mono text-sm text-white">{i + 1}</span>
            <div>
              <p className="font-semibold">{title}</p>
              <p className="text-sm text-stone-600">{text}</p>
            </div>
          </li>
        ))}
      </ol>
      <p className="mt-5 rounded-lg bg-orange-50 p-3 text-sm text-orange-900">
        Не знаешь, что выбрать? Бери «Универсальный»: он сам определяет тип запроса и работает даже без подключения к редакторам.
      </p>
    </section>
  );
}

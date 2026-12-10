import { useEffect, useState, type FormEvent, type ReactNode } from "react";
import { NavLink, Route, Routes, useParams } from "react-router-dom";
import { api } from "./api";

type Dash = {
  users: number;
  new_users_7d: number;
  readings: number;
  free_readings: number;
  paid_readings: number;
  purchases: number;
  revenue_label: string;
  active_subscriptions: number;
  conversion: number;
};

const links = [
  ["/", "Главная"],
  ["/users", "Пользователи"],
  ["/decks", "Колоды"],
  ["/spreads", "Расклады"],
  ["/products", "Тарифы"],
  ["/payments", "Платежи"],
  ["/settings", "Настройки"],
];

function Shell({ children }: { children: ReactNode }) {
  return (
    <div className="admin-body">
      <main className="app-frame">
        <p className="eyebrow">панель владельца</p>
        <h1 style={{ fontSize: 40 }}>Панель управления</h1>
        <nav className="admin-nav">
          {links.map(([to, title]) => (
            <NavLink key={to} to={`/admin${to === "/" ? "" : to}`} end={to === "/"}>
              {title}
            </NavLink>
          ))}
        </nav>
        {children}
      </main>
    </div>
  );
}

function Login() {
  const [email, setEmail] = useState("admin@example.com");
  const [password, setPassword] = useState("");
  const [error, setError] = useState("");
  async function submit(event: FormEvent) {
    event.preventDefault();
    try {
      await api("/api/v1/admin/login", { method: "POST", body: JSON.stringify({ email, password }) });
      window.location.assign("/admin");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось войти");
    }
  }
  return (
    <div className="admin-body">
      <main className="app-frame">
        <h1>Вход для владельца</h1>
        <p className="lede">Эти данные не связаны с аккаунтом MAX. Пароль задаётся при первом запуске сервера.</p>
        <form onSubmit={submit} className="panel" style={{ padding: 16 }}>
          <label className="field">Почта<input value={email} onChange={(event) => setEmail(event.target.value)} /></label>
          <label className="field">Пароль<input type="password" value={password} onChange={(event) => setPassword(event.target.value)} /></label>
          {error && <p className="error">{error}</p>}
          <button className="gold" type="submit">Войти</button>
        </form>
      </main>
    </div>
  );
}

function Dashboard() {
  const [data, setData] = useState<Dash | null>(null);
  useEffect(() => {
    api<Dash>("/api/v1/admin/dashboard").then(setData).catch(() => undefined);
  }, []);
  if (!data) return <p>Загрузка…</p>;
  const cards = [
    ["Пользователи", data.users],
    ["Новые за 7 дней", data.new_users_7d],
    ["Расклады", data.readings],
    ["Бесплатные", data.free_readings],
    ["Платные", data.paid_readings],
    ["Покупки", data.purchases],
    ["Выручка", data.revenue_label],
    ["Подписки", data.active_subscriptions],
    ["Конверсия", `${Math.round(data.conversion * 1000) / 10}%`],
  ];
  return (
    <div className="stats">
      {cards.map(([title, value]) => (
        <article key={String(title)} className="admin-card" style={{ padding: 16 }}>
          <p className="muted">{title}</p>
          <strong className="serif" style={{ fontSize: 32 }}>{value}</strong>
        </article>
      ))}
    </div>
  );
}

function Users() {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<{ id: number; max_user_id: number | null; first_name: string; free_balance: number; paid_balance: number; is_blocked: boolean }[]>([]);
  async function load(q = query) {
    const data = await api<{ items: typeof items }>(`/api/v1/admin/users?q=${encodeURIComponent(q)}`);
    setItems(data.items);
  }
  useEffect(() => {
    load("").catch(() => undefined);
  }, []);
  return (
    <section>
      <form className="field" onSubmit={(event) => { event.preventDefault(); load().catch(() => undefined); }}>
        <label>Поиск по MAX ID или имени</label>
        <input value={query} onChange={(event) => setQuery(event.target.value)} />
      </form>
      <table>
        <thead><tr><th>MAX ID</th><th>Имя</th><th>Баланс</th><th></th></tr></thead>
        <tbody>
          {items.map((user) => (
            <tr key={user.id}>
              <td>{user.max_user_id ?? "удалён"}</td>
              <td><a href={`/admin/users/${user.id}`}>{user.first_name || "без имени"}</a></td>
              <td>{user.free_balance}+{user.paid_balance}</td>
              <td>{user.is_blocked ? "блок" : ""}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function UserCard() {
  const { id = "" } = useParams();
  const [data, setData] = useState<Record<string, unknown> | null>(null);
  const [amount, setAmount] = useState(1);
  const [note, setNote] = useState("Ручное начисление");
  async function load() {
    setData(await api(`/api/v1/admin/users/${id}`));
  }
  useEffect(() => { load().catch(() => undefined); }, [id]);
  if (!data) return <p>Загрузка…</p>;
  return (
    <section className="panel" style={{ padding: 16 }}>
      <h2>Пользователь {String(data.max_user_id ?? "")}</h2>
      <p>Бесплатные: {String(data.free_balance)}. Купленные: {String(data.paid_balance)}.</p>
      <label className="field">Сколько раскладов начислить<input type="number" value={amount} onChange={(event) => setAmount(Number(event.target.value))} /></label>
      <label className="field">Комментарий<input value={note} onChange={(event) => setNote(event.target.value)} /></label>
      <button className="gold" onClick={() => api(`/api/v1/admin/users/${id}/grant`, { method: "POST", body: JSON.stringify({ amount, note }) }).then(load)}>Начислить</button>
      <button className="ghost" style={{ marginTop: 8 }} onClick={() => api(`/api/v1/admin/users/${id}/block`, { method: "POST", body: JSON.stringify({ blocked: !data.is_blocked }) }).then(load)}>
        {data.is_blocked ? "Разблокировать" : "Заблокировать"}
      </button>
    </section>
  );
}

type DeckRow = {
  id: number;
  title: string;
  slug: string;
  is_active: boolean;
  cards: number;
  description: string;
  kind: string;
  allow_reversed: boolean;
  sort_order: number;
};

function Decks() {
  const [decks, setDecks] = useState<DeckRow[]>([]);
  async function load() {
    setDecks(await api("/api/v1/admin/decks"));
  }
  useEffect(() => { load().catch(() => undefined); }, []);
  return (
    <section>
      <p className="lede">Название и описание человек видит при выборе колоды. Тексты и рисунки отдельных карт открываются по кнопке «Редактировать карты».</p>
      {decks.map((deck) => (
        <DeckEditor key={deck.id} deck={deck} onReload={load} />
      ))}
    </section>
  );
}

function DeckEditor({ deck, onReload }: { deck: DeckRow; onReload: () => Promise<void> }) {
  const [title, setTitle] = useState(deck.title);
  const [description, setDescription] = useState(deck.description);
  const [saved, setSaved] = useState(false);
  async function save(active = deck.is_active) {
    await api(`/api/v1/admin/decks/${deck.id}`, {
      method: "PATCH",
      body: JSON.stringify({
        slug: deck.slug,
        title,
        description,
        kind: deck.kind,
        allow_reversed: deck.allow_reversed,
        is_active: active,
        sort_order: deck.sort_order,
      }),
    });
    setSaved(true);
    await onReload();
  }
  return (
    <article className="admin-card" style={{ padding: 16, marginBottom: 12 }}>
      <label className="field">Название
        <input value={title} onChange={(event) => { setTitle(event.target.value); setSaved(false); }} />
      </label>
      <label className="field">Описание
        <textarea rows={3} value={description} onChange={(event) => { setDescription(event.target.value); setSaved(false); }} />
      </label>
      <p className="muted">{deck.cards} карт · {deck.is_active ? "включена" : "скрыта"}</p>
      <button className="gold" onClick={() => save().catch(() => undefined)}>Сохранить колоду</button>
      <a className="ghost" href={`/admin/decks/${deck.id}`}>Редактировать карты</a>
      <button className="ghost" style={{ marginTop: 8 }} onClick={() => save(!deck.is_active).catch(() => undefined)}>
        {deck.is_active ? "Выключить колоду" : "Включить колоду"}
      </button>
      {saved && <p className="muted">Сохранено.</p>}
    </article>
  );
}

function Cards() {
  const { id = "" } = useParams();
  const [cards, setCards] = useState<Record<string, string | number | boolean>[]>([]);
  const [current, setCurrent] = useState<Record<string, string | number | boolean> | null>(null);
  async function load() {
    const rows = await api<Record<string, string | number | boolean>[]>(`/api/v1/admin/cards?deck_id=${id}`);
    setCards(rows);
    setCurrent(rows[0] ?? null);
  }
  useEffect(() => { load().catch(() => undefined); }, [id]);
  async function save() {
    if (!current) return;
    await api(`/api/v1/admin/cards/${current.id}`, {
      method: "PATCH",
      body: JSON.stringify({ ...current, deck_id: Number(id) }),
    });
    await load();
  }
  async function upload(file: File) {
    if (!current) return;
    const body = new FormData();
    body.set("file", file);
    await api(`/api/v1/admin/cards/${current.id}/image`, { method: "POST", body });
    await load();
  }
  async function importFile(file: File) {
    const body = new FormData();
    body.set("file", file);
    await api(`/api/v1/admin/cards/import?deck_id=${id}`, { method: "POST", body });
    await load();
  }
  if (!current) return <p>В колоде пока нет карт.</p>;
  const fields = [
    ["name", "Название"],
    ["short_description", "Короткая подпись в списке колоды"],
    ["general_text", "Общий расклад, будущее и ответ на вопрос"],
    ["love_text", "Любовь"],
    ["finance_text", "Деньги"],
    ["career_text", "Работа"],
    ["advice_text", "Совет дня и фраза в конце расклада"],
  ] as const;
  return (
    <section>
      <p><a href={`/api/v1/admin/cards/export?deck_id=${id}`}>Скачать CSV</a></p>
      <label className="field">Импорт CSV или JSON<input type="file" accept=".csv,.json" onChange={(event) => event.target.files && importFile(event.target.files[0])} /></label>
      <label className="field">Карта
        <select value={String(current.id)} onChange={(event) => setCurrent(cards.find((card) => String(card.id) === event.target.value) ?? null)}>
          {cards.map((card) => <option key={String(card.id)} value={String(card.id)}>{String(card.name)}</option>)}
        </select>
      </label>
      {fields.map(([field, label]) => (
        <label key={field} className="field">{label}
          <textarea rows={3} value={String(current[field] ?? "")} onChange={(event) => setCurrent({ ...current, [field]: event.target.value })} />
        </label>
      ))}
      <label className="field">Новое изображение<input type="file" accept="image/png,image/jpeg,image/webp" onChange={(event) => event.target.files && upload(event.target.files[0])} /></label>
      <button className="gold" onClick={() => save().catch(() => undefined)}>Сохранить карту</button>
    </section>
  );
}

type SpreadRowData = {
  id: number;
  slug: string;
  title: string;
  description: string;
  domain: string;
  offered_count: number;
  pick_count: number;
  credit_cost: number;
  is_active: boolean;
  sort_order: number;
  positions: { title: string; description: string }[];
};

function SpreadsAdmin() {
  const [rows, setRows] = useState<SpreadRowData[]>([]);
  async function load() {
    setRows(await api("/api/v1/admin/spreads"));
  }
  useEffect(() => { load().catch(() => undefined); }, []);
  return (
    <section>
      <p className="lede">Название и описание человек видит при выборе темы. Подписи трёх карт появляются в готовом раскладе.</p>
      {rows.map((row) => (
        <SpreadEditor key={row.id} row={row} onReload={load} />
      ))}
    </section>
  );
}

function SpreadEditor({ row, onReload }: { row: SpreadRowData; onReload: () => Promise<void> }) {
  const [title, setTitle] = useState(row.title);
  const [description, setDescription] = useState(row.description);
  const [positions, setPositions] = useState(row.positions);
  const [saved, setSaved] = useState(false);
  async function save(active = row.is_active) {
    await api(`/api/v1/admin/spreads/${row.id}`, {
      method: "PATCH",
      body: JSON.stringify({ ...row, title, description, positions, is_active: active }),
    });
    setSaved(true);
    await onReload();
  }
  return (
    <article className="admin-card" style={{ padding: 16, marginBottom: 10 }}>
      <label className="field">Название
        <input value={title} onChange={(event) => { setTitle(event.target.value); setSaved(false); }} />
      </label>
      <label className="field">Описание
        <textarea rows={3} value={description} onChange={(event) => { setDescription(event.target.value); setSaved(false); }} />
      </label>
      {positions.map((position, index) => (
        <label key={index} className="field">Подпись {index + 1}-й карты
          <input
            value={position.title}
            onChange={(event) => {
              const next = positions.map((item, itemIndex) => itemIndex === index ? { ...item, title: event.target.value } : item);
              setPositions(next);
              setSaved(false);
            }}
          />
        </label>
      ))}
      <p className="muted">Человек выбирает {row.pick_count} из {row.offered_count}. Стоимость: {row.credit_cost} расклад. {row.is_active ? "Тема включена." : "Тема скрыта."}</p>
      <button className="gold" onClick={() => save().catch(() => undefined)}>Сохранить расклад</button>
      <button className="ghost" style={{ marginTop: 8 }} onClick={() => save(!row.is_active).catch(() => undefined)}>
        {row.is_active ? "Выключить тему" : "Включить тему"}
      </button>
      {saved && <p className="muted">Сохранено.</p>}
    </article>
  );
}

function Products() {
  const [rows, setRows] = useState<Record<string, unknown>[]>([]);
  const [free, setFree] = useState("2");
  useEffect(() => {
    api<Record<string, unknown>[]>("/api/v1/admin/products").then(setRows).catch(() => undefined);
    api<{ values: Record<string, string> }>("/api/v1/admin/settings").then((data) => setFree(data.values.free_readings_for_new)).catch(() => undefined);
  }, []);
  async function save(row: Record<string, unknown>, price: number) {
    await api(`/api/v1/admin/products/${row.id}`, {
      method: "PATCH",
      body: JSON.stringify({ ...row, price_kopecks: price }),
    });
    setRows(await api("/api/v1/admin/products"));
  }
  return (
    <section>
      <label className="field">Бесплатных раскладов новому пользователю
        <input value={free} onChange={(event) => setFree(event.target.value)} />
      </label>
      <button className="ghost" onClick={() => api("/api/v1/admin/settings", { method: "PUT", body: JSON.stringify({ values: { free_readings_for_new: free } }) })}>Сохранить подарок</button>
      {rows.map((row) => (
        <ProductRow key={String(row.id)} row={row} onSave={save} />
      ))}
    </section>
  );
}

function kindLabel(kind: string) {
  if (kind === "single") return "один расклад";
  if (kind === "pack") return "пакет";
  if (kind === "subscription") return "подписка";
  return kind;
}

function rublesToKopecks(raw: string) {
  const [rubles, fraction = ""] = raw.trim().replace(",", ".").split(".");
  const whole = Number(rubles || "0");
  const cents = Number((fraction + "00").slice(0, 2) || "0");
  if (!Number.isInteger(whole) || !Number.isInteger(cents)) return 0;
  return whole * 100 + cents;
}

function ProductRow({ row, onSave }: { row: Record<string, unknown>; onSave: (row: Record<string, unknown>, price: number) => Promise<void> }) {
  const [price, setPrice] = useState(String(Number(row.price_kopecks) / 100));
  return (
    <article className="admin-card" style={{ padding: 16, marginTop: 12 }}>
      <h2>{String(row.title)}</h2>
      <p className="muted">{kindLabel(String(row.kind))} · {row.is_active ? "активен" : "скрыт"}</p>
      <label className="field">Цена, рубли<input value={price} onChange={(event) => setPrice(event.target.value)} /></label>
      <button className="gold" onClick={() => onSave(row, rublesToKopecks(price))}>Сохранить цену</button>
    </article>
  );
}

function Payments() {
  const [rows, setRows] = useState<Record<string, string | number>[]>([]);
  useEffect(() => { api<Record<string, string | number>[]>("/api/v1/admin/payments").then(setRows).catch(() => undefined); }, []);
  return (
    <section>
      <p><a href="/api/v1/admin/payments/export">Скачать CSV</a></p>
      <table>
        <thead><tr><th>Дата</th><th>Сумма</th><th>Статус</th><th>Чек</th></tr></thead>
        <tbody>
          {rows.map((row) => (
            <tr key={String(row.id)}>
              <td>{String(row.created_at || "").slice(0, 16)}</td>
              <td>{row.amount_label}</td>
              <td>{row.status}</td>
              <td>{row.npd_receipt_url ? "есть" : String(row.npd_status || "")}</td>
            </tr>
          ))}
        </tbody>
      </table>
    </section>
  );
}

function AccountForm() {
  const [email, setEmail] = useState("");
  const [currentPassword, setCurrentPassword] = useState("");
  const [newPassword, setNewPassword] = useState("");
  const [message, setMessage] = useState("");
  const [error, setError] = useState("");
  useEffect(() => {
    api<{ email: string }>("/api/v1/admin/me").then((data) => setEmail(data.email)).catch(() => undefined);
  }, []);
  async function save() {
    setMessage("");
    setError("");
    try {
      const data = await api<{ email: string }>("/api/v1/admin/account", {
        method: "POST",
        body: JSON.stringify({ current_password: currentPassword, email, new_password: newPassword }),
      });
      setEmail(data.email);
      setCurrentPassword("");
      setNewPassword("");
      setMessage("Вход обновлён. В следующий раз используйте эти почту и пароль.");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось сохранить");
    }
  }
  return (
    <article className="admin-card" style={{ padding: 16, marginBottom: 16 }}>
      <h2 style={{ fontSize: 28 }}>Вход в панель</h2>
      <p className="lede">Почту и пароль меняют здесь. Отдельная программа для этого не нужна.</p>
      <label className="field">Почта<input value={email} onChange={(event) => setEmail(event.target.value)} /></label>
      <label className="field">Текущий пароль<input type="password" value={currentPassword} onChange={(event) => setCurrentPassword(event.target.value)} /></label>
      <label className="field">Новый пароль
        <input type="password" value={newPassword} onChange={(event) => setNewPassword(event.target.value)} />
      </label>
      <p className="muted">Новый пароль можно оставить пустым, если меняете только почту. Запишите новый пароль: старый после сохранения не подойдёт.</p>
      <button className="gold" onClick={() => save().catch(() => undefined)}>Сохранить вход</button>
      {message && <p>{message}</p>}
      {error && <p className="error">{error}</p>}
    </article>
  );
}

function Settings() {
  const [values, setValues] = useState<Record<string, string>>({});
  const [saved, setSaved] = useState(false);
  useEffect(() => { api<{ values: Record<string, string> }>("/api/v1/admin/settings").then((data) => setValues(data.values)).catch(() => undefined); }, []);
  const fields: [string, string][] = [
    ["app_name", "Название"],
    ["welcome_text", "Приветствие"],
    ["support_contact", "Контакт поддержки"],
    ["owner_name", "ФИО самозанятого"],
    ["owner_inn", "ИНН"],
    ["terms_text", "Пользовательское соглашение"],
    ["privacy_text", "Политика конфиденциальности"],
    ["help_text", "Текст помощи"],
    ["disclaimer", "Оговорка под раскладом"],
    ["maintenance_message", "Текст режима обслуживания"],
  ];
  return (
    <section>
      <AccountForm />
      {fields.map(([key, label]) => (
        <label key={key} className="field">{label}
          <textarea rows={key.endsWith("text") ? 6 : 2} value={values[key] ?? ""} onChange={(event) => setValues({ ...values, [key]: event.target.value })} />
        </label>
      ))}
      <label className="field">Технический режим
        <select value={values.maintenance_mode ?? "false"} onChange={(event) => setValues({ ...values, maintenance_mode: event.target.value })}>
          <option value="false">Выключен</option>
          <option value="true">Включён</option>
        </select>
      </label>
      <label className="field">Сообщать в MAX об оплате
        <select value={values.notify_purchases ?? "true"} onChange={(event) => setValues({ ...values, notify_purchases: event.target.value })}>
          <option value="true">Да</option>
          <option value="false">Нет</option>
        </select>
      </label>
      <label className="field">Сообщать об окончании подписки
        <select value={values.notify_subscription_end ?? "false"} onChange={(event) => setValues({ ...values, notify_subscription_end: event.target.value })}>
          <option value="false">Нет, пока не согласовано с MAX</option>
          <option value="true">Да</option>
        </select>
      </label>
      <button className="gold" onClick={() => api("/api/v1/admin/settings", { method: "PUT", body: JSON.stringify({ values }) }).then(() => setSaved(true))}>Сохранить настройки</button>
      {saved && <p>Сохранено. Перезапуск сервера не нужен.</p>}
    </section>
  );
}

export function AdminApp() {
  const [ready, setReady] = useState<"login" | "app" | "wait">("wait");
  useEffect(() => {
    api("/api/v1/admin/me").then(() => setReady("app")).catch(() => setReady("login"));
  }, []);
  if (ready === "wait") return <p className="admin-body"> </p>;
  if (ready === "login") return <Login />;
  return (
    <Shell>
      <Routes>
        <Route path="/admin" element={<Dashboard />} />
        <Route path="/admin/users" element={<Users />} />
        <Route path="/admin/users/:id" element={<UserCard />} />
        <Route path="/admin/decks" element={<Decks />} />
        <Route path="/admin/decks/:id" element={<Cards />} />
        <Route path="/admin/spreads" element={<SpreadsAdmin />} />
        <Route path="/admin/products" element={<Products />} />
        <Route path="/admin/payments" element={<Payments />} />
        <Route path="/admin/settings" element={<Settings />} />
      </Routes>
    </Shell>
  );
}

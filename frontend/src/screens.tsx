import { useEffect, useState } from "react";
import { Link, useLocation, useNavigate, useParams, useSearchParams } from "react-router-dom";
import { api, forgetSession, type Config, type Deck, type Order, type Product, type Reading, type Spread } from "./api";
import { useApp } from "./session";
import { haptic, openExternal } from "./max";

function dateLabel(value: string) {
  return new Intl.DateTimeFormat("ru-RU", { day: "numeric", month: "long" }).format(new Date(value));
}

export function Home() {
  const { config, me, reload } = useApp();
  const [active, setActive] = useState<Reading | null>(null);
  useEffect(() => {
    api<{ reading: Reading | null }>("/api/v1/readings/active").then((data) => setActive(data.reading)).catch(() => undefined);
  }, [me.id]);
  const balance = me.unlimited ? "∞" : String(me.available ?? 0);
  return (
    <section>
      <div className="hero-top">
        <div>
          <p className="eyebrow">карты для размышления</p>
          <h1>{config.app_name}</h1>
        </div>
        <div className="moon" aria-hidden="true" />
      </div>
      <p className="lede">{config.welcome_text.split("\n")[0]}</p>
      <div className="balance">
        <article>
          <span>Доступно раскладов</span>
          <strong data-testid="balance">{balance}</strong>
        </article>
        <article>
          <span>Подписка</span>
          <strong>{me.subscription ? dateLabel(me.subscription.ends_at) : "нет"}</strong>
        </article>
      </div>
      {active && (
        <Link className="choice" to={`/reading/${active.id}`}>
          <span>Незаконченный расклад ждёт вас</span>
          <small>открыть</small>
        </Link>
      )}
      <Link className="gold" to="/spreads" style={{ display: "grid", placeItems: "center", textDecoration: "none", marginTop: 16 }} data-testid="home-cta">
        Сделать расклад
      </Link>
      <nav className="menu">
        <Menu to="/decks/tarot" title="Карты Таро" text="78 классических карт" />
        <Menu to="/decks/gypsy" title="Цыганские карты" text="36 авторских карт" />
        <Menu to="/history" title="История раскладов" text="сохранённые толкования" />
        <Menu to="/shop" title="Магазин раскладов" text="пакеты и подписки" />
        <Menu to="/profile" title="Мой профиль" text="баланс и данные" />
        <Menu to="/help" title="Помощь" text="как это устроено" />
      </nav>
      <button className="ghost" style={{ marginTop: 12 }} onClick={() => reload()}>Обновить баланс</button>
    </section>
  );
}

function Menu({ to, title, text }: { to: string; title: string; text: string }) {
  return (
    <Link to={to} className="choice">
      <span>
        <strong>{title}</strong>
        <small style={{ display: "block" }}>{text}</small>
      </span>
      <span aria-hidden="true">›</span>
    </Link>
  );
}

export function Spreads() {
  const [items, setItems] = useState<Spread[]>([]);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Spread[]>("/api/v1/spreads").then(setItems).catch((reason: Error) => setError(reason.message));
  }, []);
  return (
    <section>
      <p className="eyebrow">тема</p>
      <h2>Какой расклад открыть</h2>
      <p className="lede">Вопрос вводить не нужно. Выберите тему, затем колоду.</p>
      {error && <p className="error">{error}</p>}
      <div className="menu">
        {items.map((item) => (
          <Link key={item.id} to={`/decks?spread=${item.id}`} className="choice">
            <span>
              <strong>{item.title}</strong>
              <small style={{ display: "block" }}>{item.description}</small>
            </span>
            <small>{item.pick_count} из {item.offered_count}</small>
          </Link>
        ))}
      </div>
    </section>
  );
}

export function DeckPick() {
  const [params] = useSearchParams();
  const spreadId = params.get("spread");
  const [decks, setDecks] = useState<Deck[]>([]);
  const navigate = useNavigate();
  const [error, setError] = useState("");
  useEffect(() => {
    api<Deck[]>("/api/v1/decks").then(setDecks).catch((reason: Error) => setError(reason.message));
  }, []);
  async function start(deckId: number) {
    if (!spreadId) return;
    try {
      const reading = await api<Reading>("/api/v1/readings", {
        method: "POST",
        body: JSON.stringify({ spread_id: Number(spreadId), deck_id: deckId }),
      });
      navigate(`/reading/${reading.id}`);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось начать");
    }
  }
  return (
    <section>
      <p className="eyebrow">колода</p>
      <h2>Выберите карты</h2>
      {error && <p className="error">{error}</p>}
      <div className="deck-grid">
        {decks.map((deck) => (
          <button key={deck.id} className="choice" onClick={() => start(deck.id)}>
            <span>
              <strong>{deck.title}</strong>
              <small style={{ display: "block" }}>{deck.description}</small>
            </span>
          </button>
        ))}
      </div>
    </section>
  );
}

export function Gallery() {
  const { slug = "" } = useParams();
  const [deck, setDeck] = useState<(Deck & { cards: { id: number; name: string; short_description: string; image_url: string }[] }) | null>(null);
  useEffect(() => {
    api<typeof deck>(`/api/v1/decks/${slug}`).then(setDeck).catch(() => setDeck(null));
  }, [slug]);
  if (!deck) return <p className="lede">Колода загружается…</p>;
  return (
    <section>
      <p className="eyebrow">{deck.is_demo ? "демонстрационная колода" : "колода"}</p>
      <h2>{deck.title}</h2>
      <p className="lede">{deck.description}</p>
      <div className="card-grid">
        {deck.cards.map((card) => (
          <article key={card.id} className="panel" style={{ padding: 10 }}>
            {card.image_url && <img src={card.image_url} alt="" />}
            <strong>{card.name}</strong>
            <p className="note">{card.short_description}</p>
          </article>
        ))}
      </div>
    </section>
  );
}

export function ReadingRoom() {
  const { id = "" } = useParams();
  const { reload } = useApp();
  const [reading, setReading] = useState<Reading | null>(null);
  const [error, setError] = useState("");
  const [opened, setOpened] = useState<number[]>([]);
  const navigate = useNavigate();
  useEffect(() => {
    api<Reading>(`/api/v1/readings/${id}`).then(setReading).catch((reason: Error) => setError(reason.message));
  }, [id]);
  useEffect(() => {
    if (reading?.status !== "completed") return;
    const timers = (reading.cards || []).map((_, cardIndex) =>
      window.setTimeout(() => setOpened((current) => (current.includes(cardIndex) ? current : [...current, cardIndex])), cardIndex * 450),
    );
    return () => timers.forEach(clearTimeout);
  }, [reading?.status, reading?.id, reading?.cards]);

  async function choose(slot: number) {
    if (!reading || reading.status !== "selecting") return;
    try {
      const next = await api<Reading>(`/api/v1/readings/${reading.id}/select`, {
        method: "POST",
        body: JSON.stringify({ slot_index: slot }),
      });
      haptic("select");
      setReading(next);
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось выбрать карту");
    }
  }

  async function reveal() {
    if (!reading) return;
    try {
      const next = await api<Reading>(`/api/v1/readings/${reading.id}/reveal`, { method: "POST" });
      haptic("tap");
      setReading(next);
      await reload();
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Не удалось открыть карты");
    }
  }

  async function cancel() {
    if (!reading) return;
    await api(`/api/v1/readings/${reading.id}/cancel`, { method: "POST" });
    navigate("/");
  }

  if (!reading) return <p className="lede">{error || "Раскладываем карты…"}</p>;
  if (reading.status === "completed" && reading.cards) {
    return (
      <section>
        <p className="eyebrow">{reading.spread?.title}</p>
        <h2>Ваш расклад</h2>
        <div className="result-list">
          {reading.cards.map((card, index) => (
            <article
              key={`${card.name}-${index}`}
              className={`reveal-card ${opened.includes(index) ? "" : "is-waiting"}`}
              data-testid="result-card"
            >
              {card.image_url && <img src={card.image_url} alt="" />}
              <p className="note">{card.position_title}</p>
              <h2 style={{ fontSize: 32 }}>{card.name}</h2>
              <p>{card.interpretation}</p>
            </article>
          ))}
        </div>
        <article className="panel" style={{ padding: 16, marginTop: 12 }}>
          <h2>Общее толкование</h2>
          <p className="summary" data-testid="summary">{reading.summary}</p>
        </article>
      </section>
    );
  }
  const picked = reading.selected_slots.length;
  return (
    <section>
      <p className="eyebrow">{reading.spread?.title}</p>
      <h2>Выберите {reading.pick_count} карты</h2>
      <p className="progress" data-testid="progress">{picked}/{reading.pick_count}</p>
      <p className="lede">Рубашки скрывают значения. Сервер откроет их только после кнопки.</p>
      {error && <p className="error">{error}</p>}
      <div className="card-grid">
        {Array.from({ length: reading.offered_count }, (_, slot) => {
          const selected = reading.selected_slots.includes(slot);
          return (
            <button
              key={slot}
              className={`card-slot ${selected ? "is-selected" : ""}`}
              data-testid="card-slot"
              aria-pressed={selected}
              aria-label={`Карта ${slot + 1}`}
              onClick={() => choose(slot)}
            >
              {reading.deck?.back_url && <img src={reading.deck.back_url} alt="" />}
            </button>
          );
        })}
      </div>
      <div style={{ display: "grid", gap: 8, marginTop: 16 }}>
        <button className="gold" disabled={picked !== reading.pick_count} onClick={reveal}>Открыть карты</button>
        <button className="ghost" onClick={cancel}>Отменить расклад</button>
      </div>
    </section>
  );
}

export function History() {
  const [items, setItems] = useState<{ id: number; spread_title: string; deck_title: string; completed_at: string | null }[]>([]);
  useEffect(() => {
    api<typeof items>("/api/v1/readings").then(setItems).catch(() => setItems([]));
  }, []);
  return (
    <section>
      <p className="eyebrow">память</p>
      <h2>История раскладов</h2>
      <div className="menu">
        {items.length === 0 && <p className="lede">Пока пусто. Первый расклад появится здесь после открытия карт.</p>}
        {items.map((item) => (
          <Link key={item.id} to={`/reading/${item.id}`} className="choice">
            <span>
              <strong>{item.spread_title}</strong>
              <small style={{ display: "block" }}>{item.deck_title}</small>
            </span>
            <small>{item.completed_at ? dateLabel(item.completed_at) : ""}</small>
          </Link>
        ))}
      </div>
    </section>
  );
}

export function Shop() {
  const [products, setProducts] = useState<Product[]>([]);
  const [message, setMessage] = useState("");
  const params = new URLSearchParams(window.location.search);
  const orderId = params.get("order");
  useEffect(() => {
    api<Product[]>("/api/v1/products").then(setProducts).catch((reason: Error) => setMessage(reason.message));
  }, []);
  useEffect(() => {
    if (!orderId) return;
    api<Order>(`/api/v1/orders/${orderId}/sync`).then((order) => {
      setMessage(order.status === "paid" ? "Оплата подтверждена. Расклады уже на балансе." : "Платёж ещё не подтверждён.");
    }).catch(() => undefined);
  }, [orderId]);
  async function buy(product: Product) {
    try {
      const order = await api<Order>("/api/v1/orders", { method: "POST", body: JSON.stringify({ product_id: product.id }) });
      if (!order.confirmation_url) return;
      const target = new URL(order.confirmation_url, window.location.origin);
      if (target.origin === window.location.origin) {
        window.location.assign(target.pathname);
      } else {
        openExternal(order.confirmation_url);
      }
    } catch (reason) {
      setMessage(reason instanceof Error ? reason.message : "Не удалось создать заказ");
    }
  }
  const groups = [
    ["single", "Один расклад"],
    ["pack", "Пакеты"],
    ["subscription", "Подписки"],
  ] as const;
  return (
    <section>
      <p className="eyebrow">магазин</p>
      <h2>Пополнить расклады</h2>
      <p className="lede">Цены задаёт владелец сервиса. Карты здесь не вводятся: оплата открывается на стороне платёжного сервиса.</p>
      {message && <p className="lede">{message}</p>}
      {groups.map(([kind, title]) => (
        <div key={kind} style={{ marginTop: 16 }}>
          <h2 style={{ fontSize: 28 }}>{title}</h2>
          <div className="shop-list">
            {products.filter((item) => item.kind === kind).map((item) => (
              <article key={item.id} className="panel" style={{ padding: 16 }}>
                <strong>{item.title}</strong>
                <p className="note">{item.description}</p>
                <p className="serif" style={{ fontSize: 32, margin: "8px 0" }}>{item.price_label}</p>
                <button className="gold" onClick={() => buy(item)}>Купить</button>
              </article>
            ))}
          </div>
        </div>
      ))}
    </section>
  );
}

export function MockPay() {
  const { publicId = "" } = useParams();
  const navigate = useNavigate();
  const [error, setError] = useState("");
  async function confirm() {
    try {
      await api(`/api/v1/payments/mock/confirm`, { method: "POST", body: JSON.stringify({ public_id: publicId }) });
      navigate("/profile?paid=1");
    } catch (reason) {
      setError(reason instanceof Error ? reason.message : "Тестовая оплата недоступна");
    }
  }
  return (
    <section>
      <p className="eyebrow">тестовая оплата</p>
      <h2>Песочница</h2>
      <p className="lede">Это не настоящий платёж. В production эта страница отключена. Деньги не списываются.</p>
      {error && <p className="error">{error}</p>}
      <button className="gold" onClick={confirm}>Подтвердить тестовую оплату</button>
    </section>
  );
}

export function Profile() {
  const { me, reload } = useApp();
  const [orders, setOrders] = useState<Order[]>([]);
  const [error, setError] = useState("");
  const paid = new URLSearchParams(window.location.search).get("paid");
  useEffect(() => {
    api<Order[]>("/api/v1/orders").then(setOrders).catch(() => undefined);
    if (paid) reload();
  }, [paid, reload]);
  async function remove() {
    if (!window.confirm("Удалить аккаунт и историю раскладов? Чеки и платежи останутся в обезличенном виде.")) return;
    await api("/api/v1/me", { method: "DELETE" });
    forgetSession();
    window.location.assign("/");
  }
  return (
    <section>
      <p className="eyebrow">профиль</p>
      <h2>{me.first_name || "Гость"}</h2>
      <p className="lede">{me.username ? `@${me.username}` : "Имя приходит из MAX, вводить его не нужно."}</p>
      {paid && <p className="lede">Если оплата прошла, баланс уже обновлён.</p>}
      <div className="balance">
        <article><span>Бесплатные</span><strong>{me.free_balance}</strong></article>
        <article><span>Купленные</span><strong>{me.paid_balance}</strong></article>
      </div>
      <p className="note">
        {me.subscription
          ? `Подписка «${me.subscription.title}» до ${dateLabel(me.subscription.ends_at)}. ${me.subscription.is_unlimited ? "Без ограничения числа раскладов." : `Осталось по подписке: ${me.subscription.readings_remaining}.`}`
          : "Активной подписки нет."}
      </p>
      <h2 style={{ fontSize: 28, marginTop: 18 }}>Покупки</h2>
      <div className="menu">
        {orders.length === 0 && <p className="note">Покупок пока нет.</p>}
        {orders.map((order) => (
          <article key={order.public_id} className="panel" style={{ padding: 14 }}>
            <strong>{order.title}</strong>
            <p className="note">{order.price_label} · {order.status === "paid" ? "оплачено" : order.status === "pending" ? "ожидает оплату" : order.status}</p>
            {order.npd_receipt_url && <a href={order.npd_receipt_url}>Чек самозанятого</a>}
            {order.status === "paid" && !order.npd_receipt_url && <p className="note">Чек по 422-ФЗ продавец формирует в «Мой налог» и добавит ссылку сюда.</p>}
          </article>
        ))}
      </div>
      {error && <p className="error">{error}</p>}
      <div style={{ display: "grid", gap: 8, marginTop: 16 }}>
        <Link className="ghost" to="/legal/terms" style={{ display: "grid", placeItems: "center", textDecoration: "none" }}>Пользовательское соглашение</Link>
        <Link className="ghost" to="/legal/privacy" style={{ display: "grid", placeItems: "center", textDecoration: "none" }}>Политика конфиденциальности</Link>
        <button className="danger" onClick={() => remove().catch((reason: Error) => setError(reason.message))}>Удалить аккаунт</button>
      </div>
    </section>
  );
}

export function Help() {
  const { config } = useApp();
  return (
    <section>
      <p className="eyebrow">помощь</p>
      <h2>Как пользоваться</h2>
      <p className="legal">{config.help_text}</p>
      <p className="note">Поддержка: {config.support_contact}</p>
      <p className="note">{config.disclaimer}</p>
    </section>
  );
}

export function PublicLegal() {
  const location = useLocation();
  const [config, setConfig] = useState<Config | null>(null);
  const [error, setError] = useState("");
  useEffect(() => {
    api<Config>("/api/v1/config").then(setConfig).catch((reason: Error) => setError(reason.message));
  }, []);
  if (!config) {
    return (
      <main className="app-frame">
        <p className="lede">{error || "Открываем страницу…"}</p>
      </main>
    );
  }
  const kind = location.pathname.startsWith("/legal/terms")
    ? "terms"
    : location.pathname.startsWith("/legal/privacy")
      ? "privacy"
      : "requisites";
  return (
    <main className="app-frame">
      <section>
        <p className="eyebrow">{config.app_name}</p>
        {kind === "requisites" ? (
          <>
            <h1>Реквизиты</h1>
            <p className="lede">Исполнитель — самозанятый. В сервисе оплачивается доступ к цифровым раскладам карт.</p>
            <article className="panel" style={{ padding: 16 }}>
              <p className="note">ФИО</p>
              <h2 style={{ fontSize: 28 }}>{config.owner_name}</h2>
              <p className="note">ИНН</p>
              <h2 style={{ fontSize: 32 }}>{config.owner_inn}</h2>
              <p className="note">Контакт</p>
              <p>{config.support_contact}</p>
            </article>
          </>
        ) : (
          <>
            <h1>{kind === "terms" ? "Соглашение" : "Конфиденциальность"}</h1>
            <p className="legal">{kind === "terms" ? config.terms_text : config.privacy_text}</p>
          </>
        )}
        <nav className="menu">
          <Link className="choice" to="/legal/requisites"><strong>Реквизиты</strong></Link>
          <Link className="choice" to="/legal/terms"><strong>Пользовательское соглашение</strong></Link>
          <Link className="choice" to="/legal/privacy"><strong>Политика конфиденциальности</strong></Link>
        </nav>
      </section>
    </main>
  );
}

export function Legal({ kind }: { kind: "terms" | "privacy" }) {
  const { config } = useApp();
  const text = kind === "terms" ? config.terms_text : config.privacy_text;
  return (
    <section>
      <h2>{kind === "terms" ? "Соглашение" : "Конфиденциальность"}</h2>
      <p className="legal">{text}</p>
    </section>
  );
}

export class ApiError extends Error {
  status: number;
  constructor(status: number, message: string) {
    super(message);
    this.status = status;
  }
}

const SESSION_KEY = "arcana-session";

export function rememberSession(token: string | undefined) {
  if (!token) return;
  sessionStorage.setItem(SESSION_KEY, token);
}

export function forgetSession() {
  sessionStorage.removeItem(SESSION_KEY);
}

export async function api<T>(path: string, options: RequestInit = {}): Promise<T> {
  const headers = new Headers(options.headers);
  if (options.body && !(options.body instanceof FormData)) {
    headers.set("Content-Type", "application/json");
  }
  headers.set("X-Requested-With", "XMLHttpRequest");
  const token = sessionStorage.getItem(SESSION_KEY);
  if (token) headers.set("Authorization", `Bearer ${token}`);
  const response = await fetch(path, { ...options, headers, credentials: "include" });
  if (!response.ok) {
    let detail = "Не удалось выполнить запрос";
    try {
      const payload = await response.json();
      if (payload.detail) detail = String(payload.detail);
    } catch {
      /* пустой ответ */
    }
    throw new ApiError(response.status, detail);
  }
  if (response.status === 204) return undefined as T;
  const text = await response.text();
  return (text ? JSON.parse(text) : undefined) as T;
}

export type Config = {
  app_name: string;
  welcome_text: string;
  support_contact: string;
  owner_name: string;
  owner_inn: string;
  terms_text: string;
  privacy_text: string;
  maintenance_mode: boolean;
  maintenance_message: string;
  disclaimer: string;
  help_text: string;
  dev_mode: boolean;
  bot_url?: string;
};

export type Me = {
  id: number;
  max_user_id: number | null;
  first_name: string;
  last_name: string;
  username: string;
  free_balance: number;
  paid_balance: number;
  unlimited: boolean;
  available: number | null;
  created_at: string | null;
  subscription: null | {
    title: string;
    ends_at: string;
    is_unlimited: boolean;
    readings_remaining: number | null;
    status: string;
  };
};

export type Deck = {
  id: number;
  slug: string;
  title: string;
  description: string;
  kind: string;
  allow_reversed: boolean;
  is_demo: boolean;
  back_url: string;
};

export type Spread = {
  id: number;
  slug: string;
  title: string;
  description: string;
  offered_count: number;
  pick_count: number;
  credit_cost: number;
  positions: { title: string; description: string }[];
};

export type ReadingCard = {
  position_title: string;
  name: string;
  image_url: string;
  interpretation: string;
  is_reversed: boolean;
};

export type Reading = {
  id: number;
  status: string;
  offered_count: number;
  pick_count: number;
  selected_slots: number[];
  credit_cost: number;
  spread: Spread | null;
  deck: Deck | null;
  cards: ReadingCard[] | null;
  summary: string;
  disclaimer: string;
  charge_source: string;
};

export type Product = {
  id: number;
  slug: string;
  kind: string;
  title: string;
  description: string;
  price_kopecks: number;
  price_label: string;
  readings_count: number | null;
  duration_days: number | null;
  is_unlimited: boolean;
};

export type Order = {
  public_id: string;
  status: string;
  amount_kopecks: number;
  price_label: string;
  title: string;
  confirmation_url: string;
  npd_status: string;
  npd_receipt_url: string;
};

import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, rememberSession, type Config, type Me } from "./api";
import { webApp } from "./max";

type SessionValue = {
  config: Config;
  me: Me;
  reload: () => Promise<void>;
};

const SessionContext = createContext<SessionValue | null>(null);

export function useApp() {
  const value = useContext(SessionContext);
  if (!value) throw new Error("Сессия ещё не готова");
  return value;
}

export function SessionGate({ children }: { children: ReactNode }) {
  const [config, setConfig] = useState<Config | null>(null);
  const [me, setMe] = useState<Me | null>(null);
  const [error, setError] = useState("");

  const reload = useCallback(async () => {
    setMe(await api<Me>("/api/v1/me"));
  }, []);

  useEffect(() => {
    let alive = true;
    (async () => {
      try {
        const nextConfig = await api<Config>("/api/v1/config");
        if (!alive) return;
        if (nextConfig.app_name) document.title = nextConfig.app_name;
        setConfig(nextConfig);
        if (nextConfig.maintenance_mode) return;
        const bridge = webApp();
        bridge?.ready?.();
        if (bridge?.initData) {
          const auth = await api<{ session_token?: string }>("/api/v1/auth/max", { method: "POST", body: JSON.stringify({ init_data: bridge.initData }) });
          rememberSession(auth.session_token);
        } else if (nextConfig.dev_mode) {
          const auth = await api<{ session_token?: string }>("/api/v1/auth/dev", { method: "POST" });
          rememberSession(auth.session_token);
        } else {
          setError("browser");
          return;
        }
        if (!alive) return;
        setMe(await api<Me>("/api/v1/me"));
      } catch (reason) {
        if (alive) setError(reason instanceof Error ? reason.message : "Не удалось войти");
      }
    })();
    return () => {
      alive = false;
    };
  }, []);

  const value = useMemo(() => (config && me ? { config, me, reload } : null), [config, me, reload]);

  if (config?.maintenance_mode) {
    return (
      <main className="app-frame">
        <p className="eyebrow">пауза</p>
        <h1>{config.app_name}</h1>
        <p className="lede">{config.maintenance_message}</p>
      </main>
    );
  }
  if (!value) {
    const openedInBrowser = error === "browser";
    return (
      <main className="app-frame">
        <p className="eyebrow">{config?.app_name || "колода"}</p>
        <h1>{openedInBrowser ? "Откройте в MAX" : "Открываем колоду"}</h1>
        <p className="lede">
          {openedInBrowser
            ? "Ссылка открыта в обычном браузере. Расклады доступны только из чата с ботом: мессенджер сам подтверждает, кто вы."
            : error || "Подготавливаем ваш профиль…"}
        </p>
        {openedInBrowser && config?.bot_url ? (
          <a className="gold" href={config.bot_url}>Открыть бота в MAX</a>
        ) : null}
      </main>
    );
  }
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

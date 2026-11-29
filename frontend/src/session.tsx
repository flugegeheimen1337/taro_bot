import { createContext, useCallback, useContext, useEffect, useMemo, useState, type ReactNode } from "react";
import { api, type Config, type Me } from "./api";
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
          await api("/api/v1/auth/max", { method: "POST", body: JSON.stringify({ init_data: bridge.initData }) });
        } else if (nextConfig.dev_mode) {
          await api("/api/v1/auth/dev", { method: "POST" });
        } else {
          setError("Откройте мини-приложение из чата с ботом в MAX.");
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
    return (
      <main className="app-frame">
        <p className="eyebrow">ночная аркана</p>
        <h1>Открываем колоду</h1>
        <p className="lede">{error || "Подготавливаем ваш профиль…"}</p>
      </main>
    );
  }
  return <SessionContext.Provider value={value}>{children}</SessionContext.Provider>;
}

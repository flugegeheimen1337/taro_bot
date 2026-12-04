import { useEffect } from "react";
import { NavLink, Route, Routes, useLocation, useNavigate } from "react-router-dom";
import { AdminApp } from "./admin";
import { Stars } from "./components/Stars";
import { webApp } from "./max";
import { DeckPick, Gallery, Help, History, Home, Legal, MockPay, Profile, PublicLegal, ReadingRoom, Shop, Spreads } from "./screens";
import { SessionGate } from "./session";

function Frame() {
  const location = useLocation();
  const navigate = useNavigate();
  useEffect(() => {
    const bridge = webApp();
    if (!bridge?.BackButton) return;
    const onBack = () => navigate(-1);
    if (location.pathname === "/") bridge.BackButton.hide();
    else {
      bridge.BackButton.show();
      bridge.BackButton.onClick(onBack);
    }
    return () => bridge.BackButton?.offClick(onBack);
  }, [location.pathname, navigate]);
  const hideTabs = location.pathname.startsWith("/pay/");
  return (
    <>
      <Stars />
      <main className="app-frame">
        <Routes>
          <Route path="/" element={<Home />} />
          <Route path="/spreads" element={<Spreads />} />
          <Route path="/decks" element={<DeckPick />} />
          <Route path="/decks/:slug" element={<Gallery />} />
          <Route path="/reading/:id" element={<ReadingRoom />} />
          <Route path="/history" element={<History />} />
          <Route path="/shop" element={<Shop />} />
          <Route path="/pay/mock/:publicId" element={<MockPay />} />
          <Route path="/profile" element={<Profile />} />
          <Route path="/help" element={<Help />} />
          <Route path="/legal/terms" element={<Legal kind="terms" />} />
          <Route path="/legal/privacy" element={<Legal kind="privacy" />} />
        </Routes>
      </main>
      {!hideTabs && (
        <nav className="tabbar">
          <NavLink to="/" end>Главная</NavLink>
          <NavLink to="/spreads">Расклад</NavLink>
          <NavLink to="/history">История</NavLink>
          <NavLink to="/shop">Магазин</NavLink>
        </nav>
      )}
    </>
  );
}

export function App() {
  const location = useLocation();
  if (location.pathname.startsWith("/admin")) return <AdminApp />;
  if (location.pathname.startsWith("/legal")) return <PublicLegal />;
  return (
    <SessionGate>
      <Frame />
    </SessionGate>
  );
}

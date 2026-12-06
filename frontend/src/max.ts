export type MaxWebApp = {
  initData?: string;
  platform?: string;
  ready?: () => void;
  openLink?: (url: string) => void;
  enableClosingConfirmation?: () => void;
  disableClosingConfirmation?: () => void;
  BackButton?: {
    show: () => void;
    hide: () => void;
    onClick: (callback: () => void) => void;
    offClick: (callback: () => void) => void;
  };
  HapticFeedback?: {
    impactOccurred?: (style: string) => void;
    selectionChanged?: () => void;
  };
};

declare global {
  interface Window {
    WebApp?: MaxWebApp;
  }
}

export function webApp(): MaxWebApp | undefined {
  return window.WebApp;
}

export function openExternal(url: string) {
  const bridge = webApp();
  if (bridge?.openLink) {
    bridge.openLink(url);
    return;
  }
  window.location.assign(url);
}

export function haptic(kind: "select" | "tap") {
  const feedback = webApp()?.HapticFeedback;
  if (!feedback) return;
  if (kind === "select") feedback.selectionChanged?.();
  else feedback.impactOccurred?.("light");
}

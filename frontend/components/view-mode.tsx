"use client";

import {
  createContext,
  useCallback,
  useContext,
  useEffect,
  useState,
} from "react";

export type ViewMode = "auto" | "phone" | "tablet" | "desktop";
export type EffectiveMode = Exclude<ViewMode, "auto">;

const STORAGE_KEY = "stax_view_mode";

type ViewModeCtx = {
  /** What the user picked (may be "auto") */
  mode: ViewMode;
  /** What we're actually rendering */
  effective: EffectiveMode;
  setMode: (m: ViewMode) => void;
};

const Ctx = createContext<ViewModeCtx>({
  mode: "auto",
  effective: "desktop",
  setMode: () => {},
});

function widthToMode(w: number): EffectiveMode {
  if (w < 640) return "phone";
  if (w < 1024) return "tablet";
  return "desktop";
}

export function ViewModeProvider({ children }: { children: React.ReactNode }) {
  const [mode, setModeState] = useState<ViewMode>("auto");
  const [autoMode, setAutoMode] = useState<EffectiveMode>("desktop");

  // Load saved preference + track window size for auto mode
  useEffect(() => {
    const saved = localStorage.getItem(STORAGE_KEY) as ViewMode | null;
    if (saved && ["auto", "phone", "tablet", "desktop"].includes(saved)) {
      setModeState(saved);
    }
    const onResize = () => setAutoMode(widthToMode(window.innerWidth));
    onResize();
    window.addEventListener("resize", onResize);
    return () => window.removeEventListener("resize", onResize);
  }, []);

  const setMode = useCallback((m: ViewMode) => {
    setModeState(m);
    localStorage.setItem(STORAGE_KEY, m);
  }, []);

  const effective: EffectiveMode = mode === "auto" ? autoMode : mode;

  return (
    <Ctx.Provider value={{ mode, effective, setMode }}>
      {children}
    </Ctx.Provider>
  );
}

export function useViewMode() {
  return useContext(Ctx);
}

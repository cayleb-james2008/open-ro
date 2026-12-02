import { createRoot } from "react-dom/client";
import "./index.css";
import { App } from "./App";
import { PanelErrorBoundary } from "./components/PanelErrorBoundary";

if (typeof document !== "undefined") {
  const root = document.documentElement;
  root.dataset.inputModality = "pointer";
  document.addEventListener(
    "pointerdown",
    () => {
      root.dataset.inputModality = "pointer";
    },
    true,
  );
  document.addEventListener(
    "keydown",
    (e) => {
      if (e.metaKey || e.ctrlKey || e.altKey) return;
      if (
        e.key === "Tab" ||
        e.key === "Escape" ||
        e.key === "Home" ||
        e.key === "End" ||
        e.key === "PageUp" ||
        e.key === "PageDown" ||
        e.key.startsWith("Arrow")
      ) {
        root.dataset.inputModality = "keyboard";
      }
    },
    true,
  );
}

createRoot(document.getElementById("root")!).render(
  <PanelErrorBoundary panelName="OpenRO Studio" onReset={() => window.location.reload()}>
    <App />
  </PanelErrorBoundary>,
);

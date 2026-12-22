import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { ReplayApp } from "./features/replay/ReplayApp";
import "./design/styles.css";

const root = document.getElementById("root");
if (!root) throw new Error("Replay root missing");
createRoot(root).render(
  <StrictMode>
    <ReplayApp />
  </StrictMode>,
);

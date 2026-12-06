import { StrictMode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "./App";
import { AuthProvider } from "./context/AuthContext";
import { LiveAnnouncerProvider } from "./context/LiveAnnouncerContext";
import "./styles/tokens.css";
import "./styles/global.css";
import "./styles/components.css";
import "./styles/data-display.css";

const rootEl = document.getElementById("root");
if (rootEl) {
  createRoot(rootEl).render(
    <StrictMode>
      <BrowserRouter>
        <AuthProvider>
          <LiveAnnouncerProvider>
            <App />
          </LiveAnnouncerProvider>
        </AuthProvider>
      </BrowserRouter>
    </StrictMode>,
  );
}

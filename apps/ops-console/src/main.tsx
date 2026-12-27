import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "@/App";
import { CrashBoundary } from "@/CrashBoundary";
import { AuthProvider } from "@/auth/useAuth";
import "leaflet/dist/leaflet.css";
import "@/index.css";

ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <CrashBoundary>
      <BrowserRouter>
        <AuthProvider>
          <App />
        </AuthProvider>
      </BrowserRouter>
    </CrashBoundary>
  </React.StrictMode>,
);

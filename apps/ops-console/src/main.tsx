import React from "react";
import ReactDOM from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import { App } from "@/App";
import { AskProvider } from "@/components/Ask";
import { CrashBoundary } from "@/CrashBoundary";
import { arrive } from "@/auth/handoff";
import { AuthProvider } from "@/auth/useAuth";
import { hereRoom } from "@/rooms";
import "@/index.css";

document.documentElement.dataset.room = hereRoom() ?? "dieuhanh";

void arrive().then(() => ReactDOM.createRoot(document.getElementById("root")!).render(
  <React.StrictMode>
    <CrashBoundary>
      <BrowserRouter>
        <AuthProvider>
          <AskProvider>
            <App />
          </AskProvider>
        </AuthProvider>
      </BrowserRouter>
    </CrashBoundary>
  </React.StrictMode>,
));

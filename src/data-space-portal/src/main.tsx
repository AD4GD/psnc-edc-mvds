import { StrictMode, type ReactNode } from "react";
import { createRoot } from "react-dom/client";
import { BrowserRouter } from "react-router-dom";
import "./styles/base.css";
import "./styles/layout.css";
import "./styles/components.css";
import "./styles/landing.css";
import App from "./App.tsx";
import { ApiProvider } from "./api/ApiProvider.tsx";
import { createHttpHub } from "./api/httpHub.ts";
import { KeycloakAuthProvider } from "./auth/KeycloakAuthProvider.tsx";
import { MockAuthProvider } from "./auth/MockAuthProvider.tsx";
import { applyBrand } from "./config/applyBrand.ts";
import { ConfigProvider } from "./config/ConfigContext.ts";
import { loadConfig } from "./config/loadConfig.ts";
import { ProfileProvider } from "./profile/ProfileProvider.tsx";

const config = await loadConfig();
applyBrand(config.brand);

let tree: ReactNode;
if (config.useMocks) {
  // Loaded on demand, so a deployment against the real hub does not ship the mock data.
  const { MockHub } = await import("./mock/MockHub.ts");
  const hub = new MockHub();
  const subscribe = (listener: () => void) => hub.subscribe(listener);
  tree = (
    <ApiProvider hub={hub} subscribe={subscribe}>
      <MockAuthProvider hub={hub}>
        <ProfileProvider>
          <App />
        </ProfileProvider>
      </MockAuthProvider>
    </ApiProvider>
  );
} else {
  let token: string | null = null;
  const hub = createHttpHub(config.apiBaseUrl, () => token);
  const onToken = (t: string | null) => {
    token = t;
  };
  tree = (
    <ApiProvider hub={hub}>
      <KeycloakAuthProvider config={config} onToken={onToken}>
        <ProfileProvider>
          <App />
        </ProfileProvider>
      </KeycloakAuthProvider>
    </ApiProvider>
  );
}

createRoot(document.getElementById("root")!).render(
  <StrictMode>
    <ConfigProvider config={config}>
      <BrowserRouter>{tree}</BrowserRouter>
    </ConfigProvider>
  </StrictMode>,
);

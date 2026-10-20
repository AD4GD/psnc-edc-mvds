import { StrictMode } from 'react'
import { createRoot } from 'react-dom/client'
import './index.css'
import './brand.css'
import App from './App.tsx'
import { loadConfig } from './config/loadConfig.ts';
import { ConfigProvider } from './config/ConfigContext.ts';
import { applyBrand } from './config/applyBrand.ts';
import { AuthProvider } from './auth/AuthContext.tsx';

const config = await loadConfig();
applyBrand(config.brand);

createRoot(document.getElementById('root')!).render(
  <StrictMode>
    <ConfigProvider config={config}>
      <AuthProvider config={config}>
        <App />
      </AuthProvider>
    </ConfigProvider>
  </StrictMode>,
)

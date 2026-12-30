import { useEffect } from 'react';
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { AuthProvider, useAuth } from './hooks/useAuth';
import { useAppConfig } from './hooks/useAppConfig';
import { ToastProvider } from './hooks/useToast';
import { ToastContainer } from './components/ui/Toast';
import { ZcaeLogo } from './components/ui/ZcaeLogo';
import { AppShell } from './components/layout/AppShell';
import { LoginPage } from './pages/LoginPage';
import { DashboardPage } from './pages/DashboardPage';
import { LeadsPage } from './pages/LeadsPage';
import { LeadDetailPage } from './pages/LeadDetailPage';
import { ApprovalsPage } from './pages/ApprovalsPage';
import { ConversationsPage } from './pages/ConversationsPage';
import { ServicesPage } from './pages/ServicesPage';
import { SettingsPage } from './pages/SettingsPage';
import { initNativeShell } from './lib/native';

function AuthGate() {
  const { status, loading } = useAuth();
  const { config } = useAppConfig();

  const isStandalone = config.operatingMode === 'standalone';

  if (!isStandalone && loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-canvas text-[#5F6368]">
        <ZcaeLogo size={48} />
        <div className="flex items-center gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-gblue" />
          <span className="text-sm font-medium text-[#1F1F1F]">Starting ZCAE…</span>
        </div>
      </div>
    );
  }

  if (!isStandalone && status?.password_enabled && !status.authenticated) {
    return <LoginPage />;
  }

  return (
    <Routes>
      <Route element={<AppShell />}>
        <Route path="/" element={<DashboardPage />} />
        <Route path="/leads" element={<LeadsPage />} />
        <Route path="/leads/:id" element={<LeadDetailPage />} />
        <Route path="/approvals" element={<ApprovalsPage />} />
        <Route path="/conversations" element={<ConversationsPage />} />
        <Route path="/services" element={<ServicesPage />} />
        <Route path="/settings" element={<SettingsPage />} />
        <Route path="*" element={<Navigate to="/" replace />} />
      </Route>
    </Routes>
  );
}

export default function App() {
  useEffect(() => {
    void initNativeShell();
  }, []);

  return (
    <HashRouter>
      <ToastProvider>
        <AuthProvider>
          <AuthGate />
          <ToastContainer />
        </AuthProvider>
      </ToastProvider>
    </HashRouter>
  );
}

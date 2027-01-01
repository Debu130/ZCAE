import { Suspense, lazy, useCallback, useEffect, useState } from 'react';
import { HashRouter, Navigate, Route, Routes } from 'react-router-dom';
import { Loader2 } from 'lucide-react';
import { AuthProvider, useAuth } from './hooks/useAuth';
import { useAppConfig } from './hooks/useAppConfig';
import { ToastProvider } from './hooks/useToast';
import { ToastContainer } from './components/ui/Toast';
import { ZcaeLogo } from './components/ui/ZcaeLogo';
import { ZcaeIntro, shouldShowIntro } from './components/intro/ZcaeIntro';
import { AppShell } from './components/layout/AppShell';
import { initNativeShell } from './lib/native';

// Lazy-load route pages so initial Android APK cold launch stays fast and light
const LoginPage = lazy(() => import('./pages/LoginPage').then((m) => ({ default: m.LoginPage })));
const DashboardPage = lazy(() => import('./pages/DashboardPage').then((m) => ({ default: m.DashboardPage })));
const ChatPage = lazy(() => import('./pages/ChatPage').then((m) => ({ default: m.ChatPage })));
const LeadsPage = lazy(() => import('./pages/LeadsPage').then((m) => ({ default: m.LeadsPage })));
const LeadDetailPage = lazy(() => import('./pages/LeadDetailPage').then((m) => ({ default: m.LeadDetailPage })));
const ApprovalsPage = lazy(() => import('./pages/ApprovalsPage').then((m) => ({ default: m.ApprovalsPage })));
const ConversationsPage = lazy(() => import('./pages/ConversationsPage').then((m) => ({ default: m.ConversationsPage })));
const ServicesPage = lazy(() => import('./pages/ServicesPage').then((m) => ({ default: m.ServicesPage })));
const SettingsPage = lazy(() => import('./pages/SettingsPage').then((m) => ({ default: m.SettingsPage })));

function RouteFallback() {
  return (
    <div className="flex min-h-[40vh] items-center justify-center text-[#5F6368]">
      <Loader2 className="h-5 w-5 animate-spin text-gblue" />
    </div>
  );
}

function AuthGate() {
  const { status, loading } = useAuth();
  const { config } = useAppConfig();

  const isStandalone = config.operatingMode === 'standalone';

  if (!isStandalone && loading) {
    return (
      <div className="flex min-h-screen flex-col items-center justify-center gap-3 bg-canvas text-[#5F6368]">
        <ZcaeLogo size={52} />
        <div className="flex items-center gap-2">
          <Loader2 className="h-4 w-4 animate-spin text-gblue" />
          <span className="text-sm font-medium text-[#1F1F1F]">Starting ZCAE…</span>
        </div>
      </div>
    );
  }

  if (!isStandalone && status?.password_enabled && !status.authenticated) {
    return (
      <Suspense fallback={<RouteFallback />}>
        <LoginPage />
      </Suspense>
    );
  }

  return (
    <Suspense fallback={<RouteFallback />}>
      <Routes>
        <Route element={<AppShell />}>
          <Route path="/" element={<DashboardPage />} />
          <Route path="/chat" element={<ChatPage />} />
          <Route path="/leads" element={<LeadsPage />} />
          <Route path="/leads/:id" element={<LeadDetailPage />} />
          <Route path="/approvals" element={<ApprovalsPage />} />
          <Route path="/conversations" element={<ConversationsPage />} />
          <Route path="/services" element={<ServicesPage />} />
          <Route path="/settings" element={<SettingsPage />} />
          <Route path="*" element={<Navigate to="/" replace />} />
        </Route>
      </Routes>
    </Suspense>
  );
}

export default function App() {
  const [showIntro, setShowIntro] = useState<boolean>(() => shouldShowIntro());

  useEffect(() => {
    void initNativeShell();
  }, []);

  const handleIntroDone = useCallback(() => {
    setShowIntro(false);
  }, []);

  return (
    <HashRouter>
      <ToastProvider>
        <AuthProvider>
          <AuthGate />
          {showIntro && <ZcaeIntro onFinish={handleIntroDone} />}
          <ToastContainer />
        </AuthProvider>
      </ToastProvider>
    </HashRouter>
  );
}

import React from 'react';
import { BrowserRouter, Navigate, Route, Routes } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { AuthProvider, useAuth } from './lib/auth';
import { AppShell } from './components/layout/AppShell';
import { LandingPage } from './pages/LandingPage';
import { LoginPage, RegisterPage } from './pages/AuthPages';
import { OnboardingPage } from './pages/OnboardingPage';
import { DashboardPage } from './pages/DashboardPage';
import { TicketsPage } from './pages/TicketsPage';
import { TicketDetailPage } from './pages/TicketDetailPage';
import { CopilotPage } from './pages/CopilotPage';
import { KnowledgeBasePage } from './pages/KnowledgeBasePage';
import { AutomationPage } from './pages/AutomationPage';
import { CustomerPortalPage } from './pages/CustomerPortalPage';
import { AnalyticsPage } from './pages/AnalyticsPage';
import { TeamPage } from './pages/TeamPage';
import { IntegrationsPage } from './pages/IntegrationsPage';
import { BillingPage } from './pages/BillingPage';
import { OrgSettingsPage } from './pages/OrgSettingsPage';
import { SuperAdminPage } from './pages/SuperAdminPage';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: {
      retry: 1,
      refetchOnWindowFocus: false,
    },
  },
});

function ProtectedRoute({
  children,
  allowedRoles,
}: {
  children: React.ReactNode;
  allowedRoles?: string[];
}) {
  const { user, role, loading } = useAuth();
  if (loading) {
    return (
      <div className="min-h-screen flex items-center justify-center text-xs text-slate-500">
        Loading workspace...
      </div>
    );
  }
  if (!user) {
    return <Navigate to="/login" replace />;
  }
  if (allowedRoles && role && !allowedRoles.includes(role)) {
    if (role === 'customer') return <Navigate to="/portal" replace />;
    if (role === 'super_admin') return <Navigate to="/admin" replace />;
    return <Navigate to="/app" replace />;
  }
  return <>{children}</>;
}

function WorkspaceShellRoute({
  children,
  allowedRoles = ['org_owner', 'support_manager', 'support_agent'],
}: {
  children: React.ReactNode;
  allowedRoles?: string[];
}) {
  return (
    <ProtectedRoute allowedRoles={allowedRoles}>
      <AppShell>{children}</AppShell>
    </ProtectedRoute>
  );
}

export function AppRoutes() {
  return (
    <Routes>
      <Route path="/" element={<LandingPage />} />
      <Route path="/login" element={<LoginPage />} />
      <Route path="/register" element={<RegisterPage />} />
      <Route
        path="/onboarding"
        element={
          <ProtectedRoute allowedRoles={['org_owner']}>
            <OnboardingPage />
          </ProtectedRoute>
        }
      />
      <Route path="/portal" element={<CustomerPortalPage />} />

      <Route path="/app" element={<WorkspaceShellRoute><DashboardPage /></WorkspaceShellRoute>} />
      <Route path="/app/tickets" element={<WorkspaceShellRoute><TicketsPage /></WorkspaceShellRoute>} />
      <Route path="/app/tickets/:ticketId" element={<WorkspaceShellRoute><TicketDetailPage /></WorkspaceShellRoute>} />
      <Route path="/app/copilot" element={<WorkspaceShellRoute><CopilotPage /></WorkspaceShellRoute>} />
      <Route path="/app/knowledge" element={<WorkspaceShellRoute><KnowledgeBasePage /></WorkspaceShellRoute>} />
      <Route
        path="/app/automation"
        element={
          <WorkspaceShellRoute allowedRoles={['org_owner', 'support_manager']}>
            <AutomationPage />
          </WorkspaceShellRoute>
        }
      />
      <Route
        path="/app/analytics"
        element={
          <WorkspaceShellRoute allowedRoles={['org_owner', 'support_manager']}>
            <AnalyticsPage />
          </WorkspaceShellRoute>
        }
      />
      <Route
        path="/app/team"
        element={
          <WorkspaceShellRoute allowedRoles={['org_owner', 'support_manager']}>
            <TeamPage />
          </WorkspaceShellRoute>
        }
      />
      <Route
        path="/app/integrations"
        element={
          <WorkspaceShellRoute allowedRoles={['org_owner', 'support_manager']}>
            <IntegrationsPage />
          </WorkspaceShellRoute>
        }
      />
      <Route
        path="/app/billing"
        element={
          <WorkspaceShellRoute allowedRoles={['org_owner']}>
            <BillingPage />
          </WorkspaceShellRoute>
        }
      />
      <Route
        path="/app/settings"
        element={
          <WorkspaceShellRoute allowedRoles={['org_owner']}>
            <OrgSettingsPage />
          </WorkspaceShellRoute>
        }
      />
      <Route
        path="/admin"
        element={
          <WorkspaceShellRoute allowedRoles={['super_admin']}>
            <SuperAdminPage />
          </WorkspaceShellRoute>
        }
      />
      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

export default function App() {
  return (
    <QueryClientProvider client={queryClient}>
      <AuthProvider>
        <BrowserRouter>
          <AppRoutes />
        </BrowserRouter>
      </AuthProvider>
    </QueryClientProvider>
  );
}

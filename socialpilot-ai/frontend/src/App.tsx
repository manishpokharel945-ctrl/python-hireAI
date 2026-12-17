import React, { useEffect } from 'react';
import { Navigate, Route, Routes } from 'react-router-dom';
import toast from 'react-hot-toast';
import { useAuth } from '@/contexts/AuthContext';
import { usePermissions } from '@/hooks/usePermission';
import AppLayout from '@/layouts/AppLayout';
import AuthLayout from '@/layouts/AuthLayout';
import MarketingLayout from '@/layouts/MarketingLayout';
import Spinner from '@/components/ui/Spinner';
import AcceptInvitePage from '@/pages/AcceptInvitePage';
import AISettingsPage from '@/pages/AISettingsPage';
import BillingPage from '@/pages/BillingPage';
import OnboardingPage from '@/pages/OnboardingPage';
import AdminPage from '@/pages/AdminPage';
import LegalPage from '@/pages/LegalPage';
import CustomersPage from '@/pages/CustomersPage';
import AnalyticsPage from '@/pages/AnalyticsPage';
import CreateBusinessPage from '@/pages/CreateBusinessPage';
import ContentStudioPage from '@/pages/ContentStudioPage';
import ContentCalendarPage from '@/pages/ContentCalendarPage';
import DashboardPage from '@/pages/DashboardPage';
import DesignSystemPage from '@/pages/DesignSystemPage';
import ForgotPasswordPage from '@/pages/ForgotPasswordPage';
import GoogleCallbackPage from '@/pages/GoogleCallbackPage';
import InboxPage from '@/pages/InboxPage';
import KnowledgePage from '@/pages/KnowledgePage';
import LandingPage from '@/pages/LandingPage';
import LoginPage from '@/pages/LoginPage';
import MetaCallbackPage from '@/pages/MetaCallbackPage';
import RegisterPage from '@/pages/RegisterPage';
import ResetPasswordPage from '@/pages/ResetPasswordPage';
import SettingsPage from '@/pages/SettingsPage';
import SocialAccountsPage from '@/pages/SocialAccountsPage';
import TeamPage from '@/pages/TeamPage';
import VerifyEmailPage from '@/pages/VerifyEmailPage';

function ProtectedRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <Spinner size="lg" />
      </div>
    );
  }
  if (!isAuthenticated) return <Navigate to="/login" replace />;
  return <>{children}</>;
}

function PublicAuthRoute({ children }: { children: React.ReactNode }) {
  const { isAuthenticated, isLoading } = useAuth();
  if (isLoading) {
    return (
      <div className="flex items-center justify-center h-screen">
        <Spinner size="lg" />
      </div>
    );
  }
  if (isAuthenticated) return <Navigate to="/dashboard" replace />;
  return <>{children}</>;
}

function PermissionGuard({
  anyOf,
  children,
}: {
  anyOf: string[];
  children: React.ReactNode;
}) {
  const { activeBusiness } = useAuth();
  const checks = usePermissions(anyOf);
  const allowed = checks.some(Boolean);

  useEffect(() => {
    if (activeBusiness && !allowed) {
      toast.error('You do not have permission to view this page.');
    }
  }, [activeBusiness, allowed]);

  if (activeBusiness && !allowed) {
    return <Navigate to="/dashboard" replace />;
  }
  return <>{children}</>;
}

export default function App() {
  return (
    <Routes>
      {/* Public Marketing */}
      <Route element={<MarketingLayout />}>
        <Route path="/" element={<LandingPage />} />
        <Route path="/legal/:type" element={<LegalPage />} />
      </Route>

      {/* Public Auth */}
      <Route
        element={
          <PublicAuthRoute>
            <AuthLayout />
          </PublicAuthRoute>
        }
      >
        <Route path="/login" element={<LoginPage />} />
        <Route path="/register" element={<RegisterPage />} />
        <Route path="/auth/google/callback" element={<GoogleCallbackPage />} />
        <Route path="/forgot-password" element={<ForgotPasswordPage />} />
        <Route path="/reset-password" element={<ResetPasswordPage />} />
        <Route path="/verify-email" element={<VerifyEmailPage />} />
      </Route>

      {/* Invite Acceptance */}
      <Route element={<AuthLayout />}>
        <Route path="/invite/accept" element={<AcceptInvitePage />} />
      </Route>

      {/* Development Design System */}
      {import.meta.env.DEV && <Route path="/dev/design-system" element={<DesignSystemPage />} />}

      {/* Protected Workspace */}
      <Route
        element={
          <ProtectedRoute>
            <AppLayout />
          </ProtectedRoute>
        }
      >
        <Route path="/dashboard" element={<DashboardPage />} />
        <Route path="/business/new" element={<CreateBusinessPage />} />
        <Route
          path="/inbox"
          element={
            <PermissionGuard anyOf={['inbox.view_all', 'inbox.view_assigned']}>
              <InboxPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/social-accounts"
          element={
            <PermissionGuard anyOf={['accounts.view']}>
              <SocialAccountsPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/social-accounts/callback/meta"
          element={
            <PermissionGuard anyOf={['accounts.connect']}>
              <MetaCallbackPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/team"
          element={
            <PermissionGuard anyOf={['team.view']}>
              <TeamPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/settings"
          element={
            <PermissionGuard anyOf={['business.view']}>
              <SettingsPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/settings/ai"
          element={
            <PermissionGuard anyOf={['ai.view']}>
              <AISettingsPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/content"
          element={
            <PermissionGuard anyOf={['content.view']}>
              <ContentStudioPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/calendar"
          element={
            <PermissionGuard anyOf={['content.view']}>
              <ContentCalendarPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/customers"
          element={
            <PermissionGuard anyOf={['customers.view']}>
              <CustomersPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/analytics"
          element={
            <PermissionGuard anyOf={['analytics.view']}>
              <AnalyticsPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/knowledge"
          element={
            <PermissionGuard anyOf={['knowledge.view']}>
              <KnowledgePage />
            </PermissionGuard>
          }
        />
        <Route
          path="/billing"
          element={
            <PermissionGuard anyOf={['billing.view']}>
              <BillingPage />
            </PermissionGuard>
          }
        />
        <Route
          path="/onboarding"
          element={
            <PermissionGuard anyOf={['business.view']}>
              <OnboardingPage />
            </PermissionGuard>
          }
        />
        <Route path="/admin" element={<AdminPage />} />
      </Route>

      <Route path="*" element={<Navigate to="/" replace />} />
    </Routes>
  );
}

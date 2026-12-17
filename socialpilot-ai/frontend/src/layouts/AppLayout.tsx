import React, { useState } from 'react';
import { Link, Outlet, useLocation, useNavigate } from 'react-router-dom';
import {
  BarChart3,
  BookOpen,
  Bot,
  Building2,
  Calendar,
  ChevronDown,
  ChevronLeft,
  ChevronRight,
  CreditCard,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  PenTool,
  Plus,
  Settings,
  Share2,
  Sparkles,
  UserCog,
  Users,
  X,
} from 'lucide-react';
import { useQuery } from '@tanstack/react-query';
import { useAuth } from '@/contexts/AuthContext';
import { usePermission, usePermissions } from '@/hooks/usePermission';
import { api } from '@/services/api';
import { cn } from '@/utils/cn';
import Avatar from '@/components/ui/Avatar';

interface NavItem {
  label: string;
  icon: React.ElementType;
  path: string;
  anyOfPermissions?: string[];
}

const NAV_ITEMS: NavItem[] = [
  { label: 'Overview', icon: LayoutDashboard, path: '/dashboard' },
  { label: 'Unified Inbox', icon: Inbox, path: '/inbox', anyOfPermissions: ['inbox.view_assigned', 'inbox.view_all'] },
  { label: 'AI Assistant', icon: Bot, path: '/settings/ai', anyOfPermissions: ['ai.view'] },
  { label: 'Social Accounts', icon: Share2, path: '/social-accounts', anyOfPermissions: ['accounts.view'] },
  { label: 'Content Studio', icon: PenTool, path: '/content', anyOfPermissions: ['content.view'] },
  { label: 'Content Calendar', icon: Calendar, path: '/calendar', anyOfPermissions: ['content.view'] },
  { label: 'Customers & Leads', icon: Users, path: '/customers', anyOfPermissions: ['customers.view'] },
  { label: 'Analytics', icon: BarChart3, path: '/analytics', anyOfPermissions: ['analytics.view'] },
  { label: 'Knowledge Base', icon: BookOpen, path: '/knowledge', anyOfPermissions: ['knowledge.view'] },
  { label: 'Team Management', icon: UserCog, path: '/team', anyOfPermissions: ['team.view'] },
  { label: 'Settings', icon: Settings, path: '/settings', anyOfPermissions: ['business.view'] },
  { label: 'Billing & Subscription', icon: CreditCard, path: '/billing', anyOfPermissions: ['billing.view'] },
  { label: 'Finish Setup', icon: Sparkles, path: '/onboarding', anyOfPermissions: ['business.view'] },
];

export default function AppLayout() {
  const [mobileOpen, setMobileOpen] = useState(false);
  const [collapsed, setCollapsed] = useState(false);
  const [businessMenuOpen, setBusinessMenuOpen] = useState(false);
  const location = useLocation();
  const navigate = useNavigate();
  const { user, activeBusiness, businesses, switchBusiness, logout } = useAuth();
  const canViewAI = usePermission('ai.view');

  const { data: approvalCountData } = useQuery({
    queryKey: ['ai-approvals-count', activeBusiness?.id],
    queryFn: () => api.get<{ count: number }>('/ai/approvals/count'),
    enabled: !!activeBusiness && canViewAI,
    refetchInterval: 30000,
  });
  const pendingApprovalCount = approvalCountData?.count ?? 0;

  const handleLogout = async () => {
    await logout();
    navigate('/login');
  };

  const handleSwitchBusiness = async (id: string) => {
    setBusinessMenuOpen(false);
    await switchBusiness(id);
  };

  return (
    <div className="flex h-screen bg-gray-50">
      {mobileOpen && (
        <div
          className="fixed inset-0 z-40 bg-black/50 lg:hidden"
          onClick={() => setMobileOpen(false)}
        />
      )}

      {/* Collapsible Sidebar */}
      <aside
        aria-label="Sidebar Navigation"
        className={cn(
          'fixed lg:static inset-y-0 left-0 z-50 flex flex-col bg-primary-950 text-white transition-all duration-200',
          collapsed ? 'lg:w-18' : 'w-64',
          mobileOpen ? 'translate-x-0' : '-translate-x-full lg:translate-x-0'
        )}
      >
        <div className="flex items-center justify-between px-4 h-16 border-b border-primary-800 shrink-0">
          <Link to="/dashboard" className="flex items-center gap-2.5 min-w-0">
            <div className="w-8 h-8 bg-accent-600 rounded-lg flex items-center justify-center shrink-0">
              <Sparkles className="w-5 h-5 text-white" />
            </div>
            {!collapsed && <span className="font-bold text-base truncate">SocialPilot AI</span>}
          </Link>
          <button
            type="button"
            aria-label="Close sidebar"
            className="lg:hidden p-1 text-gray-300 hover:text-white"
            onClick={() => setMobileOpen(false)}
          >
            <X className="w-5 h-5" />
          </button>
          <button
            type="button"
            aria-label={collapsed ? 'Expand sidebar' : 'Collapse sidebar'}
            className="hidden lg:inline-flex p-1 rounded text-gray-400 hover:text-white hover:bg-primary-800"
            onClick={() => setCollapsed((c) => !c)}
          >
            {collapsed ? <ChevronRight className="w-4 h-4" /> : <ChevronLeft className="w-4 h-4" />}
          </button>
        </div>

        {/* Nav items */}
        <nav className="flex-1 overflow-y-auto py-4 px-2.5 space-y-1 scrollbar-thin">
          {NAV_ITEMS.map((item) => (
            <SidebarLink
              key={item.path}
              item={item}
              collapsed={collapsed}
              isActive={location.pathname === item.path}
              badgeCount={item.path === '/settings/ai' ? pendingApprovalCount : undefined}
              onClick={() => setMobileOpen(false)}
            />
          ))}
        </nav>

        {/* User Footer */}
        <div className="p-3 border-t border-primary-800 shrink-0">
          {!collapsed && (
            <div className="flex items-center gap-3 px-2 mb-2.5">
              <Avatar name={user?.full_name} src={user?.avatar_url} size="sm" />
              <div className="min-w-0 flex-1">
                <p className="text-sm font-medium text-white truncate">{user?.full_name}</p>
                <p className="text-xs text-gray-400 truncate">{user?.email}</p>
              </div>
            </div>
          )}
          <button
            type="button"
            onClick={handleLogout}
            className={cn(
              'w-full flex items-center gap-3 px-3 py-2 rounded-lg text-sm text-gray-300 hover:text-white hover:bg-primary-800 transition-colors',
              collapsed && 'justify-center px-2'
            )}
          >
            <LogOut className="w-4 h-4 shrink-0" />
            {!collapsed && <span>Sign Out</span>}
          </button>
        </div>
      </aside>

      {/* Main Content Area */}
      <div className="flex-1 flex flex-col min-w-0">
        {/* Top Header with Business Switcher */}
        <header className="h-16 bg-white border-b border-gray-200 flex items-center justify-between px-4 lg:px-6 shrink-0">
          <div className="flex items-center gap-3">
            <button
              type="button"
              aria-label="Open menu"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden p-2 -ml-2 rounded-lg text-gray-600 hover:bg-gray-100"
            >
              <Menu className="w-5 h-5" />
            </button>

            {/* Business Switcher */}
            <div className="relative">
              <button
                type="button"
                onClick={() => setBusinessMenuOpen((o) => !o)}
                className="flex items-center gap-2 px-3 py-1.5 rounded-lg border border-gray-200 bg-gray-50 hover:bg-gray-100 text-sm font-medium text-gray-800 transition-colors"
              >
                <Building2 className="w-4 h-4 text-primary-800 shrink-0" />
                <span className="max-w-[180px] truncate">
                  {activeBusiness ? activeBusiness.name : 'Select Business'}
                </span>
                <ChevronDown className="w-4 h-4 text-gray-500" />
              </button>

              {businessMenuOpen && (
                <div className="absolute left-0 mt-2 w-64 rounded-xl bg-white shadow-lg border border-gray-200 py-1.5 z-40">
                  <div className="px-3 py-1.5 text-xs font-semibold text-gray-400 uppercase tracking-wider">
                    Workspaces
                  </div>
                  {businesses.map((biz) => (
                    <button
                      key={biz.id}
                      type="button"
                      onClick={() => handleSwitchBusiness(biz.id)}
                      className={cn(
                        'w-full text-left px-3 py-2 text-sm flex items-center justify-between hover:bg-gray-50',
                        biz.id === activeBusiness?.id && 'bg-accent-50 text-accent-700 font-medium'
                      )}
                    >
                      <span className="truncate">{biz.name}</span>
                      {biz.id === activeBusiness?.id && (
                        <span className="h-2 w-2 rounded-full bg-accent-600 shrink-0" />
                      )}
                    </button>
                  ))}
                  <div className="border-t border-gray-100 mt-1 pt-1">
                    <button
                      type="button"
                      onClick={() => {
                        setBusinessMenuOpen(false);
                        navigate('/business/new');
                      }}
                      className="w-full text-left px-3 py-2 text-sm text-accent-600 hover:bg-accent-50 flex items-center gap-2 font-medium"
                    >
                      <Plus className="w-4 h-4" />
                      Create New Workspace
                    </button>
                  </div>
                </div>
              )}
            </div>
          </div>

          <div className="flex items-center gap-3">
            {import.meta.env.DEV && (
              <Link
                to="/dev/design-system"
                className="text-xs font-medium text-gray-500 hover:text-gray-800 px-2.5 py-1 rounded border border-gray-200"
              >
                Design System
              </Link>
            )}
          </div>
        </header>

        <main className="flex-1 overflow-y-auto pb-16 lg:pb-0">
          <Outlet />
        </main>

        {/* Responsive Mobile Bottom Bar */}
        <nav
          aria-label="Mobile Navigation"
          className="lg:hidden fixed bottom-0 inset-x-0 bg-white border-t border-gray-200 flex items-center justify-around h-14 z-30"
        >
          <Link to="/dashboard" className="flex flex-col items-center text-[11px] text-gray-600">
            <LayoutDashboard className="w-5 h-5" />
            <span>Overview</span>
          </Link>
          <Link to="/inbox" className="flex flex-col items-center text-[11px] text-gray-600">
            <Inbox className="w-5 h-5" />
            <span>Inbox</span>
          </Link>
          <Link to="/team" className="flex flex-col items-center text-[11px] text-gray-600">
            <UserCog className="w-5 h-5" />
            <span>Team</span>
          </Link>
          <Link to="/settings" className="flex flex-col items-center text-[11px] text-gray-600">
            <Settings className="w-5 h-5" />
            <span>Settings</span>
          </Link>
        </nav>
      </div>
    </div>
  );
}

function SidebarLink({
  item,
  collapsed,
  isActive,
  badgeCount,
  onClick,
}: {
  item: NavItem;
  collapsed: boolean;
  isActive: boolean;
  badgeCount?: number;
  onClick: () => void;
}) {
  const { activeBusiness } = useAuth();
  const checks = usePermissions(item.anyOfPermissions || []);
  const hasPermission = !item.anyOfPermissions || checks.some(Boolean);

  // Hide permission-gated items when user lacks access (always keep Overview visible)
  if (item.anyOfPermissions && activeBusiness && !hasPermission) {
    return null;
  }

  const Icon = item.icon;
  return (
    <Link
      to={item.path}
      onClick={onClick}
      title={collapsed ? item.label : undefined}
      className={cn(
        'flex items-center gap-3 px-3 py-2.5 rounded-lg text-sm transition-colors',
        collapsed && 'justify-center px-2',
        isActive
          ? 'bg-accent-600/20 text-accent-300 font-medium'
          : 'text-gray-300 hover:text-white hover:bg-primary-800'
      )}
    >
      <Icon className="w-5 h-5 shrink-0" />
      {!collapsed && (
        <span className="flex-1 flex items-center justify-between gap-2 min-w-0">
          <span className="truncate">{item.label}</span>
          {badgeCount !== undefined && badgeCount > 0 && (
            <span className="px-1.5 py-0.5 text-[11px] font-semibold rounded-full bg-warning-500 text-white">
              {badgeCount}
            </span>
          )}
        </span>
      )}
    </Link>
  );
}

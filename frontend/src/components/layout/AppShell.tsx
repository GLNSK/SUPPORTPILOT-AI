import React, { useState } from 'react';
import { Link, NavLink, useNavigate } from 'react-router-dom';
import { useQuery, useMutation, useQueryClient } from '@tanstack/react-query';
import {
  BarChart3,
  Bell,
  BookOpen,
  Bot,
  CreditCard,
  Inbox,
  LayoutDashboard,
  LogOut,
  Menu,
  Plug,
  Settings,
  ShieldCheck,
  Sparkles,
  Users,
  Workflow,
  X,
} from 'lucide-react';
import { api } from '../../lib/api';
import { useAuth } from '../../lib/auth';
import { cn } from '../ui';

interface NavItem {
  to: string;
  label: string;
  icon: React.ReactNode;
  roles?: string[];
}

const NAV_ITEMS: NavItem[] = [
  { to: '/app', label: 'Dashboard', icon: <LayoutDashboard className="h-4 w-4" />, roles: ['org_owner', 'support_manager', 'support_agent'] },
  { to: '/app/tickets', label: 'Tickets', icon: <Inbox className="h-4 w-4" />, roles: ['org_owner', 'support_manager', 'support_agent'] },
  { to: '/app/copilot', label: 'AI Copilot', icon: <Bot className="h-4 w-4" />, roles: ['org_owner', 'support_manager', 'support_agent'] },
  { to: '/app/knowledge', label: 'Knowledge Base', icon: <BookOpen className="h-4 w-4" />, roles: ['org_owner', 'support_manager', 'support_agent'] },
  { to: '/app/automation', label: 'Automation', icon: <Workflow className="h-4 w-4" />, roles: ['org_owner', 'support_manager'] },
  { to: '/app/analytics', label: 'Analytics', icon: <BarChart3 className="h-4 w-4" />, roles: ['org_owner', 'support_manager'] },
  { to: '/app/team', label: 'Team', icon: <Users className="h-4 w-4" />, roles: ['org_owner', 'support_manager'] },
  { to: '/app/integrations', label: 'Integrations', icon: <Plug className="h-4 w-4" />, roles: ['org_owner', 'support_manager'] },
  { to: '/app/billing', label: 'Billing', icon: <CreditCard className="h-4 w-4" />, roles: ['org_owner'] },
  { to: '/app/settings', label: 'Org Settings', icon: <Settings className="h-4 w-4" />, roles: ['org_owner'] },
  { to: '/admin', label: 'Super Admin', icon: <ShieldCheck className="h-4 w-4" />, roles: ['super_admin'] },
];

export function AppShell({ children }: { children: React.ReactNode }) {
  const { user, organization, role, logout } = useAuth();
  const navigate = useNavigate();
  const queryClient = useQueryClient();
  const [mobileOpen, setMobileOpen] = useState(false);
  const [notifOpen, setNotifOpen] = useState(false);

  const { data: notifData } = useQuery({
    queryKey: ['notifications'],
    queryFn: () =>
      api.get<{
        unread_count: number;
        items: Array<{ id: string; title: string; message: string; is_read: boolean; ticket_id?: string | null; created_at: string }>;
      }>('/notifications'),
    enabled: !!user,
    refetchInterval: 30000,
  });

  const markRead = useMutation({
    mutationFn: (id: string) => api.patch(`/notifications/${id}/read`),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: ['notifications'] }),
  });

  const visibleNav = NAV_ITEMS.filter((item) => !item.roles || (role && item.roles.includes(role)));

  return (
    <div className="min-h-screen bg-surface-bg flex">
      {/* Sidebar */}
      <aside
        className={cn(
          'fixed inset-y-0 left-0 z-40 w-60 bg-white border-r border-slate-200/90 flex flex-col transition-transform lg:static lg:translate-x-0',
          mobileOpen ? 'translate-x-0' : '-translate-x-full'
        )}
      >
        <div className="h-14 px-4 flex items-center justify-between border-b border-slate-100">
          <Link to={role === 'super_admin' ? '/admin' : '/app'} className="flex items-center gap-2.5">
            <div className="h-8 w-8 rounded-lg bg-brand-600 text-white flex items-center justify-center shadow-sm">
              <Sparkles className="h-4 w-4" />
            </div>
            <div>
              <span className="text-sm font-semibold tracking-tight text-slate-900">SupportPilot</span>
              <span className="ml-1 text-xs font-medium text-brand-600">AI</span>
            </div>
          </Link>
          <button
            type="button"
            onClick={() => setMobileOpen(false)}
            className="lg:hidden p-1 text-slate-500 hover:text-slate-900"
          >
            <X className="h-4 w-4" />
          </button>
        </div>

        {organization && (
          <div className="mx-3 mt-3 rounded-lg bg-slate-50 border border-slate-200/70 px-3 py-2">
            <p className="text-xs font-medium text-slate-900 truncate">{organization.name}</p>
            <p className="text-[11px] text-slate-500 capitalize">{role?.replace('_', ' ')}</p>
          </div>
        )}

        <nav className="flex-1 px-3 py-3 space-y-0.5 overflow-y-auto">
          {visibleNav.map((item) => (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.to === '/app' || item.to === '/admin'}
              onClick={() => setMobileOpen(false)}
              className={({ isActive }) =>
                cn(
                  'flex items-center gap-2.5 px-3 py-2 rounded-lg text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-brand-50 text-brand-700'
                    : 'text-slate-600 hover:bg-slate-100/80 hover:text-slate-900'
                )
              }
            >
              {item.icon}
              <span>{item.label}</span>
            </NavLink>
          ))}
        </nav>

        <div className="p-3 border-t border-slate-100">
          <div className="flex items-center justify-between gap-2 px-2 py-1.5">
            <div className="min-w-0">
              <p className="text-xs font-medium text-slate-900 truncate">{user?.full_name}</p>
              <p className="text-[11px] text-slate-500 truncate">{user?.email}</p>
            </div>
            <button
              type="button"
              onClick={async () => {
                await logout();
                navigate('/login');
              }}
              title="Sign out"
              className="rounded-lg p-1.5 text-slate-400 hover:bg-slate-100 hover:text-slate-700"
            >
              <LogOut className="h-4 w-4" />
            </button>
          </div>
        </div>
      </aside>

      {/* Main Content */}
      <div className="flex-1 flex flex-col min-w-0">
        <header className="h-14 bg-white/90 backdrop-blur border-b border-slate-200/80 px-4 lg:px-6 flex items-center justify-between sticky top-0 z-30">
          <div className="flex items-center gap-3">
            <button
              type="button"
              onClick={() => setMobileOpen(true)}
              className="lg:hidden rounded-lg p-1.5 text-slate-600 hover:bg-slate-100"
              aria-label="Open menu"
            >
              <Menu className="h-5 w-5" />
            </button>
            <span className="text-xs font-medium text-slate-500 hidden sm:inline">
              Human-in-the-Loop Customer Support Workspace
            </span>
          </div>

          <div className="relative flex items-center gap-3">
            {organization && (
              <Link
                to="/portal"
                className="text-xs font-medium text-slate-600 hover:text-brand-600 px-2.5 py-1.5 rounded-lg border border-slate-200 bg-white"
              >
                Customer Portal
              </Link>
            )}
            <button
              type="button"
              onClick={() => setNotifOpen((v) => !v)}
              className="relative rounded-lg p-2 text-slate-500 hover:bg-slate-100 hover:text-slate-800"
              aria-label="Notifications"
            >
              <Bell className="h-4 w-4" />
              {(notifData?.unread_count || 0) > 0 && (
                <span className="absolute top-1 right-1 h-2 w-2 rounded-full bg-brand-600" />
              )}
            </button>

            {notifOpen && (
              <div className="absolute right-0 top-11 w-80 rounded-xl border border-slate-200 bg-white shadow-elevated p-3 z-50">
                <div className="flex items-center justify-between pb-2 border-b border-slate-100">
                  <span className="text-xs font-semibold text-slate-900">Notifications</span>
                  <span className="text-[11px] text-slate-500">{notifData?.unread_count || 0} unread</span>
                </div>
                <div className="max-h-72 overflow-y-auto divide-y divide-slate-100 mt-1">
                  {notifData?.items.length ? (
                    notifData.items.slice(0, 8).map((n) => (
                      <div
                        key={n.id}
                        onClick={() => {
                          if (!n.is_read) markRead.mutate(n.id);
                          if (n.ticket_id) {
                            setNotifOpen(false);
                            navigate(`/app/tickets/${n.ticket_id}`);
                          }
                        }}
                        className={cn(
                          'py-2.5 px-2 rounded-lg cursor-pointer hover:bg-slate-50',
                          !n.is_read && 'bg-brand-50/40'
                        )}
                      >
                        <p className="text-xs font-medium text-slate-900">{n.title}</p>
                        <p className="text-[11px] text-slate-500 mt-0.5">{n.message}</p>
                      </div>
                    ))
                  ) : (
                    <p className="py-6 text-center text-xs text-slate-500">No notifications yet.</p>
                  )}
                </div>
              </div>
            )}
          </div>
        </header>

        <main className="flex-1 p-4 lg:p-6 max-w-7xl w-full mx-auto">{children}</main>
      </div>
    </div>
  );
}

import { useEffect } from 'react';
import { NavLink } from 'react-router-dom';
import {
  LayoutDashboard,
  Sparkles,
  Users,
  ShieldCheck,
  MessageSquare,
  Briefcase,
  Settings,
  X,
  LogOut,
  User,
} from 'lucide-react';
import { cn } from '../../lib/cn';
import { ZcaeLogo } from '../ui/ZcaeLogo';
import type { OutreachEngineState, UserPublic } from '../../types/api';

interface SidebarProps {
  pendingApprovals: number;
  engineState: OutreachEngineState;
  apiOffline: boolean;
  isStandalone: boolean;
  passwordEnabled: boolean;
  user?: UserPublic | null;
  onLogout: () => void;
  mobileOpen: boolean;
  onCloseMobile: () => void;
}

const NAV_ITEMS = [
  { to: '/', label: 'Dashboard', icon: LayoutDashboard, end: true },
  { to: '/chat', label: 'AI Chat', icon: Sparkles },
  { to: '/leads', label: 'Leads & CRM', icon: Users },
  { to: '/approvals', label: 'Approval Queue', icon: ShieldCheck, badgeKey: 'approvals' as const },
  { to: '/conversations', label: 'Inbox', icon: MessageSquare },
  { to: '/services', label: 'Services & Playbook', icon: Briefcase },
  { to: '/settings', label: 'Settings & AI Hub', icon: Settings },
];

export function Sidebar({
  pendingApprovals,
  engineState,
  apiOffline,
  isStandalone,
  passwordEnabled,
  user,
  onLogout,
  mobileOpen,
  onCloseMobile,
}: SidebarProps) {
  useEffect(() => {
    if (!mobileOpen) return;
    const onKey = (e: KeyboardEvent) => {
      if (e.key === 'Escape') onCloseMobile();
    };
    document.addEventListener('keydown', onKey);
    return () => document.removeEventListener('keydown', onKey);
  }, [mobileOpen, onCloseMobile]);

  const statusDotClass =
    !isStandalone && apiOffline
      ? 'bg-rose-400'
      : engineState === 'running'
        ? 'bg-emerald-400'
        : engineState === 'paused'
          ? 'bg-amber-400'
          : 'bg-slate-400';

  const statusText =
    !isStandalone && apiOffline
      ? 'API Offline'
      : engineState === 'running'
        ? 'Engine Running'
        : engineState === 'paused'
          ? 'Engine Paused'
          : 'Engine Stopped';

  const content = (
    <div className="flex h-full w-60 flex-col bg-rail text-slate-200 select-none">
      {/* Brand */}
      <div className="flex h-[60px] items-center justify-between border-b border-slate-800 px-4">
        <div className="flex items-center gap-2.5">
          <ZcaeLogo size={32} className="shrink-0" />
          <div className="min-w-0 leading-tight">
            <p className="truncate text-sm font-semibold text-white tracking-tight">ZCAE</p>
            <p className="truncate text-[10px] font-medium uppercase tracking-wider text-slate-400">
              AI Executive
            </p>
          </div>
        </div>
        <button
          type="button"
          onClick={onCloseMobile}
          className="rounded-md p-1 text-slate-400 hover:bg-slate-800 hover:text-white lg:hidden"
          aria-label="Close navigation"
        >
          <X className="h-4 w-4" />
        </button>
      </div>

      {/* Navigation */}
      <nav aria-label="Sidebar navigation" className="flex-1 space-y-1 overflow-y-auto px-3 py-4">
        {NAV_ITEMS.map((item) => {
          const Icon = item.icon;
          return (
            <NavLink
              key={item.to}
              to={item.to}
              end={item.end}
              onClick={onCloseMobile}
              className={({ isActive }) =>
                cn(
                  'group flex items-center justify-between rounded-xl px-3 py-2 text-sm font-medium transition-colors',
                  isActive
                    ? 'bg-gblue text-white shadow-sm'
                    : 'text-slate-300 hover:bg-slate-800/80 hover:text-white'
                )
              }
            >
              <span className="flex items-center gap-2.5 truncate">
                <Icon className="h-4 w-4 shrink-0" />
                <span className="truncate">{item.label}</span>
              </span>
              {item.badgeKey === 'approvals' && pendingApprovals > 0 && (
                <span className="ml-2 inline-flex min-w-[20px] items-center justify-center rounded-full bg-amber-500 px-1.5 py-0.5 text-[10px] font-bold text-slate-950 tabular-nums">
                  {pendingApprovals > 99 ? '99+' : pendingApprovals}
                </span>
              )}
            </NavLink>
          );
        })}
      </nav>

      {/* Bottom User & Engine Status */}
      <div className="border-t border-slate-800 p-3 space-y-2">
        {user && (
          <div className="flex items-center gap-2 rounded-xl bg-slate-800/60 px-3 py-2">
            <div className="flex h-6 w-6 shrink-0 items-center justify-center rounded-full bg-gblue/20 text-sky-300">
              <User className="h-3.5 w-3.5" />
            </div>
            <div className="min-w-0 flex-1">
              <p className="truncate text-xs font-medium text-white">{user.username}</p>
              <p className="truncate text-[10px] text-slate-400">
                {user.email || user.role}
              </p>
            </div>
          </div>
        )}
        <div className="rounded-xl bg-slate-800/70 px-3 py-2.5">
          <div className="flex items-center gap-2">
            <span className={cn('h-2 w-2 rounded-full shrink-0', statusDotClass)} />
            <span className="truncate text-xs font-medium text-slate-200">{statusText}</span>
          </div>
          <p className="mt-1 text-[10px] text-slate-400">
            {isStandalone ? 'Mode B • On-Device Storage' : 'Mode A • SQLite • /api'}
          </p>
        </div>
        {passwordEnabled && (
          <button
            type="button"
            onClick={onLogout}
            className="flex w-full items-center gap-2 rounded-xl px-3 py-2 text-xs font-medium text-slate-400 hover:bg-slate-800 hover:text-white transition-colors"
          >
            <LogOut className="h-3.5 w-3.5" />
            Sign Out
          </button>
        )}
      </div>
    </div>
  );

  return (
    <>
      {/* Desktop sidebar */}
      <aside className="hidden lg:fixed lg:inset-y-0 lg:left-0 lg:z-30 lg:block">
        {content}
      </aside>

      {/* Mobile drawer */}
      {mobileOpen && (
        <div
          className="fixed inset-0 z-50 flex lg:hidden"
          role="dialog"
          aria-modal="true"
          aria-label="Navigation menu"
        >
          <div
            className="fixed inset-0 bg-slate-950/60 backdrop-blur-[1px]"
            onClick={onCloseMobile}
          />
          <div className="relative z-10 h-full">{content}</div>
        </div>
      )}
    </>
  );
}

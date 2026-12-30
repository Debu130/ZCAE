import { NavLink, useLocation } from 'react-router-dom';
import {
  Home,
  Users,
  ShieldCheck,
  MessageSquare,
  Settings,
} from 'lucide-react';
import { cn } from '../../lib/cn';
import { triggerLightHaptic } from '../../lib/native';

interface BottomNavProps {
  pendingApprovals: number;
}

const NAV_ITEMS = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/leads', label: 'Leads', icon: Users },
  { to: '/approvals', label: 'Queue', icon: ShieldCheck, badge: true },
  { to: '/conversations', label: 'Inbox', icon: MessageSquare },
  { to: '/settings', label: 'Settings', icon: Settings },
];

/** Google Material 3 Bottom Navigation Bar with rounded pill active indicator. */
export function BottomNav({ pendingApprovals }: BottomNavProps) {
  const location = useLocation();

  return (
    <nav
      aria-label="Primary navigation"
      className="fixed bottom-0 inset-x-0 z-40 lg:hidden border-t border-[#E8EAED] bg-[#F8F9FA]/95 backdrop-blur-md pb-safe"
    >
      <div className="mx-auto grid max-w-lg grid-cols-5 px-2 py-2">
        {NAV_ITEMS.map(({ to, label, icon: Icon, badge }) => {
          const isActive =
            to === '/' ? location.pathname === '/' : location.pathname.startsWith(to);

          return (
            <NavLink
              key={to}
              to={to}
              onClick={() => void triggerLightHaptic()}
              className="group flex flex-col items-center justify-center gap-1 py-0.5 text-center select-none active:scale-95 transition-transform duration-150"
            >
              <div
                className={cn(
                  'relative flex h-8 w-14 items-center justify-center rounded-full transition-all duration-200 ease-out',
                  isActive
                    ? 'bg-accent-light text-accent-ink shadow-[0_1px_2px_rgba(26,115,232,0.12)]'
                    : 'text-[#5F6368] group-hover:bg-black/5'
                )}
              >
                <Icon className={cn('h-[19px] w-[19px]', isActive && 'stroke-[2.25]')} />
                {badge && pendingApprovals > 0 && (
                  <span className="absolute -top-0.5 right-2 flex h-4 min-w-[16px] items-center justify-center rounded-full bg-gred px-1 text-[10px] font-bold text-white shadow-sm">
                    {pendingApprovals > 9 ? '9+' : pendingApprovals}
                  </span>
                )}
              </div>
              <span
                className={cn(
                  'text-[11px] leading-none transition-colors',
                  isActive ? 'font-semibold text-accent-ink' : 'font-medium text-[#5F6368]'
                )}
              >
                {label}
              </span>
            </NavLink>
          );
        })}
      </div>
    </nav>
  );
}

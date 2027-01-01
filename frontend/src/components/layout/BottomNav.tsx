import { NavLink, useLocation } from 'react-router-dom';
import {
  Home,
  Sparkles,
  Users,
  MessageSquare,
  Settings,
} from 'lucide-react';
import { cn } from '../../lib/cn';
import { triggerLightHaptic } from '../../lib/native';

const NAV_ITEMS: Array<{
  to: string;
  label: string;
  icon: typeof Home;
}> = [
  { to: '/', label: 'Home', icon: Home },
  { to: '/chat', label: 'Chat', icon: Sparkles },
  { to: '/leads', label: 'Leads', icon: Users },
  { to: '/conversations', label: 'Inbox', icon: MessageSquare },
  { to: '/settings', label: 'Settings', icon: Settings },
];

/** Google Material 3 Bottom Navigation Bar with rounded pill active indicator. */
export function BottomNav() {
  const location = useLocation();

  return (
    <nav
      aria-label="Primary navigation"
      className="fixed bottom-0 inset-x-0 z-40 lg:hidden border-t border-[#E8EAED] bg-[#F8F9FA]/95 backdrop-blur-md pb-safe"
    >
      <div className="mx-auto grid max-w-lg grid-cols-5 px-2 py-2">
        {NAV_ITEMS.map(({ to, label, icon: Icon }) => {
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
                    ? 'bg-gradient-to-r from-[#DBEAFE] to-[#E0E7FF] text-[#1D4ED8] shadow-[0_2px_6px_rgba(37,99,235,0.16)]'
                    : 'text-[#64748B] group-hover:bg-black/5'
                )}
              >
                <Icon className={cn('h-[19px] w-[19px]', isActive && 'stroke-[2.25]')} />
              </div>
              <span
                className={cn(
                  'text-[11px] leading-none transition-colors',
                  isActive ? 'font-semibold text-[#1D4ED8]' : 'font-medium text-[#64748B]'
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

import { Menu, Search, WifiOff } from 'lucide-react';
import { useState, type FormEvent } from 'react';
import { useNavigate } from 'react-router-dom';
import { Badge } from '../ui/Badge';
import type { OutreachEngineState } from '../../types/api';

interface TopbarProps {
  title: string;
  engineState: OutreachEngineState;
  apiOffline: boolean;
  onOpenMobile: () => void;
}

export function Topbar({ title, engineState, apiOffline, onOpenMobile }: TopbarProps) {
  const [query, setQuery] = useState('');
  const navigate = useNavigate();

  const handleSearch = (e: FormEvent) => {
    e.preventDefault();
    const trimmed = query.trim();
    if (trimmed) {
      navigate(`/leads?q=${encodeURIComponent(trimmed)}`);
    } else {
      navigate('/leads');
    }
  };

  return (
    <header className="sticky top-0 z-20 flex h-[60px] items-center justify-between gap-4 border-b border-slate-200 bg-white/95 px-4 backdrop-blur lg:px-6">
      <div className="flex items-center gap-3 min-w-0">
        <button
          type="button"
          onClick={onOpenMobile}
          className="rounded-lg p-1.5 text-slate-600 hover:bg-slate-100 lg:hidden"
          aria-label="Open menu"
        >
          <Menu className="h-5 w-5" />
        </button>
        <h1 className="truncate text-base font-semibold text-slate-900 tracking-tight">
          {title}
        </h1>
      </div>

      <div className="flex items-center gap-3">
        <form onSubmit={handleSearch} className="hidden md:block relative w-64">
          <Search className="pointer-events-none absolute left-2.5 top-1/2 h-3.5 w-3.5 -translate-y-1/2 text-slate-400" />
          <input
            type="search"
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Search leads..."
            className="h-8 w-full rounded-lg border border-slate-200 bg-slate-50 pl-8 pr-3 text-xs text-slate-900 placeholder:text-slate-400 focus:border-indigo-500 focus:bg-white focus:outline-none focus:ring-2 focus:ring-indigo-500/20"
          />
        </form>

        {apiOffline ? (
          <Badge variant="danger" size="md">
            <WifiOff className="h-3 w-3" />
            API Offline
          </Badge>
        ) : (
          <Badge
            variant={
              engineState === 'running'
                ? 'success'
                : engineState === 'paused'
                ? 'warning'
                : 'neutral'
            }
            size="md"
          >
            <span
              className={`h-1.5 w-1.5 rounded-full ${
                engineState === 'running'
                  ? 'bg-emerald-500'
                  : engineState === 'paused'
                  ? 'bg-amber-500'
                  : 'bg-slate-400'
              }`}
            />
            {engineState === 'running'
              ? 'Outreach Running'
              : engineState === 'paused'
              ? 'Paused'
              : 'Stopped'}
          </Badge>
        )}
      </div>
    </header>
  );
}

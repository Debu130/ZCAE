import { useEffect, useState } from 'react';
import { ZcaeLogo } from '../ui/ZcaeLogo';

const INTRO_SEEN_KEY = 'zcae_intro_seen_v1';

interface ZcaeIntroProps {
  forceShow?: boolean;
  onFinish: () => void;
}

/**
 * Creative "Executive Awakening" animated intro for ZCAE.
 * Pure GPU-composited CSS/SVG motion — zero extra bundle weight, 60/120fps smooth.
 */
export function ZcaeIntro({ forceShow = false, onFinish }: ZcaeIntroProps) {
  const [phase, setPhase] = useState<'enter' | 'hold' | 'exit'>('enter');

  useEffect(() => {
    const prefersReduced =
      typeof window !== 'undefined' &&
      window.matchMedia?.('(prefers-reduced-motion: reduce)').matches;

    if (!forceShow && prefersReduced) {
      sessionStorage.setItem(INTRO_SEEN_KEY, '1');
      onFinish();
      return;
    }

    const t1 = window.setTimeout(() => setPhase('hold'), 650);
    const t2 = window.setTimeout(() => setPhase('exit'), prefersReduced ? 350 : 1950);
    const t3 = window.setTimeout(() => {
      try {
        sessionStorage.setItem(INTRO_SEEN_KEY, '1');
      } catch {
        // ignore storage restrictions
      }
      onFinish();
    }, prefersReduced ? 550 : 2450);

    return () => {
      window.clearTimeout(t1);
      window.clearTimeout(t2);
      window.clearTimeout(t3);
    };
  }, [forceShow, onFinish]);

  const handleSkip = () => {
    try {
      sessionStorage.setItem(INTRO_SEEN_KEY, '1');
    } catch {
      // ignore
    }
    setPhase('exit');
    window.setTimeout(onFinish, 260);
  };

  return (
    <div
      role="status"
      aria-label="ZCAE launching"
      className={`fixed inset-0 z-[100] flex flex-col items-center justify-center overflow-hidden bg-gradient-to-br from-[#F7F9FF] via-[#EEF2FF] to-[#E5ECF7] transition-all duration-500 ease-[cubic-bezier(0.22,1,0.36,1)] ${
        phase === 'exit' ? 'opacity-0 scale-105 pointer-events-none' : 'opacity-100 scale-100'
      }`}
    >
      {/* Ambient floating aurora orbs */}
      <div className="pointer-events-none absolute -top-24 -left-20 h-72 w-72 rounded-full bg-[#3B82F6]/20 blur-3xl zcae-orb-a" />
      <div className="pointer-events-none absolute -bottom-24 -right-16 h-80 w-80 rounded-full bg-[#7C3AED]/20 blur-3xl zcae-orb-b" />
      <div className="pointer-events-none absolute top-1/3 right-1/4 h-48 w-48 rounded-full bg-[#06B6D4]/15 blur-3xl zcae-orb-a" />

      {/* Subtle Skip pill */}
      <button
        type="button"
        onClick={handleSkip}
        className="absolute top-5 right-5 pt-safe rounded-full bg-white/70 border border-slate-200/80 backdrop-blur-md px-3.5 py-1.5 text-[11px] font-semibold text-slate-600 shadow-sm hover:bg-white hover:text-slate-900 transition-all"
      >
        Skip
      </button>

      {/* Center Stage: Orbital Neural Rings + Executive Hat Drop */}
      <div className="relative flex h-48 w-48 items-center justify-center">
        {/* Outer rotating gradient arc */}
        <div className="absolute inset-0 rounded-full border border-indigo-300/40 zcae-orbit-slow">
          <span className="absolute -top-1.5 left-1/2 -translate-x-1/2 h-3 w-3 rounded-full bg-gradient-to-br from-[#2563EB] to-[#60A5FA] shadow-[0_0_12px_rgba(37,99,235,0.65)]" />
        </div>

        {/* Inner counter-rotating dashed orbit */}
        <div className="absolute inset-4 rounded-full border border-dashed border-violet-400/50 zcae-orbit-reverse">
          <span className="absolute -bottom-1.5 left-1/2 -translate-x-1/2 h-2.5 w-2.5 rounded-full bg-gradient-to-br from-[#7C3AED] to-[#C084FC] shadow-[0_0_10px_rgba(124,58,237,0.6)]" />
          <span className="absolute top-1/2 -right-1 -translate-y-1/2 h-2 w-2 rounded-full bg-gradient-to-br from-[#10B981] to-[#34D399] shadow-[0_0_10px_rgba(16,185,129,0.55)]" />
        </div>

        {/* Soft expanding pulse ring */}
        <div className="absolute h-28 w-28 rounded-[30%] bg-indigo-400/15 zcae-ring-pulse" />

        {/* Frosted glass pedestal with executive hat logo drop */}
        <div className="relative z-10 flex h-24 w-24 items-center justify-center rounded-[28px] bg-white/85 backdrop-blur-xl ring-1 ring-white shadow-[0_18px_45px_rgba(30,41,59,0.16)] zcae-hat-drop">
          <ZcaeLogo size={76} className="ring-0 shadow-none" />
        </div>
      </div>

      {/* Letter-spaced shimmer title */}
      <div className="mt-4 flex items-center gap-3 zcae-text-rise">
        {['Z', 'C', 'A', 'E'].map((ch, idx) => (
          <span
            key={ch}
            style={{ animationDelay: `${260 + idx * 75}ms` }}
            className="text-2xl font-bold tracking-wider bg-gradient-to-br from-[#0F172A] via-[#3730A3] to-[#2563EB] bg-clip-text text-transparent zcae-letter-in"
          >
            {ch}
          </span>
        ))}
      </div>

      {/* Tagline pill */}
      <div className="mt-3 rounded-full bg-white/75 border border-indigo-100 backdrop-blur-md px-4 py-1.5 shadow-sm zcae-tagline-in">
        <p className="text-[11px] font-semibold tracking-wide text-[#3730A3]">
          Your Zero-Cost AI Executive
        </p>
      </div>
    </div>
  );
}

export function shouldShowIntro(): boolean {
  try {
    return sessionStorage.getItem(INTRO_SEEN_KEY) !== '1';
  } catch {
    return false;
  }
}

export function resetIntroFlag(): void {
  try {
    sessionStorage.removeItem(INTRO_SEEN_KEY);
  } catch {
    // ignore
  }
}

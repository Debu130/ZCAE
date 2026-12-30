interface ZcaeLogoProps {
  size?: number;
  className?: string;
}

/** Minimal geometric Material 3 monogram mark for ZCAE. */
export function ZcaeLogo({ size = 32, className = '' }: ZcaeLogoProps) {
  return (
    <svg
      width={size}
      height={size}
      viewBox="0 0 40 40"
      fill="none"
      xmlns="http://www.w3.org/2000/svg"
      className={className}
      aria-label="ZCAE logo"
    >
      <rect width="40" height="40" rx="12" fill="#1A73E8" />
      <path
        d="M12.5 13.5H27.5L13.5 26.5H27.5"
        stroke="#FFFFFF"
        strokeWidth="3.2"
        strokeLinecap="round"
        strokeLinejoin="round"
      />
      <circle cx="29.5" cy="11" r="2.6" fill="#D3E3FD" />
    </svg>
  );
}

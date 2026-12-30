import { cn } from '../../lib/cn';

interface ZcaeLogoProps {
  size?: number;
  className?: string;
}

/** Crisp studio-rendered ZCAE executive hat logo mark. */
export function ZcaeLogo({ size = 32, className = '' }: ZcaeLogoProps) {
  return (
    <img
      src="./brand/zcae-logo.png"
      alt="ZCAE logo"
      width={size}
      height={size}
      draggable={false}
      style={{ width: size, height: size }}
      className={cn(
        'select-none object-cover rounded-[26%] ring-1 ring-black/[0.08] shadow-[0_1px_3px_rgba(15,23,42,0.12)]',
        className
      )}
    />
  );
}

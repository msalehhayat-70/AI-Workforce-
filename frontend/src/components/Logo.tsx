/** Original mark: ek manager node jo teen agent nodes se juda hai. */
export function LogoMark({ size = 28 }: { size?: number }) {
  return (
    <svg width={size} height={size} viewBox="0 0 32 32" fill="none" aria-hidden="true" className="logo-mark">
      <path d="M16 11v5M16 16 7 22M16 16l9 6M16 16v7" stroke="currentColor" strokeWidth="1.6" strokeLinecap="round" />
      <circle cx="16" cy="8" r="4.5" fill="var(--primary)" />
      <circle cx="7" cy="24" r="3" fill="var(--agent-research)" />
      <circle cx="16" cy="26" r="3" fill="var(--agent-content)" />
      <circle cx="25" cy="24" r="3" fill="var(--agent-seo)" />
    </svg>
  );
}

export function Logo() {
  return (
    <span className="logo">
      <LogoMark />
      <span className="logo-text">AI Virtual Workforce</span>
    </span>
  );
}

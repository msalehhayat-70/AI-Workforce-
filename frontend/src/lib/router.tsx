import { useSyncExternalStore, type AnchorHTMLAttributes, type MouseEvent } from "react";

// Chhota sa History-API router. Abhi sirf 3-4 routes hain, is liye extra dependency nahi li.
// Zaroorat barhne par isay react-router se badla ja sakta hai (sirf yeh file aur Link/navigate imports).

export function navigate(to: string, replace = false): void {
  if (window.location.pathname === to) return;
  window.history[replace ? "replaceState" : "pushState"](null, "", to);
  window.dispatchEvent(new PopStateEvent("popstate"));
}

function subscribe(onChange: () => void): () => void {
  window.addEventListener("popstate", onChange);
  return () => window.removeEventListener("popstate", onChange);
}

export function usePath(): string {
  return useSyncExternalStore(subscribe, () => window.location.pathname);
}

type LinkProps = Omit<AnchorHTMLAttributes<HTMLAnchorElement>, "href"> & { to: string };

export function Link({ to, onClick, children, ...rest }: LinkProps) {
  function handle(e: MouseEvent<HTMLAnchorElement>) {
    onClick?.(e);
    const modified = e.metaKey || e.ctrlKey || e.shiftKey || e.altKey || e.button !== 0;
    if (e.defaultPrevented || modified) return; // new tab wagera ke liye browser ka default chalne do
    e.preventDefault();
    navigate(to);
  }
  return (
    <a href={to} onClick={handle} {...rest}>
      {children}
    </a>
  );
}

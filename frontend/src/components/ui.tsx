import { ArrowPathIcon, ExclamationTriangleIcon } from "@heroicons/react/20/solid";
import type { ButtonHTMLAttributes, ReactNode } from "react";
import type { CheckStatus, Health } from "../types";

export const HEALTH_TEXT: Record<Health, string> = {
  healthy: "text-sage",
  warning: "text-brass",
  critical: "text-rust",
  unknown: "text-dim",
};

export const HEALTH_BG: Record<Health, string> = {
  healthy: "bg-sage",
  warning: "bg-brass",
  critical: "bg-rust",
  unknown: "bg-dim",
};

export const CHECK_TEXT: Record<CheckStatus, string> = {
  pass: "text-sage",
  warn: "text-brass",
  fail: "text-rust",
  skip: "text-dim",
};

export const HEALTH_WORD: Record<Health, string> = {
  healthy: "Healthy",
  warning: "Degraded",
  critical: "Failing",
  unknown: "Not checked",
};

export function Panel({ id, title, meta, action, children, className = "" }: {
  id?: string; title?: ReactNode; meta?: ReactNode; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section id={id} className={`panel scroll-mt-6 ${className}`}>
      {(title || action) && (
        <header className="flex flex-wrap items-end justify-between gap-3 border-b border-fern/70 px-5 pb-3 pt-4">
          <div>
            <h2 className="font-display text-[22px] font-semibold leading-none tracking-wide text-parch">{title}</h2>
            {meta && <p className="mt-1.5 text-[13px] text-sage">{meta}</p>}
          </div>
          {action}
        </header>
      )}
      {children}
    </section>
  );
}

export function Button({ variant = "ghost", busy, children, className = "", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost"; busy?: boolean }) {
  const styles = {
    primary: "bg-parch text-void hover:bg-[#e6d6b4] font-semibold shadow-[inset_0_-2px_0_rgb(0_0_0/0.18)]",
    ghost: "border border-fern text-parch hover:border-sage hover:bg-fern/30",
  }[variant];
  return (
    <button
      {...rest}
      disabled={busy || rest.disabled}
      className={`inline-flex items-center justify-center gap-2 rounded-[4px] px-3.5 py-2 text-sm transition-colors disabled:cursor-not-allowed disabled:opacity-45 ${styles} ${className}`}
    >
      {busy && <ArrowPathIcon className="size-4 animate-spin" aria-hidden />}
      {children}
    </button>
  );
}

export function IconButton({ label, children, ...rest }: ButtonHTMLAttributes<HTMLButtonElement> & { label: string }) {
  return (
    <button
      {...rest}
      aria-label={label}
      title={label}
      className="grid size-8 place-items-center rounded-[4px] text-sage transition-colors hover:bg-fern/40 hover:text-parch disabled:opacity-35"
    >
      {children}
    </button>
  );
}

/** Hatched tag on anything that did not come from a real tunnel. */
export function SimTag({ compact = false }: { compact?: boolean }) {
  return (
    <span
      className="hatch inline-flex items-center rounded-[3px] border border-parch/35 px-1.5 py-px text-[11px] font-medium leading-4 text-parch/85"
      title="Simulated data — not a real VPN connection"
    >
      {compact ? "Sim" : "Simulated"}
    </span>
  );
}

export function Lamp({ health, live = false }: { health: Health; live?: boolean }) {
  return (
    <span className={`relative inline-block size-2.5 rounded-full ${HEALTH_BG[health]} ${live ? "blip" : ""}`} aria-hidden>
      <span className={`absolute -inset-1 rounded-full opacity-25 ${HEALTH_BG[health]}`} />
    </span>
  );
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 px-5 py-8 text-sm text-sage">
      <ArrowPathIcon className="size-4 animate-spin" aria-hidden /> {label}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-5 py-12 text-center">
      <p className="font-display text-lg font-semibold text-parch">{title}</p>
      {children && <div className="mx-auto mt-1 max-w-sm text-sm text-sage">{children}</div>}
    </div>
  );
}

export function ErrorNote({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-[4px] border border-rust/60 bg-rust/10 px-4 py-3 text-sm text-parch">
      <ExclamationTriangleIcon className="mt-0.5 size-4 shrink-0 text-rust" aria-hidden />
      <p className="flex-1 whitespace-pre-line">{message}</p>
      {onRetry && (
        <button onClick={onRetry} className="font-medium text-parch underline decoration-brass underline-offset-4 hover:text-brass">Retry</button>
      )}
    </div>
  );
}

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

export const CHECK_BG: Record<CheckStatus, string> = {
  pass: "bg-sage",
  warn: "bg-brass",
  fail: "bg-rust",
  skip: "bg-dim",
};

export const HEALTH_WORD: Record<Health, string> = {
  healthy: "Healthy",
  warning: "Degraded",
  critical: "Failing",
  unknown: "Not checked",
};

/** Inset group with an optional small heading above it. */
export function Group({ title, action, children, className = "" }: {
  title?: ReactNode; action?: ReactNode; children: ReactNode; className?: string;
}) {
  return (
    <section className={className}>
      {(title || action) && (
        <div className="mb-2 flex items-end justify-between gap-3 px-1">
          {title && <h3 className="text-[12px] font-semibold text-sage">{title}</h3>}
          {action}
        </div>
      )}
      <div className="group-box overflow-hidden">{children}</div>
    </section>
  );
}

export function Button({ variant = "ghost", busy, children, className = "", ...rest }:
  ButtonHTMLAttributes<HTMLButtonElement> & { variant?: "primary" | "ghost"; busy?: boolean }) {
  const styles = variant === "primary" ? "glass-strong text-parch" : "glass text-parch hover:bg-[rgb(217_199_163/0.12)]";
  return (
    <button
      {...rest}
      disabled={busy || rest.disabled}
      className={`inline-flex h-7 items-center justify-center gap-1.5 rounded-full px-3 text-[12.5px] font-medium transition-colors disabled:cursor-not-allowed disabled:opacity-40 ${styles} ${className}`}
    >
      {busy && <ArrowPathIcon className="size-3.5 animate-spin" aria-hidden />}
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
      className="glass grid size-7 place-items-center rounded-full text-sage transition-colors hover:text-parch disabled:opacity-35"
    >
      {children}
    </button>
  );
}

/** Glass status pill with a coloured dot. */
export function StatusPill({ health, children }: { health: Health; children: ReactNode }) {
  return (
    <span className="glass inline-flex h-6 items-center gap-1.5 rounded-full px-2.5 text-[12px] text-parch">
      <span className={`size-1.5 rounded-full ${HEALTH_BG[health]}`} aria-hidden />
      {children}
    </span>
  );
}

export function Dot({ className }: { className: string }) {
  return <span className={`inline-block size-2 shrink-0 rounded-full ${className}`} aria-hidden />;
}

export function SimTag() {
  return <span className="rounded-full border border-parch/20 px-1.5 text-[10.5px] text-parch/70">Simulated</span>;
}

export function Loading({ label = "Loading…" }: { label?: string }) {
  return (
    <div className="flex items-center gap-2 px-4 py-6 text-[12.5px] text-sage">
      <ArrowPathIcon className="size-4 animate-spin" aria-hidden /> {label}
    </div>
  );
}

export function Empty({ title, children }: { title: string; children?: ReactNode }) {
  return (
    <div className="px-6 py-12 text-center">
      <p className="text-[15px] font-semibold text-parch">{title}</p>
      {children && <div className="mx-auto mt-1.5 max-w-sm text-[12.5px] leading-relaxed text-sage">{children}</div>}
    </div>
  );
}

export function ErrorNote({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div role="alert" className="flex items-start gap-3 rounded-xl border border-rust/40 bg-rust/10 px-4 py-3 text-[12.5px] text-parch">
      <ExclamationTriangleIcon className="mt-0.5 size-4 shrink-0 text-rust" aria-hidden />
      <p className="flex-1 whitespace-pre-line">{message}</p>
      {onRetry && <Button onClick={onRetry}>Retry</Button>}
    </div>
  );
}

/** One row inside a Group, macOS Settings style. */
export function Row({ children, onClick, selected = false, className = "" }: {
  children: ReactNode; onClick?: () => void; selected?: boolean; className?: string;
}) {
  const Tag = onClick ? "button" : "div";
  return (
    <Tag
      onClick={onClick}
      className={`flex w-full items-center gap-3 border-b hairline px-4 py-2.5 text-left last:border-b-0 ${onClick ? "transition-colors hover:bg-parch/[0.04]" : ""} ${selected ? "bg-brass/[0.14]" : ""} ${className}`}
    >
      {children}
    </Tag>
  );
}

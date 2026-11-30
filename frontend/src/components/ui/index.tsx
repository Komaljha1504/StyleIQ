import clsx from "clsx";
import { Loader2 } from "lucide-react";
import type { ButtonHTMLAttributes, InputHTMLAttributes, ReactNode, SelectHTMLAttributes } from "react";
import { forwardRef } from "react";

type Variant = "primary" | "secondary" | "ghost" | "danger" | "accent";
const variants: Record<Variant, string> = {
  primary: "bg-ink text-paper hover:bg-ink-soft disabled:bg-muted",
  accent: "bg-clay text-paper hover:brightness-110 disabled:opacity-60",
  secondary: "bg-paper text-ink border border-line-strong hover:border-ink disabled:opacity-50",
  ghost: "text-ink-soft hover:text-ink hover:bg-sand disabled:opacity-50",
  danger: "bg-paper text-danger border border-danger/40 hover:bg-danger-soft disabled:opacity-50",
};

interface ButtonProps extends ButtonHTMLAttributes<HTMLButtonElement> {
  variant?: Variant;
  size?: "sm" | "md" | "lg";
  loading?: boolean;
  icon?: ReactNode;
}

export const Button = forwardRef<HTMLButtonElement, ButtonProps>(function Button(
  { variant = "primary", size = "md", loading, icon, className, children, disabled, ...rest },
  ref,
) {
  const sizes = { sm: "h-8 px-3 text-[13px] gap-1.5", md: "h-10 px-4 text-sm gap-2", lg: "h-12 px-6 text-[15px] gap-2" };
  return (
    <button
      ref={ref}
      className={clsx(
        "inline-flex items-center justify-center rounded-md font-medium transition-colors duration-150 cursor-pointer disabled:cursor-not-allowed whitespace-nowrap",
        variants[variant],
        sizes[size],
        className,
      )}
      disabled={disabled || loading}
      {...rest}
    >
      {loading ? <Loader2 className="size-4 animate-spin" aria-hidden /> : icon}
      {children}
    </button>
  );
});

interface FieldProps {
  label?: string;
  hint?: string;
  error?: string;
  children: ReactNode;
  htmlFor?: string;
}

export function Field({ label, hint, error, children, htmlFor }: FieldProps) {
  return (
    <div className="flex flex-col gap-1.5">
      {label && (
        <label htmlFor={htmlFor} className="text-[13px] font-medium text-ink-soft">
          {label}
        </label>
      )}
      {children}
      {error ? (
        <p className="text-xs text-danger" role="alert">
          {error}
        </p>
      ) : (
        hint && <p className="text-xs text-muted">{hint}</p>
      )}
    </div>
  );
}

const inputBase =
  "h-10 w-full rounded-md border border-line-strong bg-paper px-3 text-sm text-ink placeholder:text-muted/80 focus:border-ink focus:outline-none transition-colors";

export const Input = forwardRef<HTMLInputElement, InputHTMLAttributes<HTMLInputElement>>(function Input(
  { className, ...rest },
  ref,
) {
  return <input ref={ref} className={clsx(inputBase, className)} {...rest} />;
});

export const Select = forwardRef<HTMLSelectElement, SelectHTMLAttributes<HTMLSelectElement>>(function Select(
  { className, children, ...rest },
  ref,
) {
  return (
    <select ref={ref} className={clsx(inputBase, "pr-8 appearance-none bg-[length:12px] bg-no-repeat bg-[right_12px_center]", className)}
      style={{ backgroundImage: "url(\"data:image/svg+xml;utf8,<svg xmlns='http://www.w3.org/2000/svg' viewBox='0 0 12 12'><path d='M2 4l4 4 4-4' fill='none' stroke='%238a8378' stroke-width='1.5'/></svg>\")" }}
      {...rest}>
      {children}
    </select>
  );
});

export function Chip({
  selected,
  onClick,
  children,
  swatch,
  disabled,
}: {
  selected?: boolean;
  onClick?: () => void;
  children: ReactNode;
  swatch?: string;
  disabled?: boolean;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={selected}
      className={clsx(
        "inline-flex items-center gap-1.5 h-8 px-3 rounded-full border text-[13px] transition-colors cursor-pointer disabled:opacity-50",
        selected ? "border-ink bg-ink text-paper" : "border-line-strong bg-paper text-ink-soft hover:border-ink",
      )}
    >
      {swatch && <span className="size-3 rounded-full border border-black/10" style={{ background: swatch }} />}
      {children}
    </button>
  );
}

export function Badge({ tone = "neutral", children }: { tone?: "neutral" | "clay" | "sage" | "warn" | "danger"; children: ReactNode }) {
  const tones = {
    neutral: "bg-sand text-ink-soft",
    clay: "bg-clay-soft text-clay",
    sage: "bg-sage-soft text-sage",
    warn: "bg-warn-soft text-warn",
    danger: "bg-danger-soft text-danger",
  };
  return <span className={clsx("inline-flex items-center gap-1 rounded px-2 py-0.5 text-[11px] font-medium", tones[tone])}>{children}</span>;
}

export function Card({ className, children }: { className?: string; children: ReactNode }) {
  return <div className={clsx("card", className)}>{children}</div>;
}

export function Spinner({ label = "Loading" }: { label?: string }) {
  return (
    <div className="flex items-center justify-center gap-2 py-16 text-muted" role="status">
      <Loader2 className="size-5 animate-spin" aria-hidden />
      <span className="text-sm">{label}…</span>
    </div>
  );
}

export function EmptyState({ title, body, action, icon }: { title: string; body?: string; action?: ReactNode; icon?: ReactNode }) {
  return (
    <div className="card flex flex-col items-center text-center px-6 py-14 gap-3 fade-in">
      {icon && <div className="text-muted">{icon}</div>}
      <h3 className="display text-2xl">{title}</h3>
      {body && <p className="text-sm text-muted max-w-md">{body}</p>}
      {action && <div className="mt-2">{action}</div>}
    </div>
  );
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <div className="rounded-[var(--radius-card)] border border-danger/30 bg-danger-soft/50 px-5 py-4 flex items-center justify-between gap-4" role="alert">
      <p className="text-sm text-danger">{message}</p>
      {onRetry && (
        <Button size="sm" variant="secondary" onClick={onRetry}>
          Try again
        </Button>
      )}
    </div>
  );
}

export function Notice({ tone = "neutral", children }: { tone?: "neutral" | "warn" | "sage"; children: ReactNode }) {
  const tones = { neutral: "bg-sand border-line", warn: "bg-warn-soft border-warn/30", sage: "bg-sage-soft border-sage/30" };
  return <div className={clsx("rounded-md border px-4 py-3 text-[13px] text-ink-soft", tones[tone])}>{children}</div>;
}

export function PageHeader({ eyebrow, title, description, actions }: { eyebrow?: string; title: string; description?: string; actions?: ReactNode }) {
  return (
    <header className="flex flex-col gap-4 md:flex-row md:items-end md:justify-between mb-8">
      <div className="max-w-2xl">
        {eyebrow && <p className="eyebrow mb-2">{eyebrow}</p>}
        <h1 className="display text-4xl md:text-[44px] leading-[1.05]">{title}</h1>
        {description && <p className="mt-3 text-[15px] text-ink-soft leading-relaxed">{description}</p>}
      </div>
      {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
    </header>
  );
}

export function Meter({ value, label }: { value: number; label?: string }) {
  const pct = Math.round(Math.max(0, Math.min(1, value)) * 100);
  return (
    <div className="flex items-center gap-3" aria-label={label ? `${label}: ${pct}%` : `${pct}%`}>
      <div className="h-1.5 flex-1 rounded-full bg-sand overflow-hidden">
        <div className="h-full rounded-full bg-ink transition-[width] duration-500" style={{ width: `${pct}%` }} />
      </div>
      <span className="text-xs tabular-nums text-ink-soft w-9 text-right">{pct}%</span>
    </div>
  );
}

export function Stat({ label, value, hint }: { label: string; value: ReactNode; hint?: string }) {
  return (
    <div className="card px-5 py-4">
      <p className="eyebrow">{label}</p>
      <p className="display text-3xl mt-1.5 tabular-nums">{value}</p>
      {hint && <p className="text-xs text-muted mt-1">{hint}</p>}
    </div>
  );
}

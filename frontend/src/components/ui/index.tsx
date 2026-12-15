"use client";

import * as Dialog from "@radix-ui/react-dialog";
import * as Dropdown from "@radix-ui/react-dropdown-menu";
import * as Tabs from "@radix-ui/react-tabs";
import * as Tooltip from "@radix-ui/react-tooltip";
import { Slot } from "@radix-ui/react-slot";
import { cva, type VariantProps } from "class-variance-authority";
import { Moon, Sun, X } from "lucide-react";
import { useTheme } from "next-themes";
import { useSyncExternalStore } from "react";
import { cn } from "@/lib/utils";

const buttonStyles = cva(
  "inline-flex items-center justify-center gap-2 rounded-xl px-3 py-2 text-sm font-medium transition-[transform,filter,background-color] duration-150 ease-out active:scale-[0.98] disabled:pointer-events-none disabled:opacity-50",
  {
    variants: {
      variant: {
        primary:
          "bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))] text-white! shadow-[0_10px_30px_var(--glow),inset_0_1px_0_var(--highlight)] hover:brightness-110",
        quiet:
          "border border-border bg-card/75 text-text shadow-[inset_0_1px_0_var(--highlight)] backdrop-blur hover:bg-elevated",
        ghost: "text-muted hover:bg-elevated hover:text-text",
        danger: "bg-critical text-white! hover:brightness-110",
      },
      size: {
        md: "h-10",
        sm: "h-8 rounded-lg px-2 text-xs",
      },
    },
    defaultVariants: { variant: "primary", size: "md" },
  },
);

export function Button({
  className,
  variant,
  size,
  asChild,
  ...props
}: React.ButtonHTMLAttributes<HTMLButtonElement> & VariantProps<typeof buttonStyles> & { asChild?: boolean }) {
  const Comp = asChild ? Slot : "button";
  return <Comp className={cn(buttonStyles({ variant, size }), className)} {...props} />;
}

export const fieldClass =
  "h-10 w-full rounded-xl border border-border bg-bg/70 px-3 text-sm text-text shadow-[inset_0_1px_0_var(--highlight)] placeholder:text-muted";

export function Input(props: React.InputHTMLAttributes<HTMLInputElement>) {
  return <input {...props} className={cn(fieldClass, props.className)} />;
}

export function TextArea(props: React.TextareaHTMLAttributes<HTMLTextAreaElement>) {
  return (
    <textarea
      {...props}
      className={cn(fieldClass, "min-h-28 py-2", props.className)}
    />
  );
}

export function Label({ children, htmlFor }: { children: React.ReactNode; htmlFor?: string }) {
  return (
    <label htmlFor={htmlFor} className="mb-1.5 block text-xs font-medium uppercase tracking-[0.14em] text-muted">
      {children}
    </label>
  );
}

export function Card({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <section
      className={cn(
        "relative rounded-2xl border border-border bg-card/80 p-4 shadow-[inset_0_1px_0_var(--highlight),0_18px_50px_rgba(0,0,0,0.16)] backdrop-blur-md",
        className,
      )}
    >
      {children}
    </section>
  );
}

export function Badge({ children, className }: { children: React.ReactNode; className?: string }) {
  return (
    <span className={cn("inline-flex items-center gap-1 rounded-full border px-2 py-0.5 text-xs font-medium", className)}>
      {children}
    </span>
  );
}

const pillTones = {
  critical: "border-critical/30 bg-critical/10 text-critical",
  warning: "border-warning/30 bg-warning/10 text-warning",
  healthy: "border-success/30 bg-success/10 text-success",
  info: "border-info/30 bg-info/10 text-info",
  approval: "border-approval/30 bg-approval/10 text-approval",
  neutral: "border-border bg-elevated text-muted",
} as const;

export function StatusPill({
  children,
  tone = "neutral",
  live = false,
  className,
}: {
  children: React.ReactNode;
  tone?: keyof typeof pillTones;
  live?: boolean;
  className?: string;
}) {
  return (
    <span className={cn("inline-flex items-center gap-1.5 rounded-full border px-2 py-0.5 text-xs font-medium", pillTones[tone], className)}>
      <span className={cn("h-1.5 w-1.5 rounded-full bg-current", live && "live-dot")} aria-hidden />
      {children}
    </span>
  );
}

export function Skeleton({ className }: { className?: string }) {
  return <div className={cn("animate-pulse rounded-xl bg-elevated", className)} />;
}

export function ErrorState({ message, onRetry }: { message: string; onRetry?: () => void }) {
  return (
    <Card>
      <p className="text-sm text-critical" role="alert">
        {message}
      </p>
      {onRetry ? (
        <Button className="mt-3" variant="quiet" onClick={onRetry}>
          Try again
        </Button>
      ) : null}
    </Card>
  );
}

export function EmptyState({
  title,
  body,
  action,
  className,
}: {
  title: string;
  body?: string;
  action?: React.ReactNode;
  className?: string;
}) {
  return (
    <Card className={cn("px-6 py-10 text-center", className)}>
      <div className="mx-auto mb-4 grid h-12 w-12 place-items-center rounded-2xl border border-border bg-elevated text-accent" aria-hidden>
        <span className="font-mono text-xs">SO</span>
      </div>
      <h2 className="font-medium">{title}</h2>
      {body ? <p className="mx-auto mt-2 max-w-md text-sm leading-6 text-muted">{body}</p> : null}
      {action ? <div className="mt-4 flex justify-center">{action}</div> : null}
    </Card>
  );
}

export function Stat({
  label,
  value,
  hint,
}: {
  label: string;
  value: string | number;
  hint?: string;
}) {
  return (
    <Card>
      <p className="text-xs uppercase tracking-[0.14em] text-muted">{label}</p>
      <p className="mt-2 font-mono text-2xl font-medium tracking-tight">{value}</p>
      {hint ? <p className="mt-1 text-xs text-muted">{hint}</p> : null}
    </Card>
  );
}

export function Modal({
  open,
  onOpenChange,
  title,
  children,
}: {
  open: boolean;
  onOpenChange: (open: boolean) => void;
  title: string;
  children: React.ReactNode;
}) {
  return (
    <Dialog.Root open={open} onOpenChange={onOpenChange}>
      <Dialog.Portal>
        <Dialog.Overlay className="fixed inset-0 z-40 bg-black/70 backdrop-blur-sm" />
        <Dialog.Content className="fixed left-1/2 top-1/2 z-50 max-h-[90vh] w-[min(640px,calc(100vw-1.5rem))] -translate-x-1/2 -translate-y-1/2 overflow-auto rounded-3xl border border-border bg-bg-secondary p-5 shadow-[0_30px_80px_rgba(0,0,0,0.45)]">
          <div className="mb-4 flex items-start justify-between gap-4">
            <Dialog.Title className="text-lg font-semibold tracking-tight">{title}</Dialog.Title>
            <Dialog.Close className="rounded-lg p-1 text-muted hover:bg-elevated" aria-label="Close">
              <X size={16} />
            </Dialog.Close>
          </div>
          <Dialog.Description className="sr-only">{title}</Dialog.Description>
          {children}
        </Dialog.Content>
      </Dialog.Portal>
    </Dialog.Root>
  );
}

export const TabRoot = Tabs.Root;

export const TabList = ({ children }: { children: React.ReactNode }) => (
  <Tabs.List className="flex gap-1 overflow-x-auto border-b border-border">{children}</Tabs.List>
);

export const TabTrigger = ({ value, children }: { value: string; children: React.ReactNode }) => (
  <Tabs.Trigger
    value={value}
    className="group relative shrink-0 px-3 py-2 text-sm capitalize text-muted transition-colors data-[state=active]:text-text"
  >
    {children}
    <span className="absolute inset-x-2 bottom-0 h-0.5 origin-left scale-x-0 bg-[linear-gradient(90deg,var(--accent),var(--accent-2))] transition-transform duration-200 ease-out group-data-[state=active]:scale-x-100" />
  </Tabs.Trigger>
);

export const TabContent = Tabs.Content;

export function ThemeToggle({ className }: { className?: string }) {
  const { resolvedTheme, setTheme } = useTheme();
  const ready = useSyncExternalStore(
    () => () => {},
    () => true,
    () => false,
  );
  const dark = ready && resolvedTheme !== "light";
  return (
    <button
      type="button"
      className={cn("rounded-lg p-2 text-muted hover:bg-elevated hover:text-text", className)}
      aria-label="Toggle theme"
      onClick={() => setTheme(resolvedTheme === "light" ? "dark" : "light")}
    >
      {dark ? <Sun size={18} /> : <Moon size={18} />}
    </button>
  );
}

export function Menu({
  trigger,
  children,
}: {
  trigger: React.ReactNode;
  children: React.ReactNode;
}) {
  return (
    <Dropdown.Root>
      <Dropdown.Trigger asChild>{trigger}</Dropdown.Trigger>
      <Dropdown.Portal>
        <Dropdown.Content
          align="end"
          sideOffset={8}
          className="z-50 min-w-48 rounded-2xl border border-border bg-bg-secondary p-1 text-sm shadow-[0_20px_50px_rgba(0,0,0,0.35)]"
        >
          {children}
        </Dropdown.Content>
      </Dropdown.Portal>
    </Dropdown.Root>
  );
}

export const MenuItem = ({
  children,
  onSelect,
}: {
  children: React.ReactNode;
  onSelect?: () => void;
}) => (
  <Dropdown.Item
    className="cursor-pointer rounded-xl px-3 py-2 outline-none data-[highlighted]:bg-elevated"
    onSelect={onSelect}
  >
    {children}
  </Dropdown.Item>
);

export function Hint({ label, children }: { label: string; children: React.ReactNode }) {
  return (
    <Tooltip.Provider delayDuration={200}>
      <Tooltip.Root>
        <Tooltip.Trigger asChild>{children}</Tooltip.Trigger>
        <Tooltip.Portal>
          <Tooltip.Content
            sideOffset={6}
            className="z-50 max-w-xs rounded-lg border border-border bg-bg-secondary px-2 py-1 text-xs text-text shadow-lg"
          >
            {label}
          </Tooltip.Content>
        </Tooltip.Portal>
      </Tooltip.Root>
    </Tooltip.Provider>
  );
}

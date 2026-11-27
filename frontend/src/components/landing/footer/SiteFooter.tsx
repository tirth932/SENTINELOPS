"use client";

import Link from "next/link";
import { ThemeToggle } from "@/components/ui";
import { footerCopy } from "@/lib/copy/landing";

const columns = [
  {
    title: footerCopy.product,
    links: [
      { href: "#how", label: "How it works" },
      { href: "#agents", label: "Agents" },
      { href: "#services", label: "Service map" },
      { href: "#evaluation", label: "Evaluation" },
    ],
  },
  {
    title: footerCopy.console,
    links: [
      { href: "/login", label: footerCopy.signIn },
      { href: "/register", label: footerCopy.create },
      { href: "/login?demo=1", label: footerCopy.demo },
    ],
  },
  {
    title: footerCopy.trust,
    links: [
      { href: "#security", label: "What this build does not do" },
      { href: "#security", label: "Security" },
      { href: "#mcp", label: "MCP server" },
    ],
  },
];

function LinkList({ links }: { links: { href: string; label: string }[] }) {
  return (
    <ul className="mt-3 space-y-2 text-sm text-[var(--ll-muted)]">
      {links.map((link) => (
        <li key={link.label}>
          {link.href.startsWith("/") ? (
            <Link
              href={link.href}
              className="hover:text-[var(--ll-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
            >
              {link.label}
            </Link>
          ) : (
            <a
              href={link.href}
              className="hover:text-[var(--ll-ink)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
            >
              {link.label}
            </a>
          )}
        </li>
      ))}
    </ul>
  );
}

export function SiteFooter() {
  return (
    <footer className="lower-landing relative border-t border-[var(--ll-border)]">
      <div
        aria-hidden
        className="pointer-events-none absolute inset-x-0 top-0 h-px bg-[linear-gradient(90deg,transparent,var(--accent),var(--approval),transparent)]"
      />
      <div className="mx-auto grid max-w-[1200px] gap-8 px-5 py-12 sm:px-8 md:grid-cols-4">
        <div>
          <Link href="/" className="flex items-center gap-2 font-semibold">
            <span className="grid h-8 w-8 place-items-center rounded-lg bg-[linear-gradient(135deg,var(--btn-from),var(--btn-to))] text-[10px] text-white">
              SO
            </span>
            SentinelOps
          </Link>
          <p className="mt-3 max-w-[28ch] text-sm leading-6 text-[var(--ll-muted)]">{footerCopy.blurb}</p>
          <div className="mt-3">
            <ThemeToggle />
          </div>
        </div>
        {columns.map((column) => (
          <div key={column.title}>
            <details className="md:hidden">
              <summary className="cursor-pointer text-sm font-medium">{column.title}</summary>
              <LinkList links={column.links} />
            </details>
            <div className="hidden md:block">
              <p className="text-sm font-medium">{column.title}</p>
              <LinkList links={column.links} />
            </div>
          </div>
        ))}
      </div>
      <div className="mx-auto flex max-w-[1200px] flex-wrap items-center justify-between gap-3 border-t border-[var(--ll-border)] px-5 py-4 text-sm text-[var(--ll-muted)] sm:px-8">
        <span>© {new Date().getFullYear()} SentinelOps</span>
        <span className="rounded-full border border-[var(--ll-border)] px-2 py-0.5 text-xs">{footerCopy.simulated}</span>
        <button
          type="button"
          className="rounded-lg border border-[var(--ll-border)] px-3 py-1.5 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
          onClick={() => window.scrollTo({ top: 0, behavior: "smooth" })}
        >
          {footerCopy.top}
        </button>
      </div>
    </footer>
  );
}

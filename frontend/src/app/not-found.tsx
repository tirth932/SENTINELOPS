import Link from "next/link";

export default function NotFound() {
  return (
    <div className="grid min-h-screen place-items-center px-4 text-text">
      <div className="max-w-md rounded-3xl border border-border bg-card/80 p-8 text-center shadow-[inset_0_1px_0_var(--highlight)]">
        <p className="font-mono text-xs text-muted">404</p>
        <h1 className="mt-2 text-2xl font-semibold tracking-[-0.03em]">Page not found</h1>
        <p className="mt-2 text-sm text-muted">That route is not part of SentinelOps.</p>
        <Link href="/" className="mt-4 inline-block text-sm text-accent">
          Back home
        </Link>
      </div>
    </div>
  );
}

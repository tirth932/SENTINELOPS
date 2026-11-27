"use client";

import { CreditCard, Database, Globe, KeyRound, Plug, Users, Zap } from "lucide-react";
import type { LucideIcon } from "lucide-react";
import { type CSSProperties, type KeyboardEvent as ReactKeyboardEvent, useRef, useState } from "react";
import { healthLabel, serviceCopy, serviceLegend, serviceSection, type ServiceId } from "@/lib/copy/landing";
import { Reveal, SectionHeading, useLiveMotion } from "@/components/landing/shared";
import { blast, boxById, boxes, edgePath, edges, mobileOrder, nav, VIEW } from "./graph";

const icons: Record<ServiceId, LucideIcon> = {
  "api-gateway": Globe,
  "auth-service": KeyRound,
  "payment-service": CreditCard,
  "customer-service": Users,
  "postgres-db": Database,
  redis: Zap,
  "payment-provider": Plug,
};

type Health = keyof typeof healthLabel;

function healthOf(id: ServiceId, failing: ServiceId | null): Health {
  if (failing === id) return "down";
  if (!failing && id === "payment-service") return "degraded";
  return "healthy";
}

function tone(status: Health) {
  if (status === "healthy") return "var(--success)";
  return "var(--critical)";
}

export function ServiceMap() {
  const ref = useRef<HTMLElement>(null);
  const live = useLiveMotion(ref);
  const wideButtons = useRef(new Map<ServiceId, HTMLButtonElement>());
  const narrowButtons = useRef(new Map<ServiceId, HTMLButtonElement>());
  const [selected, setSelected] = useState<ServiceId | null>(null);
  const [failing, setFailing] = useState<ServiceId | null>(null);
  const radius = selected ? blast(selected) : null;

  function choose(id: ServiceId) {
    setSelected(id);
    setFailing((current) => (current && current !== id ? null : current));
  }

  function focusNode(id: ServiceId) {
    const wide = window.matchMedia("(min-width: 1024px)").matches;
    (wide ? wideButtons : narrowButtons).current.get(id)?.focus();
  }

  function onKey(event: ReactKeyboardEvent) {
    const current = (event.target as HTMLElement).dataset.service as ServiceId | undefined;
    if (event.key === "Escape") {
      setSelected(null);
      setFailing(null);
      return;
    }
    if (!current) return;
    const move =
      event.key === "ArrowUp"
        ? nav[current].up
        : event.key === "ArrowDown"
          ? nav[current].down
          : event.key === "ArrowLeft"
            ? nav[current].left
            : event.key === "ArrowRight"
              ? nav[current].right
              : undefined;
    if (move) {
      event.preventDefault();
      focusNode(move);
    }
    if (event.key === "Enter") choose(current);
  }

  const affectedCount = radius ? radius.radius.size : 0;
  const selectedName = selected ? serviceCopy[selected].name : "";
  const caption = selected
    ? affectedCount === 0
      ? `If ${selectedName} fails, nothing else in this preview is affected.`
      : `If ${selectedName} fails, these ${affectedCount} services are affected.`
    : serviceSection.caption;

  return (
    <section
      id={serviceSection.id}
      ref={ref}
      className={`lower-landing px-5 py-24 sm:px-8 lg:py-32 ${live ? "" : "ll-paused"}`}
      onKeyDown={onKey}
      onClick={(event) => {
        if (event.target === event.currentTarget) {
          setSelected(null);
          setFailing(null);
        }
      }}
    >
      <div className="mx-auto max-w-[1200px]">
        <Reveal index={0}>
          <SectionHeading eyebrow={serviceSection.eyebrow} heading={serviceSection.heading} subcopy={serviceSection.subcopy} />
        </Reveal>
        <div className="mt-10 grid gap-4 lg:grid-cols-[minmax(0,1fr)_300px]">
          <div
            className="rounded-3xl border border-[var(--ll-border)] bg-[var(--ll-card)] p-3 shadow-[inset_0_1px_0_var(--ll-highlight)]"
            onClick={(event) => {
              if ((event.target as HTMLElement).closest("button")) return;
              setSelected(null);
              setFailing(null);
            }}
          >
            <div className="relative hidden aspect-[1200/760] w-full lg:block">
              <svg viewBox={`0 0 ${VIEW.w} ${VIEW.h}`} className="absolute inset-0 h-full w-full" aria-hidden>
                {edges.map((edge) => {
                  const path = edgePath(boxById(edge.from), boxById(edge.to));
                  const depends = radius?.down.has(edge.to) && (edge.from === selected || radius.down.has(edge.from));
                  const affected = radius?.up.has(edge.from) && (edge.to === selected || radius.up.has(edge.to));
                  const hot = Boolean(selected && (depends || affected));
                  const dim = Boolean(selected) && !hot;
                  return (
                    <path
                      key={`${edge.from}-${edge.to}`}
                      d={path}
                      fill="none"
                      stroke={depends ? "var(--accent)" : affected ? "var(--approval)" : "var(--ll-border)"}
                      strokeWidth={hot ? 2.5 : 1.5}
                      strokeDasharray={hot && live ? "7 14" : undefined}
                      className={hot && live ? "ll-dash" : undefined}
                      opacity={dim ? 0.35 : 1}
                    />
                  );
                })}
              </svg>
              {boxes.map((box) => (
                <NodeButton
                  key={box.id}
                  id={box.id}
                  selected={selected}
                  failing={failing}
                  radius={radius?.radius ?? null}
                  live={live}
                  register={(node) => {
                    if (node) wideButtons.current.set(box.id, node);
                    else wideButtons.current.delete(box.id);
                  }}
                  onSelect={choose}
                  style={{
                    left: `${(box.x / VIEW.w) * 100}%`,
                    top: `${(box.y / VIEW.h) * 100}%`,
                    width: `${(box.w / VIEW.w) * 100}%`,
                    height: `${(box.h / VIEW.h) * 100}%`,
                  }}
                />
              ))}
            </div>
            <ul className="space-y-2 lg:hidden">
              {mobileOrder.map((item) => (
                <li key={item.id} style={{ paddingLeft: item.depth * 16 }}>
                  <NodeButton
                    id={item.id}
                    selected={selected}
                    failing={failing}
                    radius={radius?.radius ?? null}
                    live={live}
                    register={(node) => {
                      if (node) narrowButtons.current.set(item.id, node);
                    }}
                    onSelect={choose}
                  />
                </li>
              ))}
            </ul>
            <ul className="sr-only">
              {edges.map((edge) => (
                <li key={`${edge.from}-${edge.to}-text`}>
                  {serviceCopy[edge.from].name} depends on {serviceCopy[edge.to].name}
                </li>
              ))}
            </ul>
          </div>
          <aside className="rounded-3xl border border-[var(--ll-border)] bg-[var(--ll-card)] p-5 shadow-[inset_0_1px_0_var(--ll-highlight)]" aria-live="polite">
            <p className="text-xs uppercase tracking-[0.16em] text-accent">Selected service</p>
            <h3 className="mt-2 text-lg font-semibold">{selected ? serviceCopy[selected].name : "None selected"}</h3>
            <p className="mt-2 text-sm leading-6 text-[var(--ll-muted)]">
              {selected ? serviceCopy[selected].summary : "Choose a service. Health on this map is simulated."}
            </p>
            {selected && radius ? (
              <dl className="mt-4 space-y-3 text-sm">
                <div>
                  <dt className="text-[var(--ll-muted)]">Simulated health</dt>
                  <dd className="mt-1">{healthLabel[healthOf(selected, failing)]}</dd>
                </div>
                <div>
                  <dt className="text-[var(--ll-muted)]">{serviceLegend.depends}</dt>
                  <dd className="mt-1">{names(radius.down) || "Nothing in this preview."}</dd>
                </div>
                <div>
                  <dt className="text-[var(--ll-muted)]">{serviceLegend.affected}</dt>
                  <dd className="mt-1">{names(radius.up) || "Nothing calls it in this preview."}</dd>
                </div>
                <div>
                  <dt className="text-[var(--ll-muted)]">Depth</dt>
                  <dd className="mt-1">
                    {radius.depth} of 6
                  </dd>
                </div>
              </dl>
            ) : null}
            <p className="mt-4 text-sm leading-6">{caption}</p>
            <div className="mt-4 flex flex-wrap gap-2">
              <button
                type="button"
                className="rounded-xl border border-[var(--ll-border)] px-3 py-2 text-sm focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
                onClick={() => {
                  setSelected(null);
                  setFailing(null);
                }}
              >
                Reset
              </button>
              <button
                type="button"
                aria-pressed={Boolean(failing)}
                disabled={!selected}
                className="rounded-xl bg-critical px-3 py-2 text-sm text-white disabled:opacity-40 focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)]"
                onClick={() => setFailing((current) => (current ? null : selected))}
              >
                Simulate failure
              </button>
            </div>
            <ul className="mt-5 space-y-2 text-xs text-[var(--ll-muted)]">
              <li className="flex items-center gap-2">
                <span className="h-0.5 w-6 bg-accent" /> {serviceLegend.depends}
              </li>
              <li className="flex items-center gap-2">
                <span className="h-0.5 w-6 bg-[var(--approval)]" /> {serviceLegend.affected}
              </li>
            </ul>
          </aside>
        </div>
      </div>
    </section>
  );
}

function names(map: Map<ServiceId, number>) {
  return [...map.keys()].map((id) => serviceCopy[id].name).join(", ");
}

function NodeButton({
  id,
  selected,
  failing,
  radius,
  live,
  onSelect,
  register,
  style,
}: {
  id: ServiceId;
  selected: ServiceId | null;
  failing: ServiceId | null;
  radius: Set<ServiceId> | null;
  live: boolean;
  onSelect: (id: ServiceId) => void;
  register: (node: HTMLButtonElement | null) => void;
  style?: CSSProperties;
}) {
  const copy = serviceCopy[id];
  const Icon = icons[id];
  const status = healthOf(id, failing);
  const inRadius = Boolean(radius?.has(id));
  const dim = Boolean(selected) && selected !== id && !inRadius;
  const pulse = live && (status === "degraded" || status === "down");
  return (
    <button
      ref={register}
      type="button"
      data-service={id}
      onClick={(event) => {
        event.stopPropagation();
        onSelect(id);
      }}
      style={style}
      aria-pressed={selected === id}
      aria-label={`${copy.name}, ${copy.role}. Simulated health ${healthLabel[status]}.`}
      className={`grid grid-rows-[minmax(0,1fr)_auto] rounded-2xl border bg-[var(--ll-card)] px-3 py-2 text-left shadow-[inset_0_1px_0_var(--ll-highlight)] focus-visible:outline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-[var(--ring)] ${
        selected === id ? "border-accent ring-2 ring-accent" : "border-[var(--ll-border)]"
      } ${dim ? "opacity-40" : "opacity-100"} ${style ? "h-full overflow-hidden lg:absolute" : "w-full"}`}
    >
      <span className="flex min-h-0 items-start gap-2 overflow-hidden">
        <Icon size={16} className="mt-0.5 shrink-0" />
        <span className="min-w-0">
          <span className="line-clamp-2 text-xs font-semibold leading-4">{copy.name}</span>
          <span className="mt-0.5 block truncate text-[10px] leading-4 text-[var(--ll-muted)]">{copy.role}</span>
        </span>
      </span>
      <span className="mt-1.5 flex items-center gap-1.5 text-[10px] font-medium leading-4">
        <span className={`h-1.5 w-1.5 rounded-full ${pulse ? "ll-pulse" : ""}`} style={{ background: tone(status) }} />
        {healthLabel[status]}
        {inRadius ? <span className="ml-auto text-accent">In radius</span> : null}
      </span>
    </button>
  );
}

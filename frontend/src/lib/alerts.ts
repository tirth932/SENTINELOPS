"use client";

import { useEffect, useState } from "react";
import type { AlertDraft } from "@/lib/copy/flow";

export type StoredAlert = AlertDraft & { read: boolean; createdAt: string };

const KEY = "sentinelops.alerts";
const SEEN = "sentinelops.alert-seen";

function readJson<T>(key: string, fallback: T): T {
  if (typeof window === "undefined") return fallback;
  try {
    const raw = window.localStorage.getItem(key);
    return raw ? (JSON.parse(raw) as T) : fallback;
  } catch {
    return fallback;
  }
}

function writeJson(key: string, value: unknown) {
  try {
    window.localStorage.setItem(key, JSON.stringify(value));
  } catch {
    /* private mode or a full disk should not break the page */
  }
}

export function readAlerts(): StoredAlert[] {
  return readJson<StoredAlert[]>(KEY, []);
}

export function readSeen(): string[] {
  return readJson<string[]>(SEEN, []);
}

export function publishAlerts(incoming: AlertDraft[]) {
  if (incoming.length === 0 || typeof window === "undefined") return;
  const current = readAlerts();
  const ids = new Set(current.map((item) => item.id));
  const next = [
    ...incoming
      .filter((item) => !ids.has(item.id))
      .map((item) => ({ ...item, read: false, createdAt: new Date().toISOString() })),
    ...current,
  ].slice(0, 40);
  writeJson(KEY, next);
  window.dispatchEvent(new Event("sentinelops-alerts"));
}

export function rememberSeen(ids: string[]) {
  const merged = [...new Set([...readSeen(), ...ids])].slice(-500);
  writeJson(SEEN, merged);
}

export function markAlertsRead() {
  const next = readAlerts().map((item) => ({ ...item, read: true }));
  writeJson(KEY, next);
  window.dispatchEvent(new Event("sentinelops-alerts"));
}

export function useAlertFeed() {
  const [items, setItems] = useState<StoredAlert[]>([]);
  useEffect(() => {
    const sync = () => setItems(readAlerts());
    sync();
    window.addEventListener("sentinelops-alerts", sync);
    window.addEventListener("storage", sync);
    return () => {
      window.removeEventListener("sentinelops-alerts", sync);
      window.removeEventListener("storage", sync);
    };
  }, []);
  return items;
}

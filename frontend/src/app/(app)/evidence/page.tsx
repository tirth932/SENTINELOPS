"use client";

import { Suspense } from "react";
import { EvidenceLibrary } from "@/components/app/evidence/evidence-library";
import { Skeleton } from "@/components/ui";

export default function EvidencePage() {
  return (
    <Suspense fallback={<Skeleton className="h-28" />}>
      <EvidenceLibrary />
    </Suspense>
  );
}

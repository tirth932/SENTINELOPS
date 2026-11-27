import { Skeleton } from "@/components/ui";

export default function Loading() {
  return (
    <div className="grid gap-3 md:grid-cols-3">
      <Skeleton className="h-28" />
      <Skeleton className="h-28" />
      <Skeleton className="h-28" />
    </div>
  );
}

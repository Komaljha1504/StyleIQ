import { useQuery } from "@tanstack/react-query";
import clsx from "clsx";
import { useState } from "react";
import { OutfitCollage } from "../components/OutfitCard";
import OutfitCard from "../components/OutfitCard";
import { EmptyState, ErrorState, PageHeader, Spinner } from "../components/ui";
import { keys } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { outfitApi } from "../services/endpoints";
import { longDate } from "../utils/format";

export default function Saved() {
  const [tab, setTab] = useState<"saved" | "history">("saved");
  const saved = useQuery({ queryKey: keys.saved, queryFn: outfitApi.saved });
  const history = useQuery({ queryKey: keys.history, queryFn: outfitApi.history });
  const active = tab === "saved" ? saved : history;

  return (
    <>
      <PageHeader eyebrow="Your outfits" title="Saved & history"
        description="Outfits you've bookmarked, and what you actually wore. Logging wears helps StyleIQ avoid repeats and learn your taste." />
      <div role="tablist" className="flex gap-6 border-b border-line mb-6">
        {(["saved", "history"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={clsx("pb-3 text-sm -mb-px border-b-2 cursor-pointer", tab === t ? "border-ink text-ink font-medium" : "border-transparent text-muted")}>
            {t === "saved" ? `Saved (${saved.data?.length ?? 0})` : `Worn (${history.data?.length ?? 0})`}
          </button>
        ))}
      </div>
      {active.isLoading ? (
        <Spinner />
      ) : active.error ? (
        <ErrorState message={errorMessage(active.error)} />
      ) : tab === "saved" ? (
        saved.data?.length ? (
          <div className="grid gap-5 md:grid-cols-2">{saved.data.map((o) => <OutfitCard key={o.id} outfit={o} showAlternatives={false} />)}</div>
        ) : (
          <EmptyState title="Nothing saved yet" body="Tap Save on any outfit you like and it will be kept here." />
        )
      ) : history.data?.length ? (
        <ol className="space-y-3">
          {history.data.map((h) => (
            <li key={h.id} className="card p-4 grid gap-4 sm:grid-cols-[140px_1fr] items-center">
              <div>
                <p className="display text-xl">{longDate(h.worn_on)}</p>
                <p className="text-xs text-muted">{h.outfit.occasion_label}</p>
              </div>
              <div className="max-w-md"><OutfitCollage outfit={h.outfit} compact /></div>
            </li>
          ))}
        </ol>
      ) : (
        <EmptyState title="No wears logged" body="Use “Wear today” on an outfit to log it. Your history shapes future recommendations." />
      )}
    </>
  );
}

import { useQuery } from "@tanstack/react-query";
import { ArrowRight, Plus, RefreshCw, Thermometer } from "lucide-react";
import { useMemo, useState } from "react";
import { Link } from "react-router-dom";
import { GapCard } from "../components/InsightCards";
import ItemCard from "../components/ItemCard";
import OutfitCard from "../components/OutfitCard";
import { Button, EmptyState, ErrorState, Notice, PageHeader, Select, Spinner, Stat } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { keys, useProfile, useTaxonomy } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { insightsApi, outfitApi } from "../services/endpoints";
import { inr, pct } from "../utils/format";

const DAYS: Record<string, number> = { most_days: 18, weekly: 5, monthly: 2, rarely: 0.5, never: 0 };

export default function Dashboard() {
  const { user } = useAuth();
  const { data: profile } = useProfile();
  const { data: taxonomy } = useTaxonomy();
  const dash = useQuery({ queryKey: keys.dashboard, queryFn: insightsApi.dashboard });
  const defaultOccasion = useMemo(() => {
    const freqs = Object.entries(profile?.occasion_frequencies ?? {});
    freqs.sort((a, b) => (DAYS[b[1]] ?? 0) - (DAYS[a[1]] ?? 0));
    return freqs[0]?.[0] ?? "everyday_casual";
  }, [profile]);
  const [occasion, setOccasion] = useState<string | null>(null);
  const [round, setRound] = useState(0);
  const chosen = occasion ?? defaultOccasion;
  const ready = (dash.data?.totals.ready ?? 0) + (dash.data?.totals.needs_review ?? 0);
  const today = useQuery({
    queryKey: ["today", chosen, round],
    queryFn: () => outfitApi.recommend({ occasion: chosen, count: 1, regenerate: round > 0 }),
    enabled: !!profile && ready >= 3,
    staleTime: 5 * 60_000,
  });

  if (dash.isLoading) return <Spinner />;
  if (dash.error) return <ErrorState message={errorMessage(dash.error)} onRetry={() => dash.refetch()} />;
  const d = dash.data!;
  const hour = new Date().getHours();
  const greeting = hour < 12 ? "Good morning" : hour < 17 ? "Good afternoon" : "Good evening";

  if (d.totals.items === 0)
    return (
      <>
        <PageHeader eyebrow="Today" title={`${greeting}, ${user?.display_name}.`} />
        <EmptyState
          title="Let's digitise your wardrobe"
          body="Start with 10 to 15 pieces you wear most: a few tops, bottoms and one or two pairs of shoes. That's enough for StyleIQ to start building outfits."
          action={<Link to="/app/wardrobe/add"><Button icon={<Plus className="size-4" />}>Add clothes</Button></Link>}
        />
      </>
    );

  const outfit = today.data?.outfits[0];
  return (
    <>
      <PageHeader eyebrow="Today" title={`${greeting}, ${user?.display_name}.`}
        description="One outfit for the day, chosen from what you own, plus what your wardrobe is telling you."
        actions={<Link to="/app/wardrobe/add"><Button variant="secondary" icon={<Plus className="size-4" />}>Add clothes</Button></Link>} />

      {d.totals.needs_review > 0 && (
        <div className="mb-6">
          <Notice tone="warn">
            {d.totals.needs_review} item{d.totals.needs_review > 1 ? "s need" : " needs"} a quick review.{" "}
            <Link to="/app/wardrobe?status=needs_review" className="underline underline-offset-2">Confirm details</Link> so recommendations stay accurate.
          </Notice>
        </div>
      )}

      <div className="grid gap-6 lg:grid-cols-[1.35fr_1fr]">
        <section aria-labelledby="today-outfit">
          <div className="flex items-center justify-between mb-3 gap-3">
            <h2 id="today-outfit" className="display text-2xl">Today's outfit</h2>
            <div className="flex items-center gap-2">
              <Select aria-label="Occasion" className="h-9 w-44" value={chosen} onChange={(e) => setOccasion(e.target.value)}>
                {taxonomy?.occasions.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}
              </Select>
              <Button size="sm" variant="secondary" onClick={() => setRound((r) => r + 1)} aria-label="Another option" icon={<RefreshCw className="size-3.5" />} />
            </div>
          </div>
          {ready < 3 ? (
            <EmptyState title="Almost there" body="Add at least a top, a bottom and footwear to get your first outfit." />
          ) : today.isLoading ? (
            <Spinner label="Composing an outfit" />
          ) : today.error ? (
            <ErrorState message={errorMessage(today.error)} onRetry={() => today.refetch()} />
          ) : outfit ? (
            <>
              {today.data?.weather && (
                <p className="mb-2 text-xs text-muted flex items-center gap-1">
                  <Thermometer className="size-3.5" /> Feels like {Math.round(today.data.weather.apparent_temperature_c)}°C
                  {today.data.weather.source === "open-meteo" && " (Open-Meteo)"}
                </p>
              )}
              <OutfitCard key={outfit.id} outfit={outfit} />
            </>
          ) : (
            <EmptyState title="No outfit for this occasion yet" body={today.data?.message ?? undefined}
              action={<Link to="/app/gaps"><Button variant="secondary">See what's missing</Button></Link>} />
          )}
        </section>

        <aside className="flex flex-col gap-6">
          <div className="grid grid-cols-2 gap-3">
            <Stat label="Items" value={d.totals.items} />
            <Stat label="Outfits worn" value={d.totals.outfits_worn} />
            <Stat label="Saved outfits" value={d.totals.saved_outfits} />
            <Stat label="Never worn" value={d.never_worn_count} hint="Items with no logged wear" />
          </div>
          <div className="card p-5">
            <div className="flex items-center justify-between">
              <p className="eyebrow">Wardrobe utility</p>
              <Link to="/app/gaps" className="text-xs text-clay inline-flex items-center gap-1">Details <ArrowRight className="size-3" /></Link>
            </div>
            {d.gap_insights ? (
              <>
                <p className="display text-4xl mt-2 tabular-nums">{pct(d.gap_insights.utility)}</p>
                <p className="text-[13px] text-ink-soft mt-1">{d.gap_insights.summary}</p>
              </>
            ) : (
              <p className="text-[13px] text-ink-soft mt-2">Run a gap analysis to see how well your wardrobe covers your lifestyle.</p>
            )}
          </div>
          {d.gap_insights?.top_gaps.slice(0, 2).map((g) => <GapCard key={g.title} gap={g} />)}
          {d.budget.last_optimization && (
            <div className="card p-5">
              <p className="eyebrow">Last budget plan</p>
              <p className="text-[13px] text-ink-soft mt-2">{d.budget.last_optimization.summary}</p>
              <p className="text-xs text-muted mt-2">Budget {inr(d.budget.last_optimization.budget)}</p>
            </div>
          )}
        </aside>
      </div>

      <section className="mt-12">
        <div className="flex items-center justify-between mb-4">
          <h2 className="display text-2xl">Recently added</h2>
          <Link to="/app/wardrobe" className="text-sm text-clay inline-flex items-center gap-1">Wardrobe <ArrowRight className="size-3.5" /></Link>
        </div>
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
          {d.recently_added.map((i) => <ItemCard key={i.id} item={i} />)}
        </div>
      </section>
    </>
  );
}

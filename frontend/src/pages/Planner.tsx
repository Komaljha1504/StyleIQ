import { useMutation } from "@tanstack/react-query";
import { CalendarDays, Sparkles } from "lucide-react";
import { useState } from "react";
import { Link } from "react-router-dom";
import { OutfitCollage } from "../components/OutfitCard";
import OutfitCard from "../components/OutfitCard";
import { Button, EmptyState, ErrorState, Field, PageHeader, Select, Spinner } from "../components/ui";
import { useTaxonomy } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { outfitApi } from "../services/endpoints";
import type { Outfit, PlanDay } from "../types/api";
import { longDate } from "../utils/format";

const QUICK = [
  { code: "college", label: "College day" },
  { code: "office", label: "Office" },
  { code: "internship", label: "Internship" },
  { code: "formal_meeting", label: "Formal meeting" },
  { code: "party", label: "Party" },
  { code: "dinner", label: "Dinner" },
  { code: "wedding", label: "Wedding / celebration" },
  { code: "festive", label: "Festival" },
  { code: "travel", label: "Travel" },
  { code: "special_event", label: "Special event" },
];

export default function Planner() {
  const { data: taxonomy } = useTaxonomy();
  const [occasion, setOccasion] = useState("college");
  const [days, setDays] = useState(5);
  const [selected, setSelected] = useState<Outfit | null>(null);
  const plan = useMutation({ mutationFn: () => outfitApi.plan(occasion, days), onSuccess: () => setSelected(null) });
  const single = useMutation({ mutationFn: (code: string) => outfitApi.recommend({ occasion: code, count: 3 }) });

  return (
    <>
      <PageHeader eyebrow="Occasion planner" title="Plan ahead"
        description="Plan a week with no outfit repeated and no piece overused, or get quick looks for a specific occasion." />

      <section className="mb-10">
        <h2 className="display text-2xl mb-3">Dressing for something specific?</h2>
        <div className="flex flex-wrap gap-2">
          {QUICK.map((q) => (
            <Button key={q.code} variant={single.variables === q.code ? "primary" : "secondary"} size="sm" onClick={() => single.mutate(q.code)}
              loading={single.isPending && single.variables === q.code}>
              {q.label}
            </Button>
          ))}
        </div>
        {single.error && <div className="mt-4"><ErrorState message={errorMessage(single.error)} /></div>}
        {single.data && (
          <div className="mt-5">
            {single.data.message && <p className="text-sm text-warn mb-3">{single.data.message}</p>}
            <div className="grid gap-5 md:grid-cols-3">
              {single.data.outfits.map((o) => <OutfitCard key={o.id} outfit={o} showAlternatives={false} />)}
            </div>
            {!single.data.outfits.length && (
              <Link to="/app/gaps" className="text-sm text-clay underline">See which pieces would make this possible</Link>
            )}
          </div>
        )}
      </section>

      <section className="card p-5">
        <div className="flex flex-wrap items-end gap-4">
          <Field label="Occasion" htmlFor="pocc">
            <Select id="pocc" className="w-56" value={occasion} onChange={(e) => setOccasion(e.target.value)}>
              {taxonomy?.occasions.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}
            </Select>
          </Field>
          <Field label="Days" htmlFor="pdays">
            <Select id="pdays" className="w-28" value={days} onChange={(e) => setDays(Number(e.target.value))}>
              {[3, 5, 7, 10, 14].map((d) => <option key={d} value={d}>{d} days</option>)}
            </Select>
          </Field>
          <Button icon={<CalendarDays className="size-4" />} onClick={() => plan.mutate()} loading={plan.isPending}>Plan my week</Button>
        </div>
      </section>

      <div className="mt-6">
        {plan.isPending ? (
          <Spinner label="Planning without repeats" />
        ) : plan.error ? (
          <ErrorState message={errorMessage(plan.error)} />
        ) : plan.data ? (
          plan.data.every((d) => !d.outfit) ? (
            <EmptyState title="Not enough to plan yet" body="Your wardrobe can't support this occasion yet. Check the gap analysis for what would help." />
          ) : (
            <PlanGrid days={plan.data} onSelect={setSelected} selected={selected} />
          )
        ) : (
          <EmptyState icon={<Sparkles className="size-6" />} title="Your week, sorted" body="Choose an occasion and number of days to plan." />
        )}
      </div>
      {selected && (
        <div className="mt-6 max-w-2xl">
          <OutfitCard key={selected.id} outfit={selected} showAlternatives={false} />
        </div>
      )}
    </>
  );
}

function PlanGrid({ days, onSelect, selected }: { days: PlanDay[]; onSelect: (o: Outfit) => void; selected: Outfit | null }) {
  return (
    <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
      {days.map((d) => (
        <button key={d.date} disabled={!d.outfit} onClick={() => d.outfit && onSelect(d.outfit)}
          className={`card p-3 text-left cursor-pointer disabled:cursor-default ${selected?.id === d.outfit?.id ? "ring-2 ring-ink" : ""}`}>
          <p className="eyebrow mb-2">{longDate(d.date)}</p>
          {d.outfit ? (
            <>
              <OutfitCollage outfit={d.outfit} compact />
              <p className="text-[12px] text-muted mt-2 tabular-nums">Score {Math.round(d.outfit.score ?? 0)}</p>
            </>
          ) : (
            <p className="text-[13px] text-muted py-6">No distinct outfit left. Your wardrobe needs more variety for this many days.</p>
          )}
        </button>
      ))}
    </div>
  );
}

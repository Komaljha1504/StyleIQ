import { useQuery } from "@tanstack/react-query";
import { Bar, BarChart, CartesianGrid, Cell, Line, LineChart, ResponsiveContainer, Tooltip, XAxis, YAxis } from "recharts";
import ItemCard from "../components/ItemCard";
import { EmptyState, ErrorState, PageHeader, Spinner, Stat } from "../components/ui";
import { keys, useLabels } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { insightsApi } from "../services/endpoints";
import { inr, pct, shortDate, titleCase } from "../utils/format";

const INK = "#1f1c18";
const AXIS = { fontSize: 11, fill: "#8a8378" };

function ChartCard({ title, children, note }: { title: string; children: React.ReactNode; note?: string }) {
  return (
    <section className="card p-5">
      <h2 className="eyebrow mb-4">{title}</h2>
      {children}
      {note && <p className="text-[11px] text-muted mt-3">{note}</p>}
    </section>
  );
}

export default function Analytics() {
  const labels = useLabels();
  const { data, isLoading, error, refetch } = useQuery({ queryKey: keys.dashboard, queryFn: insightsApi.dashboard });
  if (isLoading) return <Spinner />;
  if (error) return <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />;
  const d = data!;
  if (d.totals.items === 0)
    return (<><PageHeader eyebrow="Analytics" title="Wardrobe analytics" /><EmptyState title="No data yet" body="Add clothes and log a few outfits to see insights." /></>);
  const ra = d.recommendation_activity;

  return (
    <>
      <PageHeader eyebrow="Analytics" title="Wardrobe analytics" description="Every number here is computed from your own wardrobe, outfit history and feedback." />
      <div className="grid grid-cols-2 lg:grid-cols-4 gap-3 mb-6">
        <Stat label="Items" value={d.totals.items} hint={`${d.totals.ready} ready · ${d.totals.needs_review} to review`} />
        <Stat label="Outfits worn" value={d.totals.outfits_worn} />
        <Stat label="Recommendation acceptance" value={ra.acceptance_rate === null ? "—" : pct(ra.acceptance_rate)} hint={`${ra.recommended_outfits_worn} of ${ra.outfits_shown} shown outfits worn`} />
        <Stat label="Wardrobe value" value={d.totals.wardrobe_value ? inr(d.totals.wardrobe_value) : "—"} hint="From prices you entered" />
      </div>

      <div className="grid gap-4 lg:grid-cols-2">
        <ChartCard title="Category distribution">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={d.category_distribution} layout="vertical" margin={{ left: 10 }}>
              <XAxis type="number" allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} />
              <YAxis type="category" dataKey="label" width={130} tick={AXIS} axisLine={false} tickLine={false} />
              <Tooltip cursor={{ fill: "#efe9df" }} />
              <Bar dataKey="count" fill={INK} radius={[0, 3, 3, 0]} barSize={14} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title="Main colours">
          <ResponsiveContainer width="100%" height={220}>
            <BarChart data={d.color_distribution}>
              <XAxis dataKey="color" tick={AXIS} axisLine={false} tickLine={false} interval={0} angle={-20} height={40} />
              <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} width={24} />
              <Tooltip cursor={{ fill: "#efe9df" }} />
              <Bar dataKey="count" radius={[3, 3, 0, 0]} barSize={22}>
                {d.color_distribution.map((c) => <Cell key={c.color} fill={c.hex} stroke="#00000022" />)}
              </Bar>
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title="Outfits worn (last 30 days)">
          <ResponsiveContainer width="100%" height={200}>
            <BarChart data={d.wear_activity}>
              <CartesianGrid vertical={false} stroke="#e6e0d6" />
              <XAxis dataKey="date" tickFormatter={shortDate} tick={AXIS} axisLine={false} tickLine={false} minTickGap={24} />
              <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} width={24} />
              <Tooltip labelFormatter={(l) => shortDate(String(l))} />
              <Bar dataKey="wears" fill="#9a5b3f" radius={[3, 3, 0, 0]} />
            </BarChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title="Recommendation activity (14 days)" note={`${ra.likes} likes · ${ra.dislikes} dislikes`}>
          <ResponsiveContainer width="100%" height={200}>
            <LineChart data={ra.requests_by_day}>
              <CartesianGrid vertical={false} stroke="#e6e0d6" />
              <XAxis dataKey="date" tickFormatter={shortDate} tick={AXIS} axisLine={false} tickLine={false} minTickGap={24} />
              <YAxis allowDecimals={false} tick={AXIS} axisLine={false} tickLine={false} width={24} />
              <Tooltip labelFormatter={(l) => shortDate(String(l))} />
              <Line type="monotone" dataKey="requests" stroke={INK} strokeWidth={2} dot={false} />
            </LineChart>
          </ResponsiveContainer>
        </ChartCard>
        <ChartCard title="Style mix" note="Styles detected or confirmed on your items; preferred styles are highlighted.">
          <div className="flex flex-wrap gap-2">
            {d.style_distribution.length ? d.style_distribution.map((s) => (
              <span key={s.style} className={`rounded px-2.5 py-1 text-[13px] ${s.preferred ? "bg-ink text-paper" : "bg-sand text-ink-soft"}`}>
                {titleCase(s.style)} · {s.count}
              </span>
            )) : <p className="text-sm text-muted">No style data yet.</p>}
          </div>
        </ChartCard>
        <ChartCard title="Wardrobe utility over time" note="Recorded each time you run a gap analysis.">
          {d.utility_history.length > 1 ? (
            <ResponsiveContainer width="100%" height={180}>
              <LineChart data={d.utility_history}>
                <XAxis dataKey="created_at" tickFormatter={shortDate} tick={AXIS} axisLine={false} tickLine={false} />
                <YAxis domain={[0, 1]} tickFormatter={(v) => pct(v)} tick={AXIS} axisLine={false} tickLine={false} width={36} />
                <Tooltip formatter={(v) => pct(Number(v))} labelFormatter={(l) => shortDate(String(l))} />
                <Line type="monotone" dataKey="utility" stroke="#5f6f52" strokeWidth={2} />
              </LineChart>
            </ResponsiveContainer>
          ) : <p className="text-sm text-muted">Run gap analysis at least twice to see a trend.</p>}
        </ChartCard>
      </div>

      <div className="grid gap-6 lg:grid-cols-2 mt-8">
        <section>
          <h2 className="display text-2xl mb-3">Most worn</h2>
          {d.most_worn.length ? <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">{d.most_worn.map((i) => <ItemCard key={i.id} item={i} />)}</div>
            : <p className="text-sm text-muted">Log outfits as worn to see this.</p>}
        </section>
        <section>
          <h2 className="display text-2xl mb-3">Not worn yet <span className="text-muted text-lg">({d.never_worn_count})</span></h2>
          <div className="grid grid-cols-3 sm:grid-cols-6 gap-2">{d.never_worn.map((i) => <ItemCard key={i.id} item={i} />)}</div>
        </section>
      </div>
      {d.cost_per_wear.length > 0 && (
        <section className="mt-8 card p-5">
          <h2 className="eyebrow mb-3">Cost per wear</h2>
          <ul className="divide-y divide-line">
            {d.cost_per_wear.map((c) => (
              <li key={c.item.id} className="py-2 flex justify-between text-[13px]"><span>{c.item.name}</span>
                <span className="tabular-nums">{inr(c.cost_per_wear)} <span className="text-muted">({c.item.wear_count} wears)</span></span></li>
            ))}
          </ul>
        </section>
      )}
      {d.occasions_worn.length > 0 && (
        <p className="mt-6 text-[13px] text-muted">Occasions you dressed for: {d.occasions_worn.map((o) => `${labels.occasion(o.occasion)} (${o.count})`).join(", ")}</p>
      )}
    </>
  );
}

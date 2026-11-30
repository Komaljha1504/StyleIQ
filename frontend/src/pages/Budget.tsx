import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { Plus, Trash2, Wallet } from "lucide-react";
import { useEffect, useState } from "react";
import { OptimizationSummary, PurchaseCard } from "../components/InsightCards";
import { Badge, Button, Chip, EmptyState, ErrorState, Field, Input, Notice, PageHeader, Select, Spinner } from "../components/ui";
import { keys, useLabels, useProfile, useTaxonomy } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { insightsApi } from "../services/endpoints";
import type { OptimizationResult } from "../types/api";
import { inr, pct, shortDate, titleCase } from "../utils/format";

const STATUS_COPY: Record<string, string> = {
  no_beneficial_purchase: "Keep your money",
  no_affordable_candidates: "Nothing fits this budget",
  no_candidates: "No candidates to evaluate",
  infeasible: "No feasible selection",
};

export default function Budget() {
  const [tab, setTab] = useState<"optimise" | "shop">("optimise");
  return (
    <>
      <PageHeader eyebrow="Budget-aware optimisation" title="Spend where it counts"
        description="StyleIQ evaluates which purchase would add the most genuinely wearable outfits for your lifestyle within your budget. Extra theoretical combinations don't count, and if nothing would help enough it says so." />
      <div role="tablist" className="flex gap-6 border-b border-line mb-6">
        {(["optimise", "shop"] as const).map((t) => (
          <button key={t} role="tab" aria-selected={tab === t} onClick={() => setTab(t)}
            className={clsx("pb-3 text-sm -mb-px border-b-2 cursor-pointer", tab === t ? "border-ink text-ink font-medium" : "border-transparent text-muted")}>
            {t === "optimise" ? "Budget optimiser" : "Product discovery"}
          </button>
        ))}
      </div>
      {tab === "optimise" ? <Optimiser /> : <Discovery />}
    </>
  );
}

function Optimiser() {
  const qc = useQueryClient();
  const { data: profile } = useProfile();
  const { data: taxonomy } = useTaxonomy();
  const labels = useLabels();
  const [budget, setBudget] = useState("3000");
  const [maxItems, setMaxItems] = useState(3);
  const [catalog, setCatalog] = useState(true);
  const [mine, setMine] = useState(true);
  const [result, setResult] = useState<OptimizationResult | null>(null);
  useEffect(() => {
    if (profile?.monthly_budget) setBudget(String(profile.monthly_budget));
  }, [profile?.monthly_budget]);
  const runs = useQuery({ queryKey: keys.runs, queryFn: insightsApi.runs });
  const candidates = useQuery({ queryKey: keys.candidates, queryFn: insightsApi.candidates });
  const optimise = useMutation({
    mutationFn: () => insightsApi.optimize(Number(budget), maxItems, catalog, mine),
    onSuccess: (r) => {
      setResult(r);
      void qc.invalidateQueries({ queryKey: keys.runs });
      void qc.invalidateQueries({ queryKey: keys.dashboard });
    },
  });
  const [form, setForm] = useState({ title: "", subcategory: "", color_name: "", price: "", url: "" });
  const add = useMutation({
    mutationFn: () => insightsApi.addCandidate({ ...form, price: Number(form.price), url: form.url || null, pattern: "solid" }),
    onSuccess: () => {
      setForm({ title: "", subcategory: "", color_name: "", price: "", url: "" });
      void qc.invalidateQueries({ queryKey: keys.candidates });
    },
  });
  const remove = useMutation({
    mutationFn: insightsApi.deleteCandidate,
    onSuccess: () => qc.invalidateQueries({ queryKey: keys.candidates }),
  });

  return (
    <div className="grid gap-8 lg:grid-cols-[340px_1fr]">
      <aside className="flex flex-col gap-6">
        <div className="card p-5 flex flex-col gap-4">
          <Field label="Budget (₹)" htmlFor="budget">
            <Input id="budget" inputMode="numeric" value={budget} onChange={(e) => setBudget(e.target.value.replace(/\D/g, ""))} />
          </Field>
          <div className="flex flex-wrap gap-1.5">
            {[1500, 3000, 5000, 10000].map((b) => <Chip key={b} selected={budget === String(b)} onClick={() => setBudget(String(b))}>{inr(b)}</Chip>)}
          </div>
          <Field label="At most" htmlFor="max">
            <Select id="max" value={maxItems} onChange={(e) => setMaxItems(Number(e.target.value))}>
              {[1, 2, 3, 4, 5].map((n) => <option key={n} value={n}>{n} item{n > 1 ? "s" : ""}</option>)}
            </Select>
          </Field>
          <div className="flex flex-col gap-2 text-sm">
            <label className="flex items-center gap-2"><input type="checkbox" checked={mine} onChange={(e) => setMine(e.target.checked)} className="accent-[var(--color-ink)]" /> Items I'm considering</label>
            <label className="flex items-center gap-2"><input type="checkbox" checked={catalog} onChange={(e) => setCatalog(e.target.checked)} className="accent-[var(--color-ink)]" /> Demo catalogue (illustrative prices)</label>
          </div>
          <Button icon={<Wallet className="size-4" />} onClick={() => optimise.mutate()} loading={optimise.isPending} disabled={!budget || (!catalog && !mine)}>
            Find the best purchase
          </Button>
        </div>

        <div className="card p-5">
          <p className="eyebrow mb-3">Items you're considering</p>
          <p className="text-xs text-muted mb-3">Add something you saw in a store or online, with its real price. It's evaluated alongside the catalogue.</p>
          <form className="grid gap-2" onSubmit={(e) => { e.preventDefault(); add.mutate(); }}>
            <Input aria-label="Item name" placeholder="e.g. Tan loafers from the mall" value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
            <div className="grid grid-cols-2 gap-2">
              <Select aria-label="Type" value={form.subcategory} onChange={(e) => setForm({ ...form, subcategory: e.target.value })}>
                <option value="">Type</option>
                {taxonomy?.subcategories.map((s) => <option key={s.code} value={s.code}>{s.label}</option>)}
              </Select>
              <Select aria-label="Colour" value={form.color_name} onChange={(e) => setForm({ ...form, color_name: e.target.value })}>
                <option value="">Colour</option>
                {Object.keys(taxonomy?.colors ?? {}).map((c) => <option key={c} value={c}>{c}</option>)}
              </Select>
            </div>
            <Input aria-label="Price" inputMode="numeric" placeholder="Price in ₹" value={form.price} onChange={(e) => setForm({ ...form, price: e.target.value.replace(/\D/g, "") })} />
            <Input aria-label="Link (optional)" placeholder="https://… (optional)" value={form.url} onChange={(e) => setForm({ ...form, url: e.target.value })} />
            {add.error && <p className="text-xs text-danger">{errorMessage(add.error)}</p>}
            <Button type="submit" variant="secondary" size="sm" icon={<Plus className="size-4" />} loading={add.isPending}
              disabled={form.title.length < 2 || !form.subcategory || !form.color_name || !form.price}>Add to shortlist</Button>
          </form>
          {candidates.data && candidates.data.length > 0 && (
            <ul className="mt-4 divide-y divide-line">
              {candidates.data.map((c) => (
                <li key={c.id} className="py-2 flex items-center justify-between gap-2 text-[13px]">
                  <span className="truncate">{c.title} <span className="text-muted">· {labels.subcategory(c.subcategory)}</span></span>
                  <span className="flex items-center gap-2 shrink-0">{inr(c.price)}
                    <button aria-label={`Remove ${c.title}`} onClick={() => remove.mutate(c.id)} className="text-muted hover:text-danger cursor-pointer"><Trash2 className="size-3.5" /></button>
                  </span>
                </li>
              ))}
            </ul>
          )}
        </div>
      </aside>

      <section className="min-w-0">
        {optimise.isPending ? (
          <Spinner label="Solving with CP-SAT" />
        ) : optimise.error ? (
          <ErrorState message={errorMessage(optimise.error)} />
        ) : result ? (
          <div className="flex flex-col gap-4 fade-in">
            {STATUS_COPY[result.status] && (
              <Notice tone={result.status === "no_beneficial_purchase" ? "sage" : "warn"}>
                <strong className="font-medium">{STATUS_COPY[result.status]}.</strong> {result.summary}
              </Notice>
            )}
            {result.purchases.length > 0 && <OptimizationSummary result={result} />}
            {result.uses_demo_data && (
              <Notice tone="warn">Some suggestions come from the demonstration catalogue. Names and prices are illustrative, not live listings.</Notice>
            )}
            {result.purchases.map((p, i) => <PurchaseCard key={p.title + i} purchase={p} rank={i + 1} />)}
            {Object.keys(result.coverage).length > 0 && (
              <div className="card p-5">
                <p className="eyebrow mb-3">Occasion coverage before → after</p>
                <table className="w-full text-[13px]">
                  <tbody>
                    {Object.entries(result.coverage).map(([occ, c]) => (
                      <tr key={occ} className="border-b border-line last:border-0">
                        <td className="py-2">{labels.occasion(occ)}</td>
                        <td className="py-2 text-muted">weight {pct(c.weight)}</td>
                        <td className="py-2 text-right tabular-nums">{pct(c.before)} → <span className={c.after > c.before ? "text-sage font-medium" : ""}>{pct(c.after)}</span></td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            )}
            <details className="card p-5 text-[13px]">
              <summary className="cursor-pointer font-medium">How this was decided</summary>
              <p className="mt-3 text-ink-soft">{String(result.objective.maximise ?? "")}</p>
              <ul className="mt-2 list-disc pl-5 text-ink-soft space-y-1">
                {((result.objective.constraints as string[]) ?? []).map((c) => <li key={c}>{c}</li>)}
              </ul>
              <p className="mt-2 text-muted">{String(result.objective.solver ?? "")}</p>
            </details>
          </div>
        ) : (
          <EmptyState icon={<Wallet className="size-6" />} title="Set a budget and run the optimiser"
            body="Try ₹3,000. StyleIQ checks every affordable candidate against your wardrobe and lifestyle, then chooses the combination that adds the most practical value." />
        )}

        {runs.data && runs.data.length > 0 && (
          <div className="mt-10">
            <h2 className="display text-2xl mb-3">Previous plans</h2>
            <ul className="divide-y divide-line card">
              {runs.data.map((r) => (
                <li key={r.id}>
                  <button className="w-full px-4 py-3 flex items-center justify-between gap-3 text-left text-[13px] hover:bg-sand cursor-pointer" onClick={() => setResult(r)}>
                    <span>{shortDate(r.created_at)} · {inr(r.budget)}</span>
                    <span className="truncate text-muted">{r.purchases.map((p) => p.title).join(", ") || titleCase(r.status)}</span>
                    <Badge>{pct(r.baseline_utility)} → {pct(r.optimized_utility)}</Badge>
                  </button>
                </li>
              ))}
            </ul>
          </div>
        )}
      </section>
    </div>
  );
}

function Discovery() {
  const { data: taxonomy } = useTaxonomy();
  const [filters, setFilters] = useState({ category: "", color: "", max_price: "", brand: "", style: "", sort: "compatibility", gap_driven: false });
  const products = useQuery({
    queryKey: ["products", filters],
    queryFn: () => insightsApi.products({ ...filters, max_price: filters.max_price ? Number(filters.max_price) : undefined, gap_driven: filters.gap_driven || undefined }),
  });
  return (
    <>
      <div className="card p-4 mb-5 grid gap-3 md:grid-cols-6 items-end">
        <Field label="Category" htmlFor="pc">
          <Select id="pc" value={filters.category} onChange={(e) => setFilters({ ...filters, category: e.target.value })}>
            <option value="">All</option>
            {taxonomy?.categories.map((c) => <option key={c.code} value={c.code}>{c.label}</option>)}
          </Select>
        </Field>
        <Field label="Colour" htmlFor="pcol">
          <Select id="pcol" value={filters.color} onChange={(e) => setFilters({ ...filters, color: e.target.value })}>
            <option value="">Any</option>
            {Object.keys(taxonomy?.colors ?? {}).map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
        </Field>
        <Field label="Style" htmlFor="pst">
          <Select id="pst" value={filters.style} onChange={(e) => setFilters({ ...filters, style: e.target.value })}>
            <option value="">Any</option>
            {taxonomy?.styles.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
          </Select>
        </Field>
        <Field label="Max price (₹)" htmlFor="pmax"><Input id="pmax" inputMode="numeric" value={filters.max_price} onChange={(e) => setFilters({ ...filters, max_price: e.target.value.replace(/\D/g, "") })} /></Field>
        <Field label="Brand" htmlFor="pbr"><Input id="pbr" value={filters.brand} onChange={(e) => setFilters({ ...filters, brand: e.target.value })} /></Field>
        <Field label="Sort" htmlFor="psort">
          <Select id="psort" value={filters.sort} onChange={(e) => setFilters({ ...filters, sort: e.target.value })}>
            <option value="compatibility">Best with my wardrobe</option>
            <option value="price_asc">Price: low to high</option>
            <option value="price_desc">Price: high to low</option>
          </Select>
        </Field>
        <div className="md:col-span-6">
          <Chip selected={filters.gap_driven} onClick={() => setFilters({ ...filters, gap_driven: !filters.gap_driven })}>Only for my wardrobe gaps</Chip>
        </div>
      </div>
      {products.data?.notice && <div className="mb-4"><Notice tone="warn">{products.data.notice}</Notice></div>}
      {products.isLoading ? <Spinner /> : products.error ? <ErrorState message={errorMessage(products.error)} /> : (
        products.data?.products.length ? (
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-3">
            {products.data.products.map((p) => (
              <article key={p.id} className="card p-4 flex flex-col gap-2" data-testid="product-card">
                <div className="flex items-start justify-between gap-2">
                  <div className="flex items-center gap-2"><span className="size-4 rounded-full border border-black/10" style={{ background: p.color_hex }} />
                    <h3 className="text-[14px] font-medium">{p.title}</h3></div>
                  <p className="display text-xl tabular-nums">{inr(p.price)}</p>
                </div>
                <p className="text-xs text-muted">{p.brand} · {p.subcategory_label}</p>
                <p className="text-[13px] text-ink-soft">Pairs well with {p.compatible_items ?? 0} of your items</p>
                {p.is_demo ? <Badge tone="warn">Demo product, illustrative price</Badge> : p.url && <a className="text-clay text-sm" href={p.url} target="_blank" rel="noopener noreferrer nofollow">View</a>}
              </article>
            ))}
          </div>
        ) : <EmptyState title="No products match" body="Try widening the filters." />
      )}
    </>
  );
}

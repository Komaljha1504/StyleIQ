import { ExternalLink } from "lucide-react";
import { useLabels } from "../hooks/useData";
import type { Coverage, Gap, OptimizationResult, Purchase } from "../types/api";
import { inr, pct } from "../utils/format";
import { Badge, Meter } from "./ui";

const severityTone = { high: "danger", medium: "warn", low: "neutral" } as const;
const gapTypeLabel: Record<string, string> = {
  occasion_coverage: "Occasion coverage",
  missing_versatile_item: "Versatile addition",
  category_balance: "Balance",
  style_coverage: "Style",
  seasonal: "Season",
  color_diversity: "Colour",
  underused: "Rediscover",
  redundancy: "Redundancy",
};

export function GapCard({ gap }: { gap: Gap }) {
  return (
    <article className="card p-4 flex flex-col gap-2 fade-in" data-testid="gap-card">
      <div className="flex items-center gap-2">
        <Badge tone={severityTone[gap.severity]}>{gap.severity}</Badge>
        <span className="eyebrow">{gapTypeLabel[gap.gap_type] ?? gap.gap_type}</span>
      </div>
      <h3 className="text-[15px] font-medium">{gap.title}</h3>
      <p className="text-[13px] text-ink-soft leading-relaxed">{gap.explanation}</p>
    </article>
  );
}

export function CoverageList({ coverage }: { coverage: Coverage[] }) {
  return (
    <div className="space-y-4">
      {coverage.map((c) => (
        <div key={c.occasion}>
          <div className="flex items-baseline justify-between mb-1.5">
            <p className="text-[13px] font-medium">{c.label}</p>
            <p className="text-xs text-muted">
              {c.good_outfits} of {c.needed} outfits · {Math.round(c.days_per_month)} days/mo
            </p>
          </div>
          <Meter value={c.coverage} label={c.label} />
        </div>
      ))}
    </div>
  );
}

export function PurchaseCard({ purchase, rank }: { purchase: Purchase; rank: number }) {
  const labels = useLabels();
  return (
    <article className="card p-5 flex flex-col gap-3 fade-in" data-testid="purchase-card">
      <div className="flex items-start justify-between gap-3">
        <div className="flex items-start gap-3">
          <span className="display text-3xl text-muted leading-none">{rank}</span>
          <div>
            <h3 className="text-[15px] font-medium flex items-center gap-2">
              <span className="size-3.5 rounded-full border border-black/10" style={{ background: purchase.color_hex }} />
              {purchase.title}
            </h3>
            <p className="text-xs text-muted mt-0.5">
              {purchase.subcategory_label} · {purchase.source === "candidate" ? "Your shortlist" : purchase.is_demo ? "Demo catalogue" : "Catalogue"}
            </p>
          </div>
        </div>
        <div className="text-right">
          <p className="display text-2xl tabular-nums">{inr(purchase.price)}</p>
          {purchase.is_demo && <Badge tone="warn">Illustrative price</Badge>}
        </div>
      </div>
      {Object.keys(purchase.contexts).length > 0 && (
        <div className="grid gap-2 sm:grid-cols-2">
          {Object.entries(purchase.contexts).map(([occ, [before, after]]) => (
            <div key={occ} className="rounded-md bg-sand px-3 py-2">
              <p className="text-[12px] text-ink-soft">{labels.occasion(occ)}</p>
              <p className="text-[13px] font-medium tabular-nums">
                {pct(before)} → <span className="text-sage">{pct(after)}</span> coverage
              </p>
            </div>
          ))}
        </div>
      )}
      {purchase.complements.length > 0 && (
        <p className="text-[13px] text-ink-soft">
          <span className="font-medium text-ink">Pairs with:</span> {purchase.complements.join(", ")}
        </p>
      )}
      {purchase.enabled_outfits.length > 0 && (
        <div>
          <p className="eyebrow mb-1.5">New outfits it enables</p>
          <ul className="space-y-1">
            {purchase.enabled_outfits.slice(0, 3).map((o) => (
              <li key={o.join("|")} className="text-[12px] text-muted">
                {o.join(" + ")}
              </li>
            ))}
          </ul>
        </div>
      )}
      {purchase.gaps_addressed.length > 0 && (
        <div className="flex flex-wrap gap-1.5">
          {purchase.gaps_addressed.map((g) => (
            <Badge key={g} tone="sage">
              Fixes: {g}
            </Badge>
          ))}
        </div>
      )}
      {purchase.url && (
        <a href={purchase.url} target="_blank" rel="noopener noreferrer nofollow" className="inline-flex items-center gap-1 text-[13px] text-clay hover:underline">
          View product <ExternalLink className="size-3.5" />
        </a>
      )}
    </article>
  );
}

export function OptimizationSummary({ result }: { result: OptimizationResult }) {
  const cmp = result.objective.comparison;
  return (
    <div className="card p-5 grid gap-4 md:grid-cols-4">
      <div className="md:col-span-2">
        <p className="eyebrow">Result</p>
        <p className="mt-1 text-[15px] leading-relaxed">{result.summary}</p>
      </div>
      <div>
        <p className="eyebrow">Wardrobe utility</p>
        <p className="display text-3xl mt-1 tabular-nums">
          {pct(result.baseline_utility)} <span className="text-muted">→</span> {pct(result.optimized_utility)}
        </p>
      </div>
      <div>
        <p className="eyebrow">Spend</p>
        <p className="display text-3xl mt-1 tabular-nums">{inr(result.total_cost)}</p>
        <p className="text-xs text-muted">{inr(result.remaining_budget)} left of {inr(result.budget)}</p>
      </div>
      <p className="md:col-span-4 text-[11px] text-muted border-t border-line pt-3">
        Solver: OR-Tools CP-SAT ({result.solver_status ?? "n/a"}) · {result.candidates_considered} candidates · {result.duration_ms} ms
        {cmp && cmp.greedy_objective !== undefined && (
          <> · objective {cmp.cp_sat_objective} vs greedy baseline {cmp.greedy_objective}</>
        )}
      </p>
    </div>
  );
}

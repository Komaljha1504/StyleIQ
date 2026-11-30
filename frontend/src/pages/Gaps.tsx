import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { Search } from "lucide-react";
import { Link } from "react-router-dom";
import { CoverageList, GapCard } from "../components/InsightCards";
import { Button, EmptyState, ErrorState, Notice, PageHeader, Spinner } from "../components/ui";
import { keys, useGaps } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { insightsApi } from "../services/endpoints";
import { inr, pct, shortDate } from "../utils/format";

export default function Gaps() {
  const qc = useQueryClient();
  const report = useGaps();
  const run = useMutation({
    mutationFn: insightsApi.runGaps,
    onSuccess: (r) => {
      qc.setQueryData(keys.gaps, r);
      void qc.invalidateQueries({ queryKey: keys.dashboard });
    },
  });
  const suggested = report.data?.gaps.find((g) => g.suggested_subcategory)?.suggested_subcategory;
  const products = useQuery({
    queryKey: ["products", "gap", report.data?.id],
    queryFn: () => insightsApi.products({ gap_driven: true }),
    enabled: !!suggested,
  });
  const data = report.data;

  return (
    <>
      <PageHeader eyebrow="Wardrobe analysis" title="What your wardrobe is missing"
        description="Coverage is measured against how often you dress for each occasion. A gap only counts if your wardrobe can't support your actual lifestyle; an empty category alone isn't one."
        actions={<Button icon={<Search className="size-4" />} onClick={() => run.mutate()} loading={run.isPending}>{data ? "Re-run analysis" : "Analyse my wardrobe"}</Button>} />
      {run.error && <div className="mb-4"><ErrorState message={errorMessage(run.error)} /></div>}
      {report.isLoading ? (
        <Spinner />
      ) : !data ? (
        <EmptyState title="No analysis yet" body="Run an analysis to see how well your wardrobe covers college, work, events and everything you told us you dress for." />
      ) : (
        <div className="grid gap-6 lg:grid-cols-[1fr_1.4fr]">
          <div className="flex flex-col gap-6">
            <div className="card p-5">
              <p className="eyebrow">Wardrobe utility</p>
              <p className="display text-5xl mt-2 tabular-nums">{pct(data.utility)}</p>
              <p className="text-[13px] text-ink-soft mt-2">{data.summary}</p>
              <p className="text-[11px] text-muted mt-3">Analysed {data.item_count} items · {shortDate(data.created_at)}</p>
            </div>
            <div className="card p-5">
              <p className="eyebrow mb-4">Occasion coverage</p>
              <CoverageList coverage={data.coverage} />
              <p className="text-[11px] text-muted mt-4">
                Coverage = quality-weighted good outfits ÷ outfits needed for a two-week rotation, with each garment's reuse capped.
              </p>
            </div>
          </div>
          <div className="flex flex-col gap-3">
            {data.gaps.length === 0 ? (
              <Notice tone="sage">No meaningful gaps found. Your wardrobe already covers your lifestyle well.</Notice>
            ) : (
              data.gaps.map((g) => <GapCard key={g.title + g.gap_type} gap={g} />)
            )}
            {products.data && products.data.products.length > 0 && (
              <div className="card p-5 mt-3">
                <div className="flex items-center justify-between mb-3">
                  <p className="eyebrow">Matching products</p>
                  <Link to="/app/budget" className="text-xs text-clay">Optimise with a budget →</Link>
                </div>
                {products.data.is_demo && <p className="text-[12px] text-warn mb-3">{products.data.notice}</p>}
                <ul className="divide-y divide-line">
                  {products.data.products.slice(0, 5).map((p) => (
                    <li key={p.id} className="py-2.5 flex items-center justify-between gap-3 text-[13px]">
                      <span className="flex items-center gap-2"><span className="size-3 rounded-full border border-black/10" style={{ background: p.color_hex }} />{p.title}</span>
                      <span className="text-muted">pairs with {p.compatible_items ?? 0} items · {inr(p.price)}</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}
          </div>
        </div>
      )}
    </>
  );
}

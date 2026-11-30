import { Plus, Search } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useSearchParams } from "react-router-dom";
import ItemCard from "../components/ItemCard";
import { Button, Chip, EmptyState, ErrorState, Input, PageHeader, Select, Spinner } from "../components/ui";
import { useItems, useTaxonomy } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { titleCase } from "../utils/format";

export default function Wardrobe() {
  const { data: taxonomy } = useTaxonomy();
  const [params, setParams] = useSearchParams();
  const [q, setQ] = useState(params.get("q") ?? "");
  const filters = {
    q: params.get("q") ?? undefined,
    category: params.get("category") ?? undefined,
    color: params.get("color") ?? undefined,
    pattern: params.get("pattern") ?? undefined,
    style: params.get("style") ?? undefined,
    status: params.get("status") ?? undefined,
    favorite: params.get("favorite") === "true" ? true : undefined,
    sort: params.get("sort") ?? "newest",
  };
  const { data, isLoading, error, refetch } = useItems(filters);
  const set = (key: string, value: string | null) => {
    const next = new URLSearchParams(params);
    if (value) next.set(key, value);
    else next.delete(key);
    setParams(next, { replace: true });
  };
  useEffect(() => {
    const t = setTimeout(() => set("q", q.trim() || null), 350);
    return () => clearTimeout(t);
  }, [q]);
  const anyFilter = Object.entries(filters).some(([k, v]) => k !== "sort" && v !== undefined);

  return (
    <>
      <PageHeader eyebrow="Digital wardrobe" title="Wardrobe"
        description={data ? `${data.total} item${data.total === 1 ? "" : "s"}${anyFilter ? " match your filters" : ""}.` : undefined}
        actions={<Link to="/app/wardrobe/add"><Button icon={<Plus className="size-4" />}>Add clothes</Button></Link>} />

      <div className="flex flex-col gap-3 mb-6">
        <div className="relative">
          <Search className="absolute left-3 top-1/2 -translate-y-1/2 size-4 text-muted" aria-hidden />
          <Input aria-label="Search wardrobe" placeholder="Search, e.g. “navy kurta” or “something for a wedding”" className="pl-9" value={q}
            onChange={(e) => setQ(e.target.value)} />
        </div>
        <div className="flex flex-wrap gap-2">
          <Select aria-label="Category" className="w-auto h-9" value={filters.category ?? ""} onChange={(e) => set("category", e.target.value || null)}>
            <option value="">All categories</option>
            {taxonomy?.categories.map((c) => <option key={c.code} value={c.code}>{c.label}</option>)}
          </Select>
          <Select aria-label="Colour" className="w-auto h-9" value={filters.color ?? ""} onChange={(e) => set("color", e.target.value || null)}>
            <option value="">Any colour</option>
            {Object.keys(taxonomy?.colors ?? {}).map((c) => <option key={c} value={c}>{c}</option>)}
          </Select>
          <Select aria-label="Pattern" className="w-auto h-9" value={filters.pattern ?? ""} onChange={(e) => set("pattern", e.target.value || null)}>
            <option value="">Any pattern</option>
            {taxonomy?.patterns.map((p) => <option key={p} value={p}>{titleCase(p)}</option>)}
          </Select>
          <Select aria-label="Style" className="w-auto h-9" value={filters.style ?? ""} onChange={(e) => set("style", e.target.value || null)}>
            <option value="">Any style</option>
            {taxonomy?.styles.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
          </Select>
          <Select aria-label="Sort" className="w-auto h-9" value={filters.sort} onChange={(e) => set("sort", e.target.value)}>
            <option value="newest">Newest</option>
            <option value="most_worn">Most worn</option>
            <option value="least_worn">Least worn</option>
            <option value="name">Name</option>
          </Select>
          <Chip selected={filters.favorite} onClick={() => set("favorite", filters.favorite ? null : "true")}>Favourites</Chip>
          <Chip selected={filters.status === "needs_review"} onClick={() => set("status", filters.status === "needs_review" ? null : "needs_review")}>Needs review</Chip>
          {anyFilter && <Button size="sm" variant="ghost" onClick={() => { setQ(""); setParams({}, { replace: true }); }}>Clear</Button>}
        </div>
      </div>

      {isLoading ? (
        <Spinner />
      ) : error ? (
        <ErrorState message={errorMessage(error)} onRetry={() => refetch()} />
      ) : !data?.items.length ? (
        <EmptyState title={anyFilter ? "Nothing matches" : "Your wardrobe is empty"}
          body={anyFilter ? "Try a different search or clear the filters." : "Photograph your clothes on a plain background, one piece per photo or several in a flat-lay."}
          action={!anyFilter && <Link to="/app/wardrobe/add"><Button>Add your first items</Button></Link>} />
      ) : (
        <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-5 gap-3">
          {data.items.map((item) => <ItemCard key={item.id} item={item} />)}
        </div>
      )}
    </>
  );
}

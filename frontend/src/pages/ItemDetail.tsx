import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { ArrowLeft, Heart, RefreshCw, Sparkles, Trash2 } from "lucide-react";
import { useEffect, useState } from "react";
import { Link, useNavigate, useParams } from "react-router-dom";
import ItemCard, { ItemThumb } from "../components/ItemCard";
import { Badge, Button, Chip, ErrorState, Field, Input, Notice, Select, Spinner } from "../components/ui";
import { keys, useTaxonomy } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { wardrobeApi } from "../services/endpoints";
import type { Item } from "../types/api";
import { titleCase } from "../utils/format";

type Draft = {
  name: string;
  subcategory: string;
  pattern: string;
  colors: string[];
  formality: number;
  warmth: number;
  comfort: number;
  fit: string;
  styles: string[];
  occasions: string[];
  brand: string;
  size: string;
  purchase_price: string;
  purchase_date: string;
  notes: string;
};

const toDraft = (i: Item): Draft => ({
  name: i.name,
  subcategory: i.subcategory ?? "",
  pattern: i.pattern ?? "solid",
  colors: i.colors.map((c) => c.name),
  formality: i.formality ?? 3,
  warmth: i.warmth ?? 1,
  comfort: i.comfort ?? 2,
  fit: i.fit ?? "",
  styles: i.styles,
  occasions: i.occasions,
  brand: i.brand ?? "",
  size: i.size ?? "",
  purchase_price: i.purchase_price?.toString() ?? "",
  purchase_date: i.purchase_date ?? "",
  notes: i.notes ?? "",
});

function confidenceLabel(item: Item, attribute: string) {
  const a = item.attributes.find((x) => x.attribute === attribute);
  if (!a) return null;
  if (a.source === "user") return <Badge tone="sage">Confirmed by you</Badge>;
  if (a.confidence === null) return <Badge>Estimated from pixels</Badge>;
  const pctVal = Math.round(a.confidence * 100);
  return <Badge tone={pctVal < 45 ? "warn" : "neutral"}>Model {pctVal}% sure</Badge>;
}

export default function ItemDetail() {
  const { id = "" } = useParams();
  const navigate = useNavigate();
  const qc = useQueryClient();
  const { data: taxonomy } = useTaxonomy();
  const item = useQuery({
    queryKey: keys.item(id),
    queryFn: () => wardrobeApi.get(id),
    refetchInterval: (q) => (q.state.data?.status === "processing" ? 1500 : false),
  });
  const similar = useQuery({ queryKey: ["similar", id], queryFn: () => wardrobeApi.similar(id), enabled: item.data?.status !== "processing" });
  const [draft, setDraft] = useState<Draft | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => {
    if (item.data && item.data.status !== "processing") setDraft(toDraft(item.data));
  }, [item.data]);

  const invalidate = () => {
    void qc.invalidateQueries({ queryKey: ["items"] });
    void qc.invalidateQueries({ queryKey: keys.dashboard });
  };
  const save = useMutation({
    mutationFn: (d: Draft) =>
      wardrobeApi.update(id, {
        name: d.name,
        subcategory: d.subcategory || undefined,
        pattern: d.pattern,
        colors: d.colors,
        formality: d.formality,
        warmth: d.warmth,
        comfort: d.comfort,
        fit: d.fit || null,
        styles: d.styles,
        occasions: d.occasions,
        brand: d.brand || null,
        size: d.size || null,
        purchase_price: d.purchase_price ? Number(d.purchase_price) : null,
        purchase_date: d.purchase_date || null,
        notes: d.notes || null,
        mark_reviewed: true,
      }),
    onSuccess: (updated) => {
      qc.setQueryData(keys.item(id), updated);
      invalidate();
      setSaved(true);
      setTimeout(() => setSaved(false), 2500);
    },
  });
  const favourite = useMutation({
    mutationFn: (fav: boolean) => wardrobeApi.update(id, { favorite: fav }),
    onSuccess: (u) => { qc.setQueryData(keys.item(id), u); invalidate(); },
  });
  const reanalyze = useMutation({
    mutationFn: () => wardrobeApi.reanalyze(id),
    onSuccess: (u) => qc.setQueryData(keys.item(id), u),
  });
  const remove = useMutation({
    mutationFn: () => wardrobeApi.remove(id),
    onSuccess: () => { invalidate(); navigate("/app/wardrobe", { replace: true }); },
  });

  if (item.isLoading) return <Spinner />;
  if (item.error) return <ErrorState message={errorMessage(item.error)} />;
  const data = item.data!;
  const set = <K extends keyof Draft>(k: K, v: Draft[K]) => setDraft((d) => (d ? { ...d, [k]: v } : d));
  const toggle = (k: "styles" | "occasions" | "colors", v: string, max = 9) =>
    setDraft((d) => {
      if (!d) return d;
      const list = d[k];
      const next = list.includes(v) ? list.filter((x) => x !== v) : list.length < max ? [...list, v] : list;
      return { ...d, [k]: next };
    });
  const subAlternatives = (data.attributes.find((a) => a.attribute === "subcategory")?.predicted_value ?? null);

  return (
    <>
      <Link to="/app/wardrobe" className="inline-flex items-center gap-1 text-sm text-muted hover:text-ink mb-6">
        <ArrowLeft className="size-4" /> Wardrobe
      </Link>
      <div className="grid gap-8 lg:grid-cols-[minmax(0,420px)_1fr]">
        <div>
          <ItemThumb src={data.image_url} alt={data.name} className="aspect-[4/5] rounded-[var(--radius-card)] border border-line" />
          <div className="mt-4 flex flex-wrap gap-2">
            <Button variant="secondary" size="sm" icon={<Heart className={data.favorite ? "size-4 fill-clay text-clay" : "size-4"} />}
              onClick={() => favourite.mutate(!data.favorite)}>{data.favorite ? "Favourite" : "Add to favourites"}</Button>
            {data.subcategory && (
              <Link to={`/app/outfits?anchor=${data.id}`}><Button size="sm" variant="secondary" icon={<Sparkles className="size-4" />}>Outfits with this</Button></Link>
            )}
            <Button variant="ghost" size="sm" icon={<RefreshCw className="size-4" />} loading={reanalyze.isPending} onClick={() => reanalyze.mutate()}>Re-analyse</Button>
          </div>
          <dl className="mt-6 grid grid-cols-2 gap-y-2 text-[13px]">
            <dt className="text-muted">Worn</dt><dd>{data.wear_count} time{data.wear_count === 1 ? "" : "s"}</dd>
            <dt className="text-muted">Last worn</dt><dd>{data.last_worn_at ?? "Not yet"}</dd>
            <dt className="text-muted">Analysis</dt><dd>{data.analysis_source ?? "—"}</dd>
            <dt className="text-muted">Model</dt><dd className="truncate" title={data.model_version ?? ""}>{data.model_version ?? "—"}</dd>
          </dl>
        </div>

        <div>
          <h1 className="display text-4xl">{data.name}</h1>
          <p className="text-sm text-muted mt-1">{data.subcategory_label ?? "Clothing type not set"}</p>
          {data.status === "processing" && <div className="mt-6"><Spinner label="Analysing photo" /></div>}
          {data.status === "needs_review" && (
            <div className="mt-4"><Notice tone="warn">
              {data.processing_error ?? "StyleIQ wasn't confident about some details."} Check the highlighted fields and save to confirm.
            </Notice></div>
          )}
          {data.status === "failed" && <div className="mt-4"><ErrorState message={data.processing_error ?? "Analysis failed"} onRetry={() => reanalyze.mutate()} /></div>}

          {draft && taxonomy && (
            <form className="mt-6 grid gap-5" onSubmit={(e) => { e.preventDefault(); save.mutate(draft); }}>
              <div className="grid gap-4 sm:grid-cols-2">
                <Field label="Name" htmlFor="name"><Input id="name" value={draft.name} onChange={(e) => set("name", e.target.value)} maxLength={120} /></Field>
                <Field label="Clothing type" htmlFor="sub">
                  <Select id="sub" value={draft.subcategory} onChange={(e) => {
                    // A new type implies new typical formality/warmth/comfort; the user can still fine-tune them.
                    const spec = taxonomy.subcategories.find((s) => s.code === e.target.value);
                    setDraft((d) => d && (spec ? { ...d, subcategory: spec.code, formality: spec.formality, warmth: spec.warmth, comfort: spec.comfort } : { ...d, subcategory: e.target.value }));
                  }}
                    className={data.needs_review_fields.includes("subcategory") ? "border-warn" : undefined}>
                    <option value="" disabled>Choose a type</option>
                    {taxonomy.categories.map((c) => (
                      <optgroup key={c.code} label={c.label}>
                        {taxonomy.subcategories.filter((s) => s.category === c.code).map((s) => <option key={s.code} value={s.code}>{s.label}</option>)}
                      </optgroup>
                    ))}
                  </Select>
                  <div className="flex gap-2 items-center">{confidenceLabel(data, "subcategory")}
                    {subAlternatives && <span className="text-xs text-muted">Model suggested: {subAlternatives}</span>}</div>
                </Field>
              </div>

              <Field label="Colours (up to 3, main colour first)">
                <div className="flex flex-wrap gap-1.5">
                  {Object.entries(taxonomy.colors).map(([name, hex]) => (
                    <Chip key={name} swatch={hex} selected={draft.colors.includes(name)} onClick={() => toggle("colors", name, 3)}>{name}</Chip>
                  ))}
                </div>
                <div>{confidenceLabel(data, "colors")}</div>
              </Field>

              <div className="grid gap-4 sm:grid-cols-3">
                <Field label="Pattern" htmlFor="pattern">
                  <Select id="pattern" value={draft.pattern} onChange={(e) => set("pattern", e.target.value)}
                    className={data.needs_review_fields.includes("pattern") ? "border-warn" : undefined}>
                    {taxonomy.patterns.map((p) => <option key={p} value={p}>{titleCase(p)}</option>)}
                  </Select>
                  <div>{confidenceLabel(data, "pattern")}</div>
                </Field>
                <Field label="Fit" htmlFor="fit">
                  <Select id="fit" value={draft.fit} onChange={(e) => set("fit", e.target.value)}>
                    <option value="">Not set</option>
                    {taxonomy.fits.map((f) => <option key={f} value={f}>{titleCase(f)}</option>)}
                  </Select>
                </Field>
                <Field label={`Formality: ${draft.formality}/5`} htmlFor="formality">
                  <input id="formality" type="range" min={1} max={5} value={draft.formality} onChange={(e) => set("formality", Number(e.target.value))} className="accent-[var(--color-ink)]" />
                </Field>
                <Field label={`Warmth: ${["Very light", "Light", "Warm", "Heavy"][draft.warmth]}`} htmlFor="warmth">
                  <input id="warmth" type="range" min={0} max={3} value={draft.warmth} onChange={(e) => set("warmth", Number(e.target.value))} className="accent-[var(--color-ink)]" />
                </Field>
                <Field label={`Comfort: ${["Structured", "Balanced", "Very comfy"][draft.comfort - 1]}`} htmlFor="comfort">
                  <input id="comfort" type="range" min={1} max={3} value={draft.comfort} onChange={(e) => set("comfort", Number(e.target.value))} className="accent-[var(--color-ink)]" />
                </Field>
              </div>

              <Field label="Style">
                <div className="flex flex-wrap gap-1.5">
                  {taxonomy.styles.map((s) => <Chip key={s} selected={draft.styles.includes(s)} onClick={() => toggle("styles", s, 3)}>{titleCase(s)}</Chip>)}
                </div>
              </Field>
              <Field label="Good for (optional)" hint="Mark occasions you know this works for; the engine takes it into account.">
                <div className="flex flex-wrap gap-1.5">
                  {taxonomy.occasions.map((o) => <Chip key={o.code} selected={draft.occasions.includes(o.code)} onClick={() => toggle("occasions", o.code)}>{o.label}</Chip>)}
                </div>
              </Field>

              <div className="grid gap-4 sm:grid-cols-4">
                <Field label="Brand" htmlFor="brand"><Input id="brand" value={draft.brand} onChange={(e) => set("brand", e.target.value)} /></Field>
                <Field label="Size" htmlFor="size"><Input id="size" value={draft.size} onChange={(e) => set("size", e.target.value)} /></Field>
                <Field label="Price paid (₹)" htmlFor="price"><Input id="price" inputMode="numeric" value={draft.purchase_price} onChange={(e) => set("purchase_price", e.target.value.replace(/\D/g, ""))} /></Field>
                <Field label="Bought on" htmlFor="pdate"><Input id="pdate" type="date" value={draft.purchase_date} onChange={(e) => set("purchase_date", e.target.value)} /></Field>
              </div>
              <Field label="Notes" htmlFor="notes"><Input id="notes" value={draft.notes} onChange={(e) => set("notes", e.target.value)} maxLength={1000} /></Field>

              {save.error && <ErrorState message={errorMessage(save.error)} />}
              <div className="flex flex-wrap items-center gap-2">
                <Button type="submit" loading={save.isPending} disabled={!draft.subcategory || !draft.colors.length}>
                  {data.status === "needs_review" ? "Confirm details" : "Save changes"}
                </Button>
                {saved && <span className="text-sm text-sage">Saved</span>}
                <Button type="button" variant="danger" className="ml-auto" icon={<Trash2 className="size-4" />} loading={remove.isPending}
                  onClick={() => { if (window.confirm("Delete this item and its photos? Outfits using it are removed too.")) remove.mutate(); }}>
                  Delete
                </Button>
              </div>
            </form>
          )}

          {similar.data && similar.data.length > 0 && (
            <section className="mt-10">
              <h2 className="display text-2xl">Looks similar</h2>
              <p className="text-xs text-muted mb-3">
                {similar.data[0].method === "embedding" ? "Visual similarity from FashionSigLIP image embeddings." : "Based on type and colour (no image embedding available)."}
                {similar.data.some((s) => s.similarity > 0.93) && " Very close matches may be duplicates."}
              </p>
              <div className="grid grid-cols-3 sm:grid-cols-4 gap-3">
                {similar.data.slice(0, 4).map((s) => (
                  <div key={s.item.id}>
                    <ItemCard item={s.item} />
                    <p className="text-[11px] text-muted mt-1 tabular-nums">{Math.round(s.similarity * 100)}% similar</p>
                  </div>
                ))}
              </div>
            </section>
          )}
        </div>
      </div>
    </>
  );
}

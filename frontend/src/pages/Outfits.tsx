import { useMutation } from "@tanstack/react-query";
import { RefreshCw, Sparkles, X } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { useSearchParams } from "react-router-dom";
import ItemCard from "../components/ItemCard";
import OutfitCard from "../components/OutfitCard";
import { Button, Chip, EmptyState, ErrorState, Field, Input, Notice, PageHeader, Select, Spinner } from "../components/ui";
import { useItems, useTaxonomy } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { outfitApi } from "../services/endpoints";
import type { Item, RecommendationRequest, RecommendationResponse } from "../types/api";
import { titleCase } from "../utils/format";

type Picker = "include" | "exclude" | null;

export default function Outfits() {
  const { data: taxonomy } = useTaxonomy();
  const [params] = useSearchParams();
  const items = useItems({ sort: "name" });
  const [occasion, setOccasion] = useState(params.get("occasion") ?? "everyday_casual");
  const [prefs, setPrefs] = useState({ comfortable: false, minimal: false, formal: false });
  const [color, setColor] = useState("");
  const [style, setStyle] = useState("");
  const [include, setInclude] = useState<string[]>(params.get("anchor") ? [params.get("anchor")!] : []);
  const [exclude, setExclude] = useState<string[]>([]);
  const [temp, setTemp] = useState("");
  const [picker, setPicker] = useState<Picker>(null);
  const [result, setResult] = useState<RecommendationResponse | null>(null);
  const ran = useRef(false);

  const recommend = useMutation({
    mutationFn: (regenerate: boolean) => {
      const req: RecommendationRequest = {
        occasion, count: 6, ...prefs, color: color || null, style: style || null,
        include_item_ids: include, exclude_item_ids: exclude,
        temperature_c: temp ? Number(temp) : null, regenerate,
      };
      return outfitApi.recommend(req);
    },
    onSuccess: setResult,
  });
  useEffect(() => {
    if (!ran.current && items.data) {
      ran.current = true;
      if (items.data.total >= 3) recommend.mutate(false);
    }
  }, [items.data, recommend]);

  const byId = new Map((items.data?.items ?? []).map((i) => [i.id, i]));
  const usable = (items.data?.items ?? []).filter((i) => i.subcategory && i.status !== "processing");
  const togglePick = (item: Item) => {
    const [list, setList] = picker === "include" ? [include, setInclude] : [exclude, setExclude];
    setList(list.includes(item.id) ? list.filter((x) => x !== item.id) : [...list, item.id]);
  };

  return (
    <>
      <PageHeader eyebrow="Recommendations" title="Outfits"
        description="Ranked combinations from your wardrobe. Each one is scored on colour harmony, occasion fit, comfort, weather, freshness and your feedback." />

      <section className="card p-5 mb-8">
        <div className="grid gap-4 md:grid-cols-4">
          <Field label="Occasion" htmlFor="occ">
            <Select id="occ" value={occasion} onChange={(e) => setOccasion(e.target.value)}>
              {taxonomy?.occasions.map((o) => <option key={o.code} value={o.code}>{o.label}</option>)}
            </Select>
          </Field>
          <Field label="Include a colour" htmlFor="color">
            <Select id="color" value={color} onChange={(e) => setColor(e.target.value)}>
              <option value="">Any</option>
              {Object.keys(taxonomy?.colors ?? {}).map((c) => <option key={c} value={c}>{c}</option>)}
            </Select>
          </Field>
          <Field label="Style direction" htmlFor="style">
            <Select id="style" value={style} onChange={(e) => setStyle(e.target.value)}>
              <option value="">From my profile</option>
              {taxonomy?.styles.map((s) => <option key={s} value={s}>{titleCase(s)}</option>)}
            </Select>
          </Field>
          <Field label="Temperature (°C)" htmlFor="temp" hint="Leave empty to use local weather if your city is set.">
            <Input id="temp" inputMode="decimal" placeholder="e.g. 34" value={temp} onChange={(e) => setTemp(e.target.value.replace(/[^\d.-]/g, ""))} />
          </Field>
        </div>
        <div className="mt-4 flex flex-wrap items-center gap-2">
          <Chip selected={prefs.comfortable} onClick={() => setPrefs({ ...prefs, comfortable: !prefs.comfortable })}>Comfortable</Chip>
          <Chip selected={prefs.minimal} onClick={() => setPrefs({ ...prefs, minimal: !prefs.minimal })}>Minimalist</Chip>
          <Chip selected={prefs.formal} onClick={() => setPrefs({ ...prefs, formal: !prefs.formal })}>More formal</Chip>
          <span className="mx-1 h-5 w-px bg-line" aria-hidden />
          <Chip selected={picker === "include"} onClick={() => setPicker(picker === "include" ? null : "include")}>
            Build around… {include.length ? `(${include.length})` : ""}
          </Chip>
          <Chip selected={picker === "exclude"} onClick={() => setPicker(picker === "exclude" ? null : "exclude")}>
            Exclude… {exclude.length ? `(${exclude.length})` : ""}
          </Chip>
          <div className="ml-auto flex gap-2">
            <Button icon={<Sparkles className="size-4" />} loading={recommend.isPending && !recommend.variables} onClick={() => recommend.mutate(false)}>
              Recommend
            </Button>
            <Button variant="secondary" icon={<RefreshCw className="size-4" />} disabled={!result} loading={recommend.isPending && !!recommend.variables}
              onClick={() => recommend.mutate(true)}>
              Regenerate
            </Button>
          </div>
        </div>
        {(include.length > 0 || exclude.length > 0) && (
          <div className="mt-3 flex flex-wrap gap-2 text-[12px]">
            {include.map((id) => (
              <span key={id} className="inline-flex items-center gap-1 rounded bg-sage-soft px-2 py-1 text-sage">
                With {byId.get(id)?.name ?? "item"}
                <button aria-label="Remove" onClick={() => setInclude(include.filter((x) => x !== id))} className="cursor-pointer"><X className="size-3" /></button>
              </span>
            ))}
            {exclude.map((id) => (
              <span key={id} className="inline-flex items-center gap-1 rounded bg-danger-soft px-2 py-1 text-danger">
                Without {byId.get(id)?.name ?? "item"}
                <button aria-label="Remove" onClick={() => setExclude(exclude.filter((x) => x !== id))} className="cursor-pointer"><X className="size-3" /></button>
              </span>
            ))}
          </div>
        )}
        {picker && (
          <div className="mt-4 border-t border-line pt-4">
            <p className="text-[13px] text-ink-soft mb-3">
              {picker === "include" ? "Pick items every outfit must include (one per slot)." : "Pick items to leave out."}
            </p>
            <div className="grid grid-cols-3 sm:grid-cols-5 lg:grid-cols-8 gap-2 max-h-80 overflow-y-auto">
              {usable.map((i) => (
                <ItemCard key={i.id} item={i} selectable selected={(picker === "include" ? include : exclude).includes(i.id)} onSelect={togglePick} />
              ))}
            </div>
          </div>
        )}
      </section>

      {items.isLoading ? (
        <Spinner />
      ) : (items.data?.total ?? 0) < 3 ? (
        <EmptyState title="Add a few more clothes" body="Outfits need at least a top, a bottom and footwear in your wardrobe." />
      ) : recommend.isPending && !result ? (
        <Spinner label="Scoring combinations" />
      ) : recommend.error ? (
        <ErrorState message={errorMessage(recommend.error)} onRetry={() => recommend.mutate(false)} />
      ) : result ? (
        <>
          {result.weather && (
            <p className="text-xs text-muted mb-3">
              Weather considered: feels like {Math.round(result.weather.apparent_temperature_c)}°C ({result.weather.source === "user" ? "your input" : "Open-Meteo"})
            </p>
          )}
          {result.message && <div className="mb-4"><Notice tone="warn">{result.message}</Notice></div>}
          {result.outfits.length > 0 ? (
            <div className="grid gap-5 md:grid-cols-2">
              {result.outfits.map((o) => <OutfitCard key={o.id} outfit={o} />)}
            </div>
          ) : (
            !result.message && <EmptyState title="No outfits matched" body="Try removing a filter or exclusion." />
          )}
          <p className="text-[11px] text-muted mt-6">
            Evaluated {String(result.diagnostics.candidates_evaluated ?? "—")} combinations · rejected {String(result.diagnostics.rejected ?? "—")} that broke
            styling rules or were disliked/recently worn.
          </p>
        </>
      ) : null}
    </>
  );
}

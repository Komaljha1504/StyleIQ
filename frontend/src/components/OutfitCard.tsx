import clsx from "clsx";
import { Bookmark, Check, ChevronDown, Shirt, ThumbsDown, ThumbsUp } from "lucide-react";
import { useState } from "react";
import { useOutfitActions } from "../hooks/useData";
import type { Outfit } from "../types/api";
import { COMPONENT_LABELS } from "../utils/format";
import { ItemThumb } from "./ItemCard";
import { Badge } from "./ui";

export function OutfitCollage({ outfit, compact }: { outfit: Outfit; compact?: boolean }) {
  const items = outfit.items;
  return (
    <div className={clsx("grid gap-1.5", items.length >= 3 ? "grid-cols-3" : "grid-cols-2")}>
      {items.map((i) => (
        <figure key={i.id} className="min-w-0">
          <ItemThumb src={i.thumbnail_url} alt={i.name} className={clsx("rounded-md", compact ? "aspect-square" : "aspect-[4/5]")} />
          {!compact && (
            <figcaption className="mt-1 text-[11px] text-muted truncate" title={i.name}>
              {i.name}
            </figcaption>
          )}
        </figure>
      ))}
    </div>
  );
}

function ScoreBadge({ score }: { score: number | null }) {
  if (score === null) return null;
  return (
    <div className="text-right">
      <p className="display text-3xl leading-none tabular-nums">{Math.round(score)}</p>
      <p className="eyebrow mt-1">score</p>
    </div>
  );
}

export default function OutfitCard({ outfit: initial, onChange, showAlternatives = true }: {
  outfit: Outfit;
  onChange?: (o: Outfit) => void;
  showAlternatives?: boolean;
}) {
  const [outfit, setOutfit] = useState(initial);
  const [open, setOpen] = useState(false);
  const [worn, setWorn] = useState(false);
  const update = (o: Outfit) => {
    const merged = { ...outfit, ...o, alternatives: outfit.alternatives, tips: outfit.tips };
    setOutfit(merged);
    onChange?.(merged);
  };
  const { feedback, save, wear } = useOutfitActions(update);
  const components = Object.entries(outfit.components).filter(([k]) => COMPONENT_LABELS[k]).sort((a, b) => b[1] - a[1]);

  return (
    <article className="card p-4 md:p-5 flex flex-col gap-4 fade-in" data-testid="outfit-card">
      <div className="flex items-start justify-between gap-3">
        <div>
          {outfit.occasion_label && <Badge tone="clay">{outfit.occasion_label}</Badge>}
          <ul className="mt-2 space-y-1">
            {outfit.explanation.slice(0, 3).map((line) => (
              <li key={line} className="text-[13px] text-ink-soft leading-snug">
                {line}
              </li>
            ))}
          </ul>
        </div>
        <ScoreBadge score={outfit.score} />
      </div>
      <OutfitCollage outfit={outfit} />
      {outfit.tips.length > 0 && (
        <div className="rounded-md bg-sand px-3 py-2.5">
          <p className="eyebrow mb-1">Styling</p>
          {outfit.tips.map((t) => (
            <p key={t} className="text-[13px] text-ink-soft">
              {t}
            </p>
          ))}
        </div>
      )}
      <div className="flex flex-wrap items-center gap-1.5">
        <button
          onClick={() => feedback.mutate({ outfit, kind: "like" })}
          className={clsx("h-8 px-2.5 rounded-md border text-[13px] inline-flex items-center gap-1.5 cursor-pointer",
            outfit.feedback === "like" ? "bg-sage-soft border-sage/40 text-sage" : "border-line-strong text-ink-soft hover:border-ink")}
          aria-pressed={outfit.feedback === "like"}
        >
          <ThumbsUp className="size-3.5" /> Like
        </button>
        <button
          onClick={() => feedback.mutate({ outfit, kind: "dislike" })}
          className={clsx("h-8 px-2.5 rounded-md border text-[13px] inline-flex items-center gap-1.5 cursor-pointer",
            outfit.feedback === "dislike" ? "bg-danger-soft border-danger/30 text-danger" : "border-line-strong text-ink-soft hover:border-ink")}
          aria-pressed={outfit.feedback === "dislike"}
        >
          <ThumbsDown className="size-3.5" /> Not for me
        </button>
        <button
          onClick={() => save.mutate(outfit)}
          className={clsx("h-8 px-2.5 rounded-md border text-[13px] inline-flex items-center gap-1.5 cursor-pointer",
            outfit.saved ? "bg-ink text-paper border-ink" : "border-line-strong text-ink-soft hover:border-ink")}
          aria-pressed={outfit.saved}
        >
          <Bookmark className="size-3.5" /> {outfit.saved ? "Saved" : "Save"}
        </button>
        <button
          onClick={() => wear.mutate(outfit, { onSuccess: () => setWorn(true) })}
          disabled={worn || wear.isPending}
          className="h-8 px-2.5 rounded-md border border-line-strong text-[13px] inline-flex items-center gap-1.5 text-ink-soft hover:border-ink cursor-pointer disabled:opacity-70"
        >
          {worn ? <Check className="size-3.5" /> : <Shirt className="size-3.5" />} {worn ? "Logged as worn" : "Wear today"}
        </button>
        <button onClick={() => setOpen((v) => !v)} className="ml-auto h-8 px-2 text-[13px] text-muted hover:text-ink inline-flex items-center gap-1 cursor-pointer" aria-expanded={open}>
          Why <ChevronDown className={clsx("size-3.5 transition-transform", open && "rotate-180")} />
        </button>
      </div>
      {open && (
        <div className="border-t border-line pt-4 grid gap-4 md:grid-cols-2 fade-in">
          <div>
            <p className="eyebrow mb-2">Score breakdown</p>
            <dl className="space-y-1.5">
              {components.map(([k, v]) => (
                <div key={k} className="grid grid-cols-[130px_1fr_32px] items-center gap-2 text-[12px]">
                  <dt className="text-ink-soft">{COMPONENT_LABELS[k]}</dt>
                  <dd className="h-1.5 rounded-full bg-sand overflow-hidden">
                    <div className="h-full bg-ink/80" style={{ width: `${Math.round(v * 100)}%` }} />
                  </dd>
                  <span className="tabular-nums text-right text-muted">{Math.round(v * 100)}</span>
                </div>
              ))}
            </dl>
            <p className="mt-2 text-[11px] text-muted">Weighted scoring by StyleIQ's recommendation engine, not by an AI chatbot.</p>
          </div>
          {showAlternatives && outfit.alternatives.length > 0 && (
            <div>
              <p className="eyebrow mb-2">Alternative combinations</p>
              <div className="space-y-3">
                {outfit.alternatives.map((alt) => (
                  <div key={alt.id} className="flex items-center gap-3">
                    <div className="w-40 shrink-0">
                      <OutfitCollage outfit={alt} compact />
                    </div>
                    <div className="min-w-0">
                      <p className="text-[13px] font-medium tabular-nums">Score {Math.round(alt.score ?? 0)}</p>
                      <p className="text-[12px] text-muted truncate">{alt.items.map((i) => i.name).join(" · ")}</p>
                    </div>
                  </div>
                ))}
              </div>
            </div>
          )}
        </div>
      )}
    </article>
  );
}

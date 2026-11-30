import clsx from "clsx";
import { AlertCircle, Heart, Loader2 } from "lucide-react";
import { Link } from "react-router-dom";
import { mediaUrl } from "../services/api";
import type { Item } from "../types/api";

export function ColorDots({ colors, size = "sm" }: { colors: { name: string; hex: string }[]; size?: "sm" | "md" }) {
  return (
    <span className="inline-flex -space-x-1">
      {colors.map((c) => (
        <span
          key={c.name}
          title={c.name}
          className={clsx("rounded-full border-2 border-paper shadow-[0_0_0_1px_rgba(0,0,0,0.08)]", size === "sm" ? "size-3.5" : "size-5")}
          style={{ background: c.hex }}
        />
      ))}
    </span>
  );
}

export function ItemThumb({ src, alt, className }: { src?: string | null; alt: string; className?: string }) {
  return (
    <div className={clsx("bg-sand overflow-hidden", className)}>
      {src ? (
        <img src={mediaUrl(src)} alt={alt} loading="lazy" className="h-full w-full object-cover" />
      ) : (
        <div className="h-full w-full grid place-items-center text-muted text-xs">No image</div>
      )}
    </div>
  );
}

export default function ItemCard({ item, selectable, selected, onSelect }: {
  item: Item;
  selectable?: boolean;
  selected?: boolean;
  onSelect?: (item: Item) => void;
}) {
  const body = (
    <>
      <div className="relative">
        <ItemThumb src={item.thumbnail_url} alt={item.name} className="aspect-[4/5]" />
        {item.status === "processing" && (
          <div className="absolute inset-0 grid place-items-center bg-paper/70 backdrop-blur-[1px]">
            <span className="flex items-center gap-2 text-xs text-ink-soft">
              <Loader2 className="size-4 animate-spin" /> Analysing
            </span>
          </div>
        )}
        {item.status === "needs_review" && (
          <span className="absolute left-2 top-2 inline-flex items-center gap-1 rounded bg-warn-soft px-1.5 py-0.5 text-[11px] font-medium text-warn">
            <AlertCircle className="size-3" /> Review
          </span>
        )}
        {item.status === "failed" && (
          <span className="absolute left-2 top-2 rounded bg-danger-soft px-1.5 py-0.5 text-[11px] font-medium text-danger">Failed</span>
        )}
        {item.favorite && <Heart className="absolute right-2 top-2 size-4 fill-clay text-clay" aria-label="Favourite" />}
      </div>
      <div className="px-3 py-2.5">
        <p className="text-[13px] font-medium truncate">{item.name}</p>
        <div className="mt-1 flex items-center justify-between gap-2">
          <span className="text-xs text-muted truncate">{item.subcategory_label ?? "Type not set"}</span>
          <ColorDots colors={item.colors} />
        </div>
      </div>
    </>
  );
  const cls = clsx(
    "card overflow-hidden text-left transition-[border-color,transform] duration-150 hover:border-ink-soft/50 fade-in",
    selected && "ring-2 ring-ink border-ink",
  );
  if (selectable)
    return (
      <button type="button" className={cls + " cursor-pointer"} onClick={() => onSelect?.(item)} aria-pressed={selected}>
        {body}
      </button>
    );
  return (
    <Link to={`/app/wardrobe/${item.id}`} className={cls}>
      {body}
    </Link>
  );
}

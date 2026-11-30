import { useMutation, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ImagePlus, Upload, X } from "lucide-react";
import { useCallback, useEffect, useRef, useState } from "react";
import { Link } from "react-router-dom";
import ItemCard from "../components/ItemCard";
import { Button, ErrorState, Notice, PageHeader } from "../components/ui";
import { useItems } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { wardrobeApi } from "../services/endpoints";
import type { UploadResult } from "../types/api";

const ACCEPT = ["image/jpeg", "image/png", "image/webp"];
const MAX_BYTES = 10 * 1024 * 1024;
const MAX_FILES = 12;

interface Pending {
  file: File;
  url: string;
  error?: string;
}

export default function AddItems() {
  const [pending, setPending] = useState<Pending[]>([]);
  const [split, setSplit] = useState(false);
  const [progress, setProgress] = useState(0);
  const [result, setResult] = useState<UploadResult | null>(null);
  const [dragging, setDragging] = useState(false);
  const inputRef = useRef<HTMLInputElement>(null);
  const qc = useQueryClient();
  const recent = useItems({ sort: "newest" });

  useEffect(() => () => pending.forEach((p) => URL.revokeObjectURL(p.url)), [pending]);

  const addFiles = useCallback((files: FileList | File[]) => {
    const next: Pending[] = Array.from(files).map((file) => ({
      file,
      url: URL.createObjectURL(file),
      error: !ACCEPT.includes(file.type) ? "Use JPEG, PNG or WebP" : file.size > MAX_BYTES ? "Larger than 10 MB" : undefined,
    }));
    setPending((cur) => [...cur, ...next].slice(0, MAX_FILES));
    setResult(null);
  }, []);

  const upload = useMutation({
    mutationFn: async () => {
      const valid = pending.filter((p) => !p.error).map((p) => p.file);
      setProgress(15);
      const timer = setInterval(() => setProgress((p) => Math.min(90, p + 7)), 250);
      try {
        return await wardrobeApi.upload(valid, split);
      } finally {
        clearInterval(timer);
        setProgress(100);
      }
    },
    onSuccess: (r) => {
      setResult(r);
      setPending([]);
      void qc.invalidateQueries({ queryKey: ["items"] });
      void qc.invalidateQueries({ queryKey: ["dashboard"] });
    },
  });

  const valid = pending.filter((p) => !p.error).length;
  const uploadedIds = new Set(result?.items.map((i) => i.id));
  const justAdded = recent.data?.items.filter((i) => uploadedIds.has(i.id)) ?? [];

  return (
    <>
      <PageHeader eyebrow="Digital wardrobe" title="Add clothes"
        description="Photograph each piece on a plain surface in good light. StyleIQ detects the type, colours and pattern; you confirm anything it is unsure about." />

      <div
        onDragOver={(e) => { e.preventDefault(); setDragging(true); }}
        onDragLeave={() => setDragging(false)}
        onDrop={(e) => { e.preventDefault(); setDragging(false); addFiles(e.dataTransfer.files); }}
        className={clsx("card border-dashed border-2 flex flex-col items-center justify-center text-center gap-3 px-6 py-12 transition-colors",
          dragging ? "border-ink bg-sand" : "border-line-strong")}
      >
        <ImagePlus className="size-8 text-muted" strokeWidth={1.5} />
        <p className="display text-2xl">Drop photos here</p>
        <p className="text-sm text-muted">JPEG, PNG or WebP · up to 10 MB each · {MAX_FILES} at a time</p>
        <div className="flex flex-wrap justify-center gap-2 mt-2">
          <Button variant="secondary" onClick={() => inputRef.current?.click()}>Choose photos</Button>
        </div>
        <input ref={inputRef} type="file" accept={ACCEPT.join(",")} multiple className="sr-only" aria-label="Choose photos"
          onChange={(e) => { if (e.target.files) addFiles(e.target.files); e.target.value = ""; }} />
      </div>

      {pending.length > 0 && (
        <section className="mt-6 fade-in">
          <div className="grid grid-cols-3 sm:grid-cols-4 lg:grid-cols-6 gap-3">
            {pending.map((p, idx) => (
              <figure key={p.url} className="relative card overflow-hidden">
                <img src={p.url} alt={p.file.name} className={clsx("aspect-square w-full object-cover", p.error && "opacity-40")} />
                <button className="absolute right-1.5 top-1.5 rounded-full bg-paper/90 p-1 cursor-pointer" aria-label={`Remove ${p.file.name}`}
                  onClick={() => setPending((cur) => cur.filter((_, i) => i !== idx))}>
                  <X className="size-3.5" />
                </button>
                {p.error && <figcaption className="absolute bottom-0 inset-x-0 bg-danger-soft text-danger text-[11px] px-2 py-1">{p.error}</figcaption>}
              </figure>
            ))}
          </div>
          <label className="mt-4 flex items-start gap-2 text-sm text-ink-soft cursor-pointer">
            <input type="checkbox" className="mt-0.5 accent-[var(--color-ink)]" checked={split} onChange={(e) => setSplit(e.target.checked)} />
            <span>
              These photos show several items each (flat-lay or full outfit). Detect and split them into separate items.
              <span className="block text-xs text-muted">Uses an open-vocabulary detector; slower than single-item photos.</span>
            </span>
          </label>
          {upload.isPending && (
            <div className="mt-4 h-1.5 rounded-full bg-sand overflow-hidden" role="progressbar" aria-valuenow={progress} aria-valuemin={0} aria-valuemax={100}>
              <div className="h-full bg-ink transition-[width]" style={{ width: `${progress}%` }} />
            </div>
          )}
          <div className="mt-4 flex gap-2">
            <Button icon={<Upload className="size-4" />} onClick={() => upload.mutate()} loading={upload.isPending} disabled={!valid}>
              Upload {valid} photo{valid === 1 ? "" : "s"}
            </Button>
            <Button variant="ghost" onClick={() => setPending([])} disabled={upload.isPending}>Clear</Button>
          </div>
        </section>
      )}

      {upload.error && <div className="mt-6"><ErrorState message={errorMessage(upload.error)} /></div>}

      {result && (
        <section className="mt-8 fade-in">
          {result.rejected.length > 0 && (
            <div className="mb-4">
              <Notice tone="warn">
                {result.rejected.map((r) => <span key={r.filename} className="block">{r.filename}: {r.message}</span>)}
              </Notice>
            </div>
          )}
          <h2 className="display text-2xl mb-1">Added {result.items.length} item{result.items.length === 1 ? "" : "s"}</h2>
          <p className="text-sm text-muted mb-4">Analysis runs in the background. Open an item to review or correct what was detected.</p>
          <div className="grid grid-cols-2 sm:grid-cols-3 lg:grid-cols-6 gap-3">
            {(justAdded.length ? justAdded : result.items).map((i) => <ItemCard key={i.id} item={i} />)}
          </div>
          <div className="mt-6 flex gap-2">
            <Link to="/app/wardrobe"><Button variant="secondary">Go to wardrobe</Button></Link>
            <Link to="/app/outfits"><Button>Get outfit ideas</Button></Link>
          </div>
        </section>
      )}
    </>
  );
}

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import { useEffect, useState } from "react";
import { Button, Chip, ErrorState, Field, Input, Notice, PageHeader, Select, Spinner } from "../components/ui";
import { useProfile, useTaxonomy, useUpdateProfile } from "../hooks/useData";
import { errorMessage } from "../services/api";
import { profileApi } from "../services/endpoints";
import type { Frequency, Profile } from "../types/api";
import { humanise, titleCase } from "../utils/format";

const FREQ: Frequency[] = ["never", "rarely", "monthly", "weekly", "most_days"];

export default function ProfilePage() {
  const { data: taxonomy } = useTaxonomy();
  const { data: profile, isLoading } = useProfile();
  const update = useUpdateProfile();
  const [p, setP] = useState<Profile | null>(null);
  const [saved, setSaved] = useState(false);
  useEffect(() => { if (profile) setP(profile); }, [profile]);
  if (isLoading || !p || !taxonomy) return <Spinner />;

  const toggle = (k: "styles" | "favorite_colors" | "avoided_colors", v: string) =>
    setP({ ...p, [k]: p[k].includes(v) ? p[k].filter((x) => x !== v) : [...p[k], v] });
  const submit = async () => {
    setSaved(false);
    await update.mutateAsync({
      wardrobe_preference: p.wardrobe_preference, gender: p.gender ?? undefined, styles: p.styles,
      favorite_colors: p.favorite_colors, avoided_colors: p.avoided_colors, preferred_fits: p.preferred_fits,
      sizes: p.sizes, comfort_priority: p.comfort_priority, climate: p.climate, city: p.city ?? "",
      monthly_budget: p.monthly_budget, occasion_frequencies: p.occasion_frequencies,
    } as Partial<Profile>);
    setSaved(true);
  };

  return (
    <>
      <PageHeader eyebrow="Personalisation" title="Style profile" description="Everything here feeds the recommendation, gap and budget engines. Change it whenever your life changes." />
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-5 flex flex-col gap-4">
          <h2 className="eyebrow">Basics</h2>
          <div className="grid gap-4 sm:grid-cols-2">
            <Field label="Wardrobe" htmlFor="wp">
              <Select id="wp" value={p.wardrobe_preference} onChange={(e) => setP({ ...p, wardrobe_preference: e.target.value as Profile["wardrobe_preference"] })}>
                <option value="womenswear">Womenswear</option><option value="menswear">Menswear</option><option value="both">Both / all</option>
              </Select>
            </Field>
            <Field label="Gender (optional)" htmlFor="gender">
              <Select id="gender" value={p.gender ?? ""} onChange={(e) => setP({ ...p, gender: e.target.value || null })}>
                <option value="">Prefer not to say</option><option value="woman">Woman</option><option value="man">Man</option><option value="non_binary">Non-binary</option>
              </Select>
            </Field>
            <Field label="City" htmlFor="city" hint={p.has_location ? "Location found: weather is used" : "Used only for weather"}>
              <Input id="city" value={p.city ?? ""} onChange={(e) => setP({ ...p, city: e.target.value })} />
            </Field>
            <Field label="Climate" htmlFor="climate">
              <Select id="climate" value={p.climate} onChange={(e) => setP({ ...p, climate: e.target.value })}>
                {["hot", "warm", "moderate", "cold_winters"].map((c) => <option key={c} value={c}>{titleCase(humanise(c))}</option>)}
              </Select>
            </Field>
            <Field label="Monthly budget (₹)" htmlFor="mb">
              <Input id="mb" inputMode="numeric" value={p.monthly_budget ?? ""} onChange={(e) => setP({ ...p, monthly_budget: e.target.value ? Number(e.target.value.replace(/\D/g, "")) : null })} />
            </Field>
            <Field label="Comfort priority" htmlFor="cp">
              <Select id="cp" value={p.comfort_priority} onChange={(e) => setP({ ...p, comfort_priority: Number(e.target.value) })}>
                <option value={1}>Looks first</option><option value={2}>Balanced</option><option value={3}>Comfort first</option>
              </Select>
            </Field>
          </div>
          <h2 className="eyebrow mt-2">Sizes & fit</h2>
          <div className="grid gap-3 grid-cols-3">
            {["top", "bottom", "shoe"].map((k) => (
              <Field key={k} label={titleCase(k)} htmlFor={`size-${k}`}>
                <Input id={`size-${k}`} maxLength={12} value={p.sizes[k] ?? ""} onChange={(e) => setP({ ...p, sizes: { ...p.sizes, [k]: e.target.value } })} />
              </Field>
            ))}
            {["top", "bottom"].map((k) => (
              <Field key={`fit-${k}`} label={`${titleCase(k)} fit`} htmlFor={`fit-${k}`}>
                <Select id={`fit-${k}`} value={p.preferred_fits[k] ?? ""} onChange={(e) => {
                  const fits = { ...p.preferred_fits };
                  if (e.target.value) fits[k] = e.target.value; else delete fits[k];
                  setP({ ...p, preferred_fits: fits });
                }}>
                  <option value="">Any</option>{taxonomy.fits.map((f) => <option key={f} value={f}>{titleCase(f)}</option>)}
                </Select>
              </Field>
            ))}
          </div>
        </section>

        <section className="card p-5 flex flex-col gap-4">
          <h2 className="eyebrow">How often you dress for…</h2>
          <div className="divide-y divide-line">
            {taxonomy.occasions.map((o) => (
              <div key={o.code} className="flex items-center justify-between py-2">
                <span className="text-sm">{o.label}</span>
                <Select aria-label={o.label} className="w-32 h-8" value={p.occasion_frequencies[o.code] ?? "never"}
                  onChange={(e) => setP({ ...p, occasion_frequencies: { ...p.occasion_frequencies, [o.code]: e.target.value as Frequency } })}>
                  {FREQ.map((f) => <option key={f} value={f}>{titleCase(humanise(f))}</option>)}
                </Select>
              </div>
            ))}
          </div>
        </section>

        <section className="card p-5 lg:col-span-2 flex flex-col gap-4">
          <h2 className="eyebrow">Style & colour</h2>
          <div className="flex flex-wrap gap-2">{taxonomy.styles.map((s) => <Chip key={s} selected={p.styles.includes(s)} onClick={() => toggle("styles", s)}>{titleCase(s)}</Chip>)}</div>
          <p className="text-[13px] text-ink-soft">Favourite colours</p>
          <div className="flex flex-wrap gap-1.5">{Object.entries(taxonomy.colors).map(([n, h]) => <Chip key={n} swatch={h} selected={p.favorite_colors.includes(n)} onClick={() => toggle("favorite_colors", n)}>{n}</Chip>)}</div>
          <p className="text-[13px] text-ink-soft">Colours you avoid</p>
          <div className="flex flex-wrap gap-1.5">{Object.entries(taxonomy.colors).filter(([n]) => !p.favorite_colors.includes(n)).map(([n, h]) => <Chip key={n} swatch={h} selected={p.avoided_colors.includes(n)} onClick={() => toggle("avoided_colors", n)}>{n}</Chip>)}</div>
        </section>
      </div>
      <div className="mt-6 flex items-center gap-3">
        <Button onClick={submit} loading={update.isPending}>Save profile</Button>
        {saved && <span className="text-sm text-sage">Saved</span>}
      </div>
      {update.error && <div className="mt-3"><ErrorState message={errorMessage(update.error)} /></div>}
      <BodyMeasurements available={p.body_measurements_available} />
    </>
  );
}

function BodyMeasurements({ available }: { available: boolean }) {
  const qc = useQueryClient();
  const body = useQuery({ queryKey: ["body"], queryFn: profileApi.getBody, enabled: available });
  const [m, setM] = useState<Record<string, string>>({});
  const [consent, setConsent] = useState(false);
  useEffect(() => {
    if (body.data?.measurements) setM(Object.fromEntries(Object.entries(body.data.measurements).map(([k, v]) => [k, String(v)])));
  }, [body.data]);
  const save = useMutation({
    mutationFn: () => profileApi.saveBody({ ...Object.fromEntries(Object.entries(m).filter(([, v]) => v).map(([k, v]) => [k, Number(v)])), consent }),
    onSuccess: () => qc.invalidateQueries({ queryKey: ["body"] }),
  });
  const del = useMutation({ mutationFn: profileApi.deleteBody, onSuccess: () => { setM({}); void qc.invalidateQueries({ queryKey: ["body"] }); } });
  return (
    <section className="card p-5 mt-10 max-w-3xl">
      <h2 className="eyebrow mb-2">Body measurements (optional)</h2>
      {!available ? (
        <Notice>Body measurement storage is disabled on this server because no encryption key is configured.</Notice>
      ) : (
        <>
          <p className="text-[13px] text-ink-soft mb-4">Stored encrypted and never sent to the AI assistant. Used for future fit features. Delete them anytime.</p>
          <div className="grid gap-3 grid-cols-2 sm:grid-cols-5">
            {["height_cm", "chest_cm", "waist_cm", "hips_cm", "inseam_cm"].map((k) => (
              <Field key={k} label={titleCase(k.replace("_cm", "")) + " (cm)"} htmlFor={k}>
                <Input id={k} inputMode="decimal" value={m[k] ?? ""} onChange={(e) => setM({ ...m, [k]: e.target.value.replace(/[^\d.]/g, "") })} />
              </Field>
            ))}
          </div>
          <label className="mt-4 flex items-start gap-2 text-[13px] text-ink-soft">
            <input type="checkbox" className="mt-0.5 accent-[var(--color-ink)]" checked={consent} onChange={(e) => setConsent(e.target.checked)} />
            I consent to StyleIQ storing these measurements for my account.
          </label>
          {save.error && <p className="text-xs text-danger mt-2">{errorMessage(save.error)}</p>}
          <div className="mt-4 flex gap-2">
            <Button size="sm" onClick={() => save.mutate()} disabled={!consent} loading={save.isPending}>Save measurements</Button>
            {body.data?.measurements && <Button size="sm" variant="danger" onClick={() => del.mutate()} loading={del.isPending}>Delete measurements</Button>}
          </div>
        </>
      )}
    </section>
  );
}

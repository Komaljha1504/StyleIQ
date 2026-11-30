import clsx from "clsx";
import { useEffect, useState } from "react";
import { useNavigate } from "react-router-dom";
import { Button, Chip, ErrorState, Field, Input, Select, Spinner } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { useProfile, useTaxonomy, useUpdateProfile } from "../hooks/useData";
import { errorMessage } from "../services/api";
import type { Frequency } from "../types/api";
import { humanise, titleCase } from "../utils/format";

const LIFESTYLES: { code: string; label: string; body: string }[] = [
  { code: "college_student", label: "College student", body: "Classes most days, plans with friends, the odd function" },
  { code: "working_professional", label: "Working professional", body: "Office most days, meetings, weekends out" },
  { code: "hybrid", label: "Hybrid", body: "Some office days, mostly at home or casual" },
  { code: "frequent_traveller", label: "Frequent traveller", body: "Trips, airports, packing light" },
  { code: "social_event", label: "Social & event-oriented", body: "Parties, dinners, weddings and festivals" },
];
const FREQ_LABEL: Record<Frequency, string> = { never: "Never", rarely: "Rarely", monthly: "Monthly", weekly: "Weekly", most_days: "Most days" };
const STEPS = ["Your wardrobe", "Your week", "Your style", "Fit & budget"];

export default function Onboarding() {
  const { data: taxonomy } = useTaxonomy();
  const { data: profile } = useProfile();
  const update = useUpdateProfile();
  const { refresh } = useAuth();
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [pref, setPref] = useState<"menswear" | "womenswear" | "both">("both");
  const [lifestyle, setLifestyle] = useState<string | null>(null);
  const [freqs, setFreqs] = useState<Record<string, Frequency>>({});
  const [styles, setStyles] = useState<string[]>([]);
  const [favs, setFavs] = useState<string[]>([]);
  const [avoid, setAvoid] = useState<string[]>([]);
  const [comfort, setComfort] = useState(2);
  const [fitTop, setFitTop] = useState("");
  const [city, setCity] = useState("");
  const [budget, setBudget] = useState("");
  const [climate, setClimate] = useState("warm");
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!profile) return;
    setPref(profile.wardrobe_preference);
    setLifestyle(profile.lifestyle);
    setFreqs(profile.occasion_frequencies);
    setStyles(profile.styles);
    setFavs(profile.favorite_colors);
    setAvoid(profile.avoided_colors);
    setComfort(profile.comfort_priority);
    setCity(profile.city ?? "");
    setClimate(profile.climate);
    setStep(Math.min(profile.onboarding_step, 3));
  }, [profile]);

  if (!taxonomy || !profile) return <Spinner />;

  const chooseLifestyle = (code: string) => {
    setLifestyle(code);
    setFreqs({ ...taxonomy.lifestyles[code] });
  };
  const toggle = (list: string[], set: (v: string[]) => void, value: string) =>
    set(list.includes(value) ? list.filter((v) => v !== value) : [...list, value]);

  const save = async (next: number, finish = false) => {
    setError(null);
    const patches = [
      { wardrobe_preference: pref },
      { lifestyle: lifestyle ?? undefined, occasion_frequencies: freqs },
      { styles, favorite_colors: favs, avoided_colors: avoid.filter((c) => !favs.includes(c)) },
      {
        comfort_priority: comfort,
        preferred_fits: (fitTop ? { top: fitTop } : {}) as Record<string, string>,
        city: city || null,
        climate,
        monthly_budget: budget ? Number(budget) : null,
      },
    ];
    try {
      await update.mutateAsync({ ...patches[step], onboarding_step: next, ...(finish ? { onboarding_completed: true } : {}) });
      if (finish) {
        await refresh();
        navigate("/app/wardrobe/add", { replace: true });
      } else setStep(next);
    } catch (e) {
      setError(errorMessage(e));
    }
  };

  const canContinue = step !== 1 || Object.values(freqs).some((f) => f !== "never");

  return (
    <div className="min-h-dvh flex flex-col">
      <header className="mx-auto w-full max-w-3xl px-6 pt-8 flex items-center justify-between">
        <span className="display text-2xl">StyleIQ</span>
        <span className="text-xs text-muted">
          Step {step + 1} of {STEPS.length}
        </span>
      </header>
      <div className="mx-auto w-full max-w-3xl px-6 mt-6 grid grid-cols-4 gap-2" aria-hidden>
        {STEPS.map((s, i) => (
          <div key={s} className={clsx("h-1 rounded-full", i <= step ? "bg-ink" : "bg-line")} />
        ))}
      </div>
      <main className="mx-auto w-full max-w-3xl px-6 py-10 flex-1 fade-in" key={step}>
        <p className="eyebrow">{STEPS[step]}</p>
        {error && <div className="mt-4"><ErrorState message={error} /></div>}

        {step === 0 && (
          <section>
            <h1 className="display text-4xl md:text-5xl mt-2">Which clothes should StyleIQ understand?</h1>
            <p className="text-ink-soft mt-3">This tunes garment recognition and suggestions. You can change it anytime.</p>
            <div className="mt-8 grid gap-3 sm:grid-cols-3">
              {(["womenswear", "menswear", "both"] as const).map((p) => (
                <button key={p} onClick={() => setPref(p)} aria-pressed={pref === p}
                  className={clsx("card p-5 text-left cursor-pointer transition-colors", pref === p ? "border-ink ring-1 ring-ink" : "hover:border-ink-soft/50")}>
                  <p className="font-medium">{p === "both" ? "Both / all" : titleCase(p)}</p>
                  <p className="text-xs text-muted mt-1">{p === "both" ? "Every category, including unisex" : `Plus unisex pieces`}</p>
                </button>
              ))}
            </div>
          </section>
        )}

        {step === 1 && (
          <section>
            <h1 className="display text-4xl md:text-5xl mt-2">What does a typical month look like?</h1>
            <p className="text-ink-soft mt-3">Gap analysis and budget planning weigh each occasion by how often you actually dress for it.</p>
            <div className="mt-8 grid gap-3 sm:grid-cols-2">
              {LIFESTYLES.map((l) => (
                <button key={l.code} onClick={() => chooseLifestyle(l.code)} aria-pressed={lifestyle === l.code}
                  className={clsx("card p-4 text-left cursor-pointer", lifestyle === l.code ? "border-ink ring-1 ring-ink" : "hover:border-ink-soft/50")}>
                  <p className="font-medium text-[15px]">{l.label}</p>
                  <p className="text-xs text-muted mt-1">{l.body}</p>
                </button>
              ))}
            </div>
            <div className="mt-8 card divide-y divide-line">
              {taxonomy.occasions.map((o) => (
                <div key={o.code} className="flex items-center justify-between gap-4 px-4 py-2.5">
                  <span className="text-sm">{o.label}</span>
                  <Select aria-label={`How often: ${o.label}`} className="w-36 h-9" value={freqs[o.code] ?? "never"}
                    onChange={(e) => setFreqs({ ...freqs, [o.code]: e.target.value as Frequency })}>
                    {taxonomy.frequencies.map((f) => (
                      <option key={f} value={f}>{FREQ_LABEL[f]}</option>
                    ))}
                  </Select>
                </div>
              ))}
            </div>
          </section>
        )}

        {step === 2 && (
          <section>
            <h1 className="display text-4xl md:text-5xl mt-2">Your style, in a few taps.</h1>
            <p className="eyebrow mt-8 mb-3">Styles you like</p>
            <div className="flex flex-wrap gap-2">
              {taxonomy.styles.map((s) => (
                <Chip key={s} selected={styles.includes(s)} onClick={() => toggle(styles, setStyles, s)}>{titleCase(s)}</Chip>
              ))}
            </div>
            <p className="eyebrow mt-8 mb-3">Colours you love</p>
            <div className="flex flex-wrap gap-2">
              {Object.entries(taxonomy.colors).map(([name, hex]) => (
                <Chip key={name} swatch={hex} selected={favs.includes(name)} onClick={() => toggle(favs, setFavs, name)}>{name}</Chip>
              ))}
            </div>
            <p className="eyebrow mt-8 mb-3">Colours you avoid</p>
            <div className="flex flex-wrap gap-2">
              {Object.entries(taxonomy.colors).filter(([n]) => !favs.includes(n)).map(([name, hex]) => (
                <Chip key={name} swatch={hex} selected={avoid.includes(name)} onClick={() => toggle(avoid, setAvoid, name)}>{name}</Chip>
              ))}
            </div>
          </section>
        )}

        {step === 3 && (
          <section>
            <h1 className="display text-4xl md:text-5xl mt-2">A few optional details.</h1>
            <p className="text-ink-soft mt-3">Skip anything you like. Sizes and body measurements can be added later in your profile.</p>
            <div className="mt-8 grid gap-5 sm:grid-cols-2">
              <Field label="How much does comfort matter?">
                <div className="flex gap-2">
                  {[1, 2, 3].map((v) => (
                    <Chip key={v} selected={comfort === v} onClick={() => setComfort(v)}>{["A little", "Balanced", "A lot"][v - 1]}</Chip>
                  ))}
                </div>
              </Field>
              <Field label="Preferred fit for tops" htmlFor="fit">
                <Select id="fit" value={fitTop} onChange={(e) => setFitTop(e.target.value)}>
                  <option value="">No preference</option>
                  {taxonomy.fits.map((f) => <option key={f} value={f}>{titleCase(f)}</option>)}
                </Select>
              </Field>
              <Field label="City (for weather-aware outfits)" htmlFor="city" hint="Only used to look up local weather.">
                <Input id="city" placeholder="e.g. Pune" value={city} onChange={(e) => setCity(e.target.value)} />
              </Field>
              <Field label="Climate" htmlFor="climate">
                <Select id="climate" value={climate} onChange={(e) => setClimate(e.target.value)}>
                  {["hot", "warm", "moderate", "cold_winters"].map((c) => <option key={c} value={c}>{titleCase(humanise(c))}</option>)}
                </Select>
              </Field>
              <Field label="Monthly clothing budget (₹)" htmlFor="budget" hint="Optional; used as the default for budget planning.">
                <Input id="budget" inputMode="numeric" placeholder="3000" value={budget} onChange={(e) => setBudget(e.target.value.replace(/\D/g, ""))} />
              </Field>
            </div>
          </section>
        )}
      </main>
      <footer className="mx-auto w-full max-w-3xl px-6 pb-10 flex items-center justify-between">
        <Button variant="ghost" onClick={() => setStep(Math.max(0, step - 1))} disabled={step === 0}>Back</Button>
        <div className="flex gap-2">
          {step >= 2 && step < 3 && <Button variant="ghost" onClick={() => setStep(step + 1)}>Skip</Button>}
          {step < 3 ? (
            <Button onClick={() => save(step + 1)} loading={update.isPending} disabled={!canContinue}>Continue</Button>
          ) : (
            <Button variant="accent" onClick={() => save(4, true)} loading={update.isPending}>Start adding clothes</Button>
          )}
        </div>
      </footer>
    </div>
  );
}

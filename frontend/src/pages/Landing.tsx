import { ArrowRight, Camera, Layers, Scale, Sparkles } from "lucide-react";
import { Link } from "react-router-dom";
import { useAuth } from "../contexts/AuthContext";

const pillars = [
  {
    icon: Camera,
    title: "Understands what you own",
    body: "Photograph your clothes. A fashion vision model identifies the type, colours and patterns, and you confirm or correct anything it got wrong.",
  },
  {
    icon: Sparkles,
    title: "Outfits from your real wardrobe",
    body: "A scoring engine weighs colour harmony, occasion, comfort, weather and your feedback, and explains every recommendation it makes.",
  },
  {
    icon: Layers,
    title: "Finds the gaps that matter",
    body: "Gaps are measured against the way you actually live: college days, office weeks, weddings. An empty category on its own doesn't count.",
  },
  {
    icon: Scale,
    title: "Buys less, buys better",
    body: "Give it a budget like ₹3,000 and constraint optimisation picks the purchase that adds the most wearable outfits. If nothing would help enough, it tells you to keep your money.",
  },
];

export default function Landing() {
  const { user } = useAuth();
  const cta = user ? "/app" : "/register";
  return (
    <div className="min-h-dvh bg-canvas">
      <header className="mx-auto max-w-6xl flex items-center justify-between px-6 h-20">
        <span className="display text-3xl">StyleIQ</span>
        <nav className="flex items-center gap-2">
          {!user && (
            <Link to="/login" className="h-10 px-4 inline-flex items-center text-sm text-ink-soft hover:text-ink">
              Log in
            </Link>
          )}
          <Link to={cta} className="h-10 px-4 inline-flex items-center rounded-md bg-ink text-paper text-sm font-medium hover:bg-ink-soft">
            {user ? "Open app" : "Get started"}
          </Link>
        </nav>
      </header>

      <section className="mx-auto max-w-6xl px-6 pt-10 pb-20 md:pt-20 md:pb-28 grid gap-12 md:grid-cols-[1.2fr_1fr] items-center">
        <div className="fade-in">
          <p className="eyebrow mb-5">Wardrobe-first fashion intelligence</p>
          <h1 className="display text-[52px] md:text-[76px] leading-[0.98]">
            Your wardrobe,
            <br />
            <span className="italic text-clay">finally</span> working for you.
          </h1>
          <p className="mt-6 text-[17px] text-ink-soft max-w-xl leading-relaxed">
            StyleIQ gets more out of the clothes you already own before it suggests buying anything. It plans what to wear
            for college, work, weddings and everything in between, and makes sure each new purchase earns its place.
          </p>
          <div className="mt-9 flex flex-wrap gap-3">
            <Link to={cta} className="h-12 px-6 inline-flex items-center gap-2 rounded-md bg-ink text-paper font-medium hover:bg-ink-soft">
              Build my wardrobe <ArrowRight className="size-4" />
            </Link>
            <a href="#how" className="h-12 px-6 inline-flex items-center rounded-md border border-line-strong text-ink hover:border-ink">
              How it works
            </a>
          </div>
        </div>
        <div className="card p-6 md:p-8 fade-in" aria-label="Example budget decision">
          <p className="eyebrow">Example decision</p>
          <p className="display text-3xl mt-3 leading-tight">“I have ₹3,000. What should I buy?”</p>
          <div className="mt-6 space-y-3 text-[14px]">
            <div className="flex justify-between border-b border-line pb-3">
              <span className="text-ink-soft">Another white T-shirt</span>
              <span className="text-muted">adds almost nothing: you own two</span>
            </div>
            <div className="flex justify-between border-b border-line pb-3">
              <span className="text-ink-soft">Brown loafers</span>
              <span className="text-sage font-medium">+ office outfits with 4 items you own</span>
            </div>
            <p className="text-[12px] text-muted pt-1">
              Illustrative example. The real answer is computed from your own wardrobe and lifestyle.
            </p>
          </div>
        </div>
      </section>

      <section id="how" className="border-t border-line bg-paper">
        <div className="mx-auto max-w-6xl px-6 py-20 grid gap-10 md:grid-cols-4">
          {pillars.map(({ icon: Icon, title, body }) => (
            <div key={title}>
              <Icon className="size-5 text-clay" strokeWidth={1.75} />
              <h2 className="mt-4 text-[17px] font-medium">{title}</h2>
              <p className="mt-2 text-[14px] text-ink-soft leading-relaxed">{body}</p>
            </div>
          ))}
        </div>
      </section>
      <footer className="mx-auto max-w-6xl px-6 py-10 text-xs text-muted flex flex-wrap justify-between gap-2">
        <span>StyleIQ: a portfolio project. Product suggestions use a clearly labelled demonstration catalogue.</span>
        <span>Your photos stay private to your account.</span>
      </footer>
    </div>
  );
}

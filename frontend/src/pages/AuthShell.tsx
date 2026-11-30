import type { ReactNode } from "react";
import { Link } from "react-router-dom";

export default function AuthShell({ title, subtitle, children, footer }: {
  title: string;
  subtitle: string;
  children: ReactNode;
  footer: ReactNode;
}) {
  return (
    <div className="min-h-dvh grid md:grid-cols-2">
      <div className="hidden md:flex flex-col justify-between bg-ink text-paper p-12">
        <Link to="/" className="display text-3xl">
          StyleIQ
        </Link>
        <blockquote className="display text-4xl leading-tight max-w-md">
          “The best outfit is the one hiding in the clothes you already own.”
        </blockquote>
        <p className="text-sm text-paper/60">Outfits, gaps and smarter purchases, built from your own wardrobe.</p>
      </div>
      <div className="flex items-center justify-center px-6 py-12">
        <div className="w-full max-w-sm fade-in">
          <Link to="/" className="display text-3xl md:hidden">
            StyleIQ
          </Link>
          <h1 className="display text-4xl mt-8 md:mt-0">{title}</h1>
          <p className="text-sm text-muted mt-2 mb-8">{subtitle}</p>
          {children}
          <div className="mt-8 text-sm text-muted">{footer}</div>
        </div>
      </div>
    </div>
  );
}

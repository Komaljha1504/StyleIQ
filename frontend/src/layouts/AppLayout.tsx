import clsx from "clsx";
import {
  BarChart3,
  CalendarDays,
  Heart,
  Home,
  LogOut,
  MessageCircle,
  Search,
  Settings,
  Shirt,
  Sparkles,
  User,
  Wallet,
} from "lucide-react";
import { NavLink, Outlet, useLocation, useNavigate } from "react-router-dom";
import ErrorBoundary from "../components/ErrorBoundary";
import { useAuth } from "../contexts/AuthContext";

const primary = [
  { to: "/app", label: "Today", icon: Home, end: true },
  { to: "/app/wardrobe", label: "Wardrobe", icon: Shirt },
  { to: "/app/outfits", label: "Outfits", icon: Sparkles },
  { to: "/app/planner", label: "Planner", icon: CalendarDays },
  { to: "/app/assistant", label: "Assistant", icon: MessageCircle },
];
const secondary = [
  { to: "/app/saved", label: "Saved & history", icon: Heart },
  { to: "/app/gaps", label: "Wardrobe gaps", icon: Search },
  { to: "/app/budget", label: "Budget planner", icon: Wallet },
  { to: "/app/analytics", label: "Analytics", icon: BarChart3 },
  { to: "/app/profile", label: "Style profile", icon: User },
  { to: "/app/settings", label: "Settings", icon: Settings },
];

function SideLink({ to, label, icon: Icon, end }: { to: string; label: string; icon: typeof Home; end?: boolean }) {
  return (
    <NavLink
      to={to}
      end={end}
      className={({ isActive }) =>
        clsx(
          "flex items-center gap-3 rounded-md px-3 h-9 text-[13.5px] transition-colors",
          isActive ? "bg-ink text-paper" : "text-ink-soft hover:bg-sand hover:text-ink",
        )
      }
    >
      <Icon className="size-[17px]" strokeWidth={1.75} aria-hidden />
      {label}
    </NavLink>
  );
}

export default function AppLayout() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const location = useLocation();
  return (
    <div className="min-h-dvh lg:grid lg:grid-cols-[232px_1fr]">
      <aside className="hidden lg:flex flex-col border-r border-line bg-paper/60 px-4 py-6 sticky top-0 h-dvh">
        <NavLink to="/app" className="display text-[28px] px-3 mb-8 tracking-tight">
          StyleIQ
        </NavLink>
        <nav className="flex flex-col gap-0.5" aria-label="Primary">
          {primary.map((l) => (
            <SideLink key={l.to} {...l} />
          ))}
        </nav>
        <p className="eyebrow px-3 mt-8 mb-2">Insights</p>
        <nav className="flex flex-col gap-0.5" aria-label="Secondary">
          {secondary.map((l) => (
            <SideLink key={l.to} {...l} />
          ))}
        </nav>
        <div className="mt-auto pt-6 border-t border-line flex items-center justify-between px-3">
          <div className="min-w-0">
            <p className="text-[13px] font-medium truncate">{user?.display_name}</p>
            <p className="text-xs text-muted truncate">{user?.email}</p>
          </div>
          <button
            className="p-2 rounded-md text-muted hover:text-ink hover:bg-sand cursor-pointer"
            aria-label="Log out"
            onClick={async () => {
              await logout();
              navigate("/login");
            }}
          >
            <LogOut className="size-4" />
          </button>
        </div>
      </aside>

      <div className="min-w-0">
        <header className="lg:hidden sticky top-0 z-20 flex items-center justify-between px-5 h-14 bg-canvas/90 backdrop-blur border-b border-line">
          <NavLink to="/app" className="display text-2xl">
            StyleIQ
          </NavLink>
          <div className="flex items-center gap-1">
            <NavLink to="/app/gaps" className="p-2 text-ink-soft" aria-label="Wardrobe gaps">
              <Search className="size-5" strokeWidth={1.75} />
            </NavLink>
            <NavLink to="/app/budget" className="p-2 text-ink-soft" aria-label="Budget planner">
              <Wallet className="size-5" strokeWidth={1.75} />
            </NavLink>
            <NavLink to="/app/settings" className="p-2 text-ink-soft" aria-label="Settings">
              <Settings className="size-5" strokeWidth={1.75} />
            </NavLink>
          </div>
        </header>
        <main className="mx-auto max-w-6xl px-5 md:px-8 py-8 md:py-10 pb-28 lg:pb-12">
          <ErrorBoundary key={location.pathname}>
            <Outlet />
          </ErrorBoundary>
        </main>
      </div>

      <nav
        className="lg:hidden fixed bottom-0 inset-x-0 z-30 grid grid-cols-5 bg-paper border-t border-line pb-[env(safe-area-inset-bottom)]"
        aria-label="Mobile"
      >
        {primary.map(({ to, label, icon: Icon, end }) => (
          <NavLink
            key={to}
            to={to}
            end={end}
            className={({ isActive }) =>
              clsx("flex flex-col items-center justify-center gap-1 h-16 text-[11px]", isActive ? "text-ink" : "text-muted")
            }
          >
            <Icon className="size-5" strokeWidth={1.75} aria-hidden />
            {label}
          </NavLink>
        ))}
      </nav>
    </div>
  );
}

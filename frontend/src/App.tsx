import { lazy, Suspense, type ReactNode } from "react";
import { Navigate, Route, Routes, useLocation } from "react-router-dom";
import { Spinner } from "./components/ui";
import { useAuth } from "./contexts/AuthContext";
import AppLayout from "./layouts/AppLayout";

const Landing = lazy(() => import("./pages/Landing"));
const Login = lazy(() => import("./pages/Login"));
const Register = lazy(() => import("./pages/Register"));
const Onboarding = lazy(() => import("./pages/Onboarding"));
const Dashboard = lazy(() => import("./pages/Dashboard"));
const Wardrobe = lazy(() => import("./pages/Wardrobe"));
const AddItems = lazy(() => import("./pages/AddItems"));
const ItemDetail = lazy(() => import("./pages/ItemDetail"));
const Outfits = lazy(() => import("./pages/Outfits"));
const Planner = lazy(() => import("./pages/Planner"));
const Saved = lazy(() => import("./pages/Saved"));
const Analytics = lazy(() => import("./pages/Analytics"));
const Gaps = lazy(() => import("./pages/Gaps"));
const Budget = lazy(() => import("./pages/Budget"));
const Assistant = lazy(() => import("./pages/Assistant"));
const ProfilePage = lazy(() => import("./pages/Profile"));
const SettingsPage = lazy(() => import("./pages/Settings"));
const NotFound = lazy(() => import("./pages/NotFound"));

function RequireAuth({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  const location = useLocation();
  if (loading) return <Spinner label="Opening your wardrobe" />;
  if (!user) return <Navigate to="/login" state={{ from: location.pathname }} replace />;
  if (!user.onboarding_completed && location.pathname !== "/onboarding") return <Navigate to="/onboarding" replace />;
  return <>{children}</>;
}

function PublicOnly({ children }: { children: ReactNode }) {
  const { user, loading } = useAuth();
  if (loading) return <Spinner />;
  if (user) return <Navigate to={user.onboarding_completed ? "/app" : "/onboarding"} replace />;
  return <>{children}</>;
}

export default function App() {
  return (
    <Suspense fallback={<Spinner />}>
      <Routes>
        <Route path="/" element={<Landing />} />
        <Route path="/login" element={<PublicOnly><Login /></PublicOnly>} />
        <Route path="/register" element={<PublicOnly><Register /></PublicOnly>} />
        <Route path="/onboarding" element={<RequireAuth><Onboarding /></RequireAuth>} />
        <Route path="/app" element={<RequireAuth><AppLayout /></RequireAuth>}>
          <Route index element={<Dashboard />} />
          <Route path="wardrobe" element={<Wardrobe />} />
          <Route path="wardrobe/add" element={<AddItems />} />
          <Route path="wardrobe/:id" element={<ItemDetail />} />
          <Route path="outfits" element={<Outfits />} />
          <Route path="planner" element={<Planner />} />
          <Route path="saved" element={<Saved />} />
          <Route path="analytics" element={<Analytics />} />
          <Route path="gaps" element={<Gaps />} />
          <Route path="budget" element={<Budget />} />
          <Route path="assistant" element={<Assistant />} />
          <Route path="profile" element={<ProfilePage />} />
          <Route path="settings" element={<SettingsPage />} />
        </Route>
        <Route path="*" element={<NotFound />} />
      </Routes>
    </Suspense>
  );
}

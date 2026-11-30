import { useMutation, useQuery } from "@tanstack/react-query";
import { useState } from "react";
import { useNavigate } from "react-router-dom";
import { Badge, Button, ErrorState, Field, Input, PageHeader } from "../components/ui";
import { useAuth } from "../contexts/AuthContext";
import { errorMessage } from "../services/api";
import { assistantApi, authApi, systemApi } from "../services/endpoints";

export default function SettingsPage() {
  const { user, logout } = useAuth();
  const navigate = useNavigate();
  const models = useQuery({ queryKey: ["models"], queryFn: systemApi.models, refetchInterval: (q) => (q.state.data?.embedding_model.state === "loading" ? 3000 : false) });
  const assistant = useQuery({ queryKey: ["assistant-status"], queryFn: assistantApi.status });
  const [pw, setPw] = useState({ current: "", next: "" });
  const [pwDone, setPwDone] = useState(false);
  const change = useMutation({ mutationFn: () => authApi.changePassword(pw.current, pw.next), onSuccess: () => { setPwDone(true); setPw({ current: "", next: "" }); } });
  const [confirm, setConfirm] = useState("");
  const del = useMutation({ mutationFn: authApi.deleteAccount, onSuccess: async () => { await logout(); navigate("/", { replace: true }); } });
  const em = models.data?.embedding_model;

  return (
    <>
      <PageHeader eyebrow="Account" title="Settings" />
      <div className="grid gap-6 lg:grid-cols-2">
        <section className="card p-5">
          <h2 className="eyebrow mb-3">Account</h2>
          <p className="text-sm">{user?.display_name}</p>
          <p className="text-sm text-muted">{user?.email} · signed in with {user?.auth_provider}</p>
          <Button variant="secondary" size="sm" className="mt-4" onClick={async () => { await logout(); navigate("/login"); }}>Log out</Button>
        </section>
        <section className="card p-5">
          <h2 className="eyebrow mb-3">AI services</h2>
          <ul className="space-y-2 text-[13px]">
            <li className="flex justify-between gap-2"><span>Fashion vision model</span>
              <Badge tone={em?.state === "ready" ? "sage" : em?.state === "failed" ? "danger" : "warn"}>{em?.state ?? "…"}</Badge></li>
            {em?.info && <li className="text-xs text-muted">{String(em.info.model)} · {String(em.info.image_backend)} runtime · {String(em.info.license)}</li>}
            {em?.error && <li className="text-xs text-danger">{em.error}</li>}
            <li className="flex justify-between gap-2"><span>Multi-item detector</span><Badge>{models.data?.detector.state ?? "…"}</Badge></li>
            <li className="flex justify-between gap-2"><span>Assistant</span>
              <Badge tone={assistant.data?.llm_configured ? "sage" : "neutral"}>{assistant.data?.llm_configured ? `Gemini (${assistant.data.model})` : "Built-in (no API key)"}</Badge></li>
          </ul>
        </section>
        <section className="card p-5">
          <h2 className="eyebrow mb-3">Change password</h2>
          <form className="grid gap-3" onSubmit={(e) => { e.preventDefault(); setPwDone(false); change.mutate(); }}>
            <Field label="Current password" htmlFor="cur"><Input id="cur" type="password" autoComplete="current-password" value={pw.current} onChange={(e) => setPw({ ...pw, current: e.target.value })} /></Field>
            <Field label="New password" htmlFor="new" hint="8+ characters with a letter and a number"><Input id="new" type="password" autoComplete="new-password" value={pw.next} onChange={(e) => setPw({ ...pw, next: e.target.value })} /></Field>
            {change.error && <ErrorState message={errorMessage(change.error)} />}
            {pwDone && <p className="text-sm text-sage">Password updated.</p>}
            <Button type="submit" size="sm" variant="secondary" loading={change.isPending} disabled={!pw.current || pw.next.length < 8}>Update password</Button>
          </form>
        </section>
        <section className="card p-5 border-danger/30">
          <h2 className="eyebrow mb-3 text-danger">Delete account</h2>
          <p className="text-[13px] text-ink-soft">Permanently deletes your account, wardrobe photos, outfits, history and conversations. This cannot be undone.</p>
          <Field label='Type "DELETE" to confirm' htmlFor="del"><Input id="del" value={confirm} onChange={(e) => setConfirm(e.target.value)} /></Field>
          {del.error && <div className="mt-2"><ErrorState message={errorMessage(del.error)} /></div>}
          <Button variant="danger" size="sm" className="mt-3" disabled={confirm !== "DELETE"} loading={del.isPending} onClick={() => del.mutate()}>Delete everything</Button>
        </section>
      </div>
    </>
  );
}

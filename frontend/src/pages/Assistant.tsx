import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";
import clsx from "clsx";
import { ArrowUp, Plus, Trash2, Wrench } from "lucide-react";
import { useEffect, useRef, useState } from "react";
import { CoverageList, GapCard, OptimizationSummary, PurchaseCard } from "../components/InsightCards";
import ItemCard from "../components/ItemCard";
import OutfitCard, { OutfitCollage } from "../components/OutfitCard";
import { Badge, Button, ErrorState, Notice, Spinner } from "../components/ui";
import { errorMessage } from "../services/api";
import { assistantApi } from "../services/endpoints";
import type { ChatCard, ChatMessage } from "../types/api";
import { inr, longDate } from "../utils/format";

const SUGGESTIONS = [
  "Suggest five outfits for my college week",
  "I need an outfit for a formal dinner",
  "What can I wear with my black trousers?",
  "Suggest outfits using my least-worn clothes",
  "What is missing from my wardrobe?",
  "How should I spend my ₹3,000 budget?",
  "Suggest minimalist outfits",
  "Suggest an outfit suitable for hot weather",
];

function Cards({ cards }: { cards: ChatCard[] }) {
  const outfits = cards.filter((c) => c.type === "outfit");
  const items = cards.filter((c) => c.type === "item");
  return (
    <div className="flex flex-col gap-4 mt-3">
      {outfits.length > 0 && (
        <div className="grid gap-4 md:grid-cols-2">{outfits.map((c) => <OutfitCard key={c.outfit!.id} outfit={c.outfit!} showAlternatives={false} />)}</div>
      )}
      {items.length > 0 && (
        <div className="grid grid-cols-3 sm:grid-cols-5 gap-2">{items.map((c) => <ItemCard key={c.item!.id} item={c.item!} />)}</div>
      )}
      {cards.map((c, i) => {
        if (c.type === "plan" && c.days)
          return (
            <div key={i} className="grid gap-2 grid-cols-2 sm:grid-cols-5">
              {c.days.map((d) => (
                <div key={d.date} className="card p-2">
                  <p className="eyebrow mb-1.5">{longDate(d.date)}</p>
                  {d.outfit ? <OutfitCollage outfit={d.outfit} compact /> : <p className="text-xs text-muted">No distinct outfit</p>}
                </div>
              ))}
            </div>
          );
        if (c.type === "gaps" && c.report)
          return (
            <div key={i} className="grid gap-3 md:grid-cols-2">
              <div className="card p-4"><CoverageList coverage={c.report.coverage} /></div>
              <div className="flex flex-col gap-2">{c.report.gaps.slice(0, 3).map((g) => <GapCard key={g.title} gap={g} />)}</div>
            </div>
          );
        if (c.type === "optimization" && c.result)
          return (
            <div key={i} className="flex flex-col gap-3">
              {c.result.purchases.length > 0 && <OptimizationSummary result={c.result} />}
              {c.result.purchases.map((p, k) => <PurchaseCard key={k} purchase={p} rank={k + 1} />)}
            </div>
          );
        if (c.type === "products" && c.products)
          return (
            <div key={i} className="card p-4">
              {c.notice && <p className="text-[12px] text-warn mb-2">{c.notice}</p>}
              <ul className="divide-y divide-line">{c.products.map((p) => (
                <li key={p.id} className="py-2 flex justify-between text-[13px]"><span>{p.title}</span><span className="text-muted">{inr(p.price)}</span></li>
              ))}</ul>
            </div>
          );
        return null;
      })}
    </div>
  );
}

function Message({ m }: { m: ChatMessage }) {
  const [showTools, setShowTools] = useState(false);
  if (m.role === "user")
    return <div className="self-end max-w-[85%] rounded-2xl rounded-br-sm bg-ink text-paper px-4 py-2.5 text-[14px]">{m.content}</div>;
  return (
    <div className="max-w-full fade-in">
      <div className="flex items-center gap-2 mb-1.5">
        <span className="display text-lg">StyleIQ</span>
        <Badge tone={m.mode === "llm" ? "clay" : "neutral"}>{m.mode === "llm" ? "Gemini + tools" : "Built-in assistant"}</Badge>
        {m.tool_calls.length > 0 && (
          <button className="text-xs text-muted hover:text-ink inline-flex items-center gap-1 cursor-pointer" onClick={() => setShowTools((v) => !v)}>
            <Wrench className="size-3" /> {m.tool_calls.length} tool{m.tool_calls.length > 1 ? "s" : ""}
          </button>
        )}
      </div>
      <p className="text-[14.5px] leading-relaxed whitespace-pre-line text-ink-soft">{m.content}</p>
      {showTools && (
        <ul className="mt-2 text-xs text-muted space-y-0.5">
          {m.tool_calls.map((t, i) => <li key={i}><code>{t.name}</code> {t.ok ? "✓" : "✗"}: {t.summary}</li>)}
        </ul>
      )}
      <Cards cards={m.cards} />
    </div>
  );
}

export default function Assistant() {
  const qc = useQueryClient();
  const status = useQuery({ queryKey: ["assistant-status"], queryFn: assistantApi.status, staleTime: Infinity });
  const sessions = useQuery({ queryKey: ["sessions"], queryFn: assistantApi.sessions });
  const [sessionId, setSessionId] = useState<string | null>(null);
  const [draft, setDraft] = useState("");
  const bottom = useRef<HTMLDivElement>(null);
  useEffect(() => {
    if (!sessionId && sessions.data?.length) setSessionId(sessions.data[0].id);
  }, [sessions.data, sessionId]);
  const messages = useQuery({ queryKey: ["messages", sessionId], queryFn: () => assistantApi.messages(sessionId!), enabled: !!sessionId });
  const create = useMutation({
    mutationFn: assistantApi.createSession,
    onSuccess: (s) => {
      setSessionId(s.id);
      void qc.invalidateQueries({ queryKey: ["sessions"] });
    },
  });
  const send = useMutation({
    mutationFn: async (text: string) => {
      const id = sessionId ?? (await create.mutateAsync()).id;
      return { id, reply: await assistantApi.send(id, text) };
    },
    onMutate: (text) => {
      if (sessionId)
        qc.setQueryData<ChatMessage[]>(["messages", sessionId], (old = []) => [
          ...old, { id: "pending", role: "user", content: text, mode: null, tool_calls: [], cards: [], created_at: new Date().toISOString() }]);
    },
    onSuccess: ({ id }) => {
      void qc.invalidateQueries({ queryKey: ["messages", id] });
      void qc.invalidateQueries({ queryKey: ["sessions"] });
      void qc.invalidateQueries({ queryKey: ["saved"] });
    },
  });
  const remove = useMutation({
    mutationFn: assistantApi.deleteSession,
    onSuccess: () => { setSessionId(null); void qc.invalidateQueries({ queryKey: ["sessions"] }); },
  });
  useEffect(() => {
    bottom.current?.scrollIntoView({ behavior: "smooth", block: "end" });
  }, [messages.data, send.isPending]);

  const submit = (text: string) => {
    const t = text.trim();
    if (!t || send.isPending) return;
    setDraft("");
    send.mutate(t);
  };

  return (
    <div className="grid gap-6 lg:grid-cols-[220px_1fr] min-h-[70vh]">
      <aside className="hidden lg:flex flex-col gap-2">
        <Button variant="secondary" size="sm" icon={<Plus className="size-4" />} onClick={() => create.mutate()}>New chat</Button>
        <ul className="mt-2 flex flex-col gap-0.5">
          {sessions.data?.map((s) => (
            <li key={s.id} className="group flex items-center">
              <button onClick={() => setSessionId(s.id)} className={clsx("flex-1 truncate text-left text-[13px] px-2.5 h-8 rounded-md cursor-pointer",
                s.id === sessionId ? "bg-sand text-ink" : "text-ink-soft hover:bg-sand/60")}>{s.title}</button>
              <button aria-label="Delete conversation" onClick={() => remove.mutate(s.id)} className="opacity-0 group-hover:opacity-100 p-1 text-muted hover:text-danger cursor-pointer">
                <Trash2 className="size-3.5" />
              </button>
            </li>
          ))}
        </ul>
      </aside>
      <section className="flex flex-col min-w-0">
        <header className="mb-4">
          <p className="eyebrow">AI fashion assistant</p>
          <h1 className="display text-4xl">Ask about your wardrobe</h1>
          {status.data && !status.data.llm_configured && (
            <div className="mt-3"><Notice>
              Running the built-in assistant: no Gemini API key is configured. It understands common requests and uses the same recommendation,
              gap and budget engines. Add <code>GEMINI_API_KEY</code> on the server for free-form conversation.
            </Notice></div>
          )}
        </header>
        <div className="flex-1 flex flex-col gap-6 pb-4">
          {messages.isLoading && sessionId ? <Spinner /> : !messages.data?.length ? (
            <div className="grid gap-2 sm:grid-cols-2">
              {SUGGESTIONS.map((s) => (
                <button key={s} onClick={() => submit(s)} className="card px-4 py-3 text-left text-[13.5px] text-ink-soft hover:border-ink-soft/60 cursor-pointer">{s}</button>
              ))}
            </div>
          ) : (
            messages.data.map((m) => <Message key={m.id} m={m} />)
          )}
          {send.isPending && <p className="text-sm text-muted animate-pulse">Checking your wardrobe…</p>}
          {send.error && <ErrorState message={errorMessage(send.error)} />}
          <div ref={bottom} />
        </div>
        <form className="sticky bottom-20 lg:bottom-4 mt-auto" onSubmit={(e) => { e.preventDefault(); submit(draft); }}>
          <div className="card flex items-end gap-2 p-2 shadow-[0_8px_30px_-12px_rgba(31,28,24,0.25)]">
            <textarea aria-label="Message" rows={1} value={draft} maxLength={1000} placeholder="Ask for outfits, gaps or what to buy…"
              onChange={(e) => setDraft(e.target.value)}
              onKeyDown={(e) => { if (e.key === "Enter" && !e.shiftKey) { e.preventDefault(); submit(draft); } }}
              className="flex-1 resize-none bg-transparent px-2 py-2 text-[14px] focus:outline-none max-h-40" />
            <Button type="submit" size="sm" aria-label="Send" disabled={!draft.trim()} loading={send.isPending} icon={<ArrowUp className="size-4" />} />
          </div>
        </form>
      </section>
    </div>
  );
}

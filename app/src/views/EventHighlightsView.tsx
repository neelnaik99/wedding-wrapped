import { useCallback, useEffect, useMemo, useState } from "react"
import { api, type EventHighlightsState, type HighlightTile } from "@/api"
import { useStore } from "@/store"
import { dirty, filterTiles, move, noteOf, photosOf, setNote, toggle, type HDoc } from "@/lib/highlights"
import { cn } from "@/lib/utils"
import { UNSAVED_HIGHLIGHTS } from "@/lib/leave"
import { setLeaveGuard } from "@/router"

/**
 * `#/event-highlights` — the couple hand-picks photos per event. These photos are shown on
 * every Household's Deck (ADR 0003), so each tile says who is in frame and warns when a
 * prominent person looks worse than their own bar or blinks. Nothing is picked automatically,
 * and saving publishes nothing: the site changes on the next rebuild + redeploy.
 */
export default function EventHighlightsView() {
  const { toast } = useStore()
  const [state, setState] = useState<EventHighlightsState | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [doc, setDoc] = useState<HDoc>({ events: [] })
  const [saved, setSaved] = useState<HDoc>({ events: [] })
  const [event, setEvent] = useState<string | null>(null)
  const [tiles, setTiles] = useState<Record<string, HighlightTile[]>>({})
  const [filters, setFilters] = useState({ couple: false, crowd: false })
  const [busy, setBusy] = useState(false)
  const [justSaved, setJustSaved] = useState(false)

  useEffect(() => {
    let cancelled = false
    api
      .eventHighlights()
      .then((s) => {
        if (cancelled) return
        if (s.error) return setErr(s.error)
        setState(s)
        setDoc(s.doc)
        setSaved(s.doc)
        setEvent(s.events[0]?.key ?? null)
      })
      .catch((e) => !cancelled && setErr(e instanceof Error ? e.message : String(e)))
    return () => {
      cancelled = true
    }
  }, [])

  useEffect(() => {
    if (!event || tiles[event]) return
    let cancelled = false
    api
      .eventHighlightCandidates(event)
      .then((r) => !cancelled && setTiles((t) => ({ ...t, [r.event]: r.candidates })))
      .catch((e) => !cancelled && toast(`Couldn’t load ${event}: ${e instanceof Error ? e.message : String(e)}`))
    return () => {
      cancelled = true
    }
  }, [event, tiles, toast])

  const isDirty = useMemo(() => dirty(doc, saved), [doc, saved])
  useEffect(() => {
    if (!isDirty) return
    const warn = (e: BeforeUnloadEvent) => e.preventDefault()
    window.addEventListener("beforeunload", warn)
    setLeaveGuard(() => window.confirm(UNSAVED_HIGHLIGHTS))
    return () => {
      window.removeEventListener("beforeunload", warn)
      setLeaveGuard(null)
    }
  }, [isDirty])

  const change = useCallback((next: HDoc) => {
    setDoc(next)
    setJustSaved(false)
  }, [])

  const save = useCallback(async () => {
    setBusy(true)
    try {
      const r = await api.saveEventHighlights(doc)
      if (r.ok && r.doc) {
        setDoc(r.doc)
        setSaved(r.doc)
        setJustSaved(true)
      } else toast(`Not saved: ${r.msg ?? "the server refused"}`)
    } catch (e) {
      toast(`Save failed: ${e instanceof Error ? e.message : String(e)}`)
    } finally {
      setBusy(false)
    }
  }, [doc, toast])

  const importOld = useCallback(async () => {
    try {
      const r = await api.importEventHighlights()
      change(r.doc)
      toast("Imported the old picks, sorted by event. Review them, then Save.")
    } catch (e) {
      toast(`Import failed: ${e instanceof Error ? e.message : String(e)}`)
    }
  }, [change, toast])

  if (err) return <Page><p className="text-[14px] text-ws-warn">Couldn’t load Event highlights: {err}</p></Page>
  if (!state) return <Page><p className="text-[14px] text-ws-muted">Loading…</p></Page>
  if (!event) return <Page><p className="text-[14px] text-ws-muted">No events with photos.</p></Page>

  const max = state.max
  const picked = photosOf(doc, event)
  const all = tiles[event]
  const shown = all ? filterTiles(all, filters) : []
  const byId = new Map((all ?? []).map((t) => [t.photo_id, t]))
  const title = state.events.find((e) => e.key === event)?.title ?? event

  return (
    <Page>
      <header className="mb-3">
        <h1 className="text-[17px] font-semibold">Event highlights</h1>
        <p className="mt-0.5 max-w-[70ch] text-[13px] text-ws-muted">
          Photos you pick here are shown on every Household’s Deck, including Households with no photos of their own.
          Aim for 6–12 per event (up to {max}). Saving publishes nothing: rebuild and redeploy to publish.
        </p>
        <div className="mt-2 flex flex-wrap gap-1.5" role="tablist" aria-label="Events">
          {state.events.map((e) => (
            <button
              key={e.key}
              type="button"
              role="tab"
              aria-selected={event === e.key}
              onClick={() => setEvent(e.key)}
              className={cn("ws-btn min-h-[36px]", event === e.key && "ws-btn--primary")}
            >
              {e.title} <span className="opacity-70">{photosOf(doc, e.key).length}</span>
            </button>
          ))}
        </div>
      </header>

      {justSaved && (
        <p role="status" className="mb-3 rounded-lg border border-ws-line bg-ws-soft px-3 py-2 text-[13px]">
          Saved. Rebuild and redeploy to publish.
        </p>
      )}

      <section className="ws-panel p-3" aria-label={`Selected for ${title}`}>
        <div className="flex flex-wrap items-center gap-2">
          <h2 className="text-[14px] font-semibold">
            {title}: {picked.length} selected
          </h2>
          <span className="text-[12px] text-ws-muted">
            {picked.length >= max ? `That is the limit of ${max}.` : "Aim for 6–12. Order here is the order on the Deck."}
          </span>
          <span className="ml-auto flex flex-wrap gap-2">
            {state.import_available && !doc.events.length && (
              <button type="button" className="ws-btn min-h-[36px]" onClick={() => void importOld()}>
                Import Our picks
              </button>
            )}
            <button type="button" className="ws-btn ws-btn--primary min-h-[36px]" disabled={!isDirty || busy} onClick={() => void save()}>
              {busy ? "Saving…" : isDirty ? "Save" : "Saved"}
            </button>
          </span>
        </div>
        {picked.length > 0 && (
          <ol className="mt-2 flex gap-2 overflow-x-auto pb-1">
            {picked.map((pid, i) => {
              const t = byId.get(pid)
              return (
                <li key={pid} className="w-[104px] shrink-0">
                  <img
                    src={t?.url ?? `/cache/${encodeURI(pid)}`}
                    alt={`Selected photo ${i + 1} of ${picked.length}`}
                    loading="lazy"
                    className={cn("aspect-[4/3] w-full rounded-md object-cover ring-1", t?.warn ? "ring-2 ring-ws-warn" : "ring-ws-line")}
                  />
                  <div className="mt-1 flex items-center justify-between gap-1 text-[12px]">
                    <button type="button" className="ws-btn min-h-[32px] px-2" disabled={i === 0} aria-label={`Move photo ${i + 1} earlier`} onClick={() => change(move(doc, event, pid, -1))}>
                      ←
                    </button>
                    <span className="font-mono text-ws-muted">{i + 1}</span>
                    <button type="button" className="ws-btn min-h-[32px] px-2" disabled={i === picked.length - 1} aria-label={`Move photo ${i + 1} later`} onClick={() => change(move(doc, event, pid, 1))}>
                      →
                    </button>
                    <button type="button" className="ws-btn min-h-[32px] px-2" aria-label={`Remove photo ${i + 1}`} onClick={() => change(toggle(doc, event, pid, max))}>
                      ×
                    </button>
                  </div>
                </li>
              )
            })}
          </ol>
        )}
        <label className="mt-2 block text-[12px] text-ws-muted">
          One-line note for {title} (optional)
          <input
            type="text"
            value={noteOf(doc, event)}
            maxLength={140}
            onChange={(e) => change(setNote(doc, event, e.target.value))}
            className="mt-1 block w-full rounded-md border border-ws-line bg-white px-2 py-1.5 text-[14px] text-ws-ink"
          />
        </label>
      </section>

      <div className="mt-3 flex flex-wrap items-center gap-3 text-[13px]">
        <label className="flex min-h-[36px] items-center gap-1.5">
          <input type="checkbox" checked={filters.couple} onChange={(e) => setFilters((f) => ({ ...f, couple: e.target.checked }))} />
          Couple in frame
        </label>
        <label className="flex min-h-[36px] items-center gap-1.5">
          <input type="checkbox" checked={filters.crowd} onChange={(e) => setFilters((f) => ({ ...f, crowd: e.target.checked }))} />
          5+ faces
        </label>
        <span className="text-ws-muted">{all ? `${shown.length} of ${all.length} photos, best-looking first` : "Loading photos…"}</span>
      </div>

      <ul className="mt-2 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4">
        {shown.map((t) => {
          const n = picked.indexOf(t.photo_id)
          const on = n >= 0
          const full = !on && picked.length >= max
          const warns = t.people.filter((p) => p.warn)
          return (
            <li key={t.photo_id}>
              <button
                type="button"
                aria-pressed={on}
                disabled={full}
                onClick={() => change(toggle(doc, event, t.photo_id, max))}
                className={cn(
                  "relative block w-full overflow-hidden rounded-lg border bg-white text-left",
                  on ? "border-ws-accent ring-2 ring-ws-accent/40" : "border-ws-line",
                  full && "opacity-50"
                )}
              >
                <img src={t.url} alt={`${title} at ${t.t}, ${t.n_faces} faces`} loading="lazy" className="aspect-[4/3] w-full object-cover" />
                {on && (
                  <span className="absolute left-1.5 top-1.5 rounded-full bg-ws-accent px-2 py-0.5 font-mono text-[12px] text-white">{n + 1}</span>
                )}
                <span className="block px-2 py-1.5 text-[12px] leading-snug">
                  <span className="text-ws-muted">
                    {t.t} · {t.n_faces} {t.n_faces === 1 ? "face" : "faces"}
                  </span>
                  <span className="block text-ws-ink">{t.people.length ? t.people.map((p) => p.name).join(", ") : "No one prominent"}</span>
                  {warns.length > 0 && (
                    <span className="mt-0.5 block font-medium text-ws-warn">
                      ⚠ {warns.map((p) => `${p.name}: ${p.warn === "blink" ? "eyes closed" : "below their bar"}`).join("; ")}
                    </span>
                  )}
                </span>
              </button>
            </li>
          )
        })}
      </ul>
    </Page>
  )
}

function Page({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto max-w-[1100px] px-3 pb-10 pt-[calc(var(--nav-h)+14px)]">{children}</div>
}

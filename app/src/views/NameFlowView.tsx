import { useCallback, useEffect, useMemo, useState } from "react"
import { api, guestLabel, EVN, type ClusterFace, type Guest, type Label, type NamingCandidate, type NamingQueue } from "@/api"
import { useStore } from "@/store"
import { NameCommand } from "@/components/NameCombobox"
import { BoxedThumb } from "@/views/NamerDrawer"
import { actionFor, keyOf, sessionUnlocked, visible, type Action, type Filter } from "@/lib/naming"
import { cn } from "@/lib/utils"

const MOD = typeof navigator !== "undefined" && /Mac|iPhone|iPad/.test(navigator.platform) ? "⌘" : "Ctrl+"

const FILTERS: { id: Filter; label: string }[] = [
  { id: "all", label: "All" },
  { id: "fragment", label: "Fragments" },
  { id: "missing_guest", label: "Missing guests" },
  { id: "unknown", label: "Unknown" },
]

/**
 * `#/name` — the guided naming flow. One candidate per screen, in the order the server
 * ranked them (naming_queue.py): likely fragments of named people, then guest-list people
 * with no cluster, then unknown clusters. Every answer is a person's action. Label writes go
 * through /api/naming_label, which only names a cluster that has no label, and Z takes back
 * only what this page wrote. "Different person" / "skip" go to the skips file.
 */
export default function NameFlowView() {
  const { guests, usedBy, refresh, toast } = useStore()
  const [queue, setQueue] = useState<NamingQueue | null>(null)
  const [err, setErr] = useState<string | null>(null)
  const [filter, setFilter] = useState<Filter>("all")
  /** candidate key → photos it unlocked (0 for a skip / not-a-guest), in the order answered */
  const [done, setDone] = useState<Map<string, number>>(new Map())
  /** answers that wrote a label, newest last — what `z` can take back */
  const [undoable, setUndoable] = useState<{ key: string; cid: number; newGuest: boolean; wrote: Label }[]>([])
  /** missing guest: which nearby cluster is selected */
  const [pick, setPick] = useState<number | null>(null)

  useEffect(() => {
    let cancelled = false
    api
      .namingQueue()
      .then((q) => !cancelled && (q.error ? setErr(q.error) : setQueue(q)))
      .catch((e) => !cancelled && setErr(e instanceof Error ? e.message : String(e)))
    return () => {
      cancelled = true
    }
  }, [])

  const doneKeys = useMemo(() => new Set(done.keys()), [done])
  const taken = useMemo(() => new Set(undoable.map((u) => u.cid)), [undoable])
  const left = useMemo(() => (queue ? visible(queue.candidates, "all", doneKeys, taken) : []), [queue, doneKeys, taken])
  const todo = useMemo(() => (filter === "all" ? left : left.filter((c) => c.kind === filter)), [left, filter])
  const cur: NamingCandidate | undefined = todo[0]
  const counts = useMemo(() => {
    const n: Record<Filter, number> = { all: 0, fragment: 0, missing_guest: 0, unknown: 0 }
    for (const c of left) {
      n.all += 1
      n[c.kind] += 1
    }
    return n
  }, [left])

  useEffect(() => setPick(cur?.kind === "missing_guest" ? (cur.near[0]?.cid ?? null) : null), [cur])

  /** `wrote` is the cluster a label was written to (and whether that added a guest), or null for a skip. */
  const finish = useCallback((c: NamingCandidate, unlocked: number, wrote: { cid: number; newGuest: boolean; wrote: Label } | null) => {
    const key = keyOf(c)
    setDone((d) => new Map(d).set(key, unlocked))
    if (wrote) setUndoable((u) => u.concat([{ key, ...wrote }]))
  }, [])

  /**
   * Write a label through the safe endpoint. Returns the label as stored, or null. A refusal
   * means the cluster was labeled somewhere else since this page loaded: say so, leave the
   * label alone, and drop the candidate from this session.
   */
  const write = useCallback(
    async (c: NamingCandidate, body: { cid: number; label?: Label; same_as?: number }): Promise<Label | null> => {
      try {
        const r = await api.namingLabel(body)
        if (r.ok && r.label) {
          void refresh()
          return r.label
        }
        finish(c, 0, null)
        toast(`Not saved: ${r.msg ?? "the server refused"}. Nothing was changed.`)
      } catch (e) {
        toast(`Save failed: ${e instanceof Error ? e.message : String(e)}`)
      }
      return null
    },
    [refresh, finish, toast]
  )

  // ---- the answers ----
  const confirmFragment = useCallback(
    async (c: Extract<NamingCandidate, { kind: "fragment" }>) => {
      // the server copies the named cluster's label, same as the namer drawer's merge
      const l = await write(c, { cid: c.cid, same_as: c.target })
      if (l) {
        finish(c, c.photos_unlocked, { cid: c.cid, newGuest: false, wrote: l })
        toast(`#${c.cid} is ${c.name} — ${c.photos_unlocked} photos added. Z to undo.`)
      }
    },
    [write, finish, toast]
  )
  const assign = useCallback(
    async (c: NamingCandidate, cid: number, label: Label, unlocked: number) => {
      const l = await write(c, { cid, label })
      if (l) {
        finish(c, unlocked, { cid, newGuest: true, wrote: l })
        toast(`#${cid} named ${label.name} — ${unlocked} photos unlocked. Z to undo.`)
      }
    },
    [write, finish, toast]
  )
  const skip = useCallback(
    async (c: NamingCandidate) => {
      if (c.kind === "missing_guest") {
        finish(c, 0, null) // session only — nothing is written
        return
      }
      try {
        await api.namingSkip(
          c.kind === "fragment" ? { cid: c.cid, kind: "fragment", against: c.person } : { cid: c.cid, kind: "unknown" }
        )
        finish(c, 0, null)
        toast(
          c.kind === "fragment"
            ? `#${c.cid} is not ${c.name}. It will come back as an unknown person next time you open this page.`
            : "Skipped. Delete data/naming_skips.json to bring skips back."
        )
      } catch (e) {
        toast(`Skip failed: ${e instanceof Error ? e.message : String(e)}`)
      }
    },
    [finish, toast]
  )
  const notGuest = useCallback(
    async (c: NamingCandidate) => {
      if (c.kind === "missing_guest") return
      const l = await write(c, { cid: c.cid, label: { status: "not_guest" } })
      if (l) {
        finish(c, 0, { cid: c.cid, newGuest: false, wrote: l })
        toast(`#${c.cid} marked not a guest. Z to undo.`)
      }
    },
    [write, finish, toast]
  )
  /** Takes back the newest answer this page wrote — that cluster only, and only if nobody changed it since. */
  const undoLast = useCallback(async () => {
    const last = undoable[undoable.length - 1]
    if (!last) {
      toast("Nothing to undo in this session")
      return
    }
    try {
      const r = await api.namingUnlabel({ cid: last.cid, expect: last.wrote })
      setUndoable((u) => u.filter((x) => x !== last))
      if (!r.ok) {
        toast(`Not undone: ${r.msg ?? "the server refused"}.`)
        return
      }
      setDone((d) => {
        const n = new Map(d)
        n.delete(last.key)
        return n
      })
      void refresh()
      toast(`Undone: #${last.cid} has no label again.`)
    } catch (e) {
      toast(`Undo failed: ${e instanceof Error ? e.message : String(e)}`)
    }
  }, [undoable, refresh, toast])

  const confirm = useCallback(
    (c: NamingCandidate) => {
      if (c.kind === "fragment") void confirmFragment(c)
      else if (c.kind === "missing_guest" && pick != null) {
        const g = guests.find((x) => x.id === c.guest_id)
        const near = c.near.find((n) => n.cid === pick)
        if (g && near) void assign(c, pick, guestLabel(g), near.photos_unlocked)
      }
      // unknown: Enter belongs to the combobox, which calls assign() on select
    },
    [confirmFragment, assign, pick, guests]
  )

  // Keyboard. Keys typed into the guest search box stay there, and Enter on a focused button
  // presses that button; only the ⌘/Ctrl chords work everywhere (see actionFor).
  useEffect(() => {
    const on = (e: KeyboardEvent) => {
      if (!cur || e.repeat) return
      const a: Action | null = actionFor(e, cur.kind, (e.target as HTMLElement | null)?.tagName ?? "")
      if (!a) return
      e.preventDefault()
      if (a === "confirm") confirm(cur)
      else if (a === "skip") void skip(cur)
      else if (a === "not_guest") void notGuest(cur)
      else void undoLast()
    }
    window.addEventListener("keydown", on)
    return () => window.removeEventListener("keydown", on)
  }, [cur, confirm, skip, notGuest, undoLast])

  if (err) return <Page><p className="text-[14px] text-ws-warn">Couldn’t load the naming queue: {err}</p></Page>
  if (!queue) return <Page><p className="text-[14px] text-ws-muted">Building the queue…</p></Page>

  const named = queue.progress.named_guests + undoable.filter((u) => u.newGuest).length
  return (
    <Page>
      <header className="mb-3">
        <p className="text-[13px] text-ws-muted" aria-live="polite">
          <b className="text-ws-ink">{named}</b> of {queue.progress.guests_with_clusters} guests with photos named ·{" "}
          <b className="text-ws-ink">{counts.all}</b> left · <b className="text-ws-ink">{sessionUnlocked(done)}</b> photos
          unlocked this session
        </p>
        <div className="mt-2 flex flex-wrap gap-1.5" role="tablist" aria-label="Filter the queue">
          {FILTERS.map((f) => (
            <button
              key={f.id}
              type="button"
              role="tab"
              aria-selected={filter === f.id}
              onClick={() => setFilter(f.id)}
              className={cn("ws-btn min-h-[36px]", filter === f.id && "ws-btn--primary")}
            >
              {f.label} <span className="opacity-70">{counts[f.id]}</span>
            </button>
          ))}
        </div>
      </header>

      {!cur ? (
        <div className="ws-panel p-6 text-[14px]">
          <p className="font-medium">Nothing left in this queue.</p>
          <p className="mt-1 text-ws-muted">
            Rebuild the Decks, then check the new people in <a className="underline" href="#/review">Review</a>.
          </p>
        </div>
      ) : (
        <article key={keyOf(cur)} className="ws-panel p-4 pb-24 sm:pb-4">
          {cur.kind === "fragment" && <Fragment c={cur} />}
          {cur.kind === "unknown" && (
            <Unknown
              c={cur}
              guests={guests}
              usedBy={usedBy}
              onGuest={(g) => void assign(cur, cur.cid, guestLabel(g), cur.photos_unlocked)}
              onCustom={(name) => void assign(cur, cur.cid, { status: "labeled", name, first: name.split(" ")[0] }, cur.photos_unlocked)}
            />
          )}
          {cur.kind === "missing_guest" && <Missing c={cur} pick={pick} onPick={setPick} />}

          <div className="fixed inset-x-0 bottom-0 z-[70] flex flex-wrap gap-2 border-t border-ws-line bg-white/95 p-3 sm:static sm:mt-4 sm:border-0 sm:bg-transparent sm:p-0">
            {cur.kind === "fragment" && (
              <>
                <button type="button" className="ws-btn ws-btn--primary min-h-[44px]" onClick={() => confirm(cur)}>
                  This is {cur.name} <kbd className="opacity-70">Enter</kbd>
                </button>
                <button type="button" className="ws-btn min-h-[44px]" onClick={() => void skip(cur)}>
                  Different person <kbd className="opacity-70">{MOD}→</kbd>
                </button>
              </>
            )}
            {cur.kind === "missing_guest" && (
              <>
                <button type="button" className="ws-btn ws-btn--primary min-h-[44px]" disabled={pick == null} onClick={() => confirm(cur)}>
                  This is {cur.name.split(" ")[0]} <kbd className="opacity-70">Enter</kbd>
                </button>
                <button type="button" className="ws-btn min-h-[44px]" onClick={() => void skip(cur)}>
                  None of these <kbd className="opacity-70">{MOD}→</kbd>
                </button>
              </>
            )}
            {cur.kind === "unknown" && (
              <button type="button" className="ws-btn min-h-[44px]" onClick={() => void skip(cur)}>
                Skip <kbd className="opacity-70">{MOD}→</kbd>
              </button>
            )}
            {cur.kind !== "missing_guest" && (
              <button type="button" className="ws-btn min-h-[44px]" onClick={() => void notGuest(cur)}>
                Not a guest <kbd className="opacity-70">{MOD}.</kbd>
              </button>
            )}
            <button type="button" className="ws-btn min-h-[44px] sm:ml-auto" disabled={!undoable.length} onClick={() => void undoLast()}>
              Undo <kbd className="opacity-70">Z</kbd>
            </button>
          </div>
        </article>
      )}
    </Page>
  )
}

function Page({ children }: { children: React.ReactNode }) {
  return <div className="mx-auto max-w-[980px] px-3 pb-10 pt-[calc(var(--nav-h)+14px)]">{children}</div>
}

function Crops({ faces, title }: { faces: ClusterFace[]; title: string }) {
  return (
    <section>
      <h3 className="mb-1.5 font-mono text-[10px] uppercase tracking-[0.08em] text-ws-muted">{title}</h3>
      <div className="grid grid-cols-4 gap-1.5 sm:grid-cols-6">
        {faces.map((f) => (
          <img key={f.crop} src={f.crop} alt="" loading="lazy" className="aspect-square w-full rounded-md object-cover ring-1 ring-ws-line" />
        ))}
      </div>
    </section>
  )
}

/** Events + named co-stars + a few full photos with the face boxed — shared by fragment and unknown. */
function Evidence({ c }: { c: Extract<NamingCandidate, { cid: number }> }) {
  const events = Object.entries(c.events).sort((a, b) => b[1] - a[1])
  return (
    <>
      <p className="mt-3 flex flex-wrap gap-1.5 text-[12px]">
        {events.map(([g, n]) => (
          <span key={g} className="ws-chip bg-ws-soft text-ws-ink">
            {EVN[g] ?? g} · {n}
          </span>
        ))}
      </p>
      {c.costars.length > 0 && (
        <p className="mt-2 flex flex-wrap items-center gap-1.5 text-[13px]">
          <span className="text-ws-muted">Photographed with</span>
          {c.costars.map((s) => (
            <span key={s.person} className="inline-flex items-center gap-1.5 rounded-full bg-ws-soft py-0.5 pl-0.5 pr-2">
              <img src={s.face} alt="" className="h-6 w-6 rounded-full object-cover" />
              {s.name} ×{s.n}
            </span>
          ))}
        </p>
      )}
      <div className="mt-3 grid grid-cols-2 gap-2 sm:grid-cols-4">
        {c.context.map((p) => (
          <BoxedThumb key={p.photo} url={p.photo} box={p.box} caption={EVN[p.gallery] ?? p.gallery} />
        ))}
      </div>
    </>
  )
}

function Fragment({ c }: { c: Extract<NamingCandidate, { kind: "fragment" }> }) {
  return (
    <>
      <h2 className="text-[17px] font-semibold">Is this {c.name}?</h2>
      <p className="mt-0.5 text-[13px] text-ws-muted">
        Cluster #{c.cid} · {c.photos_unlocked} photos · {Math.round(c.sim * 100)}% similar to {c.name}, next closest
        person {Math.round(c.runner_up * 100)}%
      </p>
      <div className="mt-3 grid gap-4 sm:grid-cols-2">
        <Crops faces={c.faces} title="This cluster" />
        <Crops faces={c.target_faces} title={c.name} />
      </div>
      <Evidence c={c} />
    </>
  )
}

function Unknown({
  c,
  guests,
  usedBy,
  onGuest,
  onCustom,
}: {
  c: Extract<NamingCandidate, { kind: "unknown" }>
  guests: Guest[]
  usedBy: Record<number, number[]>
  onGuest: (g: Guest) => void
  onCustom: (name: string) => void
}) {
  return (
    <>
      <h2 className="text-[17px] font-semibold">Who is this?</h2>
      <p className="mt-0.5 text-[13px] text-ws-muted">
        Cluster #{c.cid} · {c.photos_unlocked} photos
        {c.boost.length > 0 && " · suggestions start with unnamed members of their co-stars’ Households"}
      </p>
      <div className="mt-3 grid gap-4 sm:grid-cols-[1fr_300px]">
        <div>
          <Crops faces={c.faces} title="This cluster" />
          <Evidence c={c} />
        </div>
        <div className="rounded-lg border border-ws-line">
          <NameCommand cid={c.cid} clusterEvents={c.events} guests={guests} usedBy={usedBy} onPickGuest={onGuest} onCustomName={onCustom} boost={c.boost} />
        </div>
      </div>
    </>
  )
}

function Missing({
  c,
  pick,
  onPick,
}: {
  c: Extract<NamingCandidate, { kind: "missing_guest" }>
  pick: number | null
  onPick: (cid: number) => void
}) {
  const [faces, setFaces] = useState<ClusterFace[]>([])
  useEffect(() => {
    if (pick == null) return
    let cancelled = false
    setFaces([])
    api
      .cluster(pick)
      .then((d) => !cancelled && setFaces(d.faces.slice(0, 12)))
      .catch(() => {})
    return () => {
      cancelled = true
    }
  }, [pick])
  return (
    <>
      <h2 className="text-[17px] font-semibold">Which of these is {c.name}?</h2>
      <p className="mt-0.5 text-[13px] text-ws-muted">
        {c.name} is on the guest list with no photos yet. These unnamed people appear with named members of the{" "}
        {c.household} Household.
      </p>
      <div className="mt-3 flex flex-wrap gap-2" role="radiogroup" aria-label={`Candidates for ${c.name}`}>
        {c.near.map((n) => (
          <button
            key={n.cid}
            type="button"
            role="radio"
            aria-checked={pick === n.cid}
            onClick={() => onPick(n.cid)}
            className={cn(
              "flex min-h-[44px] items-center gap-2 rounded-lg border bg-white py-1 pl-1 pr-3 text-left text-[13px]",
              pick === n.cid ? "border-ws-accent ring-2 ring-ws-accent/30" : "border-ws-line"
            )}
          >
            <img src={n.face} alt="" className="h-12 w-12 rounded-md object-cover" />
            <span>
              #{n.cid}
              <span className="block text-[11px] text-ws-muted">
                {n.n} with the Household · {n.photos_unlocked} photos
              </span>
            </span>
          </button>
        ))}
      </div>
      {faces.length > 0 && (
        <div className="mt-3">
          <Crops faces={faces} title={`Cluster #${pick}`} />
        </div>
      )}
    </>
  )
}

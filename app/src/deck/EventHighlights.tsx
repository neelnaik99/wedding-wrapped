import type { EventHighlight } from "@/types"
import type { OpenFn } from "./Selection"
import { blockFor, highlightUrls } from "@/lib/household"

/**
 * Event highlights — photos the couple hand-picked per event, shown on every Household's Deck
 * (ADR 0003). One colour block per event (DESIGN `color-block-event`): mono eyebrow with the
 * event name, the couple's note as the serif line, then the photos. A tile opens the shared
 * lightbox, where a guest can select the photo to download it. These photos are not part of
 * "Download all": they are the couple's, not the guest's.
 */
export default function EventHighlights({ events, couple, onOpen }: { events: EventHighlight[]; couple: string; onOpen: OpenFn }) {
  const shown = events.filter((e) => e.photos.length > 0)
  if (shown.length === 0) return null
  const all = highlightUrls(shown)
  return (
    <section id="event-highlights" aria-labelledby="event-highlights-h" className="px-4 py-12 lg:px-12 lg:py-20">
      <div className="mx-auto max-w-[1280px]">
        <p className="eyebrow">Picked by {couple}</p>
        <h2 id="event-highlights-h" className="h-serif mt-2 text-ink" style={{ fontSize: "clamp(30px, 3.4vw, 52px)", lineHeight: 1.08 }}>
          Event highlights
        </h2>
        <p className="body mt-3 max-w-[44ch] text-muted">Our favourite memories from each event.</p>

        <div className="mt-8 flex flex-col gap-5 lg:gap-8">
          {shown.map((e) => {
            const c = blockFor(e.key)
            return (
              <article key={e.key} className="rounded-[20px] p-5 sm:p-8 lg:p-12" style={{ background: c.bg, color: c.ink }}>
                <p className="font-mono text-[11px] uppercase tracking-[0.14em]" style={{ color: c.muted }}>
                  {e.title} · {e.photos.length} {e.photos.length === 1 ? "photo" : "photos"}
                </p>
                <h3 className="h-serif mt-2" style={{ fontSize: "clamp(24px, 2.6vw, 40px)", lineHeight: 1.12, color: c.ink }}>
                  {e.note || e.title}
                </h3>
                <ul className="mt-5 grid grid-cols-2 gap-2 sm:grid-cols-3 lg:grid-cols-4 lg:gap-3">
                  {e.photos.map((p, i) => (
                    <li key={p.l}>
                      <button
                        type="button"
                        onClick={() => onOpen(p.l, all)}
                        aria-label={`Open ${e.title} photo ${i + 1} of ${e.photos.length}`}
                        className="block w-full overflow-hidden rounded-[10px] focus:outline-none focus-visible:ring-2 focus-visible:ring-offset-2"
                        style={{ ["--tw-ring-color" as string]: c.ink, ["--tw-ring-offset-color" as string]: c.bg }}
                      >
                        <img
                          src={p.s}
                          alt={`${e.title} photo ${i + 1}`}
                          loading="lazy"
                          decoding="async"
                          className="aspect-[4/3] w-full object-cover"
                          onError={(ev) => {
                            const img = ev.currentTarget
                            if (img.src !== new URL(p.l, location.href).href) img.src = p.l
                          }}
                        />
                      </button>
                    </li>
                  ))}
                </ul>
              </article>
            )
          })}
        </div>
      </div>
    </section>
  )
}

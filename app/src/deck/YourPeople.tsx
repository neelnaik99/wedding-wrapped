import Card from "./Card"
import FaceImg from "./FaceImg"
import { useDeckExtras } from "./DeckContext"
import { MapBody, MapPills } from "./GroupMap"
import type { OpenFn } from "./Selection"
import { mapHref, mapKey, mapsOf, photosTogether, pickMap } from "@/lib/people"
import { useState } from "react"
import { cn } from "@/lib/utils"
import type { CoStar, Wrapped } from "@/types"

const fmt = (n: number) => n.toLocaleString("en-US")
const MAX_CHIPS = 8

/**
 * Beat 2 — "Your people". Leads with the guest's most-photographed-with person as a stat,
 * then their mind map inline: themselves in the middle of the people they were photographed
 * with, and a two-row preview of the photos behind the current combination. A guest with
 * fewer than two ties has no map (the build decides) and gets the stat plus face chips
 * instead; with no co-stars at all the section is absent (DESIGN connection gating).
 */
export default function YourPeople({
  data,
  accent,
  onOpen,
  meLabelOf,
  sel,
}: {
  data: Wrapped
  accent: string
  onOpen: OpenFn
  /** what a map's centre node is called (a first name when several members are selected) */
  meLabelOf: (me: number) => string
  /** the Household Selection to carry into the full-screen map's address (null on a personal deck) */
  sel: number[] | null
}) {
  const costars = data.costars ?? []
  const groups = (data.groups ?? []).filter((g) => (g.members?.length ?? 0) > 0)
  const maps = mapsOf(data.groups)
  const [mapId, setMapId] = useState<string | null>(null)
  const cur = pickMap(maps, mapId)
  if (costars.length === 0 && groups.length === 0 && !cur) return null

  // The headline stat is the top *guest* tie. costars is already sorted by shared-photo count
  // desc at build time, but it includes the couple — and the couple are in nearly everyone's
  // photos, so they'd win this stat for almost every guest and say nothing. Beat 5 is already
  // theirs; here we want the person the guest's own weekend revolved around.
  const top = costars.find((c) => c.labeled && !c.couple) ?? null
  const rest = costars.filter((c) => c !== top)

  // The map is the list: with a map on screen the chips would repeat it.
  const shown = cur ? [] : rest.slice(0, MAX_CHIPS)
  const more = cur ? 0 : rest.length - shown.length

  return (
    <Card top free={!!cur} id="people">
      <p className="eyebrow mb-2">Your people</p>
      <h2 className="h-serif title">Who you were photographed with</h2>

      {top && <TopTie c={top} accent={accent} />}

      {cur && (
        <div className="mt-7">
          <MapPills maps={maps} current={cur.id} onPick={setMapId} />
          <MapBody
            key={mapKey(cur)}
            map={cur.map}
            onOpen={onOpen}
            inline
            meLabel={meLabelOf(cur.map.me)}
            seeAllHref={(combo) => mapHref(cur.id, combo, sel)}
          />
        </div>
      )}

      {shown.length > 0 && (
        <ul className="mt-6 flex flex-wrap gap-2">
          {shown.map((c) => (
            <Chip key={c.cid} c={c} />
          ))}
          {more > 0 && (
            <li className="flex items-center rounded-full border border-dashed border-[#9c8568] px-3.5 py-1.5 text-[13px] text-muted">
              +{more} more
            </li>
          )}
        </ul>
      )}
    </Card>
  )
}

/**
 * The "most photographed with" stat — DESIGN's stat-tile idiom (mono eyebrow, serif numeral
 * tinted with the guest accent), anchored by the other person's face.
 */
function TopTie({ c, accent }: { c: CoStar; accent: string }) {
  return (
    <div className="mt-6 flex items-center gap-4 rounded-2xl bg-card p-4 ring-1 ring-white/10">
      <FaceImg
        src={c.img}
        name={c.name}
        className="h-16 w-16 shrink-0 rounded-full object-cover text-[24px] ring-2 ring-[#9c8568] lg:h-20 lg:w-20"
      />
      <div className="min-w-0">
        <p className="eyebrow">Most photographed with</p>
        <p className="h-serif mt-1 text-[22px] leading-tight text-ink lg:text-[26px]">
          You and {c.name.split(" ")[0]} were in{" "}
          <span style={{ color: accent }}>{fmt(c.n)}</span> {photosTogether(c.n).replace(/^\S+ /, "")}
        </p>
      </div>
    </div>
  )
}

/** A face + name + count chip. Non-interactive display; wrapped in the admin FaceMenu when present. */
function Chip({ c }: { c: CoStar }) {
  const extras = useDeckExtras()
  const named = !!extras?.names[c.cid] || c.labeled
  const name = extras?.names[c.cid] ?? (c.labeled ? c.name : "a friend")
  const inner = (
    <span className="flex items-center gap-2 rounded-full bg-tile py-1 pl-1 pr-3 ring-1 ring-white/10">
      <FaceImg src={c.img} name={name} className="h-8 w-8 shrink-0 rounded-full object-cover text-[13px]" />
      <span className={cn("text-[14px] leading-tight", named ? "text-ink" : "italic text-muted")}>
        {name} <span className="not-italic text-muted">· {fmt(c.n)}</span>
      </span>
    </span>
  )
  return (
    <li>
      {extras ? (
        <extras.FaceMenu cid={c.cid} name={c.labeled ? c.name : null} asChild>
          {inner}
        </extras.FaceMenu>
      ) : (
        inner
      )}
    </li>
  )
}

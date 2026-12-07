"""The personal map: every guest at the centre of the people they were photographed with.

Pure logic, no pandas and no files (build_guests.py gathers the inputs and emits the images).
A guest's map is the first entry of `wrapped.groups`, shaped like an admin-made group so the
Deck, household_deck and photo_rule treat it the same way.

Words used here:
  shared   {cid: photos shared with the viewer}, named people only
  tie      a named person who is not one of the couple and shares MIN_SHARED+ photos
"""
MAX_PEOPLE = 12   # nodes around the viewer (the narrow-screen arc holds about this many)
MIN_SHARED = 2    # photos together before someone is on the map
MIN_TIES = 2      # ties before there is a map at all
ID, NAME = "personal", "Your people"


def n_ties(shared, couple):
    """How many ties the viewer has. The couple are in most photos, so they never count."""
    return sum(1 for c, n in shared.items() if c not in couple and n >= MIN_SHARED)


def select_people(shared, couple, household=frozenset()):
    """The cids on the viewer's map, in rank order; [] when they have fewer than MIN_TIES ties.

    Household members come first and need only one shared photo (they are nodes, not ties).
    Everyone else, the couple included, needs MIN_SHARED. Rank is photos together desc, cid asc.
    """
    if n_ties(shared, couple) < MIN_TIES:
        return []
    rank = lambda c: (-shared[c], c)
    home = sorted((c for c in shared if c in household and shared[c] >= 1), key=rank)
    rest = sorted((c for c in shared if c not in household and shared[c] >= MIN_SHARED), key=rank)
    return (home + rest)[:MAX_PEOPLE]

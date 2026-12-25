"""Minifig torso units. A real minifig torso comes with its arms and hands attached, so the booklet and the piece count
treat a torso and the arms and hands on it as one element (LDraw, and the shops, keep them separate parts).

A part's kind comes from its title, or from that of the part a custom print names in `0 !BASE`, after stripping
leading `=_~` and "(Obsolete)": a torso starts with "Minifig Torso", an arm with "Minifig Arm Left" or
"Minifig Arm Right", and a hand is exactly "Minifig Hand". Anything in the "Minifig Accessory" category (hooks, hand
trucks, ...) is never an arm or a hand. An arm belongs to the torso whose shoulder it sits on, a hand to the arm whose
wrist it sits on (within SNAP LDU, in the same group, e.g. the same submodel path); other arms and hands stay parts.
"""
import numpy as np

from legoset.ldraw import Library, base_part

SNAP = 4                                    # LDU between an arm's or hand's origin and its pivot on the torso or arm
SHOULDER = {"right": np.array([-15.552, 9, 0]), "left": np.array([15.552, 9, 0])}     # in torso coordinates
WRIST = {"right": np.array([-4.995, 18.890, -9.898]), "left": np.array([4.995, 18.890, -9.898])}   # in arm coordinates
ACCESSORY = "Minifig Accessory"


def _clean(title: str) -> str:
    return " ".join(title.lstrip("=_~").replace("(Obsolete)", "").split())


def _kind_side(lib: Library, part: str) -> tuple:
    """(kind, side): ("torso", ""), ("arm", "left" or "right"), ("hand", "") or ("", "")."""
    base = base_part(part, lib)
    names = [part] + ([base] if base != part else [])
    accessory = any(lib.category(name) == ACCESSORY for name in names)
    for name in names:
        title = _clean(lib.title(name))
        if title.startswith("Minifig Torso"):
            return "torso", ""
        if accessory:
            continue
        if title == "Minifig Hand":
            return "hand", ""
        for side in ("left", "right"):
            if title.startswith(f"Minifig Arm {side.title()}"):
                return "arm", side
    return "", ""


def kind(lib: Library, part: str) -> str:
    """ "torso", "arm", "hand" or "" for any other part."""
    return _kind_side(lib, part)[0]


def _nearest(item: tuple, holders: list, items: list, pivot_of) -> int | None:
    """The holder (an index into items, of the item's group) whose pivot pivot_of(holder), in the holder's
    coordinates, is nearest to the item's origin, within SNAP; None if none is."""
    best = None
    for j in holders:
        if items[j][2] != item[2]:
            continue
        local = (np.linalg.inv(items[j][1]) @ item[1])[:3, 3]
        d = float(np.linalg.norm(local - pivot_of(j)))
        if d <= SNAP and (best is None or d < best[0]):
            best = (d, j)
    return None if best is None else best[1]


def links(lib: Library, items: list) -> dict:
    """{index of an arm: index of the torso it sits on, index of a hand: index of the arm it sits on} for items
    [(part, 4x4 matrix, group) or None]."""
    known, kinds, sides = {}, {}, {}
    for i, item in enumerate(items):
        if item is not None:
            if item[0] not in known:
                known[item[0]] = _kind_side(lib, item[0])
            kinds[i], sides[i] = known[item[0]]
    torsos = [i for i, k in kinds.items() if k == "torso"]
    out = {}
    for i in (i for i, k in kinds.items() if k == "arm"):
        j = _nearest(items[i], torsos, items, lambda _: SHOULDER[sides[i]])
        if j is not None:
            out[i] = j
    arms = sorted(out)
    for i in (i for i, k in kinds.items() if k == "hand"):
        j = _nearest(items[i], arms, items, lambda arm: WRIST[sides[arm]])
        if j is not None:
            out[i] = j
    return out


def attach(lib: Library, items: list) -> dict:
    """{index of an arm or hand: index of its torso} for items [(part, 4x4 matrix, group) or None]."""
    linked = links(lib, items)
    return {i: linked.get(j, j) for i, j in linked.items()}


def regroup(chunks: list, lib: Library, ref_of) -> list:
    """The step chunks with every attached arm and hand moved right after its torso, into the torso's step.
    ref_of(item) gives (part, 4x4 matrix, group) for a placed part and None for anything else. A chunk may end up
    empty: the caller drops it like any step without parts."""
    flat = [item for chunk in chunks for item in chunk]
    owner = attach(lib, [ref_of(item) for item in flat])
    if not owner:
        return chunks
    followers = {}
    for i, torso in sorted(owner.items()):
        followers.setdefault(torso, []).append(i)
    out, g = [], 0
    for chunk in chunks:
        out.append([])
        for item in chunk:
            if g not in owner:
                out[-1].append(item)
                out[-1] += [flat[i] for i in followers.get(g, [])]
            g += 1
    return out


def units(lib: Library, items: list) -> list:
    """[[torso index, its arm and hand indices...]] for items as in attach(), torsos with nothing attached left out."""
    groups = {}
    for i, torso in sorted(attach(lib, items).items()):
        groups.setdefault(torso, [torso]).append(i)
    return [groups[t] for t in sorted(groups)]

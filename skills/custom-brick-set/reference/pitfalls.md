# Pitfalls: lessons that became rules

These come from a real project that made one set from start to finish. Each one cost time or money once. Skim this at
Phase 0 and again before Phase 8 (printing). Examples use the invented park set (bench, tree, cat, two figures on a
path).

## 1. Final print files come from art with the real wording and logo, never from placeholders

**Rule.** Build the print files (`box.pdf`, `instructions.pdf`) only after the art has the user's real text composited
in (and the logo, if the user supplies one). `preflight.py` blocks pages with leftover magenta placeholders.
**Why.** A print file that still shows a placeholder mark or sample text is printed exactly as it is; a paid run is wasted. A placeholder is for previews only.
**How.** Two versions of every side when a logo is used: `art/<side>.png` (for printing) and `art/<side>_preview.png`
(for previews and inquiries). Run `preflight.py` as the last step before sending, and again after any change.

## 2. The box opens at the short ends, like the real thing

**Rule.** The lids are the two short end flaps; the big front and back panels do not open. Verify the orientation of
**every panel on the net** (`print/box_preview.png`) before printing.
**Why.** A box whose flaps are on the long sides looks right on screen but opens the wrong way, and end text can end up rotated 90 degrees. Nobody notices until the folded sample, and orientation cannot be fixed after printing.
**How.** After `box_net.py`, check each panel: is "up" on the front toward the top flap? Is the end text readable when
the box stands on its side? Then look at the 3D preview (`box_preview.py`).

## 3. The first inquiry carries a preview, not print files

**Rule.** The first email to any print shop is a request for a quote: an **illustrative picture**
(`print/preview_3d.jpg`, the preview variant) and the exact sizes, and the sentence "print files follow once I have
chosen a shop". The user sends it; you only draft.
**Why.** Print files are large, contain the user's artwork and photos of people, and shops sometimes answer a quote
request by starting production. Sending them early also commits you to one shop's template.

## 4. Precise dimensions in every inquiry, never "approx."

**Rule.** State the flat (unfolded) size, the sheet size, the folded box size, the quantity, the board and the finish,
in millimetres, with no "about".
**Why.** Shops quote from the numbers. "About 26 x 19 cm" invites a quote for a different sheet size and a re-quote later. Get the numbers from `box_net.py` and `instructions.py` and copy them exactly.

## 5. Shops block quick automated requests

**Rule.** Fetch slowly, 2-3 seconds between requests, cache everything, fetch few pages, and **stop at the first 403 or
429**. Prefer a shop's own tools in the user's browser. Use `legoset/polite.py`, which does this.
**Why.** A parts shop put a firewall block on an address after about ten quick requests (seen in the source project). Everything on that site then failed for hours, including the user's own shopping. Never retry through a block.
**How.** If you hit a 403: stop, tell the user plainly, and use the next source (pasted screenshots, another shop).
What worked afterwards in the same project: a slow fetcher, **2-3 seconds per request, a disk cache, abort on the
first 403**, read a few dozen store pages without trouble. Never try to get around a block (other addresses,
proxies, faked browsers); the block is the shop saying no.

## 6. 3D previews: level camera, moderate rotation, long lens

**Rule.** For previews of the box: a **level** camera (shifted lens, not tilted), a **moderate rotation of about 18
degrees**, **low pitch**, and a **long focal length**. The tool defaults are set up that way.
**Why.** A strong rotation, a high camera or a short lens makes a flat box look like a leaning trapezoid, so the box looks badly designed.
**How.** `box_preview.py PROJECT --views "YAW,PITCH,DIST;..."` for more angles; keep the same low pitch.

## 7. Heavy renders and compositing run under a memory cap; check the disk first

**Rule.** Final renders, 600 dpi booklet pages and large compositing: check free disk space (at least a few GB), run
one heavy job at a time, and on Linux under `systemd-run --user --scope -p MemoryMax=...` (about 60% of RAM).
`render.py` and the studio apply the cap by themselves where systemd scopes work (some Linux setups, such as
containers or WSL, have `systemd-run` but no user scopes: there the job runs without the cap, so stay at one job).
**Why.** Two heavy jobs at once can freeze a laptop for hours, and a disk that fills up half way through a final leaves broken files.

## 8. The booklet size comes from the box, in the box's proportion

**Rule.** Booklet = floor(box width - 14) x floor(box height - 9) mm, the same landscape proportion as the box front.
**Why.** A booklet in an ISO page size (A5, A4) does not fit the box or rattles in it, and a different proportion than the box front crops the cover. Use `fit_check.py` to confirm.
**Also.** The page count must be a multiple of 4 and the widest sheet limits the box width (see `instructions.md`).

## 9. Previews before overwriting; keep the previous version

**Rule.** Show the new version, keep the old one with a suffix (`front_v1.png`, `instructions_v1.pdf`), and overwrite
only after the user says yes.
**Why.** A "small improvement" can overwrite a version the user had approved, and it then has to be rebuilt from scratch.

## 10. Print quotes get a decision date; the DIY box starts in parallel

**Rule.** When the quote requests go out (Phase 8), agree a **decision date** with the user, a few days later. Start
the do-it-yourself fallback **at the same time**, not after the quotes fail: the "Self-cut fallback" in
`printing.md` (art printed on card at a copy shop, cut, scored and taped at home; practise on paper early). On the decision date the user takes the best real offer, or the
DIY box.
**Why.** Quote rounds are slow: replies take days, shops ask follow-up questions, decline the job, or quote too much.
In the source project the quote round cost about a week, three shops fell through, and the box was made at home
after all, with only days to spare.
**Logo box.** Some print shops decline brand-like art; respect that and print the version without the logo there.
The rules of `legal.md` still apply: a single private gift, a logo only because the user supplied or asked for it,
and inquiries show the `_preview` art.

**Sample timeline** (a two-week gift, as it went in practice; day 1 is the idea):

| day | what happens |
|-----|--------------|
| 1 | idea, cast, box size and theme words |
| 2 | model drafted, figure parts shortlisted, **parts ordered** (they take longest to arrive) |
| 3-4 | renders and box art; figure renders drawn clean |
| 5 | quote requests sent with the preview; **decision date set for day 9**; DIY net test-printed |
| 6-9 | waiting for replies; booklet built; parts arrive, colours checked, renders fixed |
| 10 | decision: shop offer or DIY |
| 11-12 | print files; copy shop prints the box sheets and the booklet |
| 13 | box cut, folded and glued; set checked against the parts list |
| 14 | buffer, then the gift |

Without a buffer like this, one late parcel or one refused print job costs the deadline. Plan the 2-3 weeks of
Phase 1 backwards from the gift date.

## More lessons from the tools

- **Never invent words.** Every name, tagline and joke on the box is the user's. Use their exact spelling and record
  it in `project.json -> texts`. A "fun" invented tagline is the quickest way to lose trust.
- **Check the parts exist before ordering.** `catalog.py check` after every model change; `NOT PRODUCED` parts must
  be swapped before the wanted list is made.
- **A wanted list needs BrickLink colours.** Without them it matches any colour and every price is wrong; that is
  why `parts.py` writes the BrickLink wanted list only with the Rebrickable key (the Pick a Brick lists need no key;
  `ordering.md`).
- **Recheck the filled bag line by line before paying.** Two quantities in an uploaded list had swapped places; only
  a line-by-line check against `parts_report.md` caught it.
- **Studs on the 20 LDU grid.** A model that "looks right" can still not click together (see `modeling.md`).
- **Keep photos private.** Photo files stay in the project's `photos/`; when Claude reads a photo, it is sent to
  Anthropic as part of the conversation; a figure shop gets them only if the user sends them, and they are never
  committed to a repository or placed in examples. Photos of other people only with their OK, or for a private surprise gift that is never posted.
- **Do not send the logo around.** The version with the logo is for printing only; shared pictures, inquiries and
  posts use the `_preview` version (`legal.md`).
- **Do not trust a "done" message from a shop.** Ask for a proof (a picture or a sample) when colours or cutting matter;
  shops convert to CMYK and colours shift a little.
- **Dates matter.** Prices and delivery times are valid on the day you checked; always write the date.
- **Say what you did not check.** "I could not find a price for the printed torso" is a good answer; a guess is not.

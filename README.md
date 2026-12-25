# Custom brick set

![From a photo to the set, its box and its booklet](docs/cafe/hero.jpg)

Ever wanted to give someone a personalized brick set? Your street, your dog, the two of you on the bench where it all
started, as a real box of bricks with instructions inside, ready to open and build.

This Claude Code skill gets you there. Describe the idea in your own words, add a few photos and talk it through. You
end up with a model made of parts you can buy, shopping lists split across shops for the lowest total price, a box
that looks like it came off a toy-shop shelf, and a building booklet to go inside. No 3D modelling or coding needed.
Just an idea, and some patience while the parts arrive in the post.

Current version: 1.0.0 (released 2026-12-25)

## What you get

- The model as an LDraw file, built in steps that turn into the booklet.
- Minifigures made from parts you can actually buy (or custom-printed ones, if you go that way).
- Order lists for BrickLink, Brick Owl and LEGO® Pick a Brick, split across shops for the lowest total price,
  shipping included.
- Box art in the style of a toy-shop box, and a box to print, cut and fold. It opens at both ends, with end flaps or
  a push tab, and comes with cut and crease lines, crop marks and a 3D preview.
- A stapled instruction booklet.
- A check of every print file before anything goes to the print shop.
- The studio, a page in your browser where you watch the set take shape while you talk.

The box gets a drawn mark and your own theme name by default, or your own logo if you want one. The skill includes
no logos.

## How it works

You and Claude go through the set together, one stage at a time: Claude asks, you answer, pick from options and say
what to change. The pictures below come from an example set, a little café with a couple and their cat, all made up
for this page. The café and the people in the photos are AI-generated; they do not exist.

**1. The idea.** You say what the set should show, in your own words, for example "us in her favourite café and her
cat stealing an ice cream". Photos of the place and of the people help a lot.

![A photo of a café next to the set made from it](docs/cafe/photo_and_model.jpg)

**2. The minifigures.** Claude reads hair, glasses, freckles and clothes from the photos and finds real parts for
each. In the studio you flip through the options and spin the figure around. When a print doesn't exist in the
right colour, Claude tells you and offers parts you can actually buy.

![Each photo next to the minifigure made from it](docs/cafe/figures.jpg)

![Choosing hair and a top in the studio's Figures tab](docs/cafe/studio_figures.gif)

**3. The model.** Claude builds the scene step by step and keeps every version, so going back is always an option. You
ask for changes the way you'd say them to a friend: "make the chairs higher", "add flowers to the window", "the cat is
levitating". After every change Claude checks that the model can really be built: no bricks stuck inside each other,
none floating in the air.

![Earlier versions of a model in the studio's Scene tab](docs/cafe/studio_scene.gif)

**4. Parts.** Claude compares prices across stores and works out which parts to buy where, so the whole order,
shipping included, costs as little as possible. Then it writes the order list for each shop and suggests swaps for
parts nobody nearby has in stock. It also catches parts that were never made in the colour you picked. For the example
café (102 pieces), the cheapest way came out as five small orders:

| Shop | Kinds of parts | Parts + shipping |
|---|---|---|
| Shop A | 28 | 202 CZK |
| Shop B | 12 | 239 CZK |
| Shop C | 4 | 190 CZK |
| Shop D | 1 | 105 CZK |
| Shop E (Germany) | 3 | 293 CZK |
| **Total** | **48** | **about 1,030 CZK (about €41)** |

Real shop names and prices change from week to week, so Claude checks them again when you are ready to order.

**5. Renders.** Pictures like the ones on a real box: the set in its own little world, close-ups of the small stories
in the scene, and a portrait of each character.

![A front render and three close-ups](docs/cafe/renders.jpg)

**6. The box.** It opens at both ends, like the boxes in the shops. Claude suggests the set name, a tagline and a
short story for the back; you pick, change or write your own. Before anything is printed, Claude checks that the
model really fits inside.

![A finished box, front and back](docs/cafe/box.jpg)

![The 3D box in the studio, turning, then with the end lids opening](docs/cafe/studio_box.gif)

The box comes in more than fifteen looks, one for each kind of box you see on toy-shop shelves: town and family
life, one set that builds three models, racing cars, big preschool bricks, adventure and fantasy worlds, dark
display boxes for grown-ups and more. Each look aims to be as professional as a real shop box while being clearly its
own: the theme name, the mark and every picture are yours, and the box is never presented as an official product.
Every box gets its own picture of the model, and the look carries on round the ends and the top. Here is the same café
in four of them:

![The café box in four looks, seen from an angle: storybook world, town corner, three builds and collector](docs/cafe/looks.jpg)

**7. The booklet.** One step per page. Small builds like a cake, a table or a figure get little boxes of their own.
Each page shows its new parts, and the full parts list goes at the back. In the studio you can spin every step in
3D.

![A whole booklet, spread by spread: the cover, the steps, the finished model and the parts list](docs/cafe/booklet.jpg)

![Paging through a booklet with each step in 3D](docs/cafe/studio_tutorial.gif)

**8. Printing.** Claude prepares the box sheet with bleed, crop marks and cut and crease lines, lays out the booklet
for stapling and tells you what to ask the print shop for. A final check goes over every file and points out
anything worth trying with the real bricks first.

![The studio's Print tab with a box sheet and the print check](docs/cafe/studio_print.jpg)

**9. Putting it together.** When the parts arrive, Claude helps you count them against the list, pack the box in the
right order and close it. Then it's ready to give.

The red square and the "More than Friends" lettering on the example box were drawn just for this page.

## The studio

![The studio's Choices tab](docs/cafe/studio.jpg)

While you work, a page stays open in your browser and keeps up with the conversation. It has six tabs:

- **Figures:** your photo next to a 3D minifigure. Flip through the suggested parts for each spot.
- **Scene:** the model in 3D next to your photo of the place. Earlier versions are one click away, and you can click
  on bricks.
- **Box:** the folded box in 3D, open or closed.
- **Tutorial:** the booklet page by page, each step in 3D.
- **Print:** exactly what goes to the print shop, with the numbers you'll need for the email.
- **Choices:** when there's a decision to make, the options sit side by side, as pictures or in 3D. Click the one
  you like.

It remembers what's on screen, so you can say "use the figure on screen" or "make the selected bricks darker".
Requests still go in the chat, not the page. Everything runs on your own computer, with nothing to install and nothing
loaded from the internet.

## Install

You need Claude Code and Python 3.10.12, 3.11.4 or newer already installed. A free Rebrickable account is optional:
it adds a ready BrickLink wanted list to the shopping lists. The skill comes packaged as a Claude Code plugin. In Claude Code, run:

```
/plugin marketplace add chlebja3/custom-brick-set-skill
/plugin install custom-brick-set@custom-brick-set
```

Then say "I want to make my own LEGO set". The first time, it asks before installing anything (a few Python
packages, the LDraw parts library and, if you like, Blender for nicer pictures) and keeps it all in one folder you
choose. `uninstall.py` removes it again. Works on Windows, macOS and Linux.

## Privacy

Your photos and project files stay in your project folder on your own computer. When Claude reads a photo, it is sent
to Anthropic as part of your conversation; a figure shop gets photos only if you send them. Use photos of other people
only with their OK, or for a private surprise gift that is never posted. Before Claude reads listings on BrickLink,
Brick Owl or Pick a Brick (in your browser or with its tools), it asks you: their terms may forbid automated reading
and your account could be banned, so the official route (you upload the list and use Easy Buy or the wishlist "Buy")
is offered as the alternative.

## No guarantees

You order, print and give the set at your own risk. Prices, stock and shop details may be out of date: check them
before you pay. The build, fit and print checks help but can miss things: check the parts list before you pay and
test-fold a paper print before the real one. Bricks and minifigure parts are small parts, not for children under 3.
The age mark on the box is decoration, not a safety rating.

## Credits and licences

- Code and guides: MIT (see `LICENSE`). The MIT licence does not cover the fonts (`skills/custom-brick-set/fonts/`,
  `web/src/fonts/`) or the third-party code in `skills/custom-brick-set/studio/assets/`, which keep their own
  licences (below), nor the images under `docs/`, which are for illustration only.
- Parts geometry comes from the LDraw Parts Library, https://www.ldraw.org, licensed under CC BY 4.0
  (https://creativecommons.org/licenses/by/4.0/; some older parts under CC BY 2.0 and CC BY 4.0). It is downloaded
  at setup time and not included here. The renders in `docs/` and `examples/park/renders/` use LDraw parts.
  LDraw™ is a trademark of the Estate of James Jessiman.
- Parts catalogue data: Rebrickable, https://rebrickable.com.
- Fonts: Liberation Sans, SIL Open Font License 1.1 (`skills/custom-brick-set/fonts/OFL.txt`); Lilita One by Juan
  Montoreano, SIL Open Font License 1.1 (`skills/custom-brick-set/fonts/LilitaOne-OFL.txt`).
- Booklet numbers: URW Gothic Demi (URW++ base35 fonts), AGPL-3.0 with the font exception
  (`skills/custom-brick-set/fonts/URW-base35-LICENSE.txt`).
- The studio page bundles three.js, Svelte, clsx (all MIT) and the Ubuntu Sans font (Ubuntu Font Licence 1.0);
  notices in `skills/custom-brick-set/studio/LICENSES.txt`.

## Trademark

LEGO®, Pick a Brick and BrickLink are trademarks of the LEGO Group of companies, which does not sponsor, authorize
or endorse this project. See the LEGO Group's
[Fair Play](https://www.lego.com/en-us/legal/notices-and-policies/fair-play) page. The box looks follow the general
style of boxes in toy shops, but the names, marks and pictures on them are this project's own drawings, not LEGO
logos or theme logos; the red square and the "More than Friends" lettering on the café boxes were drawn for this
page. A box made with this skill is a private gift: do not sell it, and do not post pictures of it with a real brand
logo on it.

## Contact

Write to <chlebikus@gmail.com>. Questions, ideas and pictures of sets you made are welcome, and so are issues
and pull requests on GitHub.

## Development

See `CLAUDE.md`.

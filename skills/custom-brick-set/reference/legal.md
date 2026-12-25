# Legal notes: trademarks, Fair Play, logos, credits

This is a plain-language summary to help you guide the user. It is not legal advice.

## Trademark notice
LEGO(R) is a trademark of the LEGO Group of companies, which does not sponsor, authorize or endorse this skill or
any set made with it. Use the name only to say that a model is built **from** LEGO bricks. Keep this sentence in
the project notes. Do not present the finished box as an official product.

## Legal line on the box (default)
Every box carries this small print (on the back or the bottom), the retail default for the "legal line": apply it,
say once in one line that you did, and let the user change it (`project.json` -> `"texts"` -> `"small_print"`):

> A one-off gift made by <maker>. Not a LEGO® product. LEGO® is a trademark of the LEGO Group, which does not
> sponsor or endorse this set.
> Warning: small parts. Not for children under 3 years.

- `<maker>` is the name the user gives for themselves (ask once, with the other texts; "us" or a first name is fine).
- **Translate the line into the box language** (`project.json` -> `"language"`), keeping its meaning; keep the
  ® marks and the name "LEGO Group" as they are.
- **Never** write "© The LEGO Group", "LEGO, the LEGO logo ... are trademarks of the LEGO Group" in the maker's
  style, a CE mark, a barcode, an item number, a safety or test claim, or any other mark or claim that suggests the
  box comes from the LEGO Group or any other company. If the user asks for one, explain why not and keep this line.

## Fair Play (the LEGO Group's rules for fans)
The LEGO Group publishes Fair Play guidelines for people who make things with or about LEGO products:
https://www.lego.com/en-us/legal/notices-and-policies/fair-play/
In short, as we understand them:
- Fan creations are welcome as long as they are made out of the person's own enjoyment, not to profit from the
  brand.
- Do not make something that looks like an official LEGO product or could confuse people about who made it.
- Do not use the LEGO logo or brand-style artwork in a way that suggests the LEGO Group is behind it.
- Read the current page yourself before relying on this summary; rules can change. If unsure, tell the user and
  suggest they read it too.

## The logo rule
- The skill **ships no logo**, and you **never add, suggest or draw a brand's logo on your own** (a toy maker's
  logo, a theme logo, a wordmark, retail trade dress). By default the brand corner holds a drawn plain mark (a
  coloured square, no lettering) and the user's own theme word; the logo slot stays empty.
- **The user's own logo file.** For a private gift the user may put a logo file of their own into the logo slot;
  you place it (`project.json` -> `"logo"`, the file in `PROJECT/art/`, never in the plugin). If the user
  explicitly asks you to get a real logo for their private gift, you may fetch it from an official source as they
  direct. Never draw or redraw a logo yourself. Either way, say once, when you place it: a box with a real logo is
  for private use only, never sold and never posted.
- **Box looks** (`box-art.md`) borrow only the layout and typical colours of current retail boxes (where a colour
  strip, the age mark or the characters go), never their artwork, theme logos, wordmarks or trade names; the user's
  own theme word and mark make the box clearly its own, never presented as an official product.
  Call the looks by their neutral names; never tell the user a look "is" a named product line.
- **The style of a set they love.** For a private gift the user may ask you to adapt any look toward the style of a
  set or franchise they love. Follow their direction for that private box, but never add real logos, wordmarks or
  franchise names on your own (only a file the user supplies or explicitly asks for), and remind them once that
  such a box must not be sold or posted.
- Print files that contain the logo are for printing only. Previews, inquiries to shops and anything else that
  might be shared use the `_preview` art with the logo slot left as a placeholder. The studio's Box tab shows the
  real art with the logo: it runs only on the user's own machine and is for their eyes; a screenshot of it is not
  for sharing.

## Private gift only
- The set is a **one-off gift or a keepsake** for the person who made it. It is **never sold**, not even at cost,
  and not offered in bulk or as a product.
- **Do not post photos or renders of the box with a logo** on social media, forums or shops. Photos of the model
  itself without a logo are the user's own choice.
- Some print shops decline brand-like art. Respect that and print the version without the logo there (the sides
  rebuilt with `"logo": null`).
- Never copy retail box art or retail instruction pages. All pictures are the user's own renders.
- **Photos of people.** Use photos of other people only with their OK, or for a private surprise gift that is
  never posted. Photo files stay in the project folder; when Claude reads a photo, it is sent to Anthropic as part
  of the conversation, and a figure shop gets them only if the user sends them.

## Credits and licences
- **LDraw parts library.** The part models used for modelling and renders come from the LDraw Parts Library, shared
  under the Creative Commons Attribution licence (CC BY 2.0/4.0): https://www.ldraw.org . The setup tool downloads
  it; credit LDraw if the user shares the model file.
- **Fonts.** The box and booklet use **Liberation Sans** (Regular and Bold), bundled in `SKILL_DIR/fonts/` under the
  **SIL Open Font License 1.1** (`OFL.txt` is next to the fonts); the theme word of play looks uses **Lilita One**,
  bundled under the same licence (`LilitaOne-OFL.txt`). It allows use in print, including a one-off box, without
  payment. Keep the licence files with the fonts.
- **Rebrickable catalog.** The parts catalog is Rebrickable's public data. Use it for checking parts only and
  credit Rebrickable if sharing results.
- **Other open tools** (Blender, Python packages) are used under their own open licences; nothing of them is
  redistributed in print files.

## What you do when asked to bend these rules
Say kindly that you can't: no copies of retail box art or instruction pages, nothing that passes the box off as an
official product, no help with selling the set. Offer the alternative, such as an original theme word and colours
chosen by the user. A logo the user supplies or explicitly asks for, or a look in the style of a set they love, on
their private gift is not bending the rules (above).

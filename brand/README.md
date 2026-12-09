# CNTXT1 brand kit

The logo, colours and type for CNTXT1. Use them to point at the kit: a README badge, a talk slide, a
post. Your own knowledge base doesn't need this folder; delete it if you like.

![CNTXT1 lockup](lockup-horizontal.svg)

## Mark

![Mark](mark.svg)

A pointy-top hexagon with softly rounded corners, on a 240 grid. Inside, a honeycomb: a cream
centre cell marked **1**, ringed by six cells that step through the purple ramp, with thin dark gaps
between them. It stands for one hub that every note links back to.

- `mark.svg`: 48 px and up.
- `mark-small.svg`: the small cut, without the drawn 1. Use it below 48 px (favicons, tabs).

## Wordmark and lockup

**CNTXT1** set in DM Sans at weight 900, tracked -0.035em, then outlined, so the files need no font.
CNTXT is ink (`#26184B`) and the 1 is the brand purple (`#6F4FB8`). On dark grounds the ink becomes
cream (`#FBF4E6`) and the 1 becomes the 300 (`#A892D8`).

| File | Use |
| :-- | :-- |
| `wordmark.svg`, `wordmark-on-dark.svg` | The name alone |
| `lockup-horizontal.svg`, `lockup-horizontal-on-dark.svg` | Mark and name together, the default |
| `social-preview.svg`, `png/social-preview.png` | GitHub social preview, 1280 × 640 |
| `png/` | PNG sizes: the mark at 16–1024 px (small cut at 16, 24 and 32), wordmarks at 600 and 1200 px wide, lockups at 800 and 1600 px wide |

Leave clear space around the lockup of at least half the mark's height. Don't recolour, stretch or
add effects: the brand is flat, with no gradients, glows or shadows.

## Colour

One hue, deep purple, tuned from Material Deep Purple, on a warm cream ground. Full ramp and roles:
`tokens.css`.

| Role | Value | On cream |
| :-- | :-- | :-- |
| Ground | `#FBF4E6` | |
| Ink (900) | `#26184B` | 14.6 : 1 |
| Muted (700) | `#4F3591` | 8.5 : 1 |
| Accent (800) | `#3B2670` | 11.3 : 1 |
| Brand (500) | `#6F4FB8` | 5.5 : 1 |

## Type

- Display: **DM Sans** 900, the wordmark and headings.
- UI: **Geist**; code and paths: **Geist Mono**.

All three are SIL OFL.

## Rebuilding

`build.py` writes every SVG and PNG here; `README.md`, `tokens.css` and `build.py` itself are
edited by hand. After a change, run this from the repo root:

```
uv run brand/build.py --font path/to/DMSans-variable.woff2
```

The font is the DM Sans variable font from Google Fonts; it is needed only to outline the type.

## Licence

The files are MIT licensed with the rest of the repo. One request: use the logo to refer to CNTXT1,
and give your own fork or project its own logo, so people can tell them apart.

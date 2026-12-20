# Binary asset provenance

The binary assets in this directory are Julian's actual files from
`accurova-abcd.zip`, committed byte-for-byte. They are the source of
truth for ABCD's footer branding and typography.

| File | Source | SHA-256 |
| --- | --- | --- |
| `accurova_icon_mask.png` | Julian's actual Accurova icon mask from `accurova-abcd.zip`; 953x953, greyscale (mode L), white glyph on black | `f6a642b4c302dfd47daa285a8c87156c2c3d1bda09813506175c76ada6cc4e22` |
| `fonts/LiberationSans-Bold.ttf` | Julian's uploaded font from `accurova-abcd.zip` | `3973aa5054fb467dd5627245d3dc82e37bf16fe075756156a570455871351582` |
| `fonts/LiberationSans-Regular.ttf` | Julian's uploaded font from `accurova-abcd.zip` | `4659bc0c58c5028dd488ec928d41d9265db43d9b669fc14ca8b0832daca7b144` |
| `fonts/LiberationSerif-Italic.ttf` | Julian's uploaded font from `accurova-abcd.zip` | `eaeaf7f2b12544ecde64290c1fa7ec403ff70fd58b313637b265400b20249242` |

Do not regenerate, redraw, or replace the icon mask from an SVG or
approximation. If the brand asset changes, replace the PNG with
Julian's supplied file and update the SHA-256 here and in
`tools/materialize_assets.py` in the same commit.

The fonts remain Liberation Sans/Serif under the SIL Open Font License
1.1; see `fonts/NOTICE.md`.

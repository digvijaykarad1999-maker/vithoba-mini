# BUFFER — the latest build, for recreating it

BUFFER is Vithoba's window onto a river road through old Maharashtrian towns, under the real sky. This is its newest
form, taken from the G9 terminal's last build (W3-27, 16 November 2026), which carries the Pi's BUFFER engine (v5.38)
plus everything the G9 added on top. The Pi (v5.42 / P-3) and the Jetson run the same engine with fewer towns and no
pan; the Jetson's own copy was not reachable (it is switched off), so if it had changes of its own, they are not here.

## What it is, as he chose it
- A car window along a wide river: the town across the water in **silhouette lighting**, a wider camera angle, each
  layer sliding at its own speed (far Sahyadris and a fort, near hills, the town behind, the river front, the roadside
  parapet with milestones), all mirrored in the river.
- **The sky follows the real clock** in Pune: the sun where it really is between today's sunrise and sunset, its
  colours by altitude, clouds, a little plane crossing once a minute; after dark the moon in its real phase, stars,
  lamps lit in the windows. Never a loop.
- **Twelve stops on the road**: Alandi, Dehu, Gadhi, Pandharpur, Paithan, Koli, Menavali, Wai, Morgaon, Jejuri, Lonar,
  Tuljapur — black-stone Hemadpanti temples with stepped shikharas, kalash and flags, deepmalas, ghats, chhatris,
  wadas in lime, indigo and ochre with teak balconies and tiled roofs, warkaris, women with brass pots, boats,
  Paithani silks drying at Paithan, Lonar's crater lake; fields, haystacks, a banyan on its ota, bullock carts between.
- Under the picture, never over it: **weather and AQI** for Pune (Open-Meteo, no key) and **headlines** (Indian
  politics, education policy, institutions; Google News RSS, no account).
- On the G9: **THE ROAD**, a player bar — play/pause the drive, the town before/after, a track of the whole road to
  click or drag, LIVE to return to where the shared clock has the road (every deck shows the same place at the same
  time). Moves are glides, never jumps.
- Drawn as **dithered pixel art** (4x4 Bayer) in a fixed Vithoba palette, small and scaled up with square pixels.

## The files (source/)
| File | What it does |
|---|---|
| `vithoba_buffer_v538.py` | the engine: palette and dither, the sky from the real sun and moon (`solar`, `sky_base`, `sky_live`, `lights`), the plane, `Geometry` and `frame()` (one picture for a clock time), `NewsFeed` (RSS headlines), `Buffer` (the Pi's F5 page). Needs numpy. |
| `vithoba_village_v538.py` | the scenery: `Landscape`, the layers, the towns of the first road, the river reflection, `scene()`. |
| `vithoba_village_w3.py` | five more towns (Dehu, Paithan, Wai, Morgaon, Lonar) and the twelve-stop `ROUTE`; adds itself on import. |
| `vithoba_river_w3.py` | the road as a player: its own time for the land (play, pause, glide to a town, LIVE) while the sky keeps real time. |
| `vithoba_pan_w3.py` | the smooth pan: each layer coloured and dithered once into a long strip, re-lit only when the light changes, then placed to the screen pixel every frame (30 fps moving, 12 still) — the land no longer hops. |
| `vithoba_roadbar_w3.py` | THE ROAD bar (pygame). |
| `vithoba_card_w3.py`, `vithoba_theme_w3.py` | the G9's card drawing and themes the road bar uses. |
| `vithoba_weather_v529.py` | Pune weather and AQI, cached, never raising into the page. |
| `render_stills.py` | draws stills with no screen: `python3 render_stills.py` (numpy + Pillow). |

The engine and scenery need only **numpy** (Pillow for saving stills). The G9 shows it with pygame; for the Mac mini's
web deck it can be redrawn in the browser (a canvas port of the same layers and dither) or rendered by the Python
server as frames — the stills in `stills/` are the reference for the look either way.

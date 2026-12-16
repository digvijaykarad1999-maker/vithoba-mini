# vithoba-mini

Vithoba on the Mac mini: the house brain and the deck in one. Build MM-8 (16 December 2026): mail.py reads new mail from every account in the Mac's Mail app (AppleScript, no passwords) and what is shared from the iPhone (POST /api/work/share), and the brain sorts each into tasks, things to read, FYI or ignore, filed by venture; it also chooses today's three by itself each morning after 7. Before that, MM-7.1 sizes and MM-7: 7 TODAY (work.py), the work page: today's three things (chosen by him or suggested by the brain), capture filed under his ventures (SDE, Vishanti Gurukul, flo101, Dimiverse; by their words, else by the brain), the plate, a focus timer that logs hours per venture (its countdown shows on every page, on the tab and on the rail), the week, and an evening review the brain writes (kept in ASK). The brain is told his ventures and today's three before every question. Before that, MM-6: 6 BUFFER is the original river road again: the G9's W3-27 engine and scenery (buffer/, unchanged; needs numpy, which the installer adds for you), drawn by the brain (river.py) and placed layer by layer in the page like the G9's smooth pan (web/river.js), with THE ROAD player, the rotating headline (BUFFER's own feeds) and Pune's weather and AQI under the picture. The original stills are in buffer/reference/. MM-5's own river (web/buffer.js) is gone. Before that, MM-4: framed scrolling lists, clearer C and 5 in the pixel font (web/fonts/VithobaPixel-600.ttf, made by tools/make_vithoba_pixel.py from Pixelify Sans, OFL). Before that, MM-3: Stone & Inlay pixel look (web/look.js, web/sky.js), the orb on every page, 5 APPS and the RAIL (the Mac's own apps beside Vithoba).

- `vithoba_mini.py` — the brain (Ollama), the memory (SQLite in ~/Vithoba/data), the house watch and the web server (port 7700, own network and Tailscale only). Standard library only; runs on macOS's Python 3.9.
- `work.py` — 7 TODAY: ventures, captures, today's three, focus sessions, the week, the review (tables items and focus in the same database).
- `web/` — the deck page (BRAIN, ASK, MEMORY, HOUSE, APPS, BUFFER, TODAY) and its fonts.
- `deck/main.swift` — Vithoba.app, the full-screen window, built on the Mac by the installer.
- `icon/` — the app icon.
- `test_vithoba_mini.py` — the tests, with a stand-in Ollama: `python3 test_vithoba_mini.py`
- `installer_template.py` + `build.py` — `python3 build.py` makes `out/install_vithoba_mini_<build>.py`, one file that tests, installs, rolls back or removes.

Change BUILD and SLUG in build.py (and BUILD in vithoba_mini.py) for each new build: MM-2, MM-3…
See VITHOBA_PROJECT_HANDOVER.md in the project for everything else.

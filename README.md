# Zibblyshop.com

The shop at https://zibblyshop.com is `index.html`. Styles and the planner catalog are in that file. Product images stay on `i.etsystatic.com`, and checkout stays on the existing Etsy listings.

## Why this file has to stay

The working shop was a direct Vercel upload, deployment `dpl_AfTFdhMBCZLKUCnRYG2TH28pmjcL`. A later Git deploy of the README-only commit `5961ea3` (`dpl_34g1G4hM7rQPMfHxvPs6AFeY7Emf` and `dpl_J6vr24ZgrPZkPqc58h3oUkA9gM3i`) replaced it, and https://zibblyshop.com returned Vercel's 404. The domain was pointed back at the upload. This file is that page, copied from the live response, so the next Git deployment serves the shop instead of an empty repo.

Do not merge a commit that removes `index.html`.

## Vercel

Project `zibblyshop` (`prj_aj2kVhExDE57yoNi3Zvu0MGczykO`) on team `nate-afcc`. Framework is Other (`framework` null). `installCommand` and `buildCommand` are null, so there is no npm install and no build. Vercel serves `index.html` from the repository root.

`vercel.json` records those settings. Its ignore command runs `python3 -m unittest tests/test_storefront.py -q`. Vercel skips a deployment when that command exits 0 and builds when it exits 1, so the command is inverted: a passing test exits 1 and a failing test exits 0. A push without the catalog does not replace the deployment that is already live.

That skip applies to a deployment of a commit that contains this `vercel.json`. It is not in effect for production until this branch is merged to `main`.

## Seasonal campaign

The homepage is the Black Friday / Cyber Monday campaign. The hero is the New Year Reset Bundle: Fitness Planner, Meal Planner, and 2027 Planner. Product cards link straight to each Etsy listing. The 12-planner bundle is not on the page. The Christmas planner listing is still in the catalog.

Two values in the `EDIT HERE` script at the top of `index.html` control the campaign:

- `BLACK_FRIDAY_PERCENT` — the store-wide Etsy discount shown in the banner. Default `30`. Change this one number to match the live sale. Listing prices on the page are not rewritten.
- `NEW_YEAR_RESET_BUNDLE_URL` — the bundle button uses this. It is `https://www.etsy.com/ca/listing/4602697564`. That string appears once.

Fitness, Meal, and 2027 link to their existing Etsy listings (`4599144707`, `4599081891`, `4599086021`). Every product card says that 25% of every sale goes to Make-A-Wish.

## Pinterest RSS

Pinterest auto-publishes new items from https://go.zibblyshop.com/pins.xml. Each item links to a product page on that domain (`/p/<slug>`). That page's "Get it on Etsy" button uses the Etsy Share & Save URL. The feed link never points at Etsy.

`scripts/build_pins_rss.py` reads `pins/manifest.json`, keeps the newest 60 pins, and writes `pins.xml`. Each `<enclosure length>` is the image file's exact byte size.

Product pages are `p/<slug>/index.html`, so `/p/<slug>` is a real path. `cleanUrls` is on, and `trailingSlash` is false, so the feed URL without a trailing slash is the one that does not redirect. `/pins.xml` is served as `application/rss+xml; charset=utf-8`.

Add a pin:

1. Save the 1000x1500 PNG as `pins/img/YYYY-MM-DD-short-name.png`.
2. Append an object to the `items` array in `pins/manifest.json`:
   - `guid`: a new id that stays stable and is never reused. The file name without `.png` is a good id.
   - `slug`: a folder that already exists under `p/`.
   - `title` and `description`: the pin text.
   - `pubDate`: UTC time, `YYYY-MM-DDTHH:MM:SSZ`. Pinterest publishes the oldest new item first.
   - `image`: the file name in `pins/img/`.
3. Run `python3 scripts/build_pins_rss.py`.
4. Commit the PNG, `pins/manifest.json`, and `pins.xml`.

In Pinterest, open Settings, then Create Pins in bulk, then Auto-publish. Connect `https://go.zibblyshop.com/pins.xml` on the claimed go.zibblyshop.com domain and choose the board.

## Daily pins

`.github/workflows/daily-pins.yml` (`daily-pins`) runs at 13:17 UTC and again at 16:17 UTC, and when started by hand. The minute is 17, not 0, because GitHub can drop a scheduled run queued at the top of the hour without recording it. The 16:17 run is the fallback. The script skips a UTC date that already has its 10 pins, so the second run does nothing when the first one committed. It uses Pillow, not a paid image API, to make 10 new 1000x1500 pins from the product photos already on the landing pages. It rotates across every product, appends them to `pins/manifest.json`, rebuilds `pins.xml` (newest 60), runs `python3 -m unittest tests/test_storefront.py -q`, and commits to `main` so Vercel redeploys.

Each feed link stays on `https://go.zibblyshop.com/p/<slug>`. That page's buy button is the product's existing Etsy Share & Save `/ca/` link, which is the only checkout. A second run on the same UTC date adds nothing.

## Check

```
python3 -m unittest tests/test_storefront.py -q
python3 -m unittest discover -s tests -q
```

The storefront test checks the 12 planners and their prices, the direct Etsy listing links, the Black Friday banner, and the New Year Reset Bundle hero. The pins test checks the RSS feed, the image byte lengths, and the product landing pages.

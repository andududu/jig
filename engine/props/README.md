# Real products

One folder a product: `product.toml` and `shape.npz`. A job names the folder and reads everything else from it; no number about the product stands in the job. `python -m unittest engine.test_props` says whether a folder is complete.

**product.toml**
- `thing`: what a person would call it ("30 mm arcade button"). `maker`, `product`, `part_number` (empty only if the maker gives none), `page` (the product on the maker's own site, not a shop's), `mass_g` (the whole product), `source` and `source_url` (where the numbers were read), `date`.
- `built`: "the maker's own file", "a scan of the real object" or "built from the maker's catalogue". Never call the last one the maker's model.
- `licence`, `credit` (what has to be said when it is shown, or empty), `may_be_shared`. Only true is allowed here. A maker's file that may not be passed on stays out of the repo, also converted or thinned; build the shape from the published measurements instead.
- `[basis]`: lists of sentences. `measured`, `maker`, `standard`, `derived`, `guess`. Whatever is guessed stands under `guess`, a short piece that fits after "Not measured:" ("how far it goes in"); the page shows it behind the small i beside the product's name. `here` (may be left out): up to three short sentences on how it differs in Jig ("The nail can't bend."). They stand first behind that i. What goes over a robot's limits doesn't belong there; the page says that under the result.
- `[use]`: the places a job needs, in metres, in the frame of the shape: where a hand holds it, what moves and along which axis, where it stands.
- `[[part]]`: `name`, `mass` in kg (they add up to `mass_g`), `colour`, `shine`, `touch` (which simple pieces belong to it). Parts that move on their own are parts of their own.

**shape.npz**, metres, z up:
- `<part>_v`, `<part>_f`: what is seen, thinned to about 5,000 triangles for the whole product. No letters, no logo.
- `touch_0`, `touch_1`, ...: the corners of convex pieces, what is touched. `touch_names`: the kind of each. `touch_volumes`: their volumes. Within 1 mm of the real shape where a hand or another thing touches it, and as few pieces as that takes. A plain cylinder, ball or box needs none: its measures stand in `[use]` and the job builds it from them.

`make.py` beside it makes `shape.npz` from the source again.

## Into a job

The button is the pattern: `engine/tasks/button.py`, `engine/test_button_real.py`.
1. The job names the folder once (`PRODUCT`), reads every measure from `[use]`, and lists it in `PRODUCTS`. `props.put` builds a loose thing in one piece, `props.fit` one part on a body of its own.
2. What the real thing can't do, the job no longer asks. The button goes in 2.25 mm and not 8, so the setting's range and its usual value changed. The real thing isn't made bigger, softer or lighter so that a robot passes.
3. What nobody has measured gets a value we chose and stands under `guess`.
4. A test holds what makes it real: its weight, where it stops, how it stands at rest.
5. Look at it: one picture at rest, one with a robot at work.
6. Count: 20 usual starts, every robot that isn't on the job's "never" list, MuJoCo 4.2.0, before and after. A robot that loses the job is named with the reason, from its readings. Moving a robot's hand is a step of its own, afterwards.

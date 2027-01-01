# YCB scans for Jig

## Licence checked 30 December 2026

The [YCB home page](https://www.ycbbenchmarks.com/) leads to [Object Models](https://www.ycbbenchmarks.com/object-models/), which links to the [download table](http://ycb-benchmarks.s3-website-us-east-1.amazonaws.com/). The [HTTPS copy](https://ycb-benchmarks.s3.amazonaws.com/index.html) gives the same terms above the object rows.

> License for the data set: Creative Commons Attribution 4.0 International (CC BY 4.0)
>
> License for the code: MIT license

The main site returned an HTTP 500 error with readable page text and links. The download table loaded normally. The Google scans are data. All ten local `LICENSE.txt` notes agree. Keep the credit and [licence link](https://creativecommons.org/licenses/by/4.0/) from [ycb.json](ycb.json) with each scan and say what changed if sharing an adaptation.

Each `google_16k` archive contains `textured.obj`, `nontextured.stl`, `texture_map.png`, `textured.mtl`, `textured.dae`, `nontextured.ply` and `kinbody.xml`. I found no licence notice inside. The JSON records the archive URL and SHA-256 of the first three files. **Same** means all three fresh files match the local copies byte for byte. The banana and drill had no local copies or licence notes, so I used their 16k links directly.

## What the papers and scans say

Calli et al., [IEEE RAM 2015, Table 2, p. 43](https://www.eng.yale.edu/grablab/pubs/calli_ram2015.pdf#page=8), gives the masses and dimensions below in the printed order. [IJRR 2017, Table 1, p. 263](https://www.eng.yale.edu/grablab/pubs/calli_ijrr2017.pdf#page=3) and [p. 264 for the drill](https://www.eng.yale.edu/grablab/pubs/calli_ijrr2017.pdf#page=4) confirms every mass and gives no dimensions.

The three scan measurements are the short and long sides of the smallest rectangle seen from above, then the height. They include handles, rims and bulging packaging. The last column flags differences over 3 mm. A dash means no such difference.

| YCB object | Local files | Mass (g) | Paper (mm) | Scan (mm) | Difference over 3 mm |
|---|---|---:|---|---|---|
| 002 Master Chef coffee can | Same | 414 | 102 × 139 | 102.2 × 102.3 × 140.2 | — |
| 003 Cracker box | Same | 411 | 60 × 158 × 210 | 71.8 × 163.9 × 213.4 | All three |
| 004 Sugar box | Same | 514 | 38 × 89 × 175 | 47.9 × 93.3 × 176.0 | Both footprint sides |
| 005 Tomato soup can | Same | 349 | 66 × 101 | 67.4 × 67.6 × 101.9 | — |
| 006 Mustard bottle | Same | 603 | 58 × 95 × 190 | 58.2 × 95.9 × 191.3 | — |
| 007 Tuna fish can | Same | 171 | 85 × 33 | 85.3 × 85.3 × 33.5 | — |
| 010 Potted meat can | Same | 370 | 50 × 97 × 82 | 57.3 × 101.5 × 83.5 | Both footprint sides |
| 011 Plastic banana | No copy | 66 | 36 × 190 | 68.8 × 197.6 × 36.7 | Length |
| 019 Pitcher base | Same | 178 | 108 × 235 | 143.9 × 149.8 × 242.4 | Width and height |
| 021 Bleach cleanser | Same | 1131 | 250 × 98 × 65 | 67.7 × 102.4 × 250.6 | Long footprint side |
| 025 Mug | Same | 118 | 80 × 82 | 93.0 × 105.3 × 81.3 | Width |
| 035 Power drill | No copy | 895 | 35 × 46 × 184 | 57.3 × 184.2 × 187.0 | See below |

For cans, pitcher and mug I read the pair as diameter and height. The paper gives no separate handle span. For the banana I compared thickness and length, leaving the width of its curve unpaired. The cleanser lists height first. The drill dimensions have no axis labels. Sorting both triples by size pairs 35 with 57.3 mm and 46 with 184.2 mm. The published numbers do not describe the full outline.

## How to use the numbers

- **Scan measurements.** Multiply the OBJ vertices in metres by 1,000. Project onto XY and try a rectangle along every edge of the convex hull, the outer boundary of the points. Keep the least area and take the full Z span for height. The banana lies flat. The drill arrives on its side (184.2 × 187.0 × 57.3 mm). Align its footprint first, stand it on the battery with the 187.0 mm axis vertical, then fit the footprint again. The STL gives the same dimensions to 0.1 mm.
- **Grasp settings.** The coffee can, cracker box and sugar box keep the published values, ranges and source wording in [the object library](../objects/), including its ICAR citation. For the rest, the JSON uses scan dimensions. A box uses both footprint sides. A cylinder uses the short side as its diameter. These spans describe the whole object. A gripper closing on a handle or the middle of a curved object can need a much smaller opening.
- **Uncertainty.** The ±2 mm and ±10 g ranges are simulation choices. The papers give no rubber fingertip measurements. [RAM p. 50](https://www.eng.yale.edu/grablab/pubs/calli_ram2015.pdf#page=15) lists friction as future work. Every grip value is a guess for dry pads based on the assumed contact material. The notes describe possible movement of contents or uneven weight. Scans show only the surface.

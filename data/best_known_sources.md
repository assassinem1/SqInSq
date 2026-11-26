# Best-known side lengths s(n) for packing n unit squares in a square, n = 1..100

Values only (no coordinates or images were downloaded or copied). Companion to `best_known.json`.

## Sources

Accessed 2026-11-25.

- Primary (values, proofs, finders): David Ellsworth, "Squares in Squares" (based on the original compiled by Erich Friedman), https://kingbird.myphotos.cc/packing/squares_in_squares.html (HTTP Last-Modified: 2026-09-24).
- Cross-check (one entry per n): triangular table view of the same site, https://kingbird.myphotos.cc/packing/squares_in_squares__triangular_table.html
- https://erich-friedman.github.io/packing/squinsqu/ (the URL named in the task) now contains only a one-line pointer saying the page is maintained by David Ellsworth at the URL above; it lists no values.
- Not consulted: the EJC Dynamic Survey DS7 PDF (older than the maintained page; several n <= 100 have records from 2024-2026 that postdate it).

## Conventions

- `value`: decimal digits exactly as printed in the source. Non-integer values are printed there with a trailing ellipsis, i.e. they are TRUNCATED (not rounded) to 14 decimals, so the stored float can be up to 1e-14 below the true side length. The only exception is n=68, printed without ellipsis (13 decimals).
- `explicit (main page)`: n appears in a figure label of the main page. Labels such as "2, 3" cover several n with one figure (remove a square).
- `implied by monotonicity`: n is not in a main-page label; value = s(m) for the smallest listed m >= n (or the next perfect square). The source states that for n <= 324 not pictured the trivial axis-aligned packing is the best known, which gives the same value ceil(sqrt(n)) in every such case here.
- `proved optimal?`: `yes` = the source says "Proved by ..." or "Trivial." (perfect squares, area bound); `unknown` = the source gives only a finder or no remark, i.e. it claims no optimality proof. The source never states that a value is non-optimal, so `no` is not used.
- Bracketed notes give the closed form or the degree of the minimal polynomial as shown in the source.

## Table

| n | value | explicit in source or implied | proved optimal? | finder / year / notes |
|---|-------|-------------------------------|-----------------|-----------------------|
| 1 | 1 | explicit (main page, label "1") | yes | trivial |
| 2 | 2 | explicit (main page, label "2, 3") | yes | proved by Frits Göbel, early 1979 |
| 3 | 2 | explicit (main page, label "2, 3") | yes | proved by Frits Göbel, early 1979 |
| 4 | 2 | explicit (main page, label "4") | yes | trivial |
| 5 | 2.70710678118654 | explicit (main page, label "5") | yes | proved by Frits Göbel, early 1979 (rigid) [s = 2 + sqrt(2)/2] |
| 6 | 3 | explicit (main page, label "6") | yes | proved by Michael Kearney and Peter Shiu, June 2001 |
| 7 | 3 | explicit (main page, label "7, 8") | yes | proved by Erich Friedman, 1999 |
| 8 | 3 | explicit (main page, label "7, 8") | yes | proved by Erich Friedman, 1999 |
| 9 | 3 | explicit (main page, label "9") | yes | trivial |
| 10 | 3.70710678118654 | explicit (main page, label "10") | yes | found by Frits Göbel, early 1979; proved by Walter Stromquist, 2003 [s = 3 + sqrt(2)/2] |
| 11 | 3.87708359002281 | explicit (main page, label "11") | unknown | found by Walter Trump, 1979 (rigid) [root of degree-8 polynomial] |
| 12 | 4 | implied by monotonicity from n=13; also explicit in triangular view | unknown | trivial (axis-aligned) packing is best known per source |
| 13 | 4 | explicit (main page, label "13") | yes | proved by Wolfram Bentz, Aug 2009 |
| 14 | 4 | explicit (main page, label "14, 15") | yes | proved by Erich Friedman, 1999 |
| 15 | 4 | explicit (main page, label "14, 15") | yes | proved by Erich Friedman, 1999 |
| 16 | 4 | perfect square (s = k); explicit in triangular view | yes | trivial |
| 17 | 4.67553009360455 | explicit (main page, label "17") | unknown | found by John Bidwell, 1998 (based on Pertti Hämäläinen, 1980) [root of degree-18 polynomial] |
| 18 | 4.82287565553229 | explicit (main page, label "18") | unknown | found by Pertti Hämäläinen, 1980 (alternative by Mats Gustafsson, 1981) [s = 7/2 + sqrt(7)/2] |
| 19 | 4.88561808316412 | explicit (main page, label "19") | unknown | found by Robert Wainwright, late 1979 (based on Charles F. Cottingham, early 1979) [s = 3 + (4/3) sqrt(2)] |
| 20 | 5 | implied by monotonicity from n=22; also explicit in triangular view | unknown | trivial (axis-aligned) packing is best known per source |
| 21 | 5 | implied by monotonicity from n=22 | unknown | trivial (axis-aligned) packing is best known per source |
| 22 | 5 | explicit (main page, label "22") | yes | proved by Wolfram Bentz, Oct 2018 |
| 23 | 5 | explicit (main page, label "23") | yes | proved by Hiroshi Nagamochi, 2005 |
| 24 | 5 | explicit (main page, label "24") | yes | proved by Erich Friedman, 1999 |
| 25 | 5 | perfect square (s = k); explicit in triangular view | yes | trivial |
| 26 | 5.62132034355964 | explicit (main page, label "26") | unknown | found by Erich Friedman, 1997 [s = 7/2 + (3/2) sqrt(2)] |
| 27 | 5.70710678118654 | explicit (main page, label "27") | unknown | found by Frits Göbel, early 1979 [s = 5 + sqrt(2)/2] |
| 28 | 5.82444461667405 | explicit (main page, label "28") | unknown | found by David Ellsworth, Dec 2025 (rigid) [root of degree-6 polynomial] |
| 29 | 5.93383346267692 | explicit (main page, label "29") | unknown | found by Thomas Schadt, Dec 2025; optimized by David Ellsworth, Dec 2025 |
| 30 | 6 | implied by monotonicity from n=33; also explicit in triangular view | unknown | trivial (axis-aligned) packing is best known per source |
| 31 | 6 | implied by monotonicity from n=33 | unknown | trivial (axis-aligned) packing is best known per source |
| 32 | 6 | implied by monotonicity from n=33 | unknown | trivial (axis-aligned) packing is best known per source |
| 33 | 6 | explicit (main page, label "33") | yes | proved by Wolfram Bentz, Oct 2018 |
| 34 | 6 | explicit (main page, label "34") | yes | proved by Hiroshi Nagamochi, 2005 |
| 35 | 6 | explicit (main page, label "35") | yes | proved by Erich Friedman, 1999 |
| 36 | 6 | perfect square (s = k); explicit in triangular view | yes | trivial |
| 37 | 6.59861960924436 | explicit (main page, label "37") | unknown | found by David W. Cantrell, Sep 2002 (improves Evert Stenlund, early 1980) [root of degree-8 polynomial] |
| 38 | 6.70710678118654 | explicit (main page, label "38") | unknown | found by Frits Göbel, early 1979 [s = 6 + sqrt(2)/2] |
| 39 | 6.81072208306864 | explicit (main page, label "39") | unknown | found by Thomas Schadt, Jan 2026; refined/optimized by David Ellsworth, Jan 2026 [root of degree-5 polynomial] |
| 40 | 6.82842712474619 | explicit (main page, label "40") | unknown | found by Frits Göbel, early 1979 (rigid) [s = 4 + 2 sqrt(2)] |
| 41 | 6.92669309446880 | explicit (main page, label "41") | unknown | found by Thomas Schadt, Dec 2025; refined/optimized by David Ellsworth, Jan 2026 [root of degree-42 polynomial] |
| 42 | 7 | implied by monotonicity from n=46; also explicit in triangular view | unknown | trivial (axis-aligned) packing is best known per source |
| 43 | 7 | implied by monotonicity from n=46 | unknown | trivial (axis-aligned) packing is best known per source |
| 44 | 7 | implied by monotonicity from n=46 | unknown | trivial (axis-aligned) packing is best known per source |
| 45 | 7 | implied by monotonicity from n=46 | unknown | trivial (axis-aligned) packing is best known per source |
| 46 | 7 | explicit (main page, label "46") | yes | proved by Wolfram Bentz, Aug 2009 |
| 47 | 7 | explicit (main page, label "47, 48") | yes | proved by Hiroshi Nagamochi, 2005 |
| 48 | 7 | explicit (main page, label "47, 48") | yes | proved by Hiroshi Nagamochi, 2005 |
| 49 | 7 | perfect square (s = k); explicit in triangular view | yes | trivial |
| 50 | 7.57142857142857 | explicit (main page, label "50") | unknown | found by Thomas Schadt, Dec 2025; optimized by David Ellsworth [s = 7 + 4/7] |
| 51 | 7.70079923541701 | explicit (main page, label "51") | unknown | found by Thomas Schadt, Jan 2026; optimized by David Ellsworth, Feb 2026 [root of degree-12 polynomial] |
| 52 | 7.70710678118654 | explicit (main page, label "52") | unknown | found by Frits Göbel, early 1979 [s = 7 + sqrt(2)/2] |
| 53 | 7.82287565553229 | explicit (main page, label "53") | unknown | found by David W. Cantrell, Sep 2002; improved by Cantrell, Dec 2024; improved/optimized by David Ellsworth, Feb 2026 [s = 13/2 + sqrt(7)/2] |
| 54 | 7.84666719284348 | explicit (main page, label "54") | unknown | found by David W. Cantrell, Oct 2005; improved by Joe DeVincentis, Apr 2014 [s = 7 - sqrt(2)/2 + sqrt(1 + sqrt(2))] |
| 55 | 7.94577100750391 | explicit (main page, label "55") | unknown | found by Thomas Schadt, Jan 2026; improved/optimized by David Ellsworth, Feb 2026 |
| 56 | 8 | implied by monotonicity from n=62; also explicit in triangular view | unknown | trivial (axis-aligned) packing is best known per source |
| 57 | 8 | implied by monotonicity from n=62 | unknown | trivial (axis-aligned) packing is best known per source |
| 58 | 8 | implied by monotonicity from n=62 | unknown | trivial (axis-aligned) packing is best known per source |
| 59 | 8 | implied by monotonicity from n=62 | unknown | trivial (axis-aligned) packing is best known per source |
| 60 | 8 | implied by monotonicity from n=62 | unknown | trivial (axis-aligned) packing is best known per source |
| 61 | 8 | implied by monotonicity from n=62 | unknown | trivial (axis-aligned) packing is best known per source |
| 62 | 8 | explicit (main page, label "62, 63") | yes | proved by Hiroshi Nagamochi, 2005 |
| 63 | 8 | explicit (main page, label "62, 63") | yes | proved by Hiroshi Nagamochi, 2005 |
| 64 | 8 | perfect square (s = k); explicit in triangular view | yes | trivial |
| 65 | 8.53553390593273 | explicit (main page, label "65") | unknown | found by Frits Göbel, early 1979 [s = 5 + (5/2) sqrt(2)] |
| 66 | 8.65685424949238 | explicit (main page, label "66") | unknown | found by Evert Stenlund, early 1980 [s = 3 + 4 sqrt(2)] |
| 67 | 8.70710678118654 | explicit (main page, label "67") | unknown | found by Evert Stenlund, early 1980 (extends Göbel's s(52)) [s = 8 + sqrt(2)/2] |
| 68 | 8.7987961402601 | explicit (main page, label "68") | unknown | found by Sigvart Brendberg, Jun 2023; improved by Thomas Schadt (Dec 2025), Joost de Winter (Aug 2026), Allen Chang, Ruilin Wang, Jake Loyd (all Sep 2026); source: not yet analytically optimized |
| 69 | 8.82719465572973 | explicit (main page, label "69") | unknown | found by Maurizio Morandi, Jun 2010; improved by David W. Cantrell (Aug 2023), hmbelvedere (Jul 2026); optimized by David Ellsworth, Sep 2026 [root of degree-38 polynomial] |
| 70 | 8.88166675700900 | explicit (main page, label "70") | unknown | found by Joe DeVincentis, Apr 2014 [root of degree-4 polynomial] |
| 71 | 8.94407155757031 | explicit (main page, label "71") | unknown | found by Thomas Schadt, Dec 2025 (improves Cantrell, Oct 2005); optimized by David Ellsworth, Jan 2026 |
| 72 | 9 | implied by monotonicity from n=79; also explicit in triangular view | unknown | trivial (axis-aligned) packing is best known per source |
| 73 | 9 | implied by monotonicity from n=79 | unknown | trivial (axis-aligned) packing is best known per source |
| 74 | 9 | implied by monotonicity from n=79 | unknown | trivial (axis-aligned) packing is best known per source |
| 75 | 9 | implied by monotonicity from n=79 | unknown | trivial (axis-aligned) packing is best known per source |
| 76 | 9 | implied by monotonicity from n=79 | unknown | trivial (axis-aligned) packing is best known per source |
| 77 | 9 | implied by monotonicity from n=79 | unknown | trivial (axis-aligned) packing is best known per source |
| 78 | 9 | implied by monotonicity from n=79 | unknown | trivial (axis-aligned) packing is best known per source |
| 79 | 9 | explicit (main page, label "79, 80") | yes | proved by Hiroshi Nagamochi, 2005 |
| 80 | 9 | explicit (main page, label "79, 80") | yes | proved by Hiroshi Nagamochi, 2005 |
| 81 | 9 | perfect square (s = k); explicit in triangular view | yes | trivial |
| 82 | 9.53553390593273 | explicit (main page, label "82") | unknown | found by Frits Göbel, early 1979 [s = 6 + (5/2) sqrt(2)] |
| 83 | 9.63475764863108 | explicit (main page, label "83") | unknown | found by Károly Hajba, Sep 2024; improved by David W. Cantrell (Nov 2024), Allen Chang (Sep 2026); optimized by David Ellsworth, Sep 2026 [root of degree-672 polynomial] |
| 84 | 9.70710678118654 | explicit (main page, label "84") | unknown | found by Evert Stenlund, early 1980 (extends Göbel's s(52)) [s = 9 + sqrt(2)/2] |
| 85 | 9.74264068711928 | explicit (main page, label "85") | unknown | found by Erich Friedman, 1997 [s = 11/2 + 3 sqrt(2)] |
| 86 | 9.82287565553229 | explicit (main page, label "86") | unknown | found by Erich Friedman, 1997 [s = 17/2 + sqrt(7)/2] |
| 87 | 9.83881526994826 | explicit (main page, label "87") | unknown | found by David Ellsworth, Dec 2024; improved by David W. Cantrell (Jan 2025), Ellsworth (Feb 2026), Allen Chang (Sep 2026) [root of degree-41 polynomial] |
| 88 | 9.88815305375857 | explicit (main page, label "88") | unknown | found by David Ellsworth, Nov 2024; improved independently by Cantrell and Ellsworth, Jan 2025; source: improvement by Thomas Schadt pending [root of degree-20 polynomial] |
| 89 | 9.94974746830583 | explicit (main page, label "89") | unknown | found by Evert Stenlund, early 1980 (continues a Göbel pattern) [s = 5 + (7/2) sqrt(2)] |
| 90 | 10 | implied by monotonicity from n=98; also explicit in triangular view | unknown | trivial (axis-aligned) packing is best known per source |
| 91 | 10 | implied by monotonicity from n=98 | unknown | trivial (axis-aligned) packing is best known per source |
| 92 | 10 | implied by monotonicity from n=98 | unknown | trivial (axis-aligned) packing is best known per source |
| 93 | 10 | implied by monotonicity from n=98 | unknown | trivial (axis-aligned) packing is best known per source |
| 94 | 10 | implied by monotonicity from n=98 | unknown | trivial (axis-aligned) packing is best known per source |
| 95 | 10 | implied by monotonicity from n=98 | unknown | trivial (axis-aligned) packing is best known per source |
| 96 | 10 | implied by monotonicity from n=98 | unknown | trivial (axis-aligned) packing is best known per source |
| 97 | 10 | implied by monotonicity from n=98 | unknown | trivial (axis-aligned) packing is best known per source |
| 98 | 10 | explicit (main page, label "98, 99") | yes | proved by Hiroshi Nagamochi, 2005 |
| 99 | 10 | explicit (main page, label "98, 99") | yes | proved by Hiroshi Nagamochi, 2005 |
| 100 | 10 | perfect square (s = k); explicit in triangular view | yes | trivial |

## Summary and checks (computed when this file was generated)

- Entries: 100 (n = 1..100). Explicit in a main-page label: 62; of these with a non-integer (non-trivial, tilted-packing) value: 36; implied/unpictured: 38.
- n with a non-integer value: 5, 10, 11, 17, 18, 19, 26, 27, 28, 29, 37, 38, 39, 40, 41, 50, 51, 52, 53, 54, 55, 65, 66, 67, 68, 69, 70, 71, 82, 83, 84, 85, 86, 87, 88, 89.
- Checks passed: values non-decreasing in n; sqrt(n) <= value <= ceil(sqrt(n)); s(k^2) = k; s(2) = s(3) = 2; s(5) = 2 + 1/sqrt(2) to 1e-13; all 20 printed closed forms agree with the printed digits (truncation only); main page and triangular view agree on all 62 listed values and on the 14 extra n the triangular view lists (12, 16, 20, 25, 30, 36, 42, 49, 56, 64, 72, 81, 90, 100).
- Sum over n = 1..100 of (value/sqrt(n) - 1) = 6.304593642847.

## Things I was unsure about

- The task named Friedman's page; its content has moved to Ellsworth's page, which is newer than DS7 and includes many 2024-2026 records (n = 28, 29, 39, 41, 50, 51, 53, 55, 68, 69, 71, 83, 87, 88). These are the current best-known values but differ from the values in older copies of the survey.
- n=68, 29, 55, 71: the source gives only a numerical value (no closed form / polynomial); n=68 is flagged "Not yet analytically optimized", so its last digits may still change.
- n=88: the source says an improvement by Thomas Schadt is pending; the value here is the one currently printed.
- n=12, 20, 30, 42, 56, 72, 90 (n = k^2 - k): value k is the trivial packing; the source gives no proof remark, so optimality is marked unknown.
- Unpictured n (e.g. 21, 31, 32, 43-45, 57-61, 73-78, 91-97): no per-n statement in the source beyond the general sentence that the trivial packing is the best known; marked unknown.
- No value is marked "unconfirmed": every value was read from the source page and cross-checked against the triangular view; nothing was filled in from memory.

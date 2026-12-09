# Handover: apparatus entries for text the edition does not have ("addition columns")

Paste this into Claude Code, started in your clone of `sushrutaproject/saktumiva2-editor`.

---

## The task

Let the editor make an apparatus entry for text that one or more witnesses have and the edition
lacks, in the middle of a passage, **with no lemma**: "add. *ekaikaṃ … api* A". At present such text
can only be hung on a neighbouring word of the edition.

Not started. Dominik is using the workaround below and wants to talk to Charles Li (author of
Saktumiva, `chchch/saktumiva`) about the Saktumiva side first. **Ask Dominik what came of that
conversation before designing anything**: it decides whether this is a patch of ours or an
upstream feature.

## The case that raised it (9 Dec 2026)

Suśrutasaṃhitā, Kalpasthāna 1. The edition (siglum NE) has 71cd and 72cd; the vulgate (A) has a
half-verse 72ab between them, which NE lacks. With 0.8.6 Dominik merged 71cd + 72ab + 72cd into one
passage, `SS.5.1.71cd`:

    NE  kapitthameṣaśṛṅgābhyām puṣpam bhallātakasya ca
        śophaḥ svāpas tathā srāvaḥ pādayoḥ sphoṭajanma ca |
    A   … puṣpaṃ bhallātakasya vā || ekaikaṃ kārayet puṣpaṃ bandhūkāṅkoṭayor api | śophaḥ srāvas …

In **Correct alignment**, A's *ekaikaṃ … api |* sat in the column of NE's *śo* (of *śophaḥ*), and
there was no way to give it a column of its own.

Before the merge, 72ab was a passage that the edition left empty. The PDF export already handles
that case (see below); it is the place *inside* a passage that has no solution.

Mind the wording: the edition omits and A adds. The entry is "add. A", not "om. A".

## Why it cannot be done now (all checked 9 Dec 2026, at 0.8.7)

- **Saktumiva folds such columns away.** `cleanupGroups()` in
  `src/saktumiva_editor/app/saktumiva/lib/apparatus.mjs` (l. 42–75; submodule at `d225f11`) takes
  every `<w>` of the base row whose text (or `lemma`) is empty and appends its cells, in every row,
  to the previous `<w>` (to the next one if there is none). It is called from `makeApp()` (l. ~995),
  **only when `opts.mergerdgs` is set** (the "merge groups" apparatus setting, on in the fixtures'
  `editor.config.json`).
- **The corrector enforces the same rule**, so that the columns shown are what the apparatus will
  say. `src/saktumiva_editor/app/aligner.mjs`, class `AlignMatrix`:
  - `_tidy()` throws "every column must keep some text of the edition; use “join” instead" for any
    group without base text, except the first and the last.
  - `cutPoints(g)` offers a split only before a base syllable that has base text before it, and
    `split(g, k)` refuses unless both halves have base text (`hasBase`).
  - `shift(s, g, dir)` moves one syllable of one witness into the neighbouring group; it can never
    make a new group.
  - Groups are `<cl>` elements in the alignment file, columns are `<w n="…">`; `toXML()` writes them.
- The corrector's UI is in `main.mjs` l. ~1432–1512 (`AL`, the buttons with `data-op` merge / split /
  shift).

## What already exists and can be reused

- **PDF export, empty lemma.** `pdfexport.py`, `Converter.app()` (l. ~105–150): when the `<lem>` has
  no text, `empty` is true, each reading is printed with `\add` ("add."), and the footnote is
  `\Afootnote[nosep]`. So an `<app>` with an empty `<lem>` should already typeset. Not tried with a
  real one in the middle of a line.
- **PDF export, a passage the edition leaves empty.** `pdfexport.py` l. ~307–315: the witnesses'
  text is noted on the next passage with the lemma `\inserted` ("inserted before verse").
- **Our patches to Saktumiva** are regex replacements in `src/saktumiva_editor/saktumiva-patches.json`
  (one so far, `opts.equivalent` in `lib/apparatus.mjs`), applied by `patches.py`. The JS tests check
  that every patch still applies after a submodule update, and `release.yml` greps the served file
  for the patch. A second patch would go the same way.

## Open questions — find out before coding

1. **Does Saktumiva produce an `<app>` with an empty `<lem>` at all?** With `mergerdgs` off,
   `cleanupGroups()` is not called. Collate the case above that way and look at the `<app>`: is
   there one for the base-less group, what is its `loc`, is it sound? This is the cheapest
   experiment and decides how big the Saktumiva patch is.
2. **How is the place of such an entry recorded?** On screen every `<app>` carries
   `loc="start,end"`, letter counts into the edition's text, turned into a range by
   `rangeFromCoords()` (`main.mjs` l. ~659). An addition has start = end: check that the highlight,
   the click on an entry and `appKey` survive an empty range.
3. **How should a column be marked as a deliberate addition**, so that it is kept while accidental
   base-less columns are still folded? First idea: `<cl type="addition">` in the alignment file,
   written by `toXML()`, and a patch that makes `cleanupGroups()` skip `<w>` inside such a `<cl>`.
   Charles Li may prefer another way; ask Dominik.
4. **Fresh collations.** A hand-corrected alignment is replaced when the text changes. Addition
   columns live only in the corrected file, like every other correction; nothing new is needed, but
   say so in the documentation.

## Sketch of the work, if it is a patch of ours

1. `aligner.mjs`: an operation that makes a base-less group out of a run of one witness's syllables
   (and lets other witnesses' syllables be shifted into it); `_tidy()` allows a base-less group that
   is marked; `toXML()` and the constructor write and read the mark; `cutPoints` / `split` unchanged.
2. `saktumiva-patches.json`: keep marked groups out of `cleanupGroups()` (and out of `mergeGroups()`
   if that joins them too: check).
3. `main.mjs`: a button in the corrector; in the apparatus below the text, an entry with no lemma
   shown as "add. … A" (`renderApp`).
4. `pdfexport.py`: probably nothing; add a test with an empty `<lem>` inside a verse line.
5. Tests: `tests/js/` has none for `AlignMatrix` operations yet (only `alignedParts` in
   `restructure.test.mjs`); add them. A golden file for one passage with an addition column.
6. README, tutorial ("Correct alignment"), CHANGELOG, version.

## The smaller alternative

Keep the rule and only remove the tedium of the workaround: a button that moves a whole run of a
witness's syllables into the neighbouring column at once. `AlignMatrix.shift()` in a loop; no change
to Saktumiva, to the alignment file or to the apparatus.

## The workaround in use

1. Split the column before the edition's *ca*, so that *ca* (with A's *vā ||*) is a column of its own.
2. With ‹ on A's row, move A's syllables from the *śo* column back into the *ca* column, one click a
   syllable, until only *śophaḥ* is left.
3. Join the *śo* column with the next, so that *śophaḥ svāpas* is one entry.

Result: *ca* ] *vā || ekaikaṃ kārayet puṣpaṃ bandhūkāṅkoṭayor api |* A.

## Practical notes for this machine

- The JS tests need Node 22 (CI uses it); this machine has Node 18, on which jsdom 31 does not load.
  `pytest` is not installed either. Both suites run on GitHub on every push.
- A module of `app/` can be tried in headless Chromium with the Playwright of pipx
  (`~/.local/share/pipx/venvs/playwright/bin/python`), serving `src/saktumiva_editor/app` over HTTP.
- `python3` with `sys.path` set to `src` runs `pdfexport.to_latex()` and `typeset()`; XeLaTeX is
  installed (TeX Live 2026).
- `node --test` from the repository root also picks up stray copies under `.claude/worktrees/`;
  run `node --test tests/js/` instead.
- GitHub's macOS runners were short on 9 Dec 2026: the release of 0.8.7 needed several reruns
  (`gh run rerun <id> --failed`); the release workflow adds files to an existing release.

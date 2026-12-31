# Changelog

## 0.20.2 (30 December 2026)

* **Translation**: the numbering of Cikitsāsthāna 5 has been compared with the edition. `\enquote` prints quotation marks.

## 0.20.1 (30 December 2026)

* **Translation**: the editor now reads the list of starred chapters from `_data/sthanas.yml` in the project, so that a star
  there is enough to show the translation of a chapter. No restart is needed: come back to the editor window. For a
  chapter whose numbering has not been compared with that of the edition, the window says so.

## 0.20.0 (30 December 2026)

* **Translation** (a trial): if the edition has a translation written in LaTeX, **Translation** in the top bar (or the
  T key) shows the translation of the open passage, with its footnotes, in a window that can be moved and resized and
  that follows you from passage to passage. The LaTeX files are only read, never changed. For now it covers the
  chapters of the Suśrutasaṃhitā that are starred on the edition's website.

## 0.19.1 (30 December 2026)

The release 0.19.0 went out without the programs; this one takes its place.

* **Dictionary**: select a word in the text, the witnesses or the apparatus and press **Look up in MW** (or the L key) to
  read its entry in Monier-Williams's *Sanskrit-English Dictionary* (1899), in a window that can be moved and resized.
  **Dictionary** in the top bar opens the same window for a word you type, in IAST or Devanagari. The editor finds the headword
  of most inflected words (*vāyuḥ*, *bhagavantam*, *gacchanti*) and offers other possibilities beside it; of a
  compound, select the part you want. The dictionary is downloaded once, the first time it is used (about 11 MB,
  about 50 MB on the disk), from the Cologne Digital Sanskrit Dictionaries' files on GitHub.

## 0.18.1 (30 December 2026)

* **Saktumiva library updated** (to 44bee52): the guide tree, which decides the order in which the witnesses are
  aligned, is worked out by a new version of the Patristic library. A passage that is collated afresh may therefore
  list its witnesses and variants in another order, and in some passages a few syllables are aligned differently; the
  witnesses' text is the same. Stored alignments, corrected by hand or not, are used as they are.

## 0.18.0 (29 December 2026)

* **Apparatus: identical readings are no longer listed**: a reading with the same letters as the lemma was given as a
  "minor" reading if the witness had so much as a line break, a page break, a caesura, a space or a punctuation sign
  there. Such readings are now left out, in the apparatus panel and in the published edition; the breaks are recorded
  in the transcriptions. Minor readings that differ from one another only in this way are given once, with all their
  witnesses. The apparatus in a published file changes when the section is next published.
* **Apparatus: the marks in a reading can be seen**: the panel showed only the letters of a reading, so that one with
  a gap or an unclear letter looked the same as the lemma. It now shows `(unclear)`, `[…]` for a gap, `¿sic?`,
  `[expansion]`, `⟨supplied⟩` and `{surplus}`, much as the published page does; the tooltip gives the size of a gap
  and the reason. A reading that consists only of a gap is shown as `[…]`, no longer as *om.*

## 0.17.0 (23 December 2026)

* **Correct alignment: move several syllables at once**: a long stretch of one witness's text that stands in the
  wrong column (a half-verse that the edition lacks, say) no longer has to be moved one syllable at a time. Click a
  syllable of the witness to mark it: **‹** then moves everything up to and including it into the previous column,
  **›** moves it and everything after it into the next one. With the pointer on **‹** or **›** you see what will
  move. It is one step for **Undo**. Without a marked syllable, **‹ ›** move one syllable, as before; clicking the
  marked syllable again, or Esc, takes the mark away.
* **Saktumiva library updated** (to 21fd931): the distances between witnesses, which decide the order in which they are
  aligned, are calculated differently. A passage that is collated afresh may therefore list its witnesses in another
  order, and in some passages the words are divided between the variants differently; the witnesses' text is
  the same. Stored alignments, corrected by hand or not, are used as they are.
* Also from Saktumiva: text marked as transposed (`<supplied corresp="#…">` pointing to a `<surplus>`) is collated
  where it belongs; and where the edition has no text, the apparatus writes the empty lemma as `<lem wit="#N"/>`,
  no longer as a `<lem>` holding only a line break.

## 0.16.0 (20 December 2026)

* **The working file is now called …_working.xml**: the file you edit used to end in `_new`, beside the published
  file with the plain name, which did not say which was which. Working files are now named `…_working.xml`
  (`provisional-edition_sarirasthana_working.xml`), and the published file keeps the plain name
  (`provisional-edition_sarirasthana.xml`), so its address on the website does not change. When you open a section
  whose working file has the old name, the editor asks whether to rename it: it renames the file with git (its
  history goes with it, and **File → History** follows it across the rename) and changes `editor.config.json` and
  the alignment files to the new name, in one commit. Nothing is renamed while there are unsaved changes, or if a
  file with the new name is already there. **Not now** asks again next time; **Keep the old name** does not, and
  **Settings → Files** still offers the rename.
* **Publish to the plain name**: for a working file named `…_working.xml` with no **Publish to** set, Publish now
  writes the same name without `_working`, instead of `…_working_with-apparatus.xml` (unless a file of another
  kind already has that name, or the section has published to the old name before). Other working files publish
  as before.

## 0.15.0 (20 December 2026)

* **Publish: GitHub repository required**: the published edition goes on the web from GitHub (GitHub Pages), so
  Publish needs the XML files of the section to be in a git repository connected to a repository on GitHub (a
  remote on github.com). The editor now looks for one when it starts and each time the Publish dialog opens.
  Where there is none, the dialog says so at the top, with the reason (no git repository, or no GitHub remote)
  and a link to the part of the tutorial that shows how to make one, and **Publish** is greyed out, with "GitHub
  repository required" as its tooltip; the File menu's tooltip says so too. A repository connected meanwhile is
  found the next time the dialog opens.
* **PDF: TeX installation required**: the PDF of a chapter is typeset with XeLaTeX, which is part of a TeX
  installation (TeX Live, MiKTeX or MacTeX). The editor now looks for it when it starts and each time the PDF
  dialog opens. Where there is none, the dialog says so at the top, and **Make PDF** is greyed out, with "TeX
  installation required" as its tooltip; **LaTeX source** still saves a zip file to typeset elsewhere (on Overleaf,
  say). TeX installed while the editor is open is found the next time the dialog opens. The editor also looks in
  the places where TeX Live, MiKTeX and MacTeX install XeLaTeX, so it is found even where it is not on the PATH.

## 0.14.0 (19 December 2026)

* **The image window is resized at any edge**: the window with the manuscript image can now be made larger or
  smaller by dragging any of its four edges or corners, not only the lower right corner.
* **The image zooms in fully again**: how far the image could be enlarged depended on the size of its window, so
  in the movable window (and in the column beside the witnesses) a large photograph could not even be shown at
  its own resolution. Now it zooms in, in any window, until one pixel of the photograph is four on the screen.
* **Stemma**: labelled inner nodes of a stemma codicum (α, β, ν: lost exemplars) are no longer reported as
  "Not a witness of this section"; only the sigla at the leaves are checked against the witnesses.

## 0.13.0 (18 December 2026)

* **The manuscript image in a window you can move**: **Enlarge** in the image's title bar (or the image viewer's
  own full-page button, which used to fill the whole screen) now shows the image in a large window of its own over
  the editing screen. Drag it by its title bar to wherever it leaves the text in view, and drag its lower right
  corner to make it larger or smaller; the image inside is zoomed and moved as before. **Dock** puts it back
  beside the witnesses. The window opens where it was last left, and stays when the witnesses column is hidden.

## 0.12.0 (17 December 2026)

* **A File menu in the top bar**: Publish, History, PDF of this chapter and NEXUS for SplitsTree are now items of
  one **File** menu, where the bar had two buttons and the Data export menu. The bar is shorter, which helps on a
  narrow laptop screen; everything works as before.
* **Releases no longer wait for macOS**: GitHub is often short of macOS machines, which held releases up for
  hours. A release is now published as soon as the Linux and Windows programs are ready, and the macOS program
  is added to it (with its checksum and attestation) when it has been built. Until then, *Check for updates* on
  a Mac says that the macOS program may follow. The tests on pull requests use one macOS machine, not two.

## 0.11.0 (17 December 2026)

* **Questions have named buttons**: the five questions that used the browser's OK and Cancel now say what each
  button does. When a text change no longer fits a hand-corrected alignment, Save asks **Replace with a fresh
  collation**, **Keep my corrected alignment** or **Do not save yet** (before: OK meant replace and Cancel meant
  keep, and there was no way to back out of the save). Likewise for removing words from the text (“omit”),
  deleting a note, correcting a witness whose alignment was corrected by hand, and saving notes that point
  nowhere. The cautious answer comes first, so Enter never removes or replaces anything; Esc puts the question
  away with nothing decided.
* **Saving**: a passage saved while the editor was still collating it could be left with its old alignment file
  (for a hand-corrected alignment: the corrected file stayed although you had chosen a fresh collation). The
  collation finished while the save was on its way and took the passage off the list of alignment files still
  to write. The file is now always written once the collation is ready.
* **Inside the program** (nothing changes in use): the editing screen's main program file, `main.mjs`, has given
  up its most self-contained parts to files of their own: `publish.mjs` (Publish), `settings.mjs` (Settings and
  History), `dataexport.mjs` (Stemma, NEXUS, PDF) and `help.mjs`, with the shared state and helpers in
  `core.mjs`. The code moved is unchanged. `main.mjs` is down from 2,900 lines to 2,270.
* **Unsaved changes show in the browser tab**: the tab's title begins with ● while there are unsaved changes, so
  it shows when the tab is behind others.

## 0.10.0 (17 December 2026)

* **Unsaved changes are kept safe**: while there are unsaved changes, the editor keeps a recovery copy of them
  with its own files (not in the project, so nothing for git or Dropbox), brought up to date every few
  seconds. After a browser crash, a closed window or a computer that lost the tab, the editor names the
  changes when the section is next opened and asks: **Restore them** or **Discard them**. Restored changes
  are unsaved changes like any others; one Undo takes them away again. Before, they were lost. Text still
  being typed in a passage is part of the copy only after Done.
* **Saving**: when the file has changed on disk, the save is refused as before, but instead of “reload the
  page” (which lost the changes) the editor now offers **Save my version as a copy**: the edition as you have
  it is written beside the file as `….unsaved-<date and time>.xml`, not in git, to compare with the new file.
  The same is offered for a recovery copy that belongs to an older version of the file.
* **Security**: the editor's server now refuses requests that come from a page of another website (the
  browser's `Sec-Fetch-Site` says so), so such a page cannot read the project's files; and XeLaTeX is
  started with `-no-shell-escape`, so a PDF export cannot run programs whatever the computer's TeX settings.
  No hole was known; both are precautions.
* **Releases can be checked**: each release now carries `SHA256SUMS.txt` and a GitHub build attestation
  (README, “Checking a download”). In the release workflow only the publishing step may write to the
  repository, and the PyInstaller version is fixed in `packaging/requirements-build.txt`.

## 0.9.0 (16 December 2026)

* **Saving and git**: when git refuses a commit (a lock file left behind, another git program busy in the
  repository), the file is still saved, but the editor now says in red that it is not in git, and the status
  line reads “Saved, but not committed to git” until a later commit succeeds. Before, it said only “Saved”,
  and Merge and Split pointed to a commit that did not exist.
* **Saving**: a file changed on disk while the editor had it open is now recognised by its content, not only
  by its time stamp. A change that kept the old time stamp (a version restored in Dropbox, a copy made with
  `cp -p` or rsync) was overwritten without warning. A file that was only touched, with the same content, can
  still be saved over.
* **Merge and Split**: the edition and the witness files are written all together or not at all. If one
  file could not be replaced (disk full, file locked), the files already replaced are put back as they were,
  and no `.saving` files are left behind. Before, some files could carry the new `xml:id`s and others the old.
* **Saving**: a file keeps its permissions when it is saved; before, an executable file lost that mark,
  which git recorded as a change.
* The editor now needs **Python 3.11** or later: Python 3.10 has had no security fixes since October 2026.
  The tests run on Python 3.11 and 3.14, and the browser tests of Merge, Split and Settings now run on
  GitHub with the others.
* **Publish**: the XSLT polyfill `<script>` now goes inside `<teiHeader><xenoData>`, after `</fileDesc>`, instead of
  directly under `<TEI>`, where it made the file fail TEI validation. A script already at the old place is moved.

## 0.8.10 (13 December 2026)

* **Publish**: the published edition loaded the XSLT polyfill from `./lib/js/`, but `lib/` is one folder above
  the edition, so in browsers without built-in XSLT the `.xml` page stayed blank. The script is now loaded from
  `../lib/js/xslt-polyfill.min.js`. **publishPolyfill** in `editor.config.json` may also be set to another path.
  Editions published with an earlier version should be published again.

## 0.8.9 (12 December 2026)

* **PDF of this chapter**: under Page, the number of the first page can be given, and the page numbers can
  alternate (1, 3, 5 …, or 2, 4, 6 … from an even first page) instead of running on: the pages of one side of a
  book that has the translation on the facing pages. All pages are then left-hand or all right-hand pages, with
  the same running head. The chapter begins on the first page even where that is a left-hand page. In
  saktumiva-edition.sty these are `\EdFirstPage` and `\EdPageStep` (1, or 2 for alternating numbers).

## 0.8.8 (10 December 2026)

* **A verse in several passages**: two passages cannot be merged when a witness has other text between them.
  They can be kept apart and still be one verse: put an `<lg>` without an `xml:id` around them in the edition,
  as in `<lg n="26"><lg xml:id="SS.6.64.21b">…</lg><lg xml:id="SS.6.64.28">…</lg></lg>`. The editor now knows
  such a verse: the passage list joins its parts with a bracket, and a click on either part shows them
  together, each with its own apparatus and witnesses. A part's id above its text opens it alone, for editing.
  The files are not changed, and the PDF already set such a wrapper as one verse.

## 0.8.7 (9 December 2026)

* **PDF of this chapter**: the heavy sparkle ❈ printed as an empty box, since neither the Devanagari font nor
  the Roman fonts have it. ⋇ (division times), of TeX Gyre Pagella, is now printed in its place, in the text,
  the apparatus, the notes and the headings, whatever Roman font is chosen. It is `\EdSparkle` in
  saktumiva-edition.sty, which a .tex file can define otherwise.

## 0.8.6 (8 December 2026)

* **Merge…**: passages could not be merged when a witness had them in another order than the edition (“… does
  not come after … here”). Such a witness is now merged too: its passages are joined in the order in which they
  stand in its file, so that its text is not changed, and the merged passage carries the `xml:id` of the
  edition. The dialog names these witnesses; the apparatus of the merged passage shows the transposition.
  The passages must still stand side by side in the witness, with no other passage between them.

## 0.8.5 (8 December 2026)

* **PDF of this chapter**: the Roman font, of the headings, the sigla and the notes, can be chosen in the dialog.
  It was and by default is TeX Gyre Pagella; the others are TeX Gyre Termes, Bonum, Schola, Heros and Adventor,
  Libertinus Serif and Junicode, which are part of TeX Live, and Brill, which has to be installed on your
  computer. In saktumiva-edition.sty the font is `\EdRomanFont` (`pagella`, `termes`, `bonum`, `schola`, `heros`,
  `adventor`, `libertinus`, `junicode`, or the name of an installed font).

## 0.8.4 (8 December 2026)

* **PDF of this chapter**: a prose paragraph now begins without an indent, and a little space follows it.
  The space is `\EdProseSkip` in saktumiva-edition.sty (`\smallskip`), which a .tex file can define otherwise.
* **PDF of this chapter**: the letter of a passage number such as 55a was set in Devanagari (॥५५अ॥). It now
  stays roman (॥५५a॥), also where the text gives the number itself.

## 0.8.3 (6 December 2026)

* **“remove avagrahas”** still gave variants such as *athāto 'nnapānarakṣākalpaṃ* ] *athāto nnapānarakṣākalpaṃ*.
  Saktumiva applies the ticked normalizations in the order of its list, where “remove avagrahas” comes after the
  sandhi normalizations. One of these (“visarga aḥ before unvoiced consonants and space + anusvāra”) restores
  an *a* after *-o* where no avagraha is written, so that *athāto nna-* was compared as *athātaḥ aṃna-*, while
  the avagraha of *athāto 'nna-* was removed afterwards: *athātaḥ ṃna-*. “remove avagrahas” is now applied
  first, before all the other normalizations, so that both spellings are treated alike. Existing alignment
  files stay valid; nothing needs to be collated again.

## 0.8.2 (6 December 2026)

* **Help → Check for updates**: when there was nothing newer, the window ended with a stray “null”. It now says
  “You already have the latest version.” The same stray “null” could appear in the other Help windows.

## 0.8.1 (5 December 2026)

* **PDF of this chapter**: a word beginning with *aṃ* or *aḥ* (*aṃsa*, *aṃśa*) lost its अ and printed as a bare
  ◌ं. The font mapping `RomDev` is fixed: the rules for a final *-aṃ*/*-aḥ* now apply only after a consonant.
  Its source, `RomDev.map`, is now kept beside `RomDev.tec` (compile with `teckit_compile -u`).

## 0.8.0 (5 December 2026)

* **PDF of this chapter**: the dialog has a section **Page**: the paper size (the book's 155 × 235 mm, A5, B5, A4,
  US Letter, or any other), the text area (width × height in mm) and the font sizes of the text and of the
  apparatus (in pt). Left empty, each is as before. On other paper, an empty text area keeps the book's
  proportions; the margins must be at least 15 mm at the sides, for the line numbers and the references.
  The choices are stored with the others in `editor.config.json` (`paperWidth`, `paperHeight`, `textWidth`,
  `textHeight`, `textSize`, `notesSize`).

## 0.7.1 (4 December 2026)

* **PDF of this chapter** failed on a chapter with a verse that begins with a `<caesura/>` or has an empty `<l>`
  (Uttaratantra 64, for one): XeLaTeX stopped at the empty line. Such line breaks are now left out.
* When XeLaTeX stops, the editor gives XeLaTeX's own error. It used to mistake a harmless warning of reledmac for
  a missing package (“Your TeX installation lacks SS.6.64.1”).
* A passage whose text already ends with its number (… || 16 ||) is not given a second number from its `xml:id`.

## 0.7.0 (4 December 2026)

* **A chapter can be exported as a PDF: a printed critical edition in Devanagari.** **Data export → PDF of this
  chapter…** typesets the chapter (adhyāya) of the open passage with XeLaTeX and reledmac, in the page design of
  *On the Plastic Surgery of the Ears and Nose*: the text large, in Devanagari, with numbered lines; below it the
  readings of the manuscripts, then those of a printed edition in a layer of their own, then your notes. The
  content of each `<trailer>` (the reference to the printed edition) is a small note in the right margin, and each
  passage ends with its number. Verses are set line by line, prose as paragraphs. The PDF opens in a new browser
  tab; it is kept with the editor's own files, not in the project.
* The dialog asks for the running head, the heading of the manuscripts' layer, which witnesses have a layer of
  their own and its heading. What you change is stored in the section's `editor.config.json` (as `"pdf"`).
* As in the book, words are joined in Devanagari where the first ends in a consonant (*ity ucyate* is set as
  इत्युच्यते); the TEI files are not changed. Lemmata that are part of a compound are marked with ॰, and a lemma
  that no witness has is marked *em.*
* **Without TeX on the computer** the same menu gives the LaTeX source instead: a zip file with the `.tex` file,
  the style file, the font, the font mapping and the hyphenation list, which can be typeset on another computer or uploaded
  to Overleaf. The button **LaTeX source** gives this zip file in any case, e.g. to adjust the pages by hand.
* Needed for the PDF: TeX Live (or MiKTeX) with XeLaTeX, reledmac and polyglossia. If something is missing, the
  editor says what. The Devanagari font, Sanskrit 2003, comes with the editor (it is in the public domain) and
  is in the zip file too, so no font has to be installed.
* The dialog offers a choice of **Devanagari font**: Sanskrit 2003 (the default), Sanskrit 2020 or
  Tiro Devanagari Sanskrit. The last two have to be installed on the computer that typesets the
  edition; if one is not, the editor says so.

## 0.6.9 (2 December 2026)

* **The text can be shown in Devanagari.** A new button **अ** next to A− A A+ (or the key **D**) switches the
  reading text between IAST and Devanagari: the centre panel, the lemmata and readings of the apparatus, the
  witnesses panel and the passage list. Only the display changes: the TEI files stay in IAST, and nothing in
  Devanagari is ever saved. Sigla, ids and anything marked with another language (`xml:lang="en"` trailers and
  notes) stay as they are. Edit text, TEI source and Correct alignment always show IAST; leaving them brings
  Devanagari back. Clicking a word still opens its apparatus entry, and Add note still goes after the selected
  word and quotes it in IAST. The setting is remembered, like the text size.
* The conversion is the editor's own, for Sanskrit: *e* and *o* are long, *ḷ* is the vowel ऌ, *'* is the avagraha,
  *|* and *||* are daṇḍas, digits become Devanagari digits. A word divided by markup (`kapittha<unclear>vilva</unclear>…`)
  is converted as a whole, so vowel signs and conjuncts stay attached; where markup begins or ends inside an
  akṣara, the whole akṣara is shown with the part where it starts.
* The Devanagari is set in Noto Serif Devanagari where it is installed (then Siddhanta, Sanskrit 2003).

## 0.6.8 (1 December 2026)

* **Verses are shown one pāda per line.** In the centre panel a caesura (`<caesura/>`) now starts a new line,
  flush left, in place of the faint vertical bar. Where an edition puts a caesura between pādas, each pāda has
  a line of its own; where it puts one between half-verses, each half-verse has. Nothing changes in the TEI,
  in Edit text (where the caesura is still a grey box that can be deleted), in the apparatus or in the
  witnesses panel.
* **Saktumiva updated.** New normalizations **i + i** and **u + u** (*i i*, *ī i* etc. read as *ī*; *u u*, *ū u*
  etc. as *ū*); “ignore punctuation” also ignores ꣸; “final nasal variants” and “ñcch/nś” were refined.
  Saktumiva no longer has the normalization **final i** (*iti atra* read as *ity atra*): where it is ticked in
  Settings it now does nothing. **i/y + vowel**, which reads *ity atra* as *iti atra*, still equates the two
  spellings. Existing alignment files stay valid.

## 0.6.7 (19 November 2026)

* **“remove avagrahas” now works when “avagrahas to short a” is ticked as well.** Saktumiva applies the ticked
  normalizations in the order of its list, where “avagrahas to short a” comes first: with both ticked, every
  avagraha had already become an *a* when “remove avagrahas” had its turn, so that it did nothing. *anye 'tra*
  and *anye tra* were compared as *anye atra* and *anye tra*, and *'tra* ] *tra* appeared in the apparatus as a
  variant. Now “remove avagrahas” wins: “avagrahas to short a” and “double avagrahas” are left out while it is
  ticked. They stay ticked in Settings, and are used again when “remove avagrahas” is unticked. Passages
  whose alignment was made with the overridden normalizations are collated again (not those corrected by hand).
* Settings warns when normalizations are ticked that contradict each other, and says which one is applied. The
  warning appears as soon as the boxes are ticked.

## 0.6.6 (19 November 2026)

* Publish: new option **Collate all passages afresh (keep the alignments I corrected by hand)**. Normally a
  passage is collated again only when its text, a witness or the collation settings have changed; with this
  option every other passage is re-collated too, e.g. after a Saktumiva update or to replace old alignment
  files. The result says how many passages were collated afresh and how many corrected alignments were kept.
* Publish no longer rewrites an alignment file that differs only in the guide tree Saktumiva adds to its header
  (whose node ids are new each time), so re-collating leaves git history clean where nothing really changed.

## 0.6.5 (18 November 2026)

* **A hand-corrected alignment is no longer set aside when a witness has scribal corrections.** A witness with an
  `<add>` or `<del>` in the passage is collated as two rows, e.g. *Hac* and *Hpc*. Before using a saved alignment
  the editor checks that every witness that has the passage is in it, and it looked for a row called *H*: finding
  none, it took the alignment to be out of date and collated the passage afresh. For an alignment corrected by
  hand this gave the message "Your corrected alignment for this passage no longer fits its text", every time the
  passage was opened in a new session, although nothing had changed; and Publish then replaced the corrected
  alignment file with the fresh collation. The corrected file is now used. Other alignment files of such
  passages are used again too, so these passages open at once instead of being collated again.
  Corrected alignments that Publish replaced are still in the git history of the project: look for the last
  commit "Alignment for … corrected by hand" of the passage.
* **From the text to the apparatus: only the entry jumped to is picked out.** Clicking a word scrolls to its
  apparatus entry while the pointer stays where it is, so that another entry arrives under the pointer. That one
  was framed as well, showed its own **↑ text** button and lit up its own lemma and witness, and looked like the
  place jumped to. Entries and readings now respond to the pointer only when the pointer itself has moved.
* The entry jumped to is brought to the middle of the window (it used to stop at the very bottom edge), and the
  view does not move at all if the entry can already be seen.
* Where one lemma follows another without a space (two parts of a compound, as after splitting a column in
  "Correct alignment"), a click on the first letter of the second one now finds the second, not the first.

## 0.6.4 (17 November 2026)

* No changes to the editor: a release made only to start archiving at Zenodo. It has no ready-made programs.

## 0.6.3 (12 November 2026)

* Apparatus: each entry has a **↑ text** button (shown when you point at the entry, or on the entry you jumped
  to) that scrolls back to its lemma in the text, which stays highlighted.

## 0.6.2 (11 November 2026)

* Correct alignment: the edition's row is no longer in bold, so its letters line up visually with the witnesses'.
* "Variants to leave out of the apparatus" now always work. Readings that differ from the lemma only by the
  selected normalizations were sometimes still listed as variants, e.g. *garbbha-* / *garbha-*, *prādurbbhāvaḥ* /
  *prādurbhāvaḥ*, *śiraḥśuddhyartham* / *-arthaṃ*, *śoṇitārśassu* / *-ārśaḥsu*. The normalized forms that an
  alignment stores for each cell do not always come out right (for instance when one normalization removes a
  geminate while another changes the neighbouring letter, or when a normalization depends on the next word), so
  the editor now also checks the two readings' own text against all the selected normalizations. This applies to
  existing alignment files too; Publish again to update the website file.
* The collation tests now run one test file at a time (they share one built copy of the app).

## 0.6.1 (10 November 2026)

* On Windows, the alignment files removed when passages are merged or split are now reported with forward
  slashes, as everywhere else. Merging and splitting themselves already worked on Windows; only the editor's own
  test of them failed there.
* The Saktumiva code inside the editor is updated to its latest version (`132a83e`). Upstream this adds a licence,
  documentation and a roadmap; the collation code is unchanged, and the editor's collations and apparatus come out
  the same.

## 0.6.0 (10 November 2026)

* **Merge passages.** With several passages shown that follow one another, **Merge…** (above the text) makes one
  passage of them, under the `xml:id` of the first, in the edition and in every witness file. Only the tags between
  the passages are removed: no text changes, and the rest of each file is left exactly as it is. Their notes go with
  them. A witness that has only a later one of the passages has it relabelled; a witness in which the passages are
  not side by side (another order, something in between) is reported, and nothing is merged until that is put right.
* **Split a passage.** **Split…** (beside Add note) divides the passage shown in two. Click in the edition's text
  where the second passage is to begin; each witness is then marked at the matching place, going by the alignment,
  and shown so that the place can be checked and moved (click, or ‹ › « »). The two parts get the ids you give
  (the first may keep the old one, or e.g. `SS.3.2.14` becomes `SS.3.2.14ab` and `SS.3.2.14cd`). Notes anchored in
  the second part go with it. Markup that the cut goes through (`<l>`, `<unclear>` …) is closed and opened again.
* Both are written to the files straight away, as one git commit, after a check that every file's text is letter for
  letter what it was; if any file changed on disk meanwhile, or any result is unsound, nothing is written. They are
  offered only when there are no unsaved changes, and Ctrl+Z does not undo them: revert the commit in git. The
  alignment files of the passages concerned are removed and made afresh.

## 0.5.1 (9 November 2026)

* **Check for updates works on macOS.** Python there does not read the Mac's keychain, so the ready-made Mac
  program (and Python from python.org) had no trusted certificates, and the check failed with
  "CERTIFICATE_VERIFY_FAILED". The editor now falls back to the `certifi` certificates, which the ready-made
  programs include, or else to the Mac's own system certificates. If you have the ready-made program, download
  this release by hand: your copy cannot see it.
* The documentation no longer recommends pipx. Install the ready-made program; on an Intel Mac, or if you prefer,
  install with Python in a virtual environment (see the README). The update command for a Python install now
  names that environment's Python in full.

## 0.5.0 (9 November 2026)

* **Several passages at once.** Shift-click in the passage list shows the range from the passage clicked last;
  Ctrl-click (⌘-click) adds or removes one; **Show several** above the list gives each passage a tick box. The centre
  panel shows them in document order as continuous text, each under its `xml:id`, with the combined apparatus
  grouped under each passage (use/omit, minor readings, long omissions, one legend of sigla), the notes grouped
  the same way, and in the Witnesses panel each witness's text of every passage. Passages that need collating are
  collated in the background in document order, each heading showing its progress ("waiting", "collating… 40%"),
  and each appears as soon as it is ready. use/omit and editing a note work here, recorded against their passage,
  with unsaved markers, undo and Save as usual. Edit text, TEI source, Add note, Correct alignment and a witness's
  edit work on one passage: click a passage's id to open it alone, or press **Show one passage** (or Esc).
  A plain click still shows one passage. The choice is remembered for the browser session. While several are
  shown, the NEXUS export's "This passage only" becomes "The passages shown".
* Browser tests (Playwright) for choosing several passages, the combined apparatus and going back to one passage,
  run by CI.
* **Data export** menu (top bar), with **NEXUS for SplitsTree…**: a character matrix of the aligned readings of the
  whole section (or of one passage), as Saktumiva's matrix editor exports it for one alignment, for SplitsTree to
  compute a tree or network from. SplitsTree's result, saved as NeXML and put in the teiHeader, is what the Stemma
  button draws. Choose the witnesses (the edition is left out unless ticked), first hand or corrected text for
  witnesses with `<add>`/`<del>` (Kac or Kpc), and as in Saktumiva: normalize spellings, merge word groups (one
  character per apparatus entry), gaps significant. The alignments are brought up to date first, as Publish does,
  or the saved alignment files are used as they are (fast). Each character is named after its passage (e.g.
  `SS.1.1.3.2`), the readings are given in Harvard-Kyoto, and a comment at the top records the choices made.
  Unlike Saktumiva, lost text (‡) is written as missing (?), not as a reading of its own.

## 0.4.3

* **Stemma** (top bar): if the edition's teiHeader has a `<stemma format="nexml">` (in `<xenoData>`, as SplitsTree6 and
  Saktumiva write it), the button draws it as a stemma codicum: the root at the top, the witnesses' sigla at the
  leaves, the inner nodes unnamed. Branch lengths are shown in proportion (with a scale), or ignored (one step per
  generation); lines straight or right-angled. Point at a branch for its length, at a siglum for its witness.
  Several stemmata, or several trees in one, are offered in a list. A witness at the root with a single branch
  (SplitsTree roots its trees at the first taxon) is drawn as a leaf, unless "Root as in the file" is ticked.
  *Download SVG* saves the drawing. The button is shown only when there is a stemma; one inside a comment is
  reported, not drawn.

## 0.4.2

* The witnesses toggle at the far right of the top bar is now a ☰ button, like the one for the passage list
  at the far left.
* Starting the editor reuses a copy that is already running only if it is the same version. After an
  update, an old copy still running is no longer opened in place of the new one; you are told it is
  still running instead.

## 0.4.1

* If the editor is already running (perhaps forgotten in another terminal window), starting it again opens
  that copy in the browser instead of starting a second one. If all ports are taken, it says by what
  (listing the running editors and how to stop them) instead of showing a Python error.
* Top bar: the buttons always stay visible in narrow windows (the project name and status are shortened
  with "…" instead). The witnesses button is now at the far right.

## 0.4.0

* Hide or show the passage list (☰ button, or the [ key) and the witnesses (Witnesses button, or ]).
* Text size of the passage: A− / A / A+ above the text (or Ctrl+− / Ctrl+0 / Ctrl++).
* Both are remembered, like the witness order.

## 0.3.0

* Witnesses panel: drag a witness by its handle (⠿) to change the order. The order is remembered for all
  projects (in the editor's preferences, not in the project). Witnesses that lack the current passage are always
  listed last.

## 0.2.0

* "Recently opened" on the start page now lists up to six sections, most recent first, instead of one entry
  per project (which kept only the last section opened in each project). Each entry opens its section directly;
  "Project…" shows the project's other sections.
* Saktumiva updated to commit ed701a3 (Dependabot, pull request #1).

## 0.1.0

First release as a package.

* Installs with pipx, or as a ready-made program for Linux, macOS (Apple silicon) and Windows.
* Project chooser: recent projects, a folder browser, a project's sections, and a setup screen that proposes
  the edition and witnesses and writes `editor.config.json`.
* Works with any project laid out as folders of TEI files (`.xml`, `.txt`, `.tei`), with optional
  `saktumiva-project.json` for shared settings; tested with the Rasendramaṅgala.
* Help → Check for updates, using GitHub Releases.
* Saktumiva is now a git submodule pinned to commit cab59bc; the editor's one change to it is applied as it is served.
* Regression tests for collation, apparatus and Publish; Dependabot proposes Saktumiva updates.
* The cache of computed alignments moved from the program folder to the user's cache folder.

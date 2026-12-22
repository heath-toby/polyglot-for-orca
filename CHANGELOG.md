# Changelog

## 3.3.4

**Fixes total silence on Orca master.** Orca made `braille.kill_flash`'s
`restore_saved` keyword-only ("Make boolean options keyword-only",
`431214d02`, 21 Dec). Polyglot still called
`_original_kill_flash(restore_saved)` positionally, so every call raised
`TypeError: kill_flash() takes 0 positional arguments but 1 was given`.

Three things turned one line into total silence:

1. Orca kills a flash on essentially every presentation, so the call is one
   of the hottest paths in the add-on.
2. The call sat in a `try:` with only a `finally:` and no `except:`, so the
   TypeError went straight back into Orca and took the presentation with it.
   Word echo, the deleted character and browse-mode content all went silent
   together, which is why this looked like a speech bug rather than a
   braille one.
3. Nothing tested it. `tests-signatures.py` checked that each replacement
   could *receive* what Orca sends, never that Polyglot *sends* something
   Orca can receive.

The call now forwards `*args, **kwargs` blind, the same pattern that had
already saved `set_locus_of_focus` from this exact upstream change.

**This was never a 3.3.x regression.** v3.2.2 contains the identical
positional call and fails the same way on this Orca; it only looked clean
because it was tested against an older build. Routing by output module was
not involved: its log showed the routing installed, three modules warmed,
103 successful routings and no errors.

**Two new guards**, each verified by reintroducing the bug it is meant to
catch:

- every outbound call to a patched Orca original is bound against the live
  signature, so a parameter that becomes keyword-only fails the suite
  instead of the screen reader;
- every direct call into an Orca module is bound the same way, which covers
  `braille.refresh` and `braille.try_reposition_cursor` — both also
  keyword-only now.

**Also in this release, from the same day's work.**

*Telling you when the output modules no longer match your languages.* Enabling
a language after setting the modules up was handled correctly -- the new
language fell back to switching voices -- and that was the problem: everything
kept working, so nothing said that one language was now paying about 150 ms a
switch while the others paid 5. Turning a language off was worse: its module
kept being started, holding an engine and an audio stream for a language
nothing would ask for. Saving settings now checks, and opens the setup dialog
with a line explaining why it appeared. Applying no longer needs a restart
either: the routing map is swapped in place, so the new modules take effect on
the next utterance.

*Made fit to share.* Two things in here only worked on the machine it was
written on. The search for Speech Dispatcher's module programs and settings
files named one synthesiser's `/opt` prefix outright; it is now built from
`SPEECHD_MODULE_PATH`, the user's own directories, the standard system ones,
and a glob of `/opt`, so a third-party engine is found by pattern rather than
by name. And a dconf dump of the author's own settings -- naming his voices,
braille tables and languages -- had been committed since the first release and
referenced by nothing; it is gone, and `*settings_backup*.dconf` is ignored.

## 3.3.3

**Routing by output module now actually works.** 3.3.0 through 3.3.2 wrote a
correct `speechd.conf`, reported success, and changed nothing audible. Three
separate faults, confirmed by running Orca with the debug log on rather than by
reasoning about it:

1. **The restart button could never have worked.** It ran
   `pkill -x speech-dispatcher`. A process's `comm` is truncated to 15
   characters and that name is 17, so `-x` matched nothing, pkill exited 1, and
   `check=False` swallowed it. Orca then reconnected to the same Speech
   Dispatcher that had never reread the file. It now stops it by pid file, and
   afterwards *verifies* which modules loaded instead of announcing success.

2. **The wrong method was patched, which is why there was no speed change.**
   The public `set_voice_family` is only the preferences entry point. The
   per-utterance path is `_speak` -> `_apply_acss` ->
   `_apply_voice_to_backend` -> `_set_family`, and that is where
   `set_synthesis_voice` is sent and the engine reload is paid. Both are patched
   now. This module's own docstring for `_fallback_voice_family` already said
   `_set_family` was the sender.

3. **Orca reports its output module as `default`**, which is not a module Speech
   Dispatcher will load. Restoring it on disable would have left the reader on
   whatever that resolves to, so the engine the per-language modules were made
   from is restored instead.

Confirmed working on a three-language setup: 47 routings in the first twenty
seconds of reading mixed German and English, flipping between `voxin-de` and
`voxin-en`, with the switch no longer audible as a pause.

New rows for the two mistakes that a test could have caught: `tests-orca-api.py`
now asserts `_set_family` exists, because routing hangs off a private method and
patching the public one looked right and did nothing; and
`tests-speech-modules.py` fails any `pkill -x` on a name longer than `comm` can
hold.

## 3.3.2

**"Could not find a configuration file for default to copy."** Orca reports its
speech output module as `default` on this machine, whose modules are `voxin` and
`espeak-ng`. `default` is not an engine, so there is no `default.conf` to copy
per-language settings from -- and the refusal mentioned a configuration file,
which sent its reader to `speechd.conf`, a file with nothing to do with it.

Orca's answer is now believed only when it names a module Speech Dispatcher
actually offers. When it does not, Polyglot asks Speech Dispatcher directly, and
failing that takes the first available module whose settings file it can find:
better a working guess than a refusal the user cannot act on.

The refusals also say what they looked for and where, and state plainly that
`speechd.conf` is not the problem. A message that blames the wrong file costs
more than no message, and this one cost two rounds of looking at the right file
and finding nothing wrong with it.

## 3.3.1

**"Set Up Output Modules" reported no speech module on a machine that was
speaking perfectly well.** It asked Orca's speech manager which modules exist,
and `get_server()` returns None until Orca's speech server has been built --
extensions are readied before that is guaranteed. The dialog then blamed the
configuration, which sent its reader to a `speechd.conf` that was entirely fine.

`available_voices.py` had already recorded this exact trap in its docstring, for
the same reason, and this is the second time it has been walked into. The module
list is now asked of Speech Dispatcher over a client of Polyglot's own, which
works at any point; Orca's server is still preferred when it is there, because it
knows which module *Orca* is on rather than merely the default.

Two consequences of the same ordering, fixed with it:

- Routing was installed once at startup and gave up silently if the speech
  server was not yet up. It now retries every two seconds for thirty seconds,
  then says in the log that it has stopped and is still switching voices.
- The refusal messages now name their own cause: whether Speech Dispatcher could
  not be reached at all, or was reached and said something unexpected. A message
  that blames the wrong thing costs more than no message.

**Signature drift on `set_locus_of_focus`, found by the weekly upstream scan.**
Orca's `FocusManager.set_locus_of_focus` has gained a bare `*` plus keyword-only
`caret_offset` and `root`, which its web script passes. Polyglot's patch named
the old parameters and forwarded them *positionally*, so against current upstream
it would raise TypeError on every focus change -- taking out focus tracking
entirely, not just the web path. It now takes `*args, **kwargs` and forwards them
untouched, which works against the older signature (whose callers still pass
`notify_script` positionally from a dozen sites), the newer one, and whatever is
added next.

`tests-signatures.py` adds 10 rows: it reads every `_patch` call out of the
source by AST, resolves the real Orca method behind each, and fails when a
replacement could not accept what Orca passes the original. Against the installed
Orca it passes; it is what will catch this on the first test run after an
upgrade, rather than a week later in a report.

## 3.3.0

**Language switching can now be about 26 times faster.** Changing the synthesis
voice makes the speech engine reload a language -- about 150 ms a switch on
voxin. Measured at the engine, synthesising to a memory buffer: a sentence costs
1.1 ms with no voice change and 114.7 ms with one, while two engines held one per
language alternate at 1.1 ms. The cost is one instance being asked to become a
different language, and an instance that never changes language is instant.

Speech Dispatcher is already the multiplexer for this: every `AddModule` line
starts its own module process, and they all stay alive. Polyglot can now keep one
module per language, each warm on its own voice, and switch which one it speaks
to. End to end, timed to the moment audio begins: 135.7 ms changing the voice,
**5.3 ms changing the module**. Rotating English, German and Russian gives a
median of 5.1 ms.

New setting, Speech -> *Switch languages by*:

1. **Voices** -- the default. Works anywhere, needs no configuration.
2. **Output modules** -- the fast path, needing `AddModule` lines a stock
   install does not have.

Voices stays the default because those lines cannot be assumed, and an
unrecognised value falls back to it. Choosing Output modules before the modules
exist logs the fact and keeps switching voices rather than breaking; a partial
setup routes the languages it can and switches voices for the rest.

*Set Up Output Modules...* on the Speech page writes the configuration: a dated
backup first, then one module settings file per language, then `AddModule` lines
fenced by comment markers. Nothing is written until Apply is pressed, and
restarting speech is a separate button again.

**The trap this had to avoid.** Naming any module explicitly turns Speech
Dispatcher's automatic discovery off. A configuration holding only per-language
lines was measured offering exactly those -- plain `voxin` and `espeak-ng` had
disappeared, which on a machine whose Orca is set to `voxin` is the user's speech
gone. The generated block therefore re-declares every pre-existing module first
and unchanged, and Apply refuses outright where one is configured unusually
enough that rewriting its line would be a guess.

Smaller things found by measuring rather than assuming:

- Selecting a module does not warm it. The first *utterance* is what loads the
  language (199 ms, against 5 ms once hot), so the modules are warmed at startup.
- The warm-up string is two spaces. It synthesises to zero samples where "Hello
  there" gives 18,593, so it is silent; and it must be two, because Orca sends a
  single character down a path that announces it as the word "space".
- Two modules cannot share one settings file. Three `AddModule` lines pointing at
  one `voxin.conf` loaded exactly one module, so each language gets its own copy.
- Disabling Polyglot now restores the output module. Unpatching cannot undo it,
  because it is a setting Orca was asked to change rather than a patch, and
  disabling mid-German would otherwise leave every language in the German module.

`tests-speech-modules.py` adds 100 rows. The first one written caught a real bug
on its first run: `espeak-ng` reduced to `espeak`, because "ng" is itself a valid
language code (Ndonga).

## 3.2.2

**The braille context window never worked.** 3.1.0 added "decide a short
braille line by the sentences around it", and the one line of it that talks to
AT-SPI called `AXText.get_text` -- a method that has never existed. The real
name is `AXText.get_all_text`.

The call sat inside a `try/except` that logged the `AttributeError` and carried
on, so the feature was simply absent: every short line fell back to being
judged alone, exactly as before the release, with no symptom to notice.

Two things let it ship. The suite covered that code path by **stubbing
`_line_in_context`**, the very function containing the bad call, so the only
unstubbed line was never executed. And the Mantis was asleep when the release
was verified, so the braille path could not be exercised by hand either.

`tests-orca-api.py` is the guard against the next one: it asserts that every
Orca attribute this add-on names actually exists, including a regex row that
extracts every `AXText.<name>` from the source and checks it against the real
class. It must be run after every Orca upgrade, because these names move --
this is the same Orca release that moved the braille `KEY_*` constants into a
new module and replaced `help_ng/` with `help/`.

A defensive `except` around a call is what turns a wrong method name into a
silent missing feature rather than a crash. Worth remembering before adding
one.

## 3.2.1

Making the seam between two voices as short as it can be, which turns out to
be mostly not ours to decide.

**Measured first.** Identical text either side of the seam, so duration could
not be mistaken for delay (the first attempt had the two voices reading
*different* text and gave a figure 100 ms too high):

1. One message, one voice -- 0.97 s for the test line.
2. Splitting into two messages, same voice -- about **33 ms** more.
3. Each change of voice -- about **150 ms** more. The first change costs
   nearer 300 ms and later ones settle around 145, both voices staying warm.

So the pause is almost entirely voxin rebuilding its engine for a different
voice, not Polyglot's splitting. All three of Toby's voices live in the same
output module, so no module switch is involved. Dialingo's own scheduler names
this engine family for exactly this: *"some drivers stop their audio, or
rebuild their engine, to change voice (Vocalizer, SAPI 5)"*.

**Why Dialingo sounds better, and why Orca cannot copy it.** Dialingo hosts the
synthesizers itself and puts a queue in front of NVDA's audio player. It scans
the synthesized audio for the last sample above a measured loudness floor (32
of 32767, calibrated per voice), cuts the trailing silence there, and places a
callback probe so it knows when the audio up to that point has *played* --
then starts the next voice. It is not waiting for the engine to say it has
finished, because engines pad their utterances and report late. Orca hands
text to speech-dispatcher over SSIP and never sees a sample of audio, so there
is nothing to trim and no probe to place.

**What did improve:**

1. **No invented full stop at a seam.** The flush now works by repeating the
   run's own ACSS rather than by inserting a `Pause`. Orca appends `"."` at
   every pause when the run ends in a letter, and a sentence-final fall is the
   one thing that makes a language boundary sound like the end of a sentence.
   The ACSS branch of `_speak_list` flushes without adding anything.
2. **`speech_min_run_words`**, new setting, default 1 (no change in
   behaviour). Above 1, a run shorter than that many words is given to its
   neighbour rather than its own voice. At 150 ms a change, a one-word run
   costs about 300 ms in and out to buy one correctly pronounced word -- which
   may well be worth it, so this is a setting and not a rule. **Braille is
   untouched: changing table per run costs nothing, so braille still switches
   on every run however short.**
3. **A whitespace-only run no longer causes a split.** The space between two
   English runs sometimes comes back labelled as a third language, and the
   line was being rebuilt to say exactly what it said before -- in two
   synthesizer calls instead of one, paying the 150 ms for nothing.

## 3.2.0

**Mixed-language speech now works on a line read.** It never had. Toby found
it the moment braille started doing the job properly:

> *"I am amazed to say it, but the braille is right where the speech is wrong.
> I have a sentence in a LibreOffice document. The first part of this is in
> English, aber der Zweiten auf Deutsch. The braille reads the first part in
> English, the second in German, exactly as intended. If I issue Read Line, the
> German voice reads the whole line."*

`SpeechPresenter._speak` takes, in Orca's own words, "a string or a list from
the speech generator" -- and `speak_line` passes the **list**. Both of
Polyglot's language blocks were guarded on `isinstance(text, str)`, so on a
line read neither ran: no per-segment voices, and not even the single-language
detection. The language came from the whole-line detector instead, and for this
sentence Lingua calls the whole line German at 0.9999999999, because "aber der
auf" is about as German as text gets. Braille was unaffected throughout because
it splits at the liblouis seam, downstream of all of this.

This is the second bug of exactly this shape. The emoticon expansion hit the
same wall and the comment explaining it was already sitting in the file a few
hundred lines below the code that needed it.

The fix rebuilds the utterance list, and the interesting part is that
`_speak_list`'s protocol is not what it looks like:

1. Strings pile up; an `ACSS` element claims the text *around* it, so the last
   ACSS of a group wins for the whole group.
2. A `Pause` is the only thing that reliably flushes a group.

So two languages need `[ACSS, text, Pause, ACSS, text]` -- and the pause goes
**between** runs only, never after the last one, because Orca appends a full
stop at every pause and a trailing one would put a stop on the end of every
line.

Rebuilt rather than spoken directly: Orca's `_speak_list` already knows how to
merge and flush groups, and reimplementing that is exactly how voices end up on
the wrong side of a boundary. A list that needs no splitting is passed through
untouched, and any failure falls back to the original list.

18 new test rows, and they do not check the list's shape -- a plausible-looking
list can still put the German voice on the English half. They run the rebuilt
list through **Orca's own `_speak_list`** with the synthesiser call stubbed, and
check which text came out in which voice.

Cost on a line read: 0.23 ms for a mixed line, and the short fragments an
utterance list carries (role names, "button", "3 of 7") are free -- they fail
the eight-word floor immediately.

## 3.1.0

Two ideas borrowed from [Dialingo](https://github.com/rashadnaqeeb/nvda-dialingo),
an NVDA add-on by Rashad Naqeeb, and a licence.

### A short braille line is now decided by the sentences around it

Script detection carries most braille lines, but languages sharing a script
need statistics, and statistics need words. A forty-cell line is a handful of
words, and the mixed detector declines anything under eight -- so on a display
it declined nearly everything and the line kept the default table.

Now, when a line is too short to judge, Polyglot reads the focused object's
text, widens the line to the sentences it cuts (at most 200 characters either
way, stopping at a paragraph break), detects that, and keeps the line's share
of the answer. A three-word German line in a German paragraph comes out in the
German table.

It never moves the voice -- the window is scored rather than detected, because
`detect()` commits to what it finds and a braille redraw has no business
changing which voice is speaking. And it gives up quietly: no focus, not a text
object, text over 20,000 characters, or a line that is not in that text (the
window title, a status bar, flat review) each fall back to judging the line
alone. Turn it off with `braille_line_context`.

### A fragment the default language surrounds must now be near certain

A foreign fragment with default-language text either side of it is held to 0.98
confidence rather than the ordinary switch threshold, judged between it and the
default alone rather than spread across every enabled language.

This fixes a fault found on the Mantis within a minute of switching mixed
braille on: a KeePassXC notification ending in `/usr/bin/gh` had the path marked
German and contracted in a German grade-1 table. The path scores 0.598 against
English and now stays put; a real German clause scores above 0.99 and still
switches. The figures are in the `EMBEDDED_FLOOR` docstring and each case is a
test row.

### Licensed, at last

GPL-3.0-or-later, with the full text in `LICENSE`. There was no licence file
before, only a line in the README saying the project was free software, which
is a sentiment rather than something anyone can rely on.

Version 3 rather than 2 because Polyglot imports Lingua, which is Apache-2.0,
and Apache-2.0 cannot be combined with GPL-2.0 -- its patent-termination clause
is an additional restriction that GPL-2.0 forbids. GPL-3.0 accommodates it.

### Not taken

Dialingo normalises text before detection -- straight apostrophes, hyphens as
spaces -- because fastText splits on whitespace alone. Measured against Lingua
on the single and the segmented path: identical confidences to three decimals
and identical offsets in every case. Lingua already handles both, so there was
nothing to gain and the change was dropped rather than carried for the look of
it.

## 3.0.0

**Braille is no longer limited to one table at a line.** Each language run is
shown in its own braille table, with an emphasis passage opening in the table
it starts in and closing in the table it ends in. A major version because it
changes where the character-to-dot mapping happens, and because it stops
Polyglot touching BRLTTY at all.

### Mixed-language braille

An English sentence with a Russian phrase reads as English braille then
Russian braille, on one line. Before, braille could only be in one table at a
time, so Polyglot picked one per line: right for most of it and wrong for the
rest. "the word is привет here" through an English table degraded the Russian
to liblouis hex escapes -- 59 cells for 23 characters, which will not fit on a
40-cell display. Per run it is 17 cells and reads properly.

Orca contracts each region with a single `louis.translate` call returning the
cells and two position maps. That call is wrapped, each run is translated with
its own table, and the cells and both maps are rejoined with their offsets
corrected. Routing keys, the cursor, attribute underlining and panning all
read those maps, so the maps are where the risk is and where the tests point.
The approach is taken from the NVDA add-on
[BrailleLanguageSwitcher](https://github.com/heath-toby/brailleLanguageSwitcher),
which wraps NVDA's equivalent call.

### BRLTTY is no longer asked to change anything

BRLAPI's own documentation says its text path is a one-to-one character table
and that a client wanting contraction should do it itself and send dot
patterns. So liblouis is asked for dots rather than letters, by prefixing
`unicode.dis`, and BRLTTY renders the U+2800 block verbatim whatever table it
has loaded. Two consequences, and the reason this is a major release:

- **`brlapi.setParameter` is not called at all.** There were 40 table-switching
  calls in the 2MB of log before this change and none after. That is the
  synchronous round trip which once stopped Orca for 49 seconds with BRLTTY
  running and no display attached -- gone, rather than worked around.
- **The display's input table is left where you put it.** It was the same table
  Polyglot had been changing underneath it.

This applies only while mixed braille is actually deciding tables, which needs
Orca's contracted braille to be on. With it off, nothing is translated client
side, BRLTTY is doing the mapping after all, and the old table switching
carries on exactly as before.

### Emphasis across a change of table

A bold passage running from English into Russian opens with UEB's `⠘⠶` and
closes with the Russian table's `⠻`, instead of being opened and closed twice.
The indicators are found by asking each table rather than by knowing anything
about it, and the join happens only where both runs actually wrapped the
passage -- UEB marks two bold words individually rather than opening a
passage, and striking the opener off a neighbour that never opened anything
would leave a terminator closing nothing. Switch it off with
**braille-join-emphasis**.

Dots 7 and 8, for the attributes with no emphasis class, are spread across the
cells each character produced using the same map, so they come through
unchanged. **The Orca braille-formatting patch needed no change.**

### How a run's table is chosen

1. **Script**, which is certain and needs no minimum length. One Cyrillic word
   is Cyrillic however few words surround it -- which matters, because a
   braille line is shorter than the statistical detector's eight-word floor.
2. **The line's own detected language**, for a line script cannot place at all.
   There is no German script, so a wholly German line takes the language
   Polyglot detected for it, as the old per-line switching did.
3. **The configured default** for the unplaced parts of a *mixed* line, not the
   line's dominant language, or a Russian-heavy line would put its English
   words in a Russian table.
4. **The statistical detector** where languages share a script, believed only
   for a run holding enough natural words. A KeePassXC notification ending in
   `/usr/bin/gh` came back marked German and was shown in a German table within
   a minute of live testing.

### Settings

- **braille-mixed-language**, on by default.
- **braille-join-emphasis**, on by default.

### Tools

- `tools/braille-tables.py` -- a line translated three ways (one table, the
  dominant language's, per run) as braille, dot numbers and BRLAPI bytes, so a
  cell can be checked by hand against a table chart.
- `tools/braille-trace.py --check` -- reads back the lines that actually
  reached the display, re-translates them and compares. That is the one check
  reading the display cannot perform: a wrong cell still feels like a cell.

### Found in review

- **The cursor did not follow cells being removed**, and was clamped a cell
  short of a run's end whether or not anything had been removed -- so it moved
  left whenever it sat at the end of a run. It now shifts by the same rule as
  the position maps.
- **A reader with contracted braille off would have lost table switching
  altogether**: the guards keyed off "installed" rather than "actually
  deciding tables", so the BRLTTY switching stood down for a feature that was
  inert. There is now an `active` check, read live so toggling contracted
  braille takes effect without a restart.
- A table with a terminator but no opener had its terminator stripped, losing
  the only mark it made. The join now requires both halves.
- `tools/braille-trace.py` used `eval` to unquote a string out of the log. A
  log file is not somewhere to take code from; it uses `ast.literal_eval`.
- CI now compiles and lints `tools/` and the new test files, which it did not.

### Testing

156 rows for braille, 296 across the add-on. Verified on an APH Mantis Q40
over `brltty.path`, and every line logged re-translates to the same cells.

## 2.12.0

**An emphasis passage that crosses a change of table now opens in one table
and closes in the other.**

Translated run by run, liblouis closes an emphasis passage at the end of each
run and opens it again at the start of the next, because each call is a line to
itself and knows nothing of its neighbours. A bold phrase running from English
into Russian therefore came out opened and closed twice. For "the word is
really **привет** here" with the whole phrase bold:

    before   ⠘⠶⠮⠀⠘⠺⠀⠊⠎⠀⠗⠂⠇⠇⠽⠘⠄⠀⠻⠏⠗⠊⠺⠑⠞⠻⠀⠐⠓    29 cells
    after    ⠘⠶⠮⠀⠘⠺⠀⠊⠎⠀⠗⠂⠇⠇⠽⠀⠏⠗⠊⠺⠑⠞⠻⠀⠐⠓      26 cells

It opens with UEB's `⠘⠶` and closes with the Russian table's `⠻`, and the
redundant pair in the middle is gone.

**The indicators are found by asking each table, not by knowing anything about
it.** A probe is translated plain and emphasised; if the plain output appears
whole inside the emphasised one, whatever sits either side of it is the pair.
That holds for every wrapping table and fails cleanly for the rest, and the
answer is remembered per table and class.

**It joins only where both runs actually wrapped the passage.** This was the
flaw in the first attempt, caught in testing: a table that *can* wrap still
marks a short emphasis word by word -- UEB marks two bold words with an
indicator before each rather than opening a passage -- so striking the opener
off a neighbour that never opened anything left a terminator closing nothing.
Both sides must have used the wrapping regime, which is visible in the output.

Nothing else is touched: emphasis that stops at the boundary, a line with no
emphasis, the word regime, and a table with no such class all come out exactly
as before.

### Added

- Setting **braille-join-emphasis**, on by default, so the two behaviours can
  be compared on the display.
- 33 more test rows, most of them on the position maps after cells are removed:
  taking an indicator out of the middle of a line is exactly the operation that
  would make routing land one cell out.

### Fixed

- `liblouis.translate` mutates the typeform list it is given. Runs are handed a
  slice, which is a fresh list, so Orca's own array is not disturbed -- but it
  is worth knowing before reusing one.

## 2.11.1

**Formatting marks work across mixed tables, and 2.11.0 was wrong to say they
did not.**

2.11.0 listed emphasis as a known limitation, on the reasoning that Orca
computes the typeform once with the region's own table and hands the same
numbers to every run. Measured rather than assumed, that reasoning is wrong:
the bit for an emphasis class is a **liblouis constant**, not something a table
chooses. Bold is always 4, italic 1, underline 2 -- or 0 where the table has no
such class. Checked across all 265 tables installed here; no table returns
anything else.

So a typeform computed with one table is already correct for every other, and
emphasis comes out *better* than one table could manage: each run is marked in
its own script's convention. Bold Russian gets the Russian table's signs
(`⠻` either side), bold English gets UEB's bold passage indicators
(`⠘⠶` ... `⠘⠄`). A run whose table has no emphasis classes ignores the
typeform without erroring.

Dots 7 and 8 -- used for size, paragraph style and selection, which have no
emphasis class -- are spread across the cells each character produced using the
same `out_position` map, so they were never at risk either. The tests now run
Orca's own spreading loop against the joined maps.

**No change to the Orca braille-formatting patch was needed.**

### Added

- 17 test rows for formatting. The important one asserts the liblouis constant
  across a spread of tables, so if that ever changes a test fails instead of
  the braille going quietly wrong.
- A row recording a quirk of Orca's own: the mask for character *i* spreads
  from `out_position[i]` to `out_position[i+1]`, which handles one character
  becoming several cells but not several becoming one. In a contraction the
  last character owns the span, so marking only the "t" of "the" marks nothing.
  True with or without mixed tables, and invisible in practice because a real
  attribute run covers whole words.

### Known

- If the **default** contraction table has no emphasis classes, Orca produces
  no typeform at all and no run gets emphasis, even one whose table supports
  it. `en-ueb-g2.ctb` has them.

## 2.11.0

**Each language on a braille line now shows in its own table.**

An English sentence with a Russian phrase in it reads as English braille then
Russian braille, on one line. Until now braille could only ever be in one
table at a time, so Polyglot picked one per line: correct for the majority of
the line and wrong for the rest. For "the word is привет here" with an English
table, the Russian degraded to liblouis hex escapes -- 59 cells for a
23-character line, which does not even fit on a 40-cell display. Per run it is
17 cells and reads properly.

The approach is taken from the NVDA add-on BrailleLanguageSwitcher: Orca
contracts each region with one `louis.translate` call returning the cells and
two position maps, and that call is wrapped so each language run is translated
with its own table and the maps are rejoined with their offsets corrected.
Routing, the cursor and panning read those maps, so the maps are where the
risk is and where the tests are.

**BrlTTY turned out not to be the obstacle, and is now left alone entirely.**
BRLAPI's own documentation says its text path is a one-to-one character table
and that a client wanting contraction should do it itself and send dot
patterns. So liblouis is asked for dots rather than letters, by prefixing
`unicode.dis`, and BrlTTY renders the U+2800 block verbatim whatever its table
says. Consequences:

- `brlapi.setParameter` is no longer called at all. In the 2MB of log before
  this change there were 40 table-switching calls; after it, none. That is the
  round trip that once stopped Orca for 49 seconds with no display attached,
  gone rather than worked around.
- The display's **input** table is left where you put it. It was the same
  table Polyglot was changing underneath it, which is what made input tables a
  nuisance.

### How a run's table is chosen

- **Script** decides first, and needs no minimum length: one Cyrillic word is
  Cyrillic however few words surround it. This matters because a braille line
  is short and the statistical detector declines anything under eight words,
  so on braille it would almost always decline.
- **A line script cannot place at all** -- a wholly German line, there being no
  German script -- takes the language Polyglot detected for the line, which is
  what the old per-line switching used. Without this a German line would have
  regressed to the default table.
- **On a mixed line**, the parts script could not place take the configured
  default language, not the line's dominant one, or a Russian-dominant line
  would put its English words in a Russian table.
- **Where languages share a script**, the statistical detector is consulted,
  but a run is believed only if it holds at least *Minimum words to switch*
  natural words. Found on the Mantis within a minute of switching this on: a
  KeePassXC notification ending in `/usr/bin/gh` came back with that path
  marked German and showed it in a German table.

### Also

- New setting, **braille-mixed-language**, on by default.
- New `tools/braille-tables.py`: a line translated three ways, as braille, dot
  numbers and BRLAPI bytes.
- New `tools/braille-trace.py --check`: re-translates the lines Polyglot put on
  the display and compares, which is the one check reading the display cannot
  perform.
- Contracted braille must be on for any of this to run, since it is the only
  path on which Orca translates. With it off the log says so, rather than
  nothing happening for no visible reason.

## 2.10.1

Declares `WEBSITE`, so [Extension Updater][eu] can find this add-on's
releases. Orca reads that field with `ast`, without importing the extension,
and shows it as a link in Preferences -> User Extensions -> Info.

No behaviour changes.

[eu]: https://github.com/heath-toby/orca-extension-updater

## 2.10.0

**Emoticons are announced the way VoiceOver says them, and the wording follows
the verbosity setting you already have.** Toby: *"I don't think I've ever seen
smiley face. I'm more used to just smiley, frown, wink, which is what MacOS
VoiceOver would say, and it's a bit more brief, per the brief mode Polyglot
has."*

The pronunciations are a hardcoded table, not a looked-up list, so the wording
was entirely ours to choose — and it had only one form, the longer one. Each
entry now carries both:

- `:)` — brief "smiley", verbose "smiley face"
- `:(` — brief "frown", verbose "sad face"
- `;)` — brief "wink", verbose "winking face"
- `:D` — brief "grin", verbose "grinning face"
- `:/` — brief "confused", verbose "confused face"
- `:O` — brief "surprised", verbose "surprised face"
- `B)` — brief "cool", verbose "cool face"

Which one you get follows the existing **Unicode character names** setting
rather than adding a second verbosity control to hunt for: *Verbose* gets the
description, *Brief* gets the one salient word. Toby's is already Brief, so
this takes effect with nothing to configure.

*Off* also gets the short word rather than silence. That setting is about
naming Unicode characters, and emoticons have their own switch — "Speak text
emoticons" — for turning them off altogether. The accessible description on
that switch now says which setting controls the wording; its visible label is
unchanged.

Entries whose name was already a single word — shrug, heart, laughing,
shocked, happy, frustrated, unamused, horrified, table flip, disapproval — are
the same in both.

117 rows in the matrix suite: each wording at Brief and at Verbose, "off"
falling back to brief, every entry carrying both names, and the earlier rows
still holding — a non-ASCII emoticon surviving the Unicode pass, and a bare
colon or a clock time left alone.

## 2.9.1

**Emoticons were never announced when reading a line.** Reported by Toby:
*"Polyglot emoticon reporting is inop. I don't hear smiley for :), frown for
:(, or any other ones that may be in a dictionary."*

The table and the matcher were both fine -- `_expand_emoticons("hello :)")`
returns `"hello smiley face"` -- and the setting was on. The fault was where it
was called from. `SpeechPresenter._speak` takes, in Orca's own words, "a string
or a list from the speech generator", and `speak_line` passes **the list**:

```python
utterances = generator.generate_line(obj, start_offset, end_offset, line, context)
self._speak(utterances, obj=obj)
```

Both expansions in `_patched_speak` are guarded by
`isinstance(text, str)`, which is therefore False for every line read. Nothing
raised, nothing logged; the text simply went by.

Emoji and Unicode names were unaffected, which is why this looked like an
emoticon-specific bug: they are caught by `_expand_unpronounceable`, which
runs inside `adjust_for_presentation` on each utterance as a plain string. An
emoticon is pure ASCII and every character of it counts as "pronounceable", so
that pass leaves it alone -- it was the one transformation with no second home.

Emoticons are now expanded in `adjust_for_presentation` alongside the speech
dictionary and the Unicode pass, **before** the Unicode pass rather than after.
That ordering is load-bearing: the Unicode pass renames any character it does
not consider speakable, which takes a non-ASCII emoticon apart before it can be
matched -- `shrug ¯\_(ツ)_/¯` becomes `shrug macron \_(ツ)_/ macron`. It runs
after the dictionary, for the reason already recorded there: a rule should get
the chance to match the characters rather than the name they are about to be
given.

The calls in `_patched_speak` are left in place. Running twice is a no-op, and
they still cover anything reaching speech without coming through the funnel.

Nine new rows driving the real patched `adjust_for_presentation`: each
emoticon announced, one mid-sentence, the non-ASCII one surviving the Unicode
pass, a bare colon and a clock time left alone, and the setting honoured when
off. 112 rows in the matrix suite.

## 2.9.0

**Changing the braille table no longer stops Orca dead.** Reported by Toby:
*"when Polyglot tries changing the braille code, it causes Orca to completely
stop while it waits for that change to happen."*

`brlapi.setParameter` is a synchronous round trip, and with BRLTTY running but
no display attached it does not come back promptly. That state is ordinary now
rather than exotic: `brltty.path` starts the service when a Bluetooth display
appears and leaves it running after the display goes away. From Toby's own
log, with Orca's main thread inside the call:

```
15:24:08 _set_brltty_text_table: en -> ru
15:24:57 _set_brltty_text_table: ERROR Unexpected end of file
```

Forty-nine seconds of a wholly stopped screen reader -- no speech, no braille,
no keys. A healthy call finishes inside the same second (`20:02:16 de -> en`,
`20:02:16 done`), and one earlier line has no closing entry at all, so that
call never returned. Toby had been working around it by stopping `brltty.path`
whenever Bluetooth disconnected.

There is nothing to wait for either: nothing here reads the reply. So the
request goes to a worker thread and the caller returns at once -- measured
against a deliberately slow fake, **0.3 ms instead of 1500 ms**. Toby: *"Just
send the command through, and leave it there."*

- A single daemon worker thread, so a call stuck inside brlapi cannot hold up
  Orca's exit either.
- A burst of language changes collapses to its last member. Setting the
  intermediate tables would be extra round trips to arrive in the same place.
- **The worker writes nothing the main thread reads.** `_apply_braille_language`
  reads `_current_brltty_text_table` either side of a switch to decide whether
  anything moved, and the flash restore compares it against a snapshot; a
  worker clearing it on failure -- which the first cut of this did -- changes
  those answers underneath the thread making them. The worker keeps its own
  record and dedupes against that.
- **A failure is retried rather than latched.** The old code set a
  `_brltty_failed` flag on the first failure and never tried again, so a
  session begun while BRLTTY was down never set a text table again *for the
  rest of the session* -- including after a display was connected later,
  which with `brltty.path` is the normal order of events. Connection failures
  now back off for 30 seconds; a failed `setParameter` does not start that
  backoff at all, because the connection was fine and the next attempt should
  be free to reconnect at once.
- `uninstall()` had the same hang on the main thread, since disabling Polyglot
  restores the default tables. It queues the restore, sends a stop and waits a
  quarter of a second at most. The worker honours a stop *after* the last
  table, so the restore still gets through.

### And it does not ask at all when there is no display

Toby, after the above: *"Is there no way where we can actually find out
whether Orca successfully connected to the braille display... Preferably, we
needn't pole anything."* There is, and it needs neither a poll nor a
subscription.

`braille.has_braille_device()` is a **local read of Orca's own
`brlapi_ready`** -- no round trip to BRLTTY, nothing to wait for. Orca
maintains it properly: `_mark_brlapi_dead` clears it and schedules a
reconnect, the backoff doubles from 2s to a 60s cap, and it is set again once
a display reports a size. A computer braille table is a property of something
being displayed, so with no display Polyglot now records what the language
wants and sends nothing. That skips the 49-second call rather than surviving
it.

The display **coming back** is caught with no timer and no callback: the next
language change sees a display present where there was none and re-applies the
table that was skipped. Polyglot's hooks run on caret moves and focus changes,
so in practice that is within a keystroke. Once, not repeatedly.

The worker stays, and is not redundant. Orca's flag can only go false *after*
a failure, so there is always a window in which the display has gone and
nothing knows yet -- which is the window Toby was living in. The gate makes the
call unnecessary; the worker makes it survivable.

If `has_braille_device` ever stops existing, the gate treats that as "display
present" and carries on as before. Going quietly silent would be the worse
failure, and the worker is what makes carrying on safe.

23 rows in `tests-brltty-worker.py`, which stands a fake `brlapi` with a
sleeping `setParameter` in front of the real one -- so the hang is reproducible
with no BRLTTY and no display.

### The debug log gets dates, a size cap, and a quieter hot path

The log had reached **108 MB** and does not rotate. Worse than the size: every
line carried the **time only**, and the file spans days -- so a 108 MB log held
several lines stamped `19:37:47` with nothing to distinguish them. Reading a
time window out of it silently matches the wrong day, which cost an analysis
during this very investigation: a window anchored on `19:37:47` returned
old-format lines from a previous day and looked exactly like proof that a
newly installed build was not running. A timestamp without a date, in an
append-only log that spans days, is not a timestamp but a trap.

- Every line is now stamped `%Y-%m-%d %H:%M:%S`, and each session opens with a
  dated banner naming the size cap.
- The log rolls at 2 MB, keeping one previous copy as `debug.log.1`.
- `kill_flash` is one of the hottest paths in the add-on -- Orca kills a flash
  on essentially every presentation -- and it logged two lines every time, the
  kill and a full display dump. That was **107 of the last 400 lines**, all
  identical. It now logs only when the restore actually moved a table, which
  is the case anyone would want to read.

Note for anyone turning it off: the log is still gated on
`ORCA_POLYGLOT_DEBUG`, read once at import, so switching it off means editing
whatever sets that variable (here, a systemd user drop-in at
`~/.config/systemd/user/orca.service.d/polyglot-debug.conf`) and restarting
Orca. Polyglot has no in-dialog toggle for it yet.

### The voice patch now takes upstream's positional `context`

Reported by the weekly maintenance agent, #3, and left open for a week.
Upstream is `voice(self, key=None, context=None, *, obj, string, language,
dialect)`, so `context` is its second **positional** parameter. The patch took
`(self, key=None, **args)`, which works only because every Orca 51 caller
passes `context` by keyword or not at all. A positional one would raise
`TypeError: takes from 1 to 2 positional arguments but 3 were given`, and the
voice would be gone entirely -- not just Polyglot's part of it. CapitalBeep was
broken by exactly this shape once, when `spell_item` grew
`(obj, start_offset)`. `context` is named explicitly now and forwarded.

### The test suite had ten red rows, and they were the harness

`tests-language-matrix.py` was 87/97 before any of this. Every one of the ten
was downstream of the caret hook's first guard:

```python
if not braille_presenter.get_presenter().use_braille():
    return _original_caret_braille(self, obj)
```

That guard is correct -- there is no reason to move braille tables when there
is no braille -- but it is False in a test process with no display, so the hook
returned Orca's original, recorded nothing, and ten rows failed in a way that
looked like the switching being broken. The suite had not exercised the caret
path since the guard was added. It stubs `use_braille` now, and is 103/103.

All notable changes to Polyglot for Orca are documented here.

The format follows [Keep a Changelog](https://keepachangelog.com/en/1.1.0/),
and this project adheres to [Semantic Versioning](https://semver.org/).

## [2.8.4] — 2026-10-28

### Fixed

- **Typing in a terminal killed character echo, deletion feedback, typed-indent
  beeps and braille-table switching.** On Orca master (v51+), the terminal
  script `orca.scripts.terminal.script.Script` overrides `update_braille` with
  signature `(self, obj, offset)` and calls `super().update_braille(obj, offset)`
  — passing `offset` as a **positional** argument. The patched
  `_patched_update_braille` was declared as `(self, obj, **args)` and so only
  accepted keyword arguments. Every text-insert and text-delete event out of
  VTE raised:

  ```
  TypeError: _patched_update_braille() takes 2 positional arguments but 3 were given
  ```

  The exception propagated up through `_on_text_deleted` / `_on_text_inserted`,
  which the terminal path uses to drive character echo and deletion feedback —
  so neither fired. Typed-indent beeps (via the Indent Beeper add-on, which
  wraps the same handlers) stopped too. And because `_patched_update_braille`
  never ran to completion, Polyglot's own `_apply_braille_language` call never
  ran either, so the braille-table switch was silently broken in terminals
  specifically — a non-English line in Wayterm would not flip tables.

- Fix: the patch now accepts `(self, obj, *positional, **args)`. The call
  reads `offset` from whichever source it arrives in (keyword or positional)
  and forwards all parameters unchanged to the original. All three callers
  work:

  ```python
  self.update_braille(obj)                  # positional obj only
  self.update_braille(obj, offset=5)        # offset as keyword
  super().update_braille(obj, offset)       # offset as positional (terminal)
  ```

## [2.8.3] — 2026-10-09

### Fixed

- **A flash message left the display in the wrong language, and nothing put it
  back.** Focus a Russian paragraph and Orca says "Focus mode"; the message is
  English, so the display is switched into the English tables to render it —
  correctly. When the message ends, the line's own tables are supposed to come
  back. They did not. The Russian line stayed in English contraction until some
  unrelated event rebuilt it, which in a document being read rather than edited
  can be a very long time. From the debug log, focus landing on a Russian
  paragraph at 11:51:18 and the tables going to `en-ueb-g2` in the same second,
  with nothing taking them back:

  ```
  11:51:18 focus-braille: detected=ru
  11:51:18 _switch_language: en -> ru (also_braille=True)
  11:51:18 _speak: text='Focus mode' detected=en
  11:51:18 _set_contraction_table: ru-litbrl-detailed.utb -> en-ueb-g2.ctb
  ```

  The restore reads a snapshot of the focus line's tables, taken by
  `_record_focus_line_state()` when the line was last brailled. In 2.8.2 that
  call sat **after** the `return` that reports whether the tables moved:

  ```python
  return (_current_contraction_table, _current_brltty_text_table) != before
  _record_focus_line_state()   # never runs
  ```

  So the snapshot was never written. It stayed `None`, the restore found nothing
  to restore to and did nothing, and the flash's English tables simply stuck.

  The call now happens before the return. Python says nothing about a statement
  after a `return` — no warning, no error — and every test passed, because the
  rows covering the flash lifecycle asserted the tables after a *rebuild*, which
  still worked. The suite now fails on any unreachable statement anywhere in the
  interceptor, which is the only reliable guard against this shape of mistake.

  This was introduced in 2.8.2 when the three braille hooks were given a shared
  decision function; the snapshot was taken inside the old inline `update_braille`
  hook, and extracting the body left it stranded past the new return. 2.8.1 and
  earlier are unaffected.

- **The table came back, but the cells on the display did not.** Contracted
  braille is on, so every line caches the liblouis output it was translated
  into, and changing the table re-translates nothing. Orca drops those caches
  on its own restore paths — `_flash_callback`, and `kill_flash` with
  `restore_saved=True` — but `_prepare_refresh` kills the flash with
  `restore_saved=False` on *every* `refresh(stop_flash=True)`, and that path
  invalidates nothing. So the table was right and the cells were still the
  flash language's.

  Nothing rebuilt them afterwards either. In a document being read rather than
  edited, Orca does not call `update_braille` again for a long time, and a
  caret move inside the same object is answered by `try_reposition_cursor`
  straight from the cache:

  ```python
  if braille.try_reposition_cursor(obj):
      return          # no rebuild, no re-translation
  self.update_braille(obj)
  ```

  That is why moving the cursor did not help. The restore now drops the cached
  translation of every line on the display when it moves the table, and not
  when it doesn't — an English message on an English line should not cost a
  re-translation of the whole display.

- **The redraw was gated on the wrong thing.** "Did the table move?" was used
  as a proxy for "does the display need redrawing?", and it is not one. With
  the display state now in the log, that one wrong idea accounted for every
  remaining symptom, in three forms:

  1. **The flash restore was skipped on exactly the case that needed it.** A
     guard compared the focus line's tables against the snapshot taken at
     flash entry, and skipped the restore when they disagreed, reasoning that
     a line rendered during the flash must not be undone. But focus almost
     always moves during a flash — switching workspace announces the
     workspace, focus then lands on the document, and "Focus mode" flashes on
     top of that — so the snapshot is the previous window's language while the
     focus line is the new one's. When they disagree the tables are sitting at
     the *flash default*, not at the new line's language, so skipping left
     `en-ueb-g2` live on a Russian paragraph:

     ```
     flash restore: skipped (flash_default=True focus_line_unchanged=False)
     display[after kill_flash(False)]: table=en-ueb-g2.ctb
         showing="'\x043f''\x0430''\x043c''\x044f''\x0442'..."
     ```

     That is the Cyrillic falling through a table that cannot map it, shown as
     literal escapes. The restore now targets the line that has focus *now*,
     falling back to the snapshot, and the guard is gone. It is a no-op when a
     line really did render during the flash, because that render set the focus
     line's tables itself.

  2. **A focus change is itself reason to rebuild.** The display holds whatever
     Orca last brailled, which on a window switch is the *frame* — the window
     title — and Orca does not necessarily replace it. Gating on the table
     meant that returning to a Russian document while the Russian table
     happened to still be active left the title sitting there. In one
     five-minute session 138 focus changes declined to redraw on that
     reasoning, several onto a document whose title line was still showing.
     The focus hook now rebuilds whenever it settles a language for a text
     line; window furniture still yields nothing and is still left alone.

  3. **The table being right says nothing about the cells.** Contracted braille
     caches each line's liblouis output, so cells translated under a previous
     table stay until something re-translates them — and a caret move inside
     the same object is answered by `try_reposition_cursor` from that very
     cache. Measured: seventeen seconds of Cyrillic shown as escapes with
     `ru-litbrl-detailed.utb` active throughout and the cursor moving the whole
     time. Polyglot now tracks the table the cells on the display were
     translated under, separately from the table that is active, and the caret
     hook rebuilds when the two diverge even though nothing "changed".

- **The debug log says what cannot be inferred.** Diagnosing this from
  Polyglot's own log twice produced the wrong answer, because what Orca has on
  the display is not deducible from what Polyglot did. With
  `ORCA_POLYGLOT_DEBUG=1` the log now records, wherever a redraw was considered
  and declined, which line Orca is showing, whether a flash is up, which table
  is active, which table the cells were rendered under and whether that makes
  them stale — plus which flash hook fired and whether the restore ran or was
  skipped and why.

### Tests

- 71 → 97 rows. The new ones pin the focus-line snapshot on all three paths
  (caret move, focus change, rebuild), drive the flash round trip and assert the
  line's tables come back, keep the two guards that must not restore (a new line
  rendered during the flash, and no flash in progress), check the three
  lifecycle hooks the restore hangs off are actually patched, and fail on any
  unreachable statement in the module. Verified by restoring the 2.8.2 ordering:
  seven rows fail, including the symptom itself — the Russian line left in
  `en-ueb-g2` after the flash.
- Three more for the cache: the restore drops the cached translation of every
  displayed line when it moves the table, drops nothing when it doesn't, and
  the row covering the first case fails if the invalidation is removed.
- Nine more for the redraw gate, one group per form above: the window-switch
  sequence in order (English line, workspace flash, focus into the document,
  "Focus mode" on top) asserting the restore follows focus rather than the
  snapshot; a focus change onto a Russian line with the Russian table already
  live asserting it redraws anyway; and a display deliberately left holding
  cells from another table asserting the caret path rebuilds it, for the right
  object, and clears the staleness. Each group verified by reverting its own
  fix and watching only its own rows fail.
- The row named "no table change means no redraw" is gone. It asserted the
  wrong idea, which is why it was green through all three of the symptoms
  above. The harness's redraw spy also notes the re-translation a real redraw
  performs; without that it modelled nothing.
- The harness's stand-in for `_set_contraction_table` now carries BRLTTY's text
  table along with it, the way the real one does. Without that the text table
  never moved under test, so the rows reading it would have passed whatever the
  restore asked for.

## [2.8.2] — 2026-10-09

### Fixed

- **Braille stayed in the previous language while speech had already switched.**
  Reading a Russian passage, the voice went Russian immediately and the display
  resolutely did not — for many lines — until the caret happened to land in just
  the right place, at which point it worked. Panning along the line did not help
  either.

  2.8.1 made `update_braille` the single owner of the braille tables, which was
  right: only one table can be active at a time, so it belongs to the line on
  the display, and switching it part-way through a line is what produced hybrid
  cells. What 2.8.1 missed is that **Orca does not call `update_braille` on most
  caret moves.** On a caret move it calls `_update_braille_caret_position`,
  which tries to reposition the cursor on the line already displayed, and
  returns the moment that succeeds:

  ```python
  if braille.try_reposition_cursor(obj):
      return
  self.update_braille(obj)
  ```

  In a word processor the body of the document is one accessible, so arrowing
  from line to line takes that early return every time and never rebuilds the
  line. Measured from the debug log on a Russian document in LibreOffice:
  speech switched at 09:40:44 and `update_braille` did not fire until
  09:40:54 — ten seconds and many lines later, when the caret finally crossed
  into a different object. Panning fails for the same reason: it re-renders the
  existing line rather than rebuilding it.

  The table decision now also runs from `_update_braille_caret_position`, which
  fires on every caret move, before Orca re-renders. Both paths share one
  helper, so they cannot disagree, and braille remains owned by the focus line
  rather than by speech — within a line the detected language is constant, the
  per-line cache makes the repeat calls a string comparison, and
  `_switch_language` returns early when nothing changed, so a table is still
  never switched mid-line.

  The web script's own override calls `super()`, so patching the default script
  covers it; LibreOffice overrides `_on_caret_moved` but delegates to `super()`,
  which reaches the same place.

- **A table change drew nothing until something forced a redraw.** Switching the
  table is not the same as re-rendering: Orca caches each line's rendered form
  in `Line._info_cache`, and with contracted braille on that cache holds the
  liblouis output. If the caret had not moved, nothing invalidated it, so the
  display sat in the old table — sometimes still showing the previous caret
  position. Panning away and back was the manual workaround, because panning
  re-renders. Polyglot now invalidates the cached lines and calls
  `braille.refresh(pan_to_cursor=False, stop_flash=False)` whenever it actually
  moves a table, and then asks the active script to **rebuild the line for that
  object** so the display corrects itself.

  Rebuilding rather than refreshing is the point. `braille.refresh` redraws
  whatever is in `braille._STATE.lines`, and those lines belong to whatever Orca
  last brailled — which on a window switch is the *frame*, i.e. the window
  title. Orca does not necessarily rebuild once focus moves on to the document:
  measured, 18 seconds passed between focus landing on a Russian paragraph and
  the next `update_braille`. So refreshing re-asserted the window title in the
  new table and left it there until the reader panned. Asking the script to
  rebuild gives the right content, in the right table, panned the way Orca pans
  it. There is no recursion, because `update_braille` is itself patched and
  re-enters the shared helper, which finds the table already correct and reports
  no change.

  Where there is no active script to rebuild with, it falls back to a refresh
  with `pan_to_cursor=True` — Orca's own default, and load-bearing: a rebuild or
  a flash-message restore leaves the viewport at the start of the line, and the
  start of an Orca braille line is the window title and the app name.
  `stop_flash=False` keeps a flash message from being cut off underneath.

- **Switching windows left the previous window's table in place.** A window
  switch moves no caret, so neither braille hook fired. Focus changes all funnel
  through `FocusManager.set_locus_of_focus` — `window:activate` ends in exactly
  that call — so the table is now settled there too, before the original runs,
  since the object is handed in and the line can be read straight off it. Window
  furniture is not text, so a frame or a button still returns None from
  `_container_line` and cannot drag the table off the content.

### Changed

- `_is_app_ignored` moved from a closure inside the patch installer to module
  level, so the shared braille helper can see it. Nested callers resolve it as a
  global instead of a closure cell, which changes nothing for them.

### Tests

- `tests-language-matrix.py` is 48 rows → **71**. New rows drive the
  per-caret-move path, the focus-change path, and the forced re-render, instead
  of `update_braille`. Each group was confirmed to fail with its own fix
  reverted — including the viewport flag and the rebuild-versus-refresh choice,
  each of which has rows of its own. 71/71 in `markup_text` and `always`, 64/71
  in `markup_only` — the same seven documented mode failures as before, since a
  bare German line has no script signal to detect.

## [2.8.1] — 2026-10-08

### Fixed

- **A line whose braille table changed was rendered half in the old table.**
  Moving onto a German line showed something that was neither German nor
  English: the right number of cells, but hybrid dots — 1246 where German
  wants 46 — and it stayed that way until you moved off the line and back.

  Only one braille table can be active at a time, so the line on the display
  owns it, and `update_braille` is the one place that decides. That was
  always the design; it was documented in `_switch_language`'s own
  docstring. But `also_braille` defaulted to `True`, and four speech-side
  call sites simply did not pass `False`: two in `_patched_speak`, one in its
  markup-only branch, and one in `_patched_speak_character`. Speech runs
  after `update_braille` has settled the line, once per utterance and once
  per character, so a single English word or echoed letter re-pointed both
  the liblouis contraction table and BRLTTY's computer-braille table at
  English while the German line was still on the display. Changing BRLTTY's
  table re-renders what is already there, which is why the cell count stayed
  German and the dots did not. Arrowing down and back up ran
  `update_braille` again and put it right.

  Found in the debug log as `speak_char: char='n' lang=en` followed by
  `_switch_language: de -> en (also_braille=True)`, in gedit, on a German
  document.

  `also_braille` now defaults to `False`, so braille is opt-in and
  `update_braille` is the only caller that asks for it. A new call site that
  forgets is now harmless rather than wrong.

- **IPA and Unicode-braille lines got their table only by accident.** Both
  are braille-only sentinels: they name a contraction table and have no
  voice, so neither is ever an enabled language — and `_language_of_line`
  keeps only enabled languages. In `markup_text` and `always` modes the
  braille path therefore never saw them, and their tables were being set
  purely as a side effect of the speech-side leak above. Closing that leak
  without this would have taken IPA and Unicode-braille braille away
  altogether. `update_braille` now asks for them outright, through a new
  `_braille_sentinel`.

### Added

- Eight rows in `tests-language-matrix.py` (48 total), covering what the
  modes have in common: whatever table the focus line settles on, speaking
  English on it — as an utterance, a character, or a short label — must not
  move it; and a Unicode-braille or IPA line must get its table from the
  braille path. Each half was checked by reverting it: the three ownership
  rows fail with the leak restored, and the two sentinel rows fail with the
  leak closed but the sentinel lookup removed.

## [2.8.0] — 2026-10-06

### Changed

- **Polyglot is an Orca extension now, not a block in
  `orca-customizations.py`.** It installs into
  `~/.local/share/orca/extensions/polyglot/` and is loaded by Orca 51's own
  extension loader, which is what the 2.x series has been building towards.
  What that buys:

  - Orca manages the lifecycle. `on_ready`, `on_enabled` and `on_disabled`
    apply and remove the patches, so turning Polyglot off in Orca's
    preferences actually stops it and a reload does not stack a second set
    of patches on the first. Every patch is recorded with what was there
    before and restored exactly, verified by fingerprinting Orca's own
    methods before, during and after a disable.
  - Settings live in Orca's per-extension store
    (`/org/gnome/orca/default/extensions/polyglot/settings`), alongside
    every other extension's, and are imported once from the old
    `org.gnome.Orca.Polyglot` schema and the older JSON file. Nothing to do
    by hand.
  - The keybinding is registered as an Orca `KeyboardCommand`, so
    Orca+Shift+L appears in Orca's own key bindings list under "Polyglot"
    rather than being bolted on.
  - Orca approves an extension by hashing every file in its directory, so
    only code lives in the package. The venv, word lists, custom character
    names, speech dictionary and debug log live in
    `~/.local/share/orca/polyglot/`, which also means the venv -- whose
    scripts bake in an absolute path -- never has to be rebuilt when the
    package moves.

  `install.sh` removes the old `# --- polyglot begin ---` block from
  `orca-customizations.py` if it finds one, and carries settings and custom
  character names over from a `polyglot_v50` or `polyglot_v51` install.

- **Phoneme rules are gone**, rather than stored and never applied. A rule
  type that could only ever do nothing was not worth a third of the editor,
  and phonetic notation is not reachable through Speech Dispatcher's text
  protocol in any case. A rule of an unknown kind -- including a phoneme
  rule saved by 2.7.0 -- is now ignored with a line in the log rather than
  applied as a literal text replacement, which is what would otherwise have
  happened to it.

- The **Language detection** mode description now says what Markup only
  actually leaves out: word lists and statistical detection both, so text
  in a language that shares the Latin alphabet is read in the default
  language unless it is tagged. The labels are unchanged.

### Fixed

- **The Test field in the rule editor stopped working as soon as a
  dictionary had been saved.** `preview()` substitutes the unsaved rules
  and calls `apply()`, which calls `load()`, which compared the file's
  modification time against what it had last read, decided the rules in
  memory were stale and read the saved ones back over the ones being
  previewed. Every rule then reported "No change", which is precisely the
  answer the field exists to disprove. It had no saved dictionary to trip
  over when it was written, so it tested clean; seven rows of the matrix
  caught it once there was one.

- **Character-by-character flicker in Markup only mode.** A space and a
  letter reached their language by different routes: the letter through the
  mode's own rule, which reads nothing out of Latin text and so gave the
  default language, and the space -- having nothing to detect from at all --
  through the line it sits in, where the full detector ran regardless of
  mode. On a German line that meant English letters and German spaces. Line
  detection now honours the detection mode, so every character of a line
  agrees, and a new matrix row checks exactly that in every mode.

- **A backslash in a text replacement broke the rule.** A text rule's
  replacement went to `re.sub` as a replacement template, so `\1` in it was
  read as a group reference; a pattern with no groups then raised at
  substitution time, and the rule was disabled for the session with nothing
  but a line in the log to say so. A text replacement is now literal both
  ways, which is what "text replacement" means.

- **A line's language could be cached against a volatile value.** The line
  cache stored whatever `detect()` returned, including the current language
  it falls back to when nothing is found -- so reading a short line while
  German was current pinned that line to German for the rest of the session.
  Only positively detected languages are cached now.

- **Disabling Polyglot left three things behind.** Orca's locale for role
  and symbol names (so Orca went on saying "Schaltfläche" with nothing
  running to explain it), the liblouis contraction table, and the BRLTTY
  text table. All three are restored now, and the BrlAPI connection is
  closed -- a disabled extension should not be holding one open.

- **Every settings change leaked a Lingua model.** The cache on Lingua
  lookups was an `lru_cache` on a method, which caches on `(self, text)` and
  so holds a strong reference to every detector it is called on. Settings
  are re-read on every change, each time building a new detector with a
  built Lingua model, and the old ones were never collected. The cache is
  an instance attribute now.

### Removed

- Dead state in the braille path: a remembered focus-line text and names
  locale, written on every line change and read by nothing. Worth removing
  rather than leaving: every bug in character language resolution has come
  from a remembered line record drifting out of step with what Orca was
  actually speaking, and this was the last of them.

- Unused helpers: `available_voices.all_voices`,
  `speech_dictionary.describe`, `speech_interceptor.get_config` and
  `get_detector`.

### Notes

- The test matrix is **40 rows**, run as `POLYGLOT_TEST_MODE=<mode>
  python3 tests-language-matrix.py`: **markup_text 40/40, always 40/40,
  markup_only 33/40**. The seven markup_only failures are the German rows
  and are that mode's documented behaviour -- German is Latin script, and
  that mode reads nothing out of the text itself. They now fail
  *uniformly*, which is the point of the flicker fix above: wrong in one
  language is a mode's limitation, wrong in two within one line was a bug.

## [2.7.0] — 2026-10-06

### Added

- **A speech dictionary with patterns, not just word swaps.** Speech ->
  Edit Speech Dictionary. Orca has a pronunciation dictionary of its own,
  but it is a flat word list: it splits the text on non-word characters and
  looks each word up exactly, so it can turn "ACME" into "acky" and nothing
  more. It cannot match a phrase, cannot tell "US" from "us" (keys are
  lowercased when saved, and Orca's own source carries a TODO about it), and
  **has no regular expressions** -- the question could not be answered from
  the dialog because the answer is no.

  Two kinds of rule:

  1. **Text replacement** -- a literal swap, optionally case-sensitive and
     optionally whole-words-only.
  2. **Regular expression** -- with backreferences, so `#(\d+)` ->
     `number \1` says "number 5" for "#5", while `#([A-Za-z]\w*)` ->
     `hash tag \1` says "hash tag LINUX" for "#LINUX".

  Each rule can be limited to one language, which is the part Orca cannot
  do: a rule for German text need not fire in English.

  Rules are applied in order, with Move Up and Move Down to change it, and
  live outside the extension package in
  `~/.local/share/orca/polyglot/speech_dictionary.json`, because Orca
  approves an extension by hashing its directory.

- **A Test field in the rule editor**, which is the point rather than a
  nicety: a regular expression that does not work gives no clue why, and
  none of it is visible without being read aloud. Typing a sample shows what
  the rule does to it, updated on every keystroke, and the OK button stays
  insensitive while the rule is invalid, with the reason stated.

### Security

- **A runaway regular expression cannot reach the speech path.** A pattern
  like `(a+)+b` against a run of a's does not finish in any useful time, and
  Python's `re` has no timeout to interrupt it with; on the speech path that
  freezes Orca outright, which for a screen reader is the worst failure
  there is. Three layers:

  1. Nested repetition is refused when a rule is saved, with an explanation
     of what to write instead.
  2. Any other pattern is run against inputs built to provoke backtracking
     -- long runs, near-misses -- **in a subprocess with a time limit**, so
     one that cannot be interrupted is killed rather than taking Orca with
     it.
  3. A pattern that survives all that but still takes over 50 ms in use is
     disabled for the session with a warning.

  Layer 1 also guards the apply path, not just the editor, so a rule written
  into the file by hand cannot hang speech either.

### Fixed

- **`tests-language-matrix.py` was testing the wrong detection mode.** It
  set `detection_mode` before calling `install()`, which calls
  `Config.load()` and reads the stored value straight back over it. Every
  run so far has therefore tested whichever mode was saved rather than the
  one it named. The mode is now set after install and can be chosen with
  `POLYGLOT_TEST_MODE`. Results: **markup_text 36/36, always 36/36,
  markup_only 30/36** -- the six failures are the German rows, and are that
  mode's documented behaviour rather than new breakage. See README.

## [2.6.1] — 2026-10-04

### Fixed

- **The braille contraction table was switched to and fro several times per
  focus change.** Found in a real debug log: inside gedit, on a German
  document, `update_braille` reported `en`, `de`, `en`, `de` within one
  second, each switch loading a liblouis table and making a BrlTTY round
  trip. The speech path had resolved the same line as German correctly at
  the same moment, which is what showed the braille side to be wrong rather
  than merely busy.

  The cause: `update_braille` asked for a line from whatever object Orca
  handed it — a frame, a label, a toolbar — and detected a language from
  whatever came back. It now resolves its line through the same
  `_container_line` the speech path uses, which returns None for an object
  that is not text, and leaves the table alone in that case.

  Detection for the line is also now shared with the speech path's cache, so
  the repeated calls Orca makes for one event cost a string comparison
  rather than a fresh detection and a churned word buffer.

### Added

- Four braille rows in `tests-language-matrix.py`: the table follows a
  German line and an English line, a button and a frame do not move it at
  all, and repeated calls for one line do not re-switch. 22 rows in total,
  all green.

  Two flaws in the test harness itself were fixed while writing them, both
  of which would have produced green rows for the wrong reason: the stub for
  `_set_contraction_table` did not mimic the real function's early return,
  so a repeat call looked like a switch; and the braille helper swallowed
  every exception, so a row could pass because nothing had run.

## [2.6.0] — 2026-10-04

Today's run of fixes to character and short-string language resolution had
reached the point where each one broke the last. This replaces the lot with
one rule, and deletes the machinery they had accumulated.

### Changed

- **Text with no language of its own now asks the object it came from,
  rather than consulting remembered state.** A single character, a space, a
  two-letter label: nothing in the text says what language it is. Every bug
  in this area came from the previous approach — a module-level record of
  "the line currently being navigated" that had to be kept in step with
  whatever Orca was actually speaking, and repeatedly was not.

  `_context_language(obj, string)` reads the answer off the structure
  instead, in three cases:

  1. **No object** — nothing to ask, so this is text being typed. The
     current language is right: it is what the accumulating words have been
     teaching.
  2. **An object that is not text** — a button, a menu item. Its label is
     the window's own furniture and belongs in the system language.
  3. **An object that is text** — detect its line. Every character of a
     German paragraph gets the same answer, spaces and punctuation
     included, and it stays right however much unrelated speech happens in
     between.

  Nothing can go stale, because nothing is remembered beyond a cache keyed
  on the line text itself: a different line simply misses.

### Removed

- `_in_char_navigation` and the `speak_character_at_offset` wrapper that set
  it; `_note_navigated_line`, `_navigated_line_language`, `_nav_line_text`
  and `_nav_line_language`; `_string_belongs_to_navigated_line`;
  `_is_single_character`; `_context_language_for_voice`; `_markup_hint_for`;
  and `_reset_language_on_app_change` with its two call sites. All were
  scaffolding for the remembered-record design, and the application-change
  reset is no longer needed at all — case 2 above handles window chrome
  directly.

### Fixed

- **Orca announced roles in the wrong language indefinitely.** Two early
  returns in `_switch_language` — "already the current language" and the
  re-entrancy guard — were both reached before `_set_orca_names_locale`, so
  Orca's own vocabulary could stay stuck on German ("Schaltfläche" for
  "button") long after the voice had returned to English. Worse, that
  German then fed straight back into detection, which is its own reason for
  the language to stick. The names locale is now set before either return;
  it is cached and idempotent, so the cost is a comparison.

### Added

- `tests-language-matrix.py` — every case checked in one run, as a table.
  Each fix today was verified in isolation and broke another case that was
  not being checked at the same time; this is the thing that should have
  existed first. 17 rows: characters of German, English and Russian lines
  including spaces, with the current language variously poisoned; a Cyrillic
  character inside a German line; sixteen UI labels; a German UI phrase;
  typing starting from the previous language and learning; whole-line
  detection; number-heavy text not splitting; real mixing splitting; and the
  names locale tracking the language.

## [2.5.1] — 2026-10-04

### Fixed

- **Character reading broke again in 2.5.0.** Preferring the default
  language for text that is not part of the remembered line was right for a
  button label and wrong for a character: a character is always being read
  out of some line, so when the line is not on record the language in use is
  the best thing left, and the default is certainly wrong. One character is
  now excluded from that fallback — the length of the string is what tells a
  character being spelled from a label like "OK".

- **Per-character membership testing removed from the character path.**
  Asking whether a character occurs in the remembered line is nearly
  useless, since almost every letter occurs in almost every line: it mostly
  answers yes, and answers inconsistently across the characters of one
  line — the same flicker as 2.2.2. The record is kept current by
  `_note_navigated_line` on every navigation keystroke, so it is simply
  trusted. Membership is still tested for multi-character strings, where it
  is cheap insurance against a label borrowing from a line.

- **The application-change reset no longer clears the remembered line.** It
  runs from the voice path, which is reached *after* the navigation path has
  resolved the line for that keystroke, so clearing there threw away a
  record just set and the first character announced after every application
  change lost its language. Resetting the current language is enough; the
  record cannot mislead for long, because a navigation keystroke refreshes
  it and a label has to pass the membership test to borrow from it.

  Confirmed this was never what fixed the labels: with the clearing gone,
  0 of 18 remain correct after tabbing.

### Verified

Five character-navigation scenarios, all 0 wrong and 0 mid-line changes:
record present; record cleared with the current language German; a stale
record refreshed by navigation; the current language poisoned to English;
and spaces specifically. Plus labels correct in the same window and after
tabbing, typing still learning, and the detector suite unchanged.

## [2.5.0] — 2026-10-04

### Fixed

- **Short button labels were read in the German voice when tabbing between
  windows.** "OK", "Go", "Up" and "No" are all under three characters, so
  there is nothing in them to detect a language from — and the context they
  fell back to was still whatever the last document had established. Four
  of twenty-four common UI labels came out German after reading a German
  page.

  Three changes, each closing a different part of it:

  1. **Focus moving to another application returns the language to the
     default and forgets the remembered line.** A window's chrome is in the
     system language, not in the language of whatever was last read. Orca
     keeps one script per application, so the active script changing is the
     signal — an identity comparison, no AT-SPI round trip.
  2. **A remembered line may only lend its language to its own text.** Every
     character of a German line passes, spaces included; a button in some
     other element does not. Where it does not, the default language is
     preferred over whatever was last spoken, because there is no positive
     evidence for anything else. (This is a per-*string* test, unlike the
     per-character one that made characters within a line disagree in
     2.2.2.)
  3. **Markup is consulted for text with no content, even in Always mode.**
     That mode means "do not trust markup over our own reading of the text",
     not "ignore it when we have no reading at all".

  Making that work needed one more thing: `detect` returns the current
  language when it has nothing to go on, which silently masked all of the
  above. It is now asked for a plain "no" when the text has no content, via
  the new public `language_detector.has_content`.

  Measured: tabbing from a German document to another window, 0 of 18
  labels in the wrong language (was 4); short labels in the *same* window as
  German text also now English; and the German line itself still reads
  entirely in German, spaces included.

## [2.4.1] — 2026-10-04

### Fixed

- **Spaces and punctuation on a non-English line were announced in English.**
  A side effect of 2.4.0. Stopping single characters from being
  content-detected was right, but detection was also the only thing tagging
  the character's voice with a language — so `SpeechGenerator.voice` fell
  through to Orca's own resolution, which reads the language from the text
  attributes at that offset, finds nothing in an unmarked document, and
  uses the global voice.

  That matters most for characters with no sound of their own. The name a
  space or a comma is given comes from Speech Dispatcher's symbol table for
  whichever language the voice is set to, so an English-voiced space is
  announced "space" in the middle of a German sentence.

  A string too short to detect from now takes its language from context
  instead: the line being navigated, or the current language. Nothing is
  detected, so the per-character flicker stays fixed.

  Measured on a 44-character German line, counting the language on each
  announcement as it reaches the speech server: all 44 now go out as German,
  including all 7 spaces, and they still do when the current language has
  been left on English by something else.

- **Typing is excluded from that**, by the same test as everywhere else: an
  object to read the character from means existing text, no object means
  typing. Otherwise a single typed character would have taken the language
  of whatever line the caret was last on, undoing the learning. Verified:
  typing English after a German line still starts German and settles on
  English.

- **Characters Polyglot names itself** — arrows, box drawing, emoji — were
  spoken with `acss=None`, which is the global voice for the same reason.
  They now carry the current language, so an arrow in a German line is
  named in German.

## [2.4.0] — 2026-10-03

### Fixed

- **Characters were still being detected individually, so the voice changed
  from one keypress to the next.** Two causes, both independent of the 2.3.1
  fix:

  1. `SpeechGenerator.voice` ran full content detection on whatever string it
     was given — **including a single character**. The word lists decline on
     one letter, but Lingua will happily name a language for it, and letters
     are shared between languages, so the answer was close to a coin toss.
     Asked once per keypress while arrowing along a line, that is exactly
     "processing each individual character every time it is read". Text
     shorter than three characters is now never content-detected; the script
     tier is unaffected, so a lone Cyrillic letter is still Russian.

  2. **Web content never took the path that knew about lines.** Caret
     navigation goes through `speak_character_at_offset`, but
     `scripts/web/script.py` announces navigated characters by calling
     `speak_character` directly, so the navigation flag was never set and
     browsing looked like typing. Navigation is now recognised by Orca
     passing an object to read the character from — typing echo passes none
     — which covers web content, spelling and flat review as well as caret
     navigation.

  Measured on the web path, which was the one still flickering: German,
  English and German lines again, 0 mid-line language changes in each.

### Removed

- **The "Switch pause (seconds)" setting is gone.** It and its
  `time.sleep()` dated from the initial release with no recorded rationale,
  and the duration never had a purpose: each utterance already carries its
  own voice before being queued, and separate utterances already produce an
  audible break. What it was really asking — whether to mark the boundary
  between two languages — is now answered by Orca's own **insert pauses
  between utterances** preference, which is the same question, and still
  skipped at punctuation level "all" so the full stop is not read aloud.
  The stored key is reset on the first save.

## [2.3.1] — 2026-10-03

### Fixed

- **Characters within one line disagreed about their language.** 2.2.2 decided
  whether to trust the remembered line by asking whether the character being
  spoken appeared anywhere in that line's text. That is a *per-character*
  test, so whenever the record was stale the answer depended on which letters
  happened to occur in the previous line — and letters are shared between
  languages, so the answer changed from keypress to keypress. Reading an
  English line with a stale German record gave this, for 57 characters:

  ```
  DDDDDEDDDDDDDDEDDDDDDDEDEDDDDEDDDDDDDDDEDDDDDDDEEDDDDDDDD
  ```

  Fourteen language changes inside one line, 49 characters wrong.

  The record is now keyed off the **line**, not the character: the navigation
  entry point resolves the line for the object and offset Orca is announcing,
  re-detects it only when it has actually changed, and every character in that
  line then gets the same answer. Measured across German, English and Russian
  lines, and an English line whose every letter also occurs in the German one:
  **0 mid-line language changes** in all of them. A Cyrillic character still
  overrides on script, and a notification arriving mid-line no longer disturbs
  the rest of it.

  Kept apart from the `_focus_line_*` snapshot, which belongs to the braille
  flash save/restore and must not be written from the speech path.

### Changed

- The language-boundary marker now **ends the previous segment** instead of
  opening the next one, which is both how Orca does it and acoustically what
  is wanted: the sentence break is spoken in the voice that is finishing, not
  the one starting. Segments are therefore queued one behind, so a segment can
  be marked once the following one is known to be in another language.

## [2.3.0] — 2026-10-03

### Fixed

- **Speech and the keyboard froze on mixed-language lines.** The
  mixed-language path called `time.sleep(language_switch_pause)` on Orca's
  main loop between segments, once per language change. At the default 0.3s
  that is 0.3s of frozen keyboard, AT-SPI and speech per switch — and a
  156-word alternating line produces 23 switches, so **6.9 seconds** of dead
  main loop for one line. Measured.

  Replaced with Orca's own idiom for a pause: end the previous utterance and
  let the synthesiser's sentence prosody provide the gap, exactly as
  `speech_generator._generate_pause` does, and skipped at punctuation level
  "all" for the same reason Orca skips it. The separate speak calls already
  produced an audible break, so nothing is lost. **The setting is no longer
  a duration** — any value above zero marks the boundary, 0 leaves it
  unmarked. Its label is unchanged.

- **Numbers were read as German.** `detect_multiple_languages_of` is handed
  the raw text, noise and all — it has to be, since character offsets are
  needed back — and on number-heavy prose it mislabels badly. "I have 1
  apple 2 oranges 3 pears 4 plums and 5 bananas in the basket" came back as
  German for the first half, with no German in it at all. That spurious
  switch then triggered the sleep above, which is why numbers and freezing
  arrived together.

  Mixed-language segments are now weighed against the word lists, which have
  the final say when they are sure, and neighbours that then agree are
  merged back into one segment. Four number-heavy English lines that used to
  split no longer split at all; genuinely mixed German and Russian text still
  splits correctly.

### Changed

- **Typing analyses again, as it did before 2.2.2.** Reading a character and
  typing a character both arrive at `speech_presenter.speak_character` and
  are otherwise indistinguishable, but they want opposite things: a
  navigated character belongs to a line whose language is known, while a
  typed one has no line yet — only what has been typed so far, whose
  language has to be learned as it grows. 2.2.2 gave both the line's
  language, which fixed navigation and broke typing.

  Orca separates them one level up: caret navigation and flat review go
  through `speak_character_at_offset`, while typing and key echo call
  `speak_character` directly. Wrapping the former is enough to tell the two
  apart. Navigation reads the line's language; typing goes back to the
  ordinary detection chain, so it starts in whichever language was previous
  and switches as the words accumulate.

  Measured: navigating a German line after an English utterance, 0 of 10
  characters wrong; typing English after a German line starts German and
  settles on English by the fourth character; typing German after an English
  line does the reverse.

## [2.2.2] — 2026-10-03

### Changed

- **A character is now read in the language of the line it is in.** A single
  character has no language of its own -- a Latin letter is a Latin letter --
  so character announcements had nothing to go on and fell back to
  `_current_language`, which is volatile: any utterance between two
  keystrokes (a notification, a status message, a role name) moves it. The
  result was arrowing through a German line and hearing every letter, and
  every comma and space, in English.

  The line's language was already being detected and recorded, in
  `_record_focus_line_state`, but only the braille flash save/restore ever
  read it. Character announcements now consult it, and the recorded line
  text goes with it so a character that cannot have come from that line
  falls back rather than trusting a stale record.

  The resolution order for a character is now: the language Orca resolved
  from markup (except in **Always** mode, which ignores markup by
  definition), then the character's own Unicode script, then the line's
  language, then the current language, then the default. The script still
  outranks the line, so a Cyrillic letter inside a German line is read as
  Russian.

  Measured, arrowing through a German line after an English utterance has
  moved the current language: 16 of 16 characters read in the wrong
  language before, 0 of 16 after.

### Fixed

- The markup language hint in character announcements was compared raw, so
  Orca handing over `en-GB` or `de_DE` never matched a configured language
  and the hint was silently discarded. It is now normalised the same way
  the rest of the add-on normalises language tags.

- The character-language chain in **Markup only** mode had an unreachable
  branch: it assigned the default language before trying the Unicode-script
  fallback, so the fallback could never run. All modes now share one chain.

## [2.2.1] — 2026-10-03

### Fixed

- **Everything was read in the last foreign voice used.** 2.2.0 emitted an
  utterance carrying only a language, on the assumption that Orca would
  always supply a voice. It does not, and cannot: `apply_voice_set` has
  nothing to add for a language with no voice set, and it deliberately
  never maps a language onto the global set — so the user's main language
  got no voice at all.

  Speech Dispatcher's synthesis voice is connection state.
  `speechdispatcherfactory._set_family` sends `set_synthesis_voice` only
  when the family carries a name, and never clears it. Recorded what
  actually reached the server for `de -> en -> ru -> en`:

  ```
  de: set_synthesis_voice('viktor-embedded-high')   set_language de
  en: *** nothing ***                               set_language en
  ru: set_synthesis_voice('yuri-embedded-high')     set_language ru
  en: *** nothing ***                               set_language en
  ```

  So every English utterance after a German or Russian one was spoken by
  that voice. `set_language` could not rescue it, a single-language
  embedded voice ignoring it. This is what made line reading erratic,
  punctuation come out in the wrong language, and typing echo sound German
  or Russian on English text.

  Polyglot now names a concrete voice for every language it switches to,
  taken from Speech Dispatcher when the user has no voice set for it. A
  configured voice set still overrides it — `apply_voice_overrides` merges
  the set's family over ours — so tuned voices are untouched.

- **Short utterances could not get back to the default language.** The
  word-threshold rule is meant to stop a stray line dragging the voice off
  the language you mostly read; it was also making the way back just as
  slow. A one-word utterance had to be matched by a run of agreeing
  detections, so after a single German line every short English utterance
  kept being read in German. Typing echo, arriving one word at a time, was
  the worst case, and character echo never recovered at all, having no
  content to detect from. Returning to the default language is now
  immediate on confident evidence.

- **Word-list evidence now outranks Lingua on short text.** Measured on
  single words, Lingua is confidently wrong often enough to matter — it
  calls "Kaffee" English at 0.91 and "Zucker" English at 0.94 — while the
  word lists have both as German-exclusive and are right. A verdict too
  thin to conclude but unambiguous (words from one language's list and no
  other's) now claims the answer rather than letting Lingua have it, and
  still goes through the stability rule.

  Measured effect, reading a German sentence word by word after making
  "return to default" cheap: 5 of 10 words wrongly read as English before
  this, 0 of 10 after. Typing English after a German line: 8 of 10 words
  wrong in 2.2.0, 2 of 10 now (the two being "I" and "am", which no word
  list claims). The dictionary tier's score on short UI fragments rose
  from 12/16 to 16/16.

## [2.2.0] — 2026-10-03

### Changed

- **Voices are Orca's job now.** Polyglot no longer stores a voice, rate,
  pitch or volume per language. It tags each utterance with nothing but a
  language, and Orca 51's `speech_manager.apply_voice_set` overlays the
  matching voice set — which the user configures in Orca's own
  **Voice Sets** preferences, with Orca's own previews and keybindings.

  Measured: an ACSS carrying only `lang='de'` comes back from
  `apply_voice_set` as `viktor-embedded-high` at the configured rate,
  pitch, inflection and volume. A language with no voice set still works —
  Speech Dispatcher is told to switch language and picks its own voice.

  This also fixes a quiet old trap: a language used to be skipped unless it
  had a voice name stored, so enabling one without choosing a voice meant
  it silently never switched. Ticking it is now enough.

- **The Languages page is a list of tick boxes and braille tables.** The
  per-language "Customize..." dialog is gone, because voice, rate, pitch
  and volume all moved to Orca. The braille contraction table is the one
  per-language setting voice sets do not cover, so it stays — inline on the
  row rather than behind a dialog that would otherwise hold one combo box.

- Uppercase, hyperlink and system voice types are now handled by Orca's own
  per-voice-type lookup inside the voice set, rather than by Polyglot
  overlaying them itself.

### Added

- **A one-time import of the old per-language voices into Orca voice
  sets**, so upgrading does not silently discard tuned voices. It is
  deliberately conservative: a language Orca already has a voice set for is
  left alone, the default language is skipped (the global set already is
  the main voice), and volume is only copied when it falls within Orca's
  0–10 range, because Polyglot's spin button allowed 0–100 and a larger
  number cannot be trusted to mean the same thing.

- `available_voices.py` — 73 lines that answer the one question left after
  the above: which languages Speech Dispatcher has a voice for. Replaces
  `voice_mapper.py` (293 lines), which discovered every voice, parsed
  Orca's `user-settings.conf` by hand (with a lenient JSON fallback for
  when that file is malformed) and maintained a voice table.
  `config_ui` now shares this instead of carrying a second copy of the
  Speech Dispatcher query.

### Removed

- `voice_mapper.py`, `VoiceMapper`, `get_mapper()`, the per-language ACSS
  cache, `auto_configure_from_profiles`, `sync_from_voices`, and
  `LanguageSettingsDialog`.
- The `voice-name`, `voice-lang`, `voice-dialect`, `rate`, `average-pitch`
  and `gain` settings per language. They are pruned from the store on the
  first save after the import above.

### Fixed

- **Per-language settings were never pruned from the store.** The prune
  path had a `get_all_keys()` fast path and a fallback for stores without
  one; `ExtensionSettings` has no such method, so the fallback was the only
  path ever taken — and it worked out which languages to prune from
  `enabled_languages`, which by save time no longer contains the language
  the user had just unticked. Nothing was ever removed. `Config` now
  remembers the languages the store was loaded with.

## [2.1.0] — 2026-10-03

### Added

- **Dictionary-based language detection.** A third detection tier that
  decides by counting word-list membership: of the words on this line,
  how many are in the German list and in no other? No model, no
  training, no confidence score — just set membership, so a wrong answer
  can always be explained by naming the words that caused it.

  The decision is made on *exclusive* words — those held by exactly one
  enabled language. Shared vocabulary ("Information", "Radio") is real in
  both languages and so tells us nothing, while "der" and "the" each
  settle the matter on their own.

  Three 30,000-word lists come to under 1 MB and answer in about 0.03 ms,
  against Lingua's 292 MB shared library and 0.11 ms on the same text.

- **`fetch-dictionaries.sh`** installs the word lists into
  `~/.local/share/orca/polyglot/dictionaries/<lang>.txt` — plain text,
  one word per line, most frequent first, meant to be read and edited.
  They live in the data directory rather than the extension package
  because Orca approves an extension by hashing every file in its
  directory, so a list added after install would un-approve the add-on.

  The lists are cross-pruned as they are written. A subtitle corpus is
  full of the other languages — "this" is the 17th most common word in
  the English list and the 5262nd in the German one, because German
  subtitles quote English — and left in, those words destroy the signal
  entirely. A word is dropped from a language when another language ranks
  it at least 5x more highly.

  A hunspell/myspell `.dic` is used for any language with no list of its
  own. Those hold stems rather than written forms ("Haus" is listed,
  "Häuser" is not), so a frequency list beats them for this purpose.

- **Configurable detection order** (Settings → Detection → Word Lists).
  Script first is right when each script belongs to one language —
  Cyrillic text is Russian, and no word list improves on that. Word lists
  first is right when two enabled languages share a script, since Russian
  and Ukrainian are both Cyrillic and only the words can separate them.

- **Word-list tuning**: words unique to one language (default 2), minimum
  share of those words (default 0.60), and most common words to load
  (default 30000).

### Changed

- `LanguageDetector.detect` now walks a configurable list of tiers
  instead of a hardcoded script-then-Lingua pair. The word-threshold
  stability rule moved into a shared `_commit`, so one knob governs how
  twitchy every content-based tier is.

- The dictionary tier is inactive until word lists for at least two
  languages are installed. With one list, every hit would win and every
  unknown word would look like a miss, so it stays out of the chain.

- Word lists count as content-based detection, so they are consulted only
  in the **Markup + text** and **Always** detection modes. **Markup only**
  still runs Unicode script detection alone.

- `emoji` dependency upgraded to 2.16.0. `lingua-language-detector` 2.2.0
  is current.

### Fixed

- `detect(fallback_to_current=False)` now really does return `None` when
  no tier finds a signal. The Lingua tier used to return the current
  language from several of its own exit paths, which the documented
  behaviour said it would not do.

## [1.1.10] — 2026-05-12

### Fixed

- **Multi-component emoji names (ZWJ sequences) like
  `:family_man_woman_girl:` no longer mangle when preceded by a
  literal label colon.** `_expand_emojis`'s regex was
  `r":([^:]+):"` — character class excluded colons but not
  whitespace. For input "Family: :family_man_woman_girl:", that
  greedily matched `": :"` (label colon, space, emoji's leading
  colon) before reaching the real emoji name, eating its start
  and leaving the rest unmatched. Symptom: ZWJ family sequences
  rendered as `"Family family_man_woman_girl:"` with underscores
  un-substituted and a trailing colon. Fix is a one-character
  regex tweak — `[^\s:]` instead of `[^:]` — so the emoji name
  match can't span whitespace.

  Now reads cleanly:
  - `"Family: 👨‍👩‍👧"` → `"Family: family man woman girl"`
  - `"Reactions: 👨‍👩‍👧‍👦 then 🇬🇧"` →
    `"Reactions: family man woman girl boy then United Kingdom"`
  - Label colons in non-emoji contexts (URLs, times like
    `12:30`, `var:value`) pass through untouched.

## [1.1.9] — 2026-05-12

### Fixed

- **Flag emoji (regional-indicator pairs) silently dropped from
  speech and braille after v1.1.8.** The v1.1.8 regional-indicator
  silencing in `_is_invisible_formatting` fired in
  `_expand_unpronounceable`, which runs in
  `presenter.adjust_for_presentation` — that's *upstream* of
  `_patched_speak`'s `_expand_emojis` call. So the regional
  indicators were stripped from the text before the emoji module
  ever saw them, and the flag was never resolved to its country
  name. Symptom: a chat message ending in `🇬🇧` produced silence
  instead of "United Kingdom".
- **Fix**: `_expand_unpronounceable` now runs whole-string emoji
  expansion FIRST (idempotent — if `_patched_speak` runs it again
  later, the second call no-ops). Multi-codepoint sequences
  (flag pairs, heart+VS-16, ZWJ family sequences) get resolved to
  their full names while their constituent codepoints are still
  intact. Orphan regional indicators (a single unpaired letter)
  still get silenced in brief mode, since they're not part of a
  valid emoji sequence.

## [1.1.8] — 2026-05-12

### Changed

- **Brief-mode Unicode announcements now silence variation
  selectors and regional indicator letters.** Both were leaking
  through the existing invisible-formatting filter because
  variation selectors are category Mn (combining mark) and
  regional indicators are So (other symbol) — neither caught
  by the catch-all Cf check.
  - **Variation selectors** U+FE00..FE0F + U+E0100..E01EF.
    VS-16 in particular is attached to most emoji to request
    emoji-style rendering; you'd hear "red heart variation
    selector 16" instead of just "red heart". Now: silent in
    brief, still named in verbose for users who need to know.
  - **Regional indicator letters** U+1F1E6..1F1FF. Pairs of
    these form flag emojis ("🇬🇧" = "G" + "B" → UK flag); the
    emoji module resolves complete pairs into country names in
    line reading. Reading each letter individually as "REGIONAL
    INDICATOR SYMBOL LETTER G" added noise without information.
    Now: silent in brief, still named in verbose.

Verbose mode is unchanged — both ranges still announce by name
for users who want to know about every codepoint. Skin-tone
emoji modifiers (U+1F3FB..1F3FF) are left as-is: they carry real
semantic content and already read tolerably ("medium skin tone"
etc.) via the emoji module.

## [1.1.7] — 2026-05-12

### Fixed

- **Flash restore no longer undoes legitimate post-flash language
  switches.** When a flash message (e.g. "Focus mode" on app
  switch) was active and the user navigated into content of a
  different language during the flash, `_patched_speak` correctly
  switched braille tables to the new language — and then the
  flash's `_restore_pre_flash_state` ran on flash expiry and put
  the tables back to the pre-flash values. The user had to bump
  the caret (line up + line down) to trigger another
  `update_braille` and re-switch the tables. Symptom traced
  live in the debug log:

      _speak: trust acss lang=de text='Versuchen wir, …'
      _set_contraction_table: en -> de           ← correct
      _set_brltty_text_table: en -> de
      _set_contraction_table: de -> en           ← flash restore stomped it
      _set_brltty_text_table: de -> en

  Restore now checks two conditions before applying: (a) the
  tables are still at the flash-default values (no speech-side
  switch has happened), AND (b) `_focus_line_*` is unchanged
  (no `update_braille` has fired for a new line). If either
  changed during the flash, the current state already reflects
  the right language for what the user is doing — leave alone.
- Dropped `_current_language` and `_current_names_locale` from
  flash save/restore. Those are speech-side state and self-
  correct on the next voice resolution. Restoring them
  unconditionally was the secondary mechanism causing the
  symptom above to feel "sticky" even after a single caret
  movement (it took a `update_braille` to fully clear).

## [1.1.6] — 2026-05-12

### Changed

- **The "Split mixed-language text into segments" setting is now
  the single switch for mid-line language changes.** With it
  **off** (default), every line speaks (and brailles) in its
  dominant language — the value `AXObject.get_locale` reports for
  the paragraph / line obj. With it **on**, per-segment markup
  and Lingua-driven splitting can flip mid-line as before.
  - `_patched_voice` ignores `args.language` (range-specific
    markup from `generate_line`'s `split_substring_by_language`)
    in non-mixed mode. Falls through to obj-locale, which is one
    consistent value per line.
  - `_patched_speak` trusts the ACSS family.lang voice() resolved
    in non-mixed mode. Skips per-utterance text detection, which
    was the source of word-navigation language flips on
    statistically-ambiguous short text. The "Words before
    switching" threshold becomes largely advisory in non-mixed
    mode; switches still happen but at line boundaries (where
    update_braille drives them), not per word.

Fixes the user-reported pattern: "word navigation sometimes
thinks I'm reading English, then line navigation correctly says
German" — the line's obj-locale is consistent; only per-utterance
detection on a single word's worth of text was ambiguous.

The mixed-language checkbox stays as the user-facing knob for
"I have multilingual content and want mid-line switching".

## [1.1.5] — 2026-05-05

### Fixed

- **`_switch_language` no longer short-circuits braille work when
  the same language has already been set with `also_braille=False`.**
  Speech-side patches pass `also_braille=False` so they don't flap
  tables mid-utterance; they still update `_current_language`.
  When `_patched_update_braille` then called `_switch_language` for
  the same language with the default `also_braille=True`, the early
  return `if lang_code == _current_language: return` fired *before*
  reaching the braille block — so tables stayed on the previous
  language indefinitely. Symptom: caught live on the user's debug
  log:

      _switch_language: en -> de (also_braille=False)
      update_braille: detected=de         ← never followed by a set_contraction_table

  Fix: only short-circuit when the caller doesn't want braille
  switched. If `also_braille=True`, fall through so the table-
  level helpers can decide whether they're actually no-ops (they
  already short-circuit on identical values, so this is cheap).

## [1.1.4] — 2026-05-05

### Fixed

- **`_patched_speak` now switches braille tables again** (reverts
  the `also_braille=False` from v1.1.2 for this patch only).
  v1.1.2 disabled it to fix the flash-snapshot bug; v1.1.3
  introduced the `_focus_line_*` tracker which makes the flash
  snapshot correct *regardless* of what speech-side patches do.
  With that protection in place, restoring v1.1.0's speech-driven
  table updates is safe — and it restores speech's role as a
  "second pass" that corrects any miss from `update_braille`.
  Symptom this fixes: in *always* mode (Lingua statistical
  detection), braille tables would lag a long way behind speech
  — German content reading in default tables for half a passage
  before switching, and not switching back to default until well
  past the word threshold.
- **`_patched_speak_character` markup-only fallback chain** —
  removed the `_focus_line_language` step that v1.1.3 added,
  reverted `detect_character` to `fallback_to_current=True`. The
  `_focus_line_language` tracker was stale on intra-line caret
  movement (update_braille doesn't fire there), so it could
  point at a previous line's language. The detector's own
  `_current_language` is kept fresh by speech and is the better
  per-character fallback.

`_patched_voice` keeps `also_braille=False`. Voice() is called
per-segment in mixed-language line reading; if it switched braille
each call, the line's braille would flap mid-line between
segment languages. The line should braille in one language (the
dominant or first), set once by `update_braille`. Speech-side
calls (speak, speak_character) are different — they're per
utterance / per character within a single language context, so
their table updates are corrective, not flappy.

## [1.1.3] — 2026-05-05

Restores two pre-v1.1.2 behaviours that the v1.1.2 architectural
change accidentally regressed, by introducing a "focus line"
state tracker that decouples flash-message correctness from
speech-side mutations.

### Fixed

- **Character navigation now updates braille tables again.** v1.1.2
  blanket-disabled braille-table switching from speech-side patches
  to fix a flash-message snapshot bug. But Orca's `update_braille`
  doesn't always fire on intra-line caret movement, so the braille
  table stayed stale during character navigation and the user had
  to scroll line-by-line for braille to track language changes.
  `_patched_speak_character` now switches braille tables again
  (the bug it was indirectly causing is fixed differently — see
  next entry).
- **Character speech now falls back to the focus line's language
  before defaulting.** When `voice()` couldn't resolve a markup
  language for a single character and the character itself had no
  script signal (i.e., plain Latin in a markup-tagged line), the
  fallback chain hit "default language" — so a Latin character in
  a German-marked line would silently read in English. Chain is
  now: voice()'s ACSS family.lang → Unicode-script detection →
  focus-line language → default. Closes the "markup reads right
  on line, but character navigation reads English" gap.
- **Flash-message snapshot now reads from a focus-line tracker
  rather than `_current_*`.** This is what makes the two fixes
  above safe to ship together. `_record_focus_line_state` runs
  inside `_patched_update_braille` after the language switch, and
  the flash hook saves/restores that snapshot — so speech for the
  flash message can perturb `_current_*` (which it does, because
  `_patched_speak` still detects the flash language) without
  contaminating the saved focus-line state. The v1.1.2 fix
  prevented contamination by stopping speech-side patches from
  touching braille at all; this release prevents it via state
  separation instead, which is the right architectural answer.

## [1.1.2] — 2026-05-05

Polish release fixing one **High** issue and a handful of **Medium**
and **Low** items that surfaced in a follow-up audit of the v1.1.1
flash-message work.

### Fixed

- **Flash message snapshot was taken too late.** Orca calls
  `speech.speak()` *before* `braille.display_message()`, and our
  `_patched_speak` was switching braille tables as a side effect of
  detecting the flash text's language. By the time
  `_patched_display_message` snapshotted the "current" tables, they
  were already the flash's language, not the focus line's — so the
  later "restore" put braille onto the wrong tables for a window
  after the flash. Symptom: focus on an English line, German
  notification arrives, after the flash the still-displayed English
  line was in German contraction / BRLTTY tables until the next
  AT-SPI event triggered `update_braille`. **Fix at the root**:
  `_patched_speak`, `_patched_speak_character`, and `_patched_voice`
  no longer touch braille tables (`_switch_language` accepts an
  `also_braille=False` argument they all pass). `_patched_update_braille`
  is now the sole authority for the contraction + BRLTTY text tables;
  the snapshot at flash entry is correct by construction.
- **Flash patches now wrap their bodies in try/except and respect
  `_config.enabled`** — bringing them in line with every other
  monkey-patch in the module. A transient error in our save/restore
  no longer prevents Orca's flash from rendering.
- **Flash-state save/restore now covers `_current_language` and the
  symbol-name locale**, not just the two braille tables. After a
  flash, character announcements no longer use the flash's name
  locale ("Komma" for a comma in an English line).
- **Replaced the dual-`None` "in flash" gate with an explicit
  `_in_flash` boolean**, fixing a sentinel collision where the very
  first event after Orca startup could "save" `(None, None)` and
  leave the state machine confused.
- **`_set_contraction_table` no longer caches the new value before
  the underlying call succeeds.** A transient liblouis error would
  previously leave the cache claiming a successful set, suppressing
  future same-value calls.
- **`_switch_to_default_braille_tables` now switches contraction +
  BRLTTY together or not at all** — half-switched states (BRLTTY on
  one language, contraction on another) produced wrong braille.
- **`_patched_kill_flash(restore_saved=False)` now restores
  pre-flash state too.** Caller-overwrite is a harmless cache hit;
  caller-no-overwrite (detection_mode=off, empty text, short-circuit
  paths) gets the right tables instead of leaving the flash's tables
  to stick.
- **Detection mode "Off" now writes `detection_mode = "off"`**
  instead of leaving the prior value in place. State transitions are
  cleaner; no behavioural change in normal use.

### Removed

- Dead constant `_STATISTICAL_MODES` in `config.py`.

## [1.1.1] — 2026-05-05

### Fixed

- **Flash messages now use the default-language braille tables** and
  revert when the focus line is restored. Previously, a flash
  (notification, time announcement, mode string) inherited whichever
  braille tables were active for the focus line — so a German line
  followed by an English notification flashed in German contraction,
  or with German computer-braille text-table mappings on BRLTTY.
  Worse, after the flash, the line content sometimes stayed on the
  flash's tables until the next caret movement. Now: on
  `display_message`, contraction (liblouis) and BRLTTY text table
  switch to the default language; on `_flash_callback` and
  `kill_flash(restore_saved=True)`, both tables restore to whatever
  was active before the flash, *before* Orca re-renders the focus
  line.

## [1.1.0] — 2026-05-04

### Added

- **Detection-mode combo** replaces the previous on/off toggle. Four
  values:
  - **Off** — never switch language. Emoji and Unicode-character reading
    still work.
  - **Markup only** — trust language tags from documents and Orca (which
    include AT-SPI text-attribute language and Orca 50's own markup-aware
    detection), plus deterministic Unicode-script detection for non-Latin
    scripts (Cyrillic, Arabic, BRAILLE, IPA, …). Skips statistical
    detection — short technical text is no longer misclassified.
  - **Markup + text** *(default)* — markup or script signals, plus Lingua
    statistical detection on plain Latin-script text. This matches the
    previous default behaviour.
  - **Always (ignore markup)** — never trust markup hints; always run our
    own full detection. Useful when document `lang` attributes are stale.
- **Object-locale fallback.** When `voice()` is called without an explicit
  language argument (paragraph and phrase reads via Ctrl+Up/Ctrl+Down),
  Polyglot now consults `AXObject.get_locale(obj)` — the same path
  Orca's built-in resolver uses — so per-language voice profiles and
  braille tables follow paragraph navigation, not just line navigation.
- **Localised symbol announcements.** When the active language changes,
  Orca's character/symbol-name modules (`mathsymbols`, `keynames`,
  `cmdnames`, …) reload under that locale via `setLocaleForNames`.
  Reading German content announces "Komma" with the German voice;
  switching back to English content reverts to "comma". Cached so the
  reload only fires on actual locale transitions.
- **Unicode braille auto-detection.** Lines made of U+2800–U+28FF braille
  pattern characters automatically switch the liblouis contraction table
  to `unicode-braille.utb` so the raw dot patterns are preserved on a
  refreshable display. No manual setting change needed for transcription
  work.
- **Configurable mixed-language word cap** (Detection page → Mixed
  Language → "Max words for mixed-language detection", default 600). Long
  multi-language lines no longer hang Orca on Lingua's high-accuracy
  splitter.
- Per-sentence and per-word chunking for mixed-language detection on
  long text — Lingua now sees short chunks individually instead of one
  monolithic call.
- Language-code normalisation across BCP 47 (`de-DE`, `en-Latn-US`),
  POSIX locale (`de_DE`, `de_DE.UTF-8`, `de@variant`), and stray casing
  variants. All collapse to a bare ISO 639-1 code.
- `is-configured` GSettings sentinel so deliberately clearing every
  language is no longer treated as a fresh install on next start.

### Fixed

- **BRAILLE and IPA auto-switching now actually fire** from the
  dispatcher. The contraction-table swap was wired up at every layer
  except the topmost `detect()` check, which gated on
  `enabled_languages` and so silently rejected the sentinel codes.
- **Markup-only mode no longer keeps a stale voice across context
  switches** (alt-tab, app changes, paragraph navigation). The detector's
  internal "current language" stayed out of sync with the speech
  interceptor's, so `_patched_speak` would echo the previous language
  whenever there was no script signal in the new context.
- **First-run auto-config writes to the correct contraction-table key**
  (`contraction_table`, not the orphaned `braille_table`); the
  auto-discovered braille table from existing Orca per-language profiles
  is no longer silently dropped on first save.
- **Sentinel script mappings populated on first run** — IPA and BRAILLE
  rows on the Scripts page no longer require a second Orca launch to
  appear.
- `_load_gsettings` no longer clobbers `script_to_language` defaults when
  the GSettings store has the schema's empty default.
- `_extract_default_profile_settings` resolves `rate`, `average-pitch`,
  and `gain` independently across `profiles.default` and `general`. A
  profile that only set `rate` no longer shadows `general`'s pitch and
  gain.
- `_patched_voice` now guards `_detector` against `None` so debug logs
  don't fill with `AttributeError`s when the addon is enabled but no
  languages are configured yet.
- `_patched_say_all` guards `_config` against `None` (consistent with
  every other patch entry point).
- Removed dead `_patch_braille_refresh` function (defined but never
  called; reached into Orca-internal `_STATE.lines`).

### Changed

- `_patched_speak` markup-only path now only overwrites the caller's ACSS
  when no ACSS was passed in, matching `_patched_speak_character`'s
  policy. Preserves uppercase/hyperlink overrides voice() merged in
  upstream.
- `LanguageDetector.detect()` and `detect_character()` accept a
  `fallback_to_current` kwarg. With `False`, callers get `None` for
  no-signal text instead of a stale previous language. Side-effect-free
  in this mode — the detector's `_current_language` is no longer
  mutated as a side effect of a fallback=False call.

## [1.0.0]

Initial release.

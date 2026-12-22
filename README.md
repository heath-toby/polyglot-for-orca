# Polyglot for Orca

An add-on for the [Orca screen reader](https://wiki.gnome.org/Projects/Orca) on Linux that enhances speech and braille with automatic language switching, emoji reading, and Unicode character pronunciation.

**This version is for Orca 51** (GNOME 49+), where it installs as a user extension. Version
1.x loaded itself from `orca-customizations.py` and is what to use on Orca 50 and earlier.

## Why this add-on when Orca has built-in language switching?

Orca switches voice when a document *tells* it the language. Polyglot is for everything else:

- **Detection, not just markup** -- Orca needs a language tag. Polyglot reads the text itself:
  Unicode script, then word lists, then a statistical model, in an order you choose. Most text
  on a Linux desktop carries no language tag at all.
- **Braille** -- Orca's own switching is speech-only. Polyglot switches both the liblouis
  contraction table and the BrlTTY text table, and keeps them in step with the focused line.
- **Characters, spaces and punctuation** -- a single character has no language, so Orca reads
  it in whatever voice is current. Polyglot answers from the line it sits in, which is why
  arrowing along a German sentence reads its commas and spaces in German too.
- **Mixed lines** -- one line, several languages, each segment in its own voice.
- **A speech dictionary with patterns** -- Orca's pronunciation dictionary swaps whole words
  and nothing else. See [Speech dictionary](#speech-dictionary).
- **Emoji and Unicode character reading** -- speaks emoji names and Unicode character names
  that TTS engines cannot pronounce.

Voices themselves are Orca's job: Polyglot tags an utterance with a language and Orca applies
the voice set you configured for it. See [Voices](#voices).

## Features

### Language Switching
- **Automatic voice switching** -- detects the language of text as it is spoken and tags the utterance with that language. Orca then applies the voice you configured for it in **Orca Preferences -> Voice Sets**, with its rate, pitch, inflection and volume. Polyglot deliberately stores no voices of its own; see [Voices](#voices).
- **Mixed-language support** -- detects multiple languages on the same line and speaks each segment with the correct voice **and shows each in its own braille table**, so an English sentence with a Russian phrase in it reads as English braille then Russian braille on one line.
- **Characters follow their line** -- arrowing through a line announces each character, comma and space in that line's language. A character has no language of its own, so the line it sits in is the only sensible answer, and the answer comes from asking the object Orca is speaking about rather than from anything Polyglot remembers. A non-Latin character still overrides it, so a Cyrillic letter in a German line is read as Russian.
- **Window chrome stays in the system language** -- a button, a menu item or a tab is not text, which is what tells Polyglot it is looking at the window's own furniture rather than at content. Those are read in your default language, so short labels are not announced in the language of whatever document you were just in.
- **Typing learns as you go** -- typed text has no object to ask, which is what distinguishes it from navigation. It starts in whichever language was previous and switches once enough words have accumulated to be sure.
- **Braille contraction table switching** -- picks the liblouis contraction table per language *run* within a line, falling back to the line's own language where a run has no script of its own to go by.
- **No BrlTTY table switching** -- it is no longer needed, and not doing it is better. Cells leave Orca as Unicode braille, which BrlTTY renders verbatim whatever its own table says, so the table Polyglot used to change per line is left alone. That removes the `brlapi.setParameter` round trip that could stop Orca outright, and leaves the display's **input** table where you put it, since it was the same table.
- **Three-tier detection** -- Unicode script analysis (instant, for Cyrillic, Arabic, Hebrew, Greek, CJK, etc.), then plain word lists (counts how many words belong to each language and to no other), then the [Lingua](https://github.com/pemistahl/lingua-py) library for anything the word lists cannot settle. The order is configurable. See [Word lists](#word-lists).
- **Default language bias** -- the default language is given priority to prevent false switches on short technical text like terminal commands.
- **Uppercase voice preservation** -- uppercase pitch changes and other voice-type overrides (hyperlink, system) keep working across a language switch, because Orca resolves the voice type inside the language's voice set.

### Emoji and Unicode Character Reading
- **Emoji reading** -- expands emojis to their spoken names (e.g. "grinning face", "thumbs up"). Works during line reading, character navigation, and flat review. Names follow the detected language, so emojis in German text are spoken in German ("grinsendes Gesicht", "Daumen hoch"), in Russian as Russian, and so on. Supports 14 languages.
- **Unicode character pronunciation** -- speaks the names of characters that TTS engines normally can't pronounce, covering virtually all of Unicode: box drawing characters, arrows, mathematical operators, geometric shapes, currency symbols, fractions, superscripts, subscripts, dashes, quotation marks, musical symbols, card suits, braille patterns, technical symbols, dingbats, and more. Common symbols use friendly names (e.g. "copyright", "en dash", "one half", "infinity"). Repeated characters are collapsed (e.g. "80 light horizontal characters" instead of silence).
- **Independent of language switching** -- emoji and Unicode character reading works even with auto language switching disabled.

### Setup and Configuration
- **Auto-configuration** -- on first launch, enables every language Speech Dispatcher has a voice for. No manual setup required.
- **Keeps up with your voices** -- on every launch, a language whose voices have all gone is dropped from detection. Whether a *particular* voice still exists is Orca's business, and Orca's Voice Sets page says so.
- **Settings dialog** -- press Orca+Shift+L to open settings at any time.

## Requirements

- **Orca 51 or later** -- Polyglot is a user extension, and the extension system did
  not exist before 51. (Version 1.x loaded itself from `orca-customizations.py` and
  works on Orca 50 and earlier.)
- **Python 3.10+**
- **Speech Dispatcher** with at least one TTS engine installed (e.g. espeak-ng, RHVoice, Piper)
- **pip** or **python3-venv** (for installing dependencies)

### Optional

- **BrlTTY** -- for braille display support and text table switching
- **liblouis** -- for contracted braille output (usually installed with Orca)
- Multiple TTS voices in different languages (the add-on discovers these automatically)
- **Word lists** -- for dictionary-based detection. Not bundled; run
  `./fetch-dictionaries.sh` to install them. See [Word lists](#word-lists).

## Installation

```bash
git clone https://github.com/heath-toby/polyglot-for-orca.git
cd polyglot-for-orca
./install.sh
orca --replace &
```

The installer puts **code only** in `~/.local/share/orca/extensions/polyglot/` and
approves it with `orca --approve-extension polyglot`. Everything else — the Python venv
holding `lingua` and `emoji`, your custom character names, the debug log — goes in
Polyglot's data directory, `~/.local/share/orca/polyglot/`.

That split is not tidiness. Orca approves a user extension by hashing **every file in its
directory** and refuses to load it if anything changed since approval, logging only a
debug line. Anything written at runtime therefore has to live outside the package, or the
extension would quietly stop loading. Keeping the venv out has a second benefit: its
scripts bake in an absolute path, so a venv inside the package would need rebuilding every
time the package moved.

Orca re-checks the hash on every start, so after editing anything under `polyglot/`
re-run `./install.sh` — it re-approves as part of installing.

### Upgrading from version 1.x

Nothing to do. Settings used to live in a private GSettings schema,
`org.gnome.Orca.Polyglot` (and before that a JSON file); they now use Orca's own
per-extension settings store. The first time the extension runs it imports every value
from whichever old backend it finds and marks the import done so it never runs twice.

Orca's store is one flat dictionary per extension, so the per-language relocatable
schemas are flattened to `languages.<code>.<setting>` keys — dots are legal in extension
setting names. Your per-language voice, rate, pitch, gain and braille contraction table
all come across.

The installer also rescues your custom character names from a pre-extension install
folder, and builds a fresh venv in the data directory.

## Uninstallation

```bash
chmod +x uninstall.sh
./uninstall.sh
```

This completely removes the add-on and restores Orca to its original state. If you had other customizations in `orca-customizations.py`, they are preserved.

## Usage

Once installed, Polyglot works automatically. Navigate text as usual -- when the language of the text changes, the voice and braille table switch to match. Emojis and special Unicode characters are spoken by name during all types of navigation.

### Settings

Press **Orca+Shift+L** to open the settings dialog. From here you can:

- Choose a language detection mode (Off, Markup only, Markup + text, Always — see below)
- Enable or disable Unicode character reading including emojis (independent of language switching)
- Edit the speech dictionary: text, pattern and per-language pronunciation rules (see [Speech dictionary](#speech-dictionary))
- Enable or disable mixed-language detection (speech only; braille always uses whole-line detection). Whether a language boundary is marked with a short break follows Orca's own "insert pauses between utterances" setting.
- Choose which languages are active
- Set the default language
- Tick the languages to detect, and set each one's braille contraction table
- Choose the detection order and tune the word lists (see [Word lists](#word-lists))
- Map Unicode scripts to languages (e.g. Cyrillic to Russian)
- Set the word threshold (how many words before switching)

Orca+Shift+L is the **only** place Polyglot is configured. Orca Preferences → User
Extensions → Polyglot is where you enable, disable, remove or read information about the
extension, but its **Settings button is deliberately inactive**: Orca's generated
preferences dialog can only render simple declarative controls, and Polyglot's settings
are nothing like a flat form — a per-language list of tick boxes and braille tables, a
script-to-language mapping editor, a custom character name editor. None of that can be
declared, and there is no hook to supply a custom dialog in its place, so declaring
preferences would only produce a second, poorer settings dialog beside the real one.

### Voices

Polyglot does not store voices. It works out *which language* is being spoken and tags the
utterance with it; Orca supplies the voice.

Configure them in **Orca Preferences -> Voice Sets**. "New Voice Set" creates a set for a
specific language, and each set holds a voice (person), rate, pitch, inflection and volume
per voice type — default, uppercase, hyperlink, system. Orca's own previews apply, and you
can bind a key to any set from the Commands page.

This replaces the per-language voice table Polyglot used to keep, for three reasons worth
stating: Orca's dialog has working previews where a generated extension pane cannot, the
voice-type overlay (uppercase pitch, hyperlink voice) is handled properly rather than
re-implemented, and there is only one place to look when a voice is wrong.

A language with **no** voice set still works. Polyglot names the first Speech Dispatcher
voice for that language and leaves rate and pitch at your global settings, so set a voice
set up only when you want that language to sound different.

Polyglot has to name *some* voice, which is worth knowing if you wonder why it still talks
about voices at all. Speech Dispatcher's synthesis voice is connection state: Orca sends
`set_synthesis_voice` only when a voice is named, and never clears it. An utterance that
named no voice would be spoken by whatever voice the previous one selected — so after a
German line, English would come out in the German voice, and `set_language` cannot rescue
it because a single-language embedded voice ignores it. Naming a voice for every language
is what makes voice sets safe to rely on; yours overrides it whenever you have one.

Two things to know:

1. **The global ("Global") set is your main language.** There is no need to create a set
   for it as well.
2. **A manually activated voice set overrides detection.** If you bind a key to the German
   set and press it, Orca uses that set for everything until you switch back to Global.

Upgrading from 2.1 or earlier imports your old per-language voices into Orca voice sets
once, skipping any language that already has a set and skipping the default language. If
you would rather start fresh, delete the sets in Orca Preferences and build them again.

### Switching language quickly

Changing the synthesis voice makes the speech engine reload a language. On voxin
that costs about **150 ms every single switch**, which is the biggest downgrade
Polyglot has: a sentence that changes language three times loses nearly half a
second to dead air.

It does not have to. Measured by synthesising to a memory buffer, so no audio is
involved:

1. synthesise a sentence, no voice change — 1.1 ms
2. change the language on that engine, then synthesise — 114.7 ms
3. two engines, one per language, alternating — 1.1 ms

The cost is not synthesis and it is not Speech Dispatcher. It is *one engine
instance being asked to become a different language*. An instance that never
changes language is instant.

Speech Dispatcher is already the multiplexer that fixes this. Every `AddModule`
line starts a separate module process with its own engine, and they all stay
alive. So rather than asking one module to change language, Polyglot can keep
**one module per language, each already warm**, and change which one it speaks
to. This is the same architecture NVDA's Dialingo reaches with its "Language
table" driver: never change a voice, change which engine you are talking to.

End to end, timed to the moment audio begins:

1. same module, no change — 5.2 ms
2. changing the synthesis voice, the old way — 135.7 ms
3. **changing module, each warm on its own voice — 5.3 ms**

Rotating English, German and Russian on a real three-language setup gives a
median of **5.1 ms** and a worst case of 5.6 ms.

**Choosing it.** Settings -> Speech -> *Switch languages by*:

1. **Voices** — the default. Works on any install with no configuration, and
   costs the 150 ms.
2. **Output modules** — the fast path. Needs one `AddModule` line per language
   in `speechd.conf`, which a stock install does not have.

Because those lines cannot be assumed, **Voices stays the default** and an
unrecognised setting falls back to it. If you pick Output modules before the
modules exist, Polyglot says so in its log and keeps switching voices, so
nothing breaks — you just do not get the speed yet. A partial setup is fine
too: languages that have a module take the fast path and the rest switch
voices, so you can add them one at a time.

**Setting it up.** Tick your languages first, then press *Set Up Output
Modules...* on the Speech page. It shows which modules exist and which it would
add, and nothing is written until you press Apply. Apply then:

1. copies `speechd.conf` to a dated backup beside itself,
2. writes one module settings file per language,
3. adds its `AddModule` lines, fenced by comment markers so you can delete them
   by hand later.

Speech Dispatcher has to restart before it notices. *Restart Speech Now* does
that and reconnects Orca; if speech does not come back, `systemctl --user
restart orca` recovers it.

**One thing it has to get right.** Naming any module explicitly turns Speech
Dispatcher's automatic discovery *off*. A block containing only per-language
lines was measured offering exactly those lines — plain `voxin` and `espeak-ng`
had vanished. On a machine whose Orca is set to `voxin`, that is the user's
speech gone. So the generated block re-declares every module that was already
there, first and unchanged. Where an existing module is configured unusually and
cannot be rewritten safely, Apply refuses and changes nothing rather than
guessing.

**What it costs.** One module process per language, a few MB each when idle.
They start once and stay, so their audio streams are persistent rather than
churned — which matters on a Bluetooth sink, where repeatedly opening streams is
the thing to avoid. The first utterance on each module is what makes its engine
load a language (about 200 ms; selecting the module is not enough), so Polyglot
warms them at startup by speaking two spaces to each — silent, measured at zero
samples against 18,593 for real text. Two spaces rather than one because Orca
sends a single character down a path that announces it as the word "space".

### Detection modes

Polyglot has four detection modes:

- **Off** — never switch language. Emoji and Unicode-character reading still work.
- **Markup only** — trust language tags from documents and Orca (AT-SPI locales and Orca's own markup-aware detection), plus deterministic Unicode-script detection for non-Latin scripts (Cyrillic, Arabic, BRAILLE, IPA, …). Nothing is read out of the text itself, so short technical text is never misclassified — but neither is a German sentence, since German shares the Latin alphabet. Text in an untagged Latin-script language is read in your default language.
- **Markup + text** *(default)* — same as Markup only, plus Lingua statistical detection on plain Latin-script text. This is the previous behaviour and what most users want.
- **Always (ignore markup)** — never trust language tags from upstream; always run our own full detection. Useful when document `lang` attributes are stale or unreliable.

Mixed-language splitting and the word threshold only apply in the two modes that run statistical detection (Markup + text and Always).

Word lists count as content-based detection, so they too are only consulted in **Markup + text** and **Always**. In **Markup only** the sole non-markup tier is Unicode script detection — so if you have installed word lists and nothing seems to use them, this mode is why.

### Word lists

The question the word-list tier answers is deliberately a dull one: of the words on this line, how many are in the German list and in no other? No model, no training, no confidence score -- just set membership, which means a wrong answer can always be explained by naming the words that caused it.

Install them with:

```bash
./fetch-dictionaries.sh              # for the languages Polyglot has enabled
./fetch-dictionaries.sh de en ru     # or name them
WORDS=50000 ./fetch-dictionaries.sh  # keep more words (default 30000)
```

They land in `~/.local/share/orca/polyglot/dictionaries/<lang>.txt`, one word per line, most frequent first, `#` for comments. They are plain text on purpose: open them, read them, edit them. A word your synthesiser keeps getting wrong in the wrong voice is one line in a text file.

They live in the data directory rather than in the extension package because Orca approves an extension by hashing every file in its directory -- a list added after install would un-approve the add-on.

**Why this is worth having.** Lingua is a 292 MB shared library whose reasoning you cannot inspect. Three word lists of 30,000 words come to under 1 MB, answer in about 0.03 ms against Lingua's 0.11 ms on the same text, and say why.

**At least two lists are needed.** With one, every hit would win and every unknown word would look like a miss, so the tier stays out of the chain until a second list exists.

**Sources are cross-pruned.** The lists come from [FrequencyWords](https://github.com/hermitdave/FrequencyWords) (OpenSubtitles, CC-BY-SA 4.0), and a subtitle corpus is full of the other languages: "this" is the 17th most common word in the English list and the 5262nd in the German one, because German subtitles quote English. Left in, those words destroy the signal. So `fetch-dictionaries.sh` drops a word from a language when another language ranks it at least 5x more highly, which removes "this" from German and "guten" from English while leaving genuinely shared words ("Information", "Radio") in both, where they simply cast no vote.

A hunspell or myspell `.dic` under `/usr/share/hunspell` or `/usr/share/myspell` is used for any language with no list of its own. Those hold stems rather than the forms people write -- German "Haus" is listed, "Häuser" is not -- so a frequency list beats them for this purpose.

#### Detection order

Settings -> Detection -> Word Lists offers:

1. **Script, then word lists, then Lingua** *(default)* -- right when each script belongs to one language. Cyrillic text is Russian, and no word list is going to improve on that.
2. **Word lists, then script, then Lingua** -- right when two enabled languages share a script. Russian and Ukrainian are both Cyrillic, and script detection can only ever name one of them; the words can tell them apart.
3. **Script, then Lingua, then word lists**
4. **Word lists, then Lingua, then script**

Whichever is first, a tier that cannot decide passes the question to the next, and if none can, the current language is kept.

#### Tuning

- **Words unique to one language** (default 2) -- how many words must belong to one language's list and no other before that language is chosen.
- **Minimum share of those words** (default 0.60) -- the winner must hold at least this share of all such words, so a line with even evidence for two languages is left undecided.
- **Most common words to load** (default 30000) -- lists are frequency-ordered, so this keeps the commonest words only. 0 loads the whole list.

The **Words before switching** threshold on the General page applies to word-list results too, so one stray line cannot flip the voice.

### Speech dictionary

**Speech -> Edit Speech Dictionary** holds rules for how words and patterns are pronounced.
Orca has a pronunciation dictionary of its own, and it is worth knowing exactly what it does,
because the dialog does not say: it splits the text on non-word characters and looks up each
word exactly and case-insensitively. So it can replace one word with another, and that is all.
It cannot match a phrase, it cannot distinguish "US" from "us" (keys are lowercased when
saved), and it has **no regular expressions**.

Two kinds of rule here:

1. **Text replacement** -- a literal swap. Optionally case-sensitive, so "US" can become
   "U S" while "us" is left alone, and optionally whole-words-only, so "cat" does not fire
   inside "concatenate".
2. **Regular expression** -- a Python pattern, with backreferences in the replacement.
   `#(\d+)` -> `number \1` reads "#5" as "number 5"; `#([A-Za-z]\w*)` -> `hash tag \1`
   reads "#LINUX" as "hash tag LINUX". Backslash 1 stands for the first bracketed part of the
   pattern, backslash 2 for the second.

Every rule can be limited to **one language**, which is the thing Orca cannot do: a rule for
German text need not fire in English. Rules are applied in order, from the top, with Move Up
and Move Down to change it.

The **Test** field shows what a rule does to a sample as you type, and OK stays unavailable
while a rule is invalid, with the reason given. That is there because a regular expression
that does not work gives no clue as to why.

Rules live in `~/.local/share/orca/polyglot/speech_dictionary.json`, outside the extension
package, because Orca approves an extension by hashing every file in its directory.

#### Runaway patterns

A pattern like `(a+)+b` against a long run of a's does not finish in any useful time, and
Python's regular expressions cannot be interrupted. On the speech path that would freeze Orca
with no speech and no keyboard, so a pattern has to prove itself before it can be saved:
nested repetition is refused outright, and anything else is tried against inputs designed to
provoke it, in a separate process with a time limit. A rule that survives that but still
takes over 50 ms in use is switched off for the session, with a note in the log. The first
check also guards the rules as they are applied, so editing the file by hand cannot hang
speech either.

#### Respelling a word the voice gets wrong

Phonetic notation is not an option here, and not for a reason Polyglot can do anything about:
Speech Dispatcher's text protocol carries text, and the engines behind it either read phonetic
markup aloud as text or discard it. So the way to fix a word is to respell it -- "tomato" to
"tom-ah-toe", "Siobhan" to "shiv-awn" -- with a text or pattern rule. That works with every
voice, and unlike an engine's own pronunciation dictionary it can be limited to one language.

### Detection modes and the test matrix

`tests-language-matrix.py` checks the whole of language resolution in one run. Pick the mode
with `POLYGLOT_TEST_MODE`:

```bash
POLYGLOT_TEST_MODE=markup_text python3 tests-language-matrix.py
```

**markup_text** and **always** pass all 48 rows. **markup_only** fails seven of them, all
German, and that is the mode behaving as documented rather than a defect: with no language
markup to go on it uses the default language and does no content detection, so German text in
an unmarked document reads in the default voice. If you run markup_only and want German
recognised, or want the word lists used at all, you want **markup_text**.

One row is mode-independent and must pass in all three: every character of a line is read in
the same language as every other. A mode that cannot recognise German is a limitation; a line
read half in English and half in German is a bug, and that row is there to catch it coming
back.

### Debug logging

To enable debug logging for troubleshooting:

```bash
ORCA_POLYGLOT_DEBUG=1 orca
```

Or, if Orca runs via systemd:

```bash
systemctl --user set-environment ORCA_POLYGLOT_DEBUG=1
systemctl --user restart orca
```

Logs are written to `~/.local/share/orca/polyglot/debug.log`.

## How it works

Polyglot is an Orca 51 extension. Orca loads it from
`~/.local/share/orca/extensions/polyglot/`, having first checked that the hash of every file
in the package is one you approved, and calls `on_ready`, `on_enabled` and `on_disabled` to
start and stop it. Starting it means monkey-patching these, each recorded with what was there
before so that disabling Polyglot restores Orca exactly:

- `speech_presenter.speak_message` -- expands emojis and Unicode characters in list content from speech generators
- `speech_presenter._speak` -- detects language before speaking and substitutes the appropriate ACSS voice; expands emojis in text
- `speech_presenter.speak_character` -- detects script for character navigation; speaks emoji names and Unicode character names instead of passing unpronounceable characters to the TTS
- `speech_presenter.say_all` -- expands emojis during continuous reading
- `speech_generator.SpeechGenerator.voice` -- provides language-aware voice selection; the voice itself is resolved downstream by Orca's `apply_voice_set`
- `speech_presenter.adjust_for_presentation` -- applies the speech dictionary, then expands unpronounceable Unicode characters (box drawings, arrows, etc.) before Orca's repeat handler, so repeated characters get proper descriptions
- `default.Script.update_braille` -- detects language before building braille regions and sets the correct contraction table
- `braille.display_message`, `braille._flash_callback`, `braille.kill_flash` -- render flash messages in the default language's tables and restore the focus line's afterwards

Language detection uses three tiers, in a configurable order:
1. **Unicode script detection** (fast) -- identifies non-Latin scripts (Cyrillic, Arabic, etc.) by examining character names. This is instant and needs only a few characters.
2. **Word lists** -- counts how many words are in each enabled language's list, and how many are in exactly one of them. The decision is made on those exclusive words, because shared vocabulary is real in both languages and so tells us nothing. Inactive until at least two lists are installed. See [Word lists](#word-lists).
3. **Lingua statistical detection** (slower) -- distinguishes between Latin-script languages (English vs German vs French etc.) using n-gram models. A confidence threshold and noise filter prevent false switches on technical text.

A tier that cannot answer passes the question down, and if none of them can, the language already in use is kept.

### Mixed-language braille

Orca contracts each braille region with a single `louis.translate` call that
returns the cells plus two maps: the text offset of every cell, and the cell of
every text offset. Routing keys, the cursor, attribute underlining and panning
all read those maps. Polyglot wraps that one call: the line is split into
language runs, each run is translated with its own table, and the cells and
both maps are joined back together with their offsets corrected. The approach
is taken from the NVDA add-on
[BrailleLanguageSwitcher](https://github.com/heath-toby/brailleLanguageSwitcher),
which wraps NVDA's equivalent call.

BrlTTY looks as though it should make this impossible, since Orca sends text
and BrlTTY turns text into dots. It does not, and BRLAPI says so itself: its
text path is a one-to-one character table, and a client wanting contraction
should "perform it itself (e.g. thanks to liblouis) and send the resulting dot
patterns ... exactly the same problem as font rendering on a graphical
display". Orca already does that for contracted braille.

So Polyglot asks liblouis for dots rather than letters, by prefixing
`unicode.dis` to the table list. The result is U+2800-block characters whose
low byte *is* the dot pattern, and BrlTTY renders those verbatim -- its
`ttb_translate.c` checks for the Unicode braille row and returns the cell
unchanged, whatever text table is loaded.

Two things decide a run's table:

1. **Script**, which is certain and needs no minimum length. One Cyrillic word
   in an English sentence is Cyrillic whether or not there are eight words
   around it -- which matters, because a braille line is short and the
   statistical detector declines anything under eight words.
2. **The line's own detected language**, for a line script cannot place at all.
   There is no German script, so a wholly German line is invisible to script
   detection; it takes the language Polyglot detected for the line, which is
   what the old per-line table switching used.

On a *mixed* line the parts script could not place take the configured default
language rather than the line's dominant one, or a line where Russian
dominates would put its English words in a Russian table.

Where several languages share a script, the statistical detector is consulted
for the runs script left undecided -- but a run is believed only if it holds at
least **Minimum words to switch** natural words. Without that guard a file path
such as `/usr/bin/gh` came back marked German and was shown in a German table.

**Contracted braille must be on** (Orca Preferences, Braille), because that is
the only path on which Orca translates anything. With it off, mixed braille is
inert and says so in the log.

#### Formatting marks

Both ways Orca marks formatting survive being split across tables, and
emphasis comes out better than it could with one table.

**Emphasis signs** -- bold, italic and underline -- are a liblouis typeform,
and each run is translated with its own table's signs. Bold Russian is marked
the Russian way (`⠻` either side); bold English gets UEB's bold passage
indicators (`⠘⠶` ... `⠘⠄`). With one table for the line, one of those two had
to be wrong.

This works because Orca computes the typeform once, with the region's own
table, and the bit for an emphasis class is a **liblouis constant** rather than
something each table picks: bold is always 4, italic 1, underline 2, or 0 where
the table has no such class. Checked across all 265 tables shipped here, and
asserted in the tests so that if liblouis ever stops being true, a test fails
rather than the braille going quietly wrong. A run whose table has no emphasis
classes at all -- IPA, for instance -- simply ignores the typeform; it does not
error and does not mark anything.

**Dots 7 and 8**, used for the attributes with no emphasis class (size,
paragraph style, selection), are spread from the per-character mask across the
cells each character produced, using the same `out_position` map. The tests run
Orca's own spreading loop against the joined maps and check that marking a
Russian word marks only cells belonging to the Russian run, and that marks
either side of a run boundary both survive.

**An emphasis passage that crosses a change of table opens in the first table
and closes in the last.** Translated run by run, liblouis closes the passage at
the end of one run and opens it again at the start of the next, because each
call is a line to itself and knows nothing of its neighbours. So a bold phrase
running from English into Russian came out opened and closed twice. It is now
joined: for "the word is really **привет** here" with the whole phrase bold,

    ⠘⠶⠮⠀⠘⠺⠀⠊⠎⠀⠗⠂⠇⠇⠽⠀⠏⠗⠊⠺⠑⠞⠻⠀⠐⠓

opens with UEB's `⠘⠶` and closes with the Russian table's `⠻`, with nothing in
between. Switch it off with **braille-join-emphasis** if you would rather each
run marked its own text.

The indicators are found by asking each table rather than by knowing anything
about it: a probe is translated plain and emphasised, and if the plain output
appears whole inside the emphasised one, whatever sits either side is the pair.
That holds for every wrapping table and fails cleanly for the rest.

**It only joins where both runs actually wrapped the passage.** A table that
can wrap still marks a short emphasis word by word -- UEB marks two bold words
with an indicator before each rather than opening a passage -- and striking the
opener off a neighbour that never opened anything would leave a terminator
closing nothing. So two bold English words followed by bold Russian are left
exactly as they were, and each code marks its own text.

One quirk of Orca's, worth knowing and not caused by this: the mask for
character *i* is spread from `out_position[i]` up to `out_position[i+1]`, which
handles one character becoming several cells but not several becoming one. In a
contraction every character but the last has an empty span and the last owns
them all, so marking only the "t" of "the" marks nothing. It never shows,
because a real attribute run covers whole words.

The one case that does not work: if your **default** contraction table has no
emphasis classes, Orca produces no typeform at all and no run gets emphasis,
even one whose own table supports it. Choose a default that has them --
`en-ueb-g2.ctb` does.

Other limit: a line longer than 2000 characters is shown in one table rather
than segmented.

#### Deciding a short line by the sentences around it

Script detection carries most braille lines: one Cyrillic word is Cyrillic
however few words surround it. Languages that share a script are the hard case
-- script cannot tell English from German -- and that is where statistics have
to decide. But statistical detection needs words, and a forty-cell line is a
handful of them. Polyglot's mixed detector declines anything under eight words,
so on a display it used to decline nearly everything and the line kept the
default table.

The words around the line are evidence, though, and they are in the same
paragraph. So when a line is too short to judge, Polyglot reads the focused
object's text, widens the line to the sentences it cuts (at most 200 characters
either way, stopping at a paragraph break), detects *that*, and keeps the
line's share of the answer. A three-word German line in a German paragraph now
comes out in the German table.

Two things make this safe to do on every redraw:

1. **It never moves the voice.** The window is *scored*, not detected --
   `detect()` commits to what it finds, and a braille redraw has no business
   changing which voice is speaking.
2. **It gives up quietly.** No focus, not a text object, text over 20,000
   characters, or a line that is not in that text at all (braille shows plenty
   that is not: the window title, a status bar, flat review) -- each of those
   simply falls back to judging the line alone, as before.

Turn it off with `braille_line_context` if a line's context ever misleads it.

The idea is from [Dialingo](https://github.com/rashadnaqeeb/nvda-dialingo), an
NVDA add-on by Rashad Naqeeb; see Credits.

#### A higher bar for a fragment the default language surrounds

A foreign fragment with default-language text either side of it is making a
surprising claim, so it is held to a much higher confidence than an ordinary
language switch -- 0.98, judged between it and the default alone rather than
spread across every enabled language.

This fixed a real fault found on the Mantis within a minute of switching mixed
braille on: a KeePassXC notification ending in the path `/usr/bin/gh` came back
with the path marked German, and the path was then contracted in a German
grade-1 table. The path scores 0.598 against English and now stays in the
default table. A genuine German clause scores above 0.99 and still switches.

Measured, not guessed -- the figures are in the `EMBEDDED_FLOOR` docstring, and
`tests-context-window.py` holds each case as a row.

#### Seeing what it did

    ./tools/braille-tables.py "the word is привет here"

shows a line translated three ways -- one table, the dominant language's table,
and a table per run -- as braille, as dot numbers and as the bytes BRLAPI
receives, so a cell can be checked by hand against a table chart.

    ORCA_POLYGLOT_DEBUG=1       # then restart Orca
    ./tools/braille-trace.py --check

reads back the lines Polyglot actually put on the display, re-translates each
one here, and compares. Agreement means the cells on the display are the cells
the tables call for, which is the one thing reading the display cannot tell
you: a wrong cell still feels like a cell.


## Troubleshooting

**No language switching happens:**
- Check that the add-on is enabled: Orca+Shift+L, ensure "Enable auto language switching" is ticked
- Check that at least two languages are ticked on the Languages page
- If you expect detection on plain Latin-script text, check the detection mode is **Markup + text** or **Always**. **Markup only** runs Unicode-script detection and nothing else, by design.
- Enable debug logging and check `debug.log`

**Wrong language detected:**
- Increase the word threshold in settings (default is 2)
- The default language is biased -- short technical text stays in the default language by design
- The log says which method decided and why, e.g. `4 of 4 unique words are de-only (100%)`

**Right language, wrong voice:**
- Voices are Orca's, not Polyglot's. Check **Orca Preferences -> Voice Sets** for that language; see [Voices](#voices).
- If no voice set exists for it, Speech Dispatcher picks the voice, which may not be the one you want.
- If *every* language is speaking in one voice, a voice set is probably still manually active -- switch back to "Global".

**Braille table not switching:**
- Ensure the contraction table is set for the language on the Languages page (Orca+Shift+L -> Languages)
- Contracted braille must be enabled in Orca's braille settings

**A language is missing from the Languages page:**
- Only languages Speech Dispatcher has a voice for are offered. Run `spd-list -s` to see what is available.
- If a voice was installed after Orca started, restart Orca -- the list is read once at startup.

**Emojis not spoken in some applications:**
- Emoji reading works best in web browsers and terminals. Some applications (e.g. LibreOffice) may not expose emoji characters through their accessibility interface, which prevents expansion during line reading. Character and word navigation may still work.

## License

GPL-3.0-or-later. The full text is in [LICENSE](LICENSE).

Version 3 rather than 2 for a concrete reason: Polyglot imports
[Lingua](https://github.com/pemistahl/lingua-py), which is Apache-2.0, and
Apache-2.0's patent-termination clause counts as an additional restriction
under GPL-2.0, which GPL-2.0 forbids. GPL-3.0 accommodates it explicitly, so
version 3 is the version that can actually be combined with what Polyglot
already uses. Orca itself is LGPL-2.1-or-later and the `emoji` package is
BSD, both of which are fine either way.

One consequence worth recording: GPL-2.0-only code cannot be taken into this
project. That rules out lifting code from Dialingo (see Credits), which is
GPL-2.0 — its ideas are credited and reimplemented here rather than copied.

## Credits

The braille and detection work owes two ideas to
[Dialingo](https://github.com/rashadnaqeeb/nvda-dialingo), an NVDA add-on by
Rashad Naqeeb that does language detection with fastText:

1. **Deciding a short line by the sentences around it.** A forty-cell
   braille line is a handful of words, and statistical detection needs more
   than that. Dialingo's `sentence_window` widens the span to the sentences
   it cuts and slices the answer back down. Polyglot does the same, in
   `sentence_window` and `slice_runs`.
2. **A higher bar for a surprising claim.** A foreign fragment surrounded by
   default-language text is held to `EMBEDDED_FLOOR` rather than the
   ordinary switch threshold. Dialingo's worked example is a good one: "only
   English knows 'slash'".

Both are reimplemented against Lingua rather than copied, and the thresholds
were measured here rather than carried over.

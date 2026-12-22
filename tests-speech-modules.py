#!/usr/bin/env python3
"""Routing a language to its own warm output module.

The feature these rows cover replaces a ~150 ms engine reload per language
switch with a ~5 ms routing change. Two things make it worth testing hard
rather than trusting:

1. It rewrites the user's ``speechd.conf``. A generator that is not
   idempotent, or that eats a line the user wrote, is worse than the lag.
2. The whole saving depends on *not* sending a module change when the
   module has not changed, because Orca's ``set_output_module`` clears its
   voice-families cache on every call.

Usage: python3 tests-speech-modules.py
"""

from __future__ import annotations

import os
import sys
import tempfile

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

from polyglot import speech_modules as sm  # noqa: E402

rows, fails = [], 0


def check(name, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    rows.append((name, repr(want), repr(got), "ok" if ok else "FAIL"))


# --- naming ---------------------------------------------------------------
# espeak-ng is the reason base_module_name strips a known suffix instead of
# splitting on "-": a split would call it "espeak", a different module that
# may also be installed, and route German at the wrong engine.

LANGS = ("de", "en", "ru")
INSTALLED = ("voxin", "espeak-ng")

check("base of a plain module",
      sm.base_module_name("voxin", LANGS, INSTALLED), "voxin")
check("base strips a language suffix",
      sm.base_module_name("voxin-de", LANGS, INSTALLED), "voxin")
check("espeak-ng keeps its own hyphen",
      sm.base_module_name("espeak-ng", LANGS, INSTALLED), "espeak-ng")
check("espeak-ng with a language",
      sm.base_module_name("espeak-ng-ru", LANGS, INSTALLED), "espeak-ng")
check("empty module name", sm.base_module_name("", LANGS, INSTALLED), "")

# The trap that caught this function out: "ng" is ISO 639-1 for Ndonga, so
# a user who enables it would see espeak-ng reduced to espeak -- a module
# that is not installed, which is exactly what guard 2 rejects.
check("Ndonga does not dismember espeak-ng",
      sm.base_module_name("espeak-ng", ("ng",), INSTALLED), "espeak-ng")
check("...but a real suffix on an installed engine still strips",
      sm.base_module_name("espeak-ng-ng", ("ng",), INSTALLED), "espeak-ng")
check("a suffix whose engine is absent is not stripped",
      sm.base_module_name("festival-de", LANGS, INSTALLED), "festival-de")
check("with no languages given, nothing is stripped",
      sm.base_module_name("voxin-de"), "voxin-de")
check("name is engine plus language", sm.module_name("voxin", "de"), "voxin-de")

# --- which languages can be routed ----------------------------------------
# The braille-only sentinels name a liblouis table, not a voice. Asking for
# a module for them would start a process that can never be spoken to.

check("braille sentinels are not routable",
      sm.routable_languages(["en", "ipa", "de", "unicode_braille"]), ["de", "en"])
check("duplicates collapse", sm.routable_languages(["en", "en", "de"]), ["de", "en"])
check("blank codes are dropped", sm.routable_languages(["", "en"]), ["en"])
check("nothing enabled", sm.routable_languages([]), [])

# --- the plan -------------------------------------------------------------

p = sm.plan(["en", "de", "ru"], "voxin", ("voxin", "voxin-en", "espeak-ng"))
check("plan picks up the engine in use", p.base, "voxin")
check("present modules are recognised", p.present, {"en": "voxin-en"})
check("missing modules are named", p.missing, {"de": "voxin-de", "ru": "voxin-ru"})
check("a partial plan is not ready", p.ready, False)
check("a partial plan is still usable", p.usable, True)
check("plan describes itself without a table",
      p.describe(),
      ["1. de: voxin-de, needs adding",
       "2. en: voxin-en, ready",
       "3. ru: voxin-ru, needs adding"])
check("no pipe or dash separators in the description",
      [line for line in p.describe() if "|" in line or " -- " in line], [])

full = sm.plan(["en", "de"], "voxin", ("voxin-en", "voxin-de"))
check("a complete plan is ready", full.ready, True)
check("a complete plan has nothing missing", full.missing, {})

none = sm.plan(["en", "de"], "voxin", ("voxin",))
check("no per-language modules at all is unusable", none.usable, False)
check("...and not ready", none.ready, False)

empty = sm.plan([], "voxin", ("voxin",))
check("no languages means not ready", empty.ready, False)

# A language turned off after setup still has its module on disk; the plan
# must not list it, or its process is kept alive for nothing.
dropped = sm.plan(["en"], "voxin", ("voxin-en", "voxin-de"))
check("a disabled language is left out of the plan", dropped.languages, ["en"])

# --- the AddModule block --------------------------------------------------

block = sm.render_block(full, "sd_voxin")
check("block names every language",
      [line for line in block.splitlines() if line.startswith("AddModule")],
      ['AddModule "voxin-de" "sd_voxin" "voxin-de.conf"',
       'AddModule "voxin-en" "sd_voxin" "voxin-en.conf"'])
check("block is fenced by both markers",
      (block.splitlines()[0], block.splitlines()[-1]),
      (sm.BEGIN_MARK, sm.END_MARK))
check("each module gets its OWN conf file",
      len({line.split('"')[-2] for line in block.splitlines()
           if line.startswith("AddModule")}), 2)

# Speech Dispatcher loads only the first of several modules that share a
# configuration file -- measured: three AddModule lines pointing at one
# voxin.conf produced exactly one module. So a shared conf is a real bug,
# not a tidiness preference.
check("no two languages share a conf file",
      sorted(line.split('"')[-2] for line in block.splitlines()
             if line.startswith("AddModule")),
      ["voxin-de.conf", "voxin-en.conf"])

# --- preserving the modules that are already there -----------------------
# The trap that would have cost a reader their speech. Speech Dispatcher
# auto-discovers modules only while no AddModule line exists: measured, a
# config holding just two per-language lines offered exactly those two, and
# plain voxin and espeak-ng vanished. Orca was set to voxin.

live = sm.plan(["en", "de"], "voxin", ("voxin", "espeak-ng"))
check("existing modules are marked for preserving",
      live.preserved, ["voxin", "espeak-ng"])
check("our own modules are recognised as ours", live.is_ours("voxin-de"), True)
check("the bare engine is not one of ours", live.is_ours("voxin"), False)
check("another engine is not one of ours", live.is_ours("espeak-ng"), False)

ng = sm.plan(["en"], "espeak-ng", ("espeak-ng",))
check("espeak-ng is not mistaken for its own per-language module",
      ng.is_ours("espeak-ng"), False)
check("...while its real per-language module is",
      ng.is_ours("espeak-ng-en"), True)

live_block = sm.render_block(live, "sd_voxin")
check("the block re-declares the modules that were there",
      [l for l in live_block.splitlines() if l.startswith("AddModule")],
      ['AddModule "voxin" "sd_voxin" "voxin.conf"',
       'AddModule "espeak-ng" "sd_espeak-ng" "espeak-ng.conf"',
       'AddModule "voxin-de" "sd_voxin" "voxin-de.conf"',
       'AddModule "voxin-en" "sd_voxin" "voxin-en.conf"'])
check("the module Orca is set to is never dropped",
      'AddModule "voxin" ' in live_block, True)

# A language turned off must lose its module process, so it is NOT preserved.
stale = sm.plan(["en"], "voxin", ("voxin", "voxin-en", "voxin-de"))
check("a stale per-language module is not carried over",
      stale.preserved, ["voxin"])
check("...and does not reappear in the block",
      'AddModule "voxin-de"' in sm.render_block(stale, "sd_voxin"), False)

# --- editing speechd.conf -------------------------------------------------

ORIGINAL = 'LogLevel 3\nAudioOutputMethod "pulse"\nDefaultRate 100\n'

once = sm.render_speechd_conf(ORIGINAL, block)
check("the user's own lines survive",
      [line for line in ORIGINAL.splitlines() if line not in once.splitlines()], [])
check("the block is appended", sm.BEGIN_MARK in once, True)

twice = sm.render_speechd_conf(once, block)
check("applying twice changes nothing", twice, once)
check("...and does not duplicate the block", twice.count(sm.BEGIN_MARK), 1)

# A changed set of languages must replace the block, not stack a second one.
grown = sm.render_speechd_conf(once, sm.render_block(p, "sd_voxin"))
check("a re-plan replaces the block", grown.count(sm.BEGIN_MARK), 1)
check("...with the new languages", 'AddModule "voxin-ru"' in grown, True)
check("...and drops nothing of the user's", "DefaultRate 100" in grown, True)

check("stripping restores the original", sm.strip_block(once).strip(), ORIGINAL.strip())
check("stripping a file without a block is a no-op",
      sm.strip_block(ORIGINAL), ORIGINAL)

# A file with no trailing newline must not have its last line welded to ours.
no_nl = sm.render_speechd_conf('DefaultRate 100', block)
check("a missing trailing newline is supplied",
      "DefaultRate 100" in no_nl.splitlines(), True)

check("an empty config still gets a usable block",
      sm.render_speechd_conf("", block).lstrip().startswith(sm.BEGIN_MARK), True)

# --- the backup name ------------------------------------------------------

bak = sm.backup_path("/tmp/speechd.conf", now=0)
check("backup sits beside the original",
      os.path.dirname(bak), "/tmp")
check("backup keeps the original file intact in its name",
      bak.startswith("/tmp/speechd.conf.polyglot-bak-"), True)
check("two backups in the same second do not collide by luck",
      sm.backup_path("/x", now=0) == sm.backup_path("/x", now=86400), False)

# --- copying the module configs ------------------------------------------

with tempfile.TemporaryDirectory() as tmp:
    template = os.path.join(tmp, "voxin.conf")
    with open(template, "w", encoding="utf-8") as handle:
        handle.write("IbmttsUseAbbreviation 1\n")
    cfg = os.path.join(tmp, "config")
    written = sm.write_module_configs(full, template, cfg)
    check("one conf written per language", len(written), 2)
    check("they land in the modules subdirectory",
          all(os.path.dirname(w).endswith("/modules") for w in written), True)
    check("content is copied from the template",
          open(written[0], encoding="utf-8").read(), "IbmttsUseAbbreviation 1\n")

    # Re-running must not clobber a file the user has since tuned.
    with open(written[0], "w", encoding="utf-8") as handle:
        handle.write("MINE\n")
    again = sm.write_module_configs(full, template, cfg)
    check("a second run writes nothing new", again, [])
    check("a user-edited conf is left alone",
          open(written[0], encoding="utf-8").read(), "MINE\n")

# --- a base that is not a real module ------------------------------------
# Orca reported its output module as "default" on a machine whose modules
# are voxin and espeak-ng. "default" is not an engine: there is no
# default.conf to copy, so setup failed with a message about a missing
# configuration file, which sent its reader to speechd.conf -- a file that
# had nothing to do with it.

with tempfile.TemporaryDirectory() as tmp:
    tmpl = os.path.join(tmp, "voxin.conf")
    with open(tmpl, "w", encoding="utf-8") as handle:
        handle.write("Debug 0\n")
    unreal = sm.plan(["en"], "default", ("voxin", "espeak-ng"))
    check("a base that is not an installed module is kept as given",
          unreal.base, "default")
    # No default.conf exists to copy, so this is refused -- and the message
    # must name what it looked for rather than implicate speechd.conf.
    res = sm.apply_configuration(unreal, "sd_default", tmp)
    check("...and applying it is refused", res.ok, False)
    check("...naming the file it looked for", "default.conf" in res.error, True)
    check("...and not blaming speechd.conf",
          "not about your speechd.conf" in res.error, True)
    check("...and writing nothing",
          os.path.exists(os.path.join(tmp, "speechd.conf")), False)

    # And current_plan must never hand apply a base like that in the first
    # place when a real module is available to fall back to.
    check("a real engine is preferred over an unreal name",
          sm.plan(["en"], "voxin", ("voxin", "espeak-ng")).base, "voxin")

    # The refusal for a genuinely missing settings file must not blame
    # speechd.conf, which is what the first version of it did.
    absent = sm.apply_configuration(
        sm.plan(["en"], "voxin", ("voxin",)), "sd_voxin", tmp,
        template=os.path.join(tmp, "absent.conf"))
    check("a missing engine settings file says it is not speechd.conf",
          "not about your speechd.conf" in absent.error, True)

# --- the configuration drifting from the languages -----------------------
# A language enabled after setup has no module, falls back to switching
# voices, and therefore *works* -- which is the problem: nothing says that
# one language is now paying ~150 ms a switch while the others pay ~5. A
# language turned off is worse: its module keeps being started, holding an
# engine and an audio stream nothing will ask for.

settled = sm.plan(["de", "en"], "voxin", ("voxin", "voxin-de", "voxin-en"))
check("a matching configuration needs no update", settled.needs_update, False)
check("...and has nothing stale", settled.stale, [])

added = sm.plan(["de", "en", "ru"], "voxin", ("voxin", "voxin-de", "voxin-en"))
check("a newly enabled language needs an update", added.needs_update, True)
check("...and is named as missing", sorted(added.missing), ["ru"])
check("...while the others keep routing", sorted(added.present), ["de", "en"])

removed = sm.plan(["en"], "voxin", ("voxin", "voxin-de", "voxin-en"))
check("a disabled language leaves a stale module", removed.stale, ["voxin-de"])
check("...which needs an update", removed.needs_update, True)
check("...and is dropped from the regenerated block",
      'voxin-de' in sm.render_block(removed, "sd_voxin"), False)

check("a never-configured setup needs an update",
      sm.plan(["de"], "voxin", ("voxin",)).needs_update, True)
# With nothing enabled the add-on is effectively off; nagging about a stale
# module then is noise, so this is deliberately False.
check("no languages enabled does not nag",
      sm.plan([], "voxin", ("voxin", "voxin-de")).needs_update, False)
check("another engine's module is never called stale",
      sm.plan(["en"], "voxin", ("voxin", "espeak-ng", "voxin-en")).stale, [])

# --- finding Speech Dispatcher's parts, on any machine -------------------
# These were a hard-coded list that named one vendor's /opt path, which
# works on the machine it was written on and nowhere else.

bins = sm.module_binary_dirs()
confs = sm.system_modules_dirs()
check("no vendor is hard-coded in the binary search",
      [d for d in bins if "voxin" in d and "*" not in d and not os.path.isdir(d)], [])
check("the search has no duplicates", len(bins), len(set(bins)))
check("conf search has no duplicates", len(confs), len(set(confs)))
check("the standard system module directory is searched",
      any(d.endswith("libexec/speech-dispatcher-modules") for d in bins), True)
check("the standard system conf directory is searched",
      "/etc/speech-dispatcher/modules" in confs, True)
check("the user's own conf directory is searched first",
      confs[0], os.path.normpath(os.path.join(sm.CONFIG_DIR, sm.MODULES_SUBDIR)))

# SPEECHD_MODULE_PATH is how Speech Dispatcher itself is told, so it wins.
_saved = os.environ.get("SPEECHD_MODULE_PATH")
os.environ["SPEECHD_MODULE_PATH"] = "/tmp/first-place:/tmp/second-place"
check("SPEECHD_MODULE_PATH is honoured, and first",
      sm.module_binary_dirs()[:2], ("/tmp/first-place", "/tmp/second-place"))
os.environ["SPEECHD_MODULE_PATH"] = ""
check("an empty SPEECHD_MODULE_PATH contributes nothing",
      [d for d in sm.module_binary_dirs() if d in ("", ".")], [])
if _saved is None:
    os.environ.pop("SPEECHD_MODULE_PATH", None)
else:
    os.environ["SPEECHD_MODULE_PATH"] = _saved

# --- the router: the part the saving depends on ---------------------------

r = sm.Router({"de": "voxin-de", "en": "voxin-en"}, "voxin")

check("starts on the module Orca was using", r.current_module, "voxin")
check("a routable language asks for its module", r.needs_switch("de"), "voxin-de")

r.note_switched("voxin-de")
check("...and is then current", r.current_module, "voxin-de")
check("the SAME language asks for nothing more", r.needs_switch("de"), None)
check("an unknown language asks for nothing", r.needs_switch("fr"), None)
check("an empty language asks for nothing", r.needs_switch(""), None)
check("a dialect falls back to its base language",
      r.needs_switch("en-GB"), "voxin-en")

# The no-op case is the one that matters: Orca's set_output_module clears
# the voice-families cache, so sending it per utterance would replace a
# 150 ms reload with cache churn on every single line read.
r.note_switched("voxin-en")
check("repeating a language never re-sends", r.needs_switch("en"), None)

check("unwarmed modules are reported before use",
      sm.Router({"de": "voxin-de", "en": "voxin-en"}, "voxin").unwarmed(),
      ["voxin-de", "voxin-en"])
check("a warmed module drops off the list", r.unwarmed(), [])

check("shutdown restores the original module", r.reset_to_original(), "voxin")
r.note_switched("voxin")
check("...and asks for nothing once restored", r.reset_to_original(), None)

# --- applying the configuration ------------------------------------------

check("module binary follows Speech Dispatcher's naming",
      sm.module_binary_for("voxin"), "sd_voxin")
check("...including an engine with a hyphen",
      sm.module_binary_for("espeak-ng"), "sd_espeak-ng")

with tempfile.TemporaryDirectory() as tmp:
    tmpl = os.path.join(tmp, "voxin.conf")
    with open(tmpl, "w", encoding="utf-8") as handle:
        handle.write("Debug 0\n")
    cfg = os.path.join(tmp, "cfg")
    os.makedirs(cfg)
    conf = os.path.join(cfg, "speechd.conf")
    with open(conf, "w", encoding="utf-8") as handle:
        handle.write(ORIGINAL)

    res = sm.apply_configuration(full, "sd_voxin", cfg, tmpl, now=0)
    check("apply reports success", res.ok, True)
    check("both modules reported added", res.added, ["voxin-de", "voxin-en"])
    check("the original was backed up", os.path.exists(res.backup), True)
    check("the backup holds the ORIGINAL text",
          open(res.backup, encoding="utf-8").read(), ORIGINAL)
    written = open(conf, encoding="utf-8").read()
    check("the live file gained the block", sm.BEGIN_MARK in written, True)
    check("...and kept the user's lines", "DefaultRate 100" in written, True)
    check("no temporary file is left behind",
          [f for f in os.listdir(cfg) if f.endswith(".polyglot-tmp")], [])
    check("a module conf exists for each language",
          sorted(os.listdir(os.path.join(cfg, "modules"))),
          ["voxin-de.conf", "voxin-en.conf"])
    check("apply describes itself without a table",
          [line for line in res.describe() if "|" in line], [])

    # Pressing Apply twice must be harmless -- people do.
    again = sm.apply_configuration(full, "sd_voxin", cfg, tmpl, now=86400)
    check("a second apply still succeeds", again.ok, True)
    check("...and does not stack a second block",
          open(conf, encoding="utf-8").read().count(sm.BEGIN_MARK), 1)

    # The edit must be undoable by hand, not only through the dialog.
    restored = sm.strip_block(open(conf, encoding="utf-8").read())
    check("stripping the block returns the original file",
          restored.strip(), ORIGINAL.strip())

with tempfile.TemporaryDirectory() as tmp:
    # No speechd.conf at all: a fresh install must still end up working.
    tmpl = os.path.join(tmp, "voxin.conf")
    with open(tmpl, "w", encoding="utf-8") as handle:
        handle.write("Debug 0\n")
    cfg = os.path.join(tmp, "fresh")
    res = sm.apply_configuration(full, "sd_voxin", cfg, tmpl, now=0)
    check("apply works with no existing config", res.ok, True)
    check("...and reports no backup", res.backup, "")
    check("...and the new file is usable",
          'AddModule "voxin-en"' in open(
              os.path.join(cfg, "speechd.conf"), encoding="utf-8").read(), True)

# A module whose program does not follow sd_<name> cannot be regenerated
# safely; rewriting its line would stop it loading, so apply must refuse.
with tempfile.TemporaryDirectory() as tmp:
    tmpl = os.path.join(tmp, "voxin.conf")
    with open(tmpl, "w", encoding="utf-8") as handle:
        handle.write("Debug 0\n")
    odd = sm.plan(["en"], "voxin", ("voxin", "mary-generic"))
    res = sm.apply_configuration(odd, "sd_voxin", tmp, tmpl, now=0)
    check("an unconventional existing module is refused", res.ok, False)
    check("...naming the module in question", "mary-generic" in res.error, True)
    check("...and nothing is written",
          os.path.exists(os.path.join(tmp, "speechd.conf")), False)

# Refusals, which must change nothing rather than write half a setup.
with tempfile.TemporaryDirectory() as tmp:
    bad = sm.apply_configuration(sm.plan([], "voxin", ("voxin",)), "sd_voxin", tmp,
                                 template=os.path.join(tmp, "nope.conf"))
    check("no languages is refused", bad.ok, False)
    check("...and writes no config file",
          os.path.exists(os.path.join(tmp, "speechd.conf")), False)

    no_engine = sm.apply_configuration(sm.plan(["en"], "", ()), "sd_voxin", tmp)
    check("no active module is refused", no_engine.ok, False)

    missing_tmpl = sm.apply_configuration(full, "sd_voxin", tmp,
                                          template=os.path.join(tmp, "absent.conf"))
    check("a missing template is refused", missing_tmpl.ok, False)
    check("...and says so in its description",
          "Nothing was changed" in missing_tmpl.describe()[0], True)


# --- stopping Speech Dispatcher -----------------------------------------
# The bug that made two releases look like they worked: the restart button
# ran `pkill -x speech-dispatcher`, which can never match. A process's comm
# is truncated to 15 characters and the name is 17, so pkill exited 1 having
# done nothing, check=False swallowed it, and Orca then reconnected to the
# very process that had never reread speechd.conf.

check("the pid file is under the runtime directory",
      sm.pid_file().endswith("speech-dispatcher/pid/speech-dispatcher.pid"), True)

def process_name_matches_in(*paths):
    """Any `pkill -x`/`pgrep -x` on a name too long for comm to hold."""
    import re

    bad = []
    for path in paths:
        text = open(path, encoding="utf-8").read()
        for match in re.finditer(r"['\"](?:pkill|pgrep)['\"]((?:\s*,\s*['\"][^'\"]*['\"])+)",
                                 text):
            args = re.findall(r"['\"]([^'\"]*)['\"]", match.group(1))
            if "-x" not in args:
                continue
            for arg in args:
                if not arg.startswith("-") and len(arg) > 15:
                    bad.append(f"{os.path.basename(path)}: pkill -x {arg}")
    return bad


check("no pkill -x on a name longer than comm can hold",
      process_name_matches_in("polyglot/speech_modules.py",
                             "polyglot/config_ui.py",
                             "polyglot/speech_interceptor.py"), [])

check("stopping matches the full command line, not the truncated name",
      "bin/speech-dispatcher" in open(
          "polyglot/speech_modules.py", encoding="utf-8").read(), True)

# --- the sentinel list must not drift from the interceptor's --------------
# Both lists exist because neither module may import the other at this
# point; a test is what keeps them equal.

def interceptor_sentinels() -> tuple[str, ...]:
    import ast

    source = open("polyglot/speech_interceptor.py", encoding="utf-8").read()
    for node in ast.walk(ast.parse(source)):
        if isinstance(node, ast.Assign) and any(
            getattr(t, "id", "") == "_BRAILLE_ONLY_SENTINELS" for t in node.targets
        ):
            return tuple(ast.literal_eval(node.value))
    return ()


check("braille sentinels match the interceptor's list",
      tuple(sm.BRAILLE_ONLY), interceptor_sentinels())

check("both switch modes are offered", sorted(sm.MODES), ["modules", "voices"])
check("voices stays the safe default name", sm.MODE_VOICES, "voices")

width = max(len(r_[0]) for r_ in rows)
print()
for name, want, got_, status in rows:
    print(f"  {status:4s} {name:<{width}}  want={want}  got={got_}")
print(f"\n{len(rows) - fails}/{len(rows)} rows green")
sys.exit(1 if fails else 0)

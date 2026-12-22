"""Switch languages by output module instead of by synthesis voice.

Why this module exists
----------------------

Changing the synthesis voice on one Speech Dispatcher output module makes
the engine reload that language's data. On voxin that costs about 150 ms
per switch, which is the single biggest downgrade in Polyglot: a sentence
that changes language three times pays nearly half a second in dead air.

Measured on this project's reference machine, synthesising to a memory
buffer so no audio is involved:

1. synthesise a sentence, no voice change ............  1.1 ms
2. eciSetParam(LANGUAGE_DIALECT) then synthesise .... 114.7 ms
3. two warm handles, one per language, alternating ..  1.1 ms

The cost is not synthesis and it is not Speech Dispatcher's plumbing. It
is one engine instance being asked to become a different language. An
instance that never changes language is instant.

Speech Dispatcher is already the multiplexer that fixes this. Every
``AddModule`` line in ``speechd.conf`` starts a separate module *process*
with its own engine, and they all stay alive. So instead of asking one
module to change language, keep one module per language -- each already
warm on its own voice -- and change which module is spoken to.

End to end through Speech Dispatcher, timed to the *begin* callback, which
is the latency a reader actually hears:

1. same module, no change ...........................  5.2 ms
2. SET SYNTHESIS_VOICE on one module (the old way) .. 135.7 ms
3. SET OUTPUT_MODULE, each module warm on its voice ..  5.3 ms

That is the whole idea, and it is the same architecture NVDA's Dialingo
reaches with its "Language table" driver: never change a voice, change
which engine you are talking to.

What this costs
---------------

One module process per language, a few MB each when idle. They are started
once and stay, so the audio streams they hold are persistent rather than
churned -- which matters on a Bluetooth sink, where repeatedly opening and
closing streams is the thing to avoid.

Why it is not the default
-------------------------

It needs ``AddModule`` lines that a stock install does not have. Polyglot
cannot assume them, so ``MODE_VOICES`` stays the default and this path is
opted into; :func:`plan` reports what is missing and
:func:`render_speechd_conf` writes it, but only when the user asks.
"""

from __future__ import annotations

import glob
import os
import re
import shutil
import time

# How Polyglot decides which voice speaks a language run.
#
# MODE_VOICES   -- set the synthesis voice on one module. Works everywhere,
#                  needs no configuration, costs ~150 ms a switch on voxin.
# MODE_MODULES  -- route to a per-language module that is already warm.
#                  Needs AddModule lines, costs ~5 ms a switch.
MODE_VOICES = "voices"
MODE_MODULES = "modules"
MODES = (MODE_VOICES, MODE_MODULES)

#: Languages that name a braille table rather than a voice. They never have
#: a module, and asking for one would be a category error. Kept in step with
#: ``speech_interceptor._BRAILLE_ONLY_SENTINELS``; a test asserts they match.
BRAILLE_ONLY = ("ipa", "unicode_braille")

#: Where a user's own Speech Dispatcher configuration lives.
CONFIG_DIR = os.path.join(
    os.environ.get("XDG_CONFIG_HOME") or os.path.expanduser("~/.config"),
    "speech-dispatcher",
)

#: Module configuration files are looked up in ``<config dir>/modules``.
#: Speech Dispatcher will not load two modules from the same configuration
#: file -- tried, and only the first of three appeared in LIST OUTPUT
#: MODULES -- so each language genuinely needs its own copy.
MODULES_SUBDIR = "modules"

#: Extra places to look for Speech Dispatcher's parts, beyond the standard
#: ones. A third-party synthesiser often installs under ``/opt``, so those
#: are found by glob rather than named: hard-coding one vendor's path would
#: make this work on the machine it was written on and nowhere else.
_OPT_GLOBS = (
    "/opt/*/usr/lib*/speech-dispatcher-modules",
    "/opt/*/lib*/speech-dispatcher-modules",
)
_OPT_CONF_GLOBS = (
    "/opt/*/etc/speech-dispatcher/modules",
)


def _data_home() -> str:
    return (os.environ.get("XDG_DATA_HOME")
            or os.path.expanduser("~/.local/share"))


def module_binary_dirs() -> tuple[str, ...]:
    """Where module programs may live, most specific first.

    Built rather than fixed. ``SPEECHD_MODULE_PATH`` is honoured first
    because that is how Speech Dispatcher itself is told, then the user's
    own directory, then the standard system ones, then anything under
    ``/opt`` that looks right.
    """
    found = []
    for entry in (os.environ.get("SPEECHD_MODULE_PATH") or "").split(":"):
        if entry.strip():
            found.append(entry.strip())
    found.append(os.path.join(_data_home(), "..", "libexec",
                              "speech-dispatcher-modules"))
    found.append(os.path.expanduser("~/.local/libexec/speech-dispatcher-modules"))
    found.extend((
        "/usr/libexec/speech-dispatcher-modules",
        "/usr/lib64/speech-dispatcher-modules",
        "/usr/lib/speech-dispatcher-modules",
        "/usr/local/libexec/speech-dispatcher-modules",
    ))
    for pattern in _OPT_GLOBS:
        found.extend(sorted(glob.glob(pattern)))
    return tuple(dict.fromkeys(os.path.normpath(d) for d in found))


def system_modules_dirs() -> tuple[str, ...]:
    """Where stock module settings files may live, most specific first.

    One of these holds the file copied per language. A synthesiser packaged
    under ``/opt`` keeps its own there, which is why those are globbed.
    """
    found = [os.path.join(CONFIG_DIR, MODULES_SUBDIR)]
    for pattern in _OPT_CONF_GLOBS:
        found.extend(sorted(glob.glob(pattern)))
    found.extend((
        "/etc/speech-dispatcher/modules",
        "/usr/local/etc/speech-dispatcher/modules",
        "/usr/share/speech-dispatcher/modules",
    ))
    return tuple(dict.fromkeys(os.path.normpath(d) for d in found))


def base_module_name(module: str, languages=(), available=()) -> str:
    """The engine a module name belongs to, with any language suffix removed.

    ``voxin-de`` and ``voxin`` are both the voxin engine, so the first must
    reduce to the second: the engine's own configuration file is the
    template every per-language copy is made from.

    Two traps here, both found by the tests rather than by reasoning.

    The first is ``espeak-ng``. Splitting on "-" turns it into ``espeak``,
    a *different* module that may also be installed, so the suffix has to
    be matched rather than split off.

    The second is subtler and is why this takes arguments. Matching any
    two-letter suffix is not enough either, because ``ng`` is itself a real
    ISO 639-1 code (Ndonga) -- so a bare suffix match also turns
    ``espeak-ng`` into ``espeak``. Hence both guards:

    1. the suffix must be a language the user actually has enabled, and
    2. stripping it must leave the name of a module that really exists,

    because an engine Polyglot is going to copy a configuration file from
    must be installed in the first place. ``espeak-ng`` with Ndonga enabled
    survives guard 2 whenever plain ``espeak`` is absent, and ``voxin-de``
    reduces to ``voxin`` because ``voxin`` is there.

    With no languages given nothing is stripped, which is the safe answer:
    a caller that does not know the languages cannot tell a suffix from a
    module whose name simply ends that way.
    """
    if not module:
        return ""
    for lang in languages:
        suffix = f"-{lang}"
        if not lang or not module.endswith(suffix):
            continue
        stripped = module[: -len(suffix)]
        if not stripped:
            continue
        if available and stripped not in available:
            continue
        return stripped
    return module


def module_name(base: str, lang_code: str) -> str:
    """The module name Polyglot gives ``lang_code`` on engine ``base``.

    Self-describing on purpose: the name says both which engine answers and
    which language it is warm on, so ``LIST OUTPUT MODULES`` and Orca's own
    preferences stay readable rather than filling with opaque names.
    """
    return f"{base}-{lang_code}"




def routable_languages(enabled_languages) -> list[str]:
    """The enabled languages that could have a module, in a stable order.

    Braille-only sentinels are dropped: they name a table, not a voice.
    """
    return sorted(
        lang
        for lang in dict.fromkeys(enabled_languages)
        if lang and lang not in BRAILLE_ONLY
    )


class Plan:
    """What routing by module would need, and what is already in place.

    Deliberately inert: building a plan reads configuration and asks Speech
    Dispatcher what modules exist, and changes nothing. Applying it is a
    separate, explicit step, because it rewrites the user's
    ``speechd.conf`` and restarts their speech.
    """

    def __init__(self, base: str, languages, available) -> None:
        self.base = base
        self.languages = list(languages)
        self.available = tuple(available)
        #: language -> module name, for modules that already exist.
        self.present: dict[str, str] = {}
        #: language -> module name, for modules that would have to be added.
        self.missing: dict[str, str] = {}
        for lang in self.languages:
            name = module_name(base, lang)
            if name in self.available:
                self.present[lang] = name
            else:
                self.missing[lang] = name

    def is_ours(self, module: str) -> bool:
        """Whether ``module`` is one Polyglot generates for this engine.

        Matched as the engine's name plus a two-letter suffix. The loose
        two-letter test is safe *here*, unlike in :func:`base_module_name`,
        because the prefix must equal this plan's already-resolved base:
        with base ``espeak-ng``, ``espeak-ng`` itself cannot match because
        it has no suffix at all.
        """
        prefix = f"{self.base}-"
        if not module.startswith(prefix):
            return False
        suffix = module[len(prefix):]
        return len(suffix) == 2 and suffix.isalpha() and suffix.islower()

    @property
    def preserved(self) -> list[str]:
        """Existing modules the block must re-declare, or they are lost.

        This is the trap that makes the whole feature dangerous if missed.
        Speech Dispatcher auto-discovers modules *only while no AddModule
        line is present*: measured, a configuration holding nothing but two
        per-language lines offered exactly those two, and plain ``voxin``
        and ``espeak-ng`` disappeared. On a machine whose Orca is set to
        ``voxin``, that is the user's speech gone.

        So every module that exists now and is not one of ours is listed
        again in the block. Stale per-language modules for languages the
        user has since turned off are deliberately *not* preserved, which
        is how their processes stop.
        """
        return [m for m in self.available if not self.is_ours(m)]

    @property
    def stale(self) -> list[str]:
        """Our modules that exist for languages no longer enabled.

        They are not merely untidy: each is a module process Speech
        Dispatcher starts and keeps alive, holding an engine and an audio
        stream for a language nothing will ever ask for. Re-applying drops
        them, because the block is rewritten whole.
        """
        wanted = {module_name(self.base, lang) for lang in self.languages}
        return [m for m in self.available if self.is_ours(m) and m not in wanted]

    @property
    def needs_update(self) -> bool:
        """Whether the written configuration no longer matches the languages.

        The question behind the dialog that offers to rewrite it. True when
        a language has been enabled since setup and has no module, or when
        one has been turned off and its module is still being started.

        This exists because the failure was *silent*. A language with no
        module is handled correctly -- it falls back to switching voices --
        so everything still works and nothing says that one language is
        now paying 150 ms a switch while the others pay 5.
        """
        return bool(self.languages) and bool(self.missing or self.stale)

    @property
    def ready(self) -> bool:
        """True when every routable language already has its module."""
        return bool(self.languages) and not self.missing

    @property
    def usable(self) -> bool:
        """True when at least one language can be routed.

        A partial setup is worth using: languages with a module take the
        fast path and the rest fall back to setting a voice, so adding
        modules one at a time never breaks anything.
        """
        return bool(self.present)

    def describe(self) -> list[str]:
        """Numbered, speech-friendly lines describing the plan.

        No table: a screen reader reads column separators aloud.
        """
        lines = []
        for i, lang in enumerate(self.languages, 1):
            if lang in self.present:
                lines.append(f"{i}. {lang}: {self.present[lang]}, ready")
            else:
                lines.append(f"{i}. {lang}: {self.missing[lang]}, needs adding")
        return lines


def query_modules():
    """(available modules, the default module) asked of Speech Dispatcher.

    Asked over a client of our own rather than through Orca's speech
    manager, for the reason ``available_voices`` already records: the
    manager's view is empty until the speech server has started, and an
    extension is readied before that is guaranteed. Going straight to
    Speech Dispatcher works at any point, which matters here because this
    is reached from a settings dialog the user may open at any time.

    Returns ``((), "")`` if Speech Dispatcher cannot be reached, which the
    caller must treat as "unknown", never as "nothing installed".
    """
    try:
        import speechd

        client = speechd.SSIPClient("polyglot-modules")
        try:
            available = tuple(client.list_output_modules() or ())
            current = client.get_output_module() or ""
        finally:
            client.close()
        return available, current
    except Exception:  # pylint: disable=broad-exception-caught
        return (), ""


def plan(enabled_languages, current_module: str, available_modules) -> Plan:
    """Work out the per-language modules for the engine now in use."""
    languages = routable_languages(enabled_languages)
    base = base_module_name(current_module, languages, available_modules)
    return Plan(base, languages, available_modules)


# --- Writing the configuration -------------------------------------------

#: Everything Polyglot adds sits between these markers, so a later run can
#: replace its own block without touching a line the user wrote. Removing
#: the feature is then a matter of deleting what lies between them.
BEGIN_MARK = "# >>> Polyglot per-language output modules >>>"
END_MARK = "# <<< Polyglot per-language output modules <<<"

_BLOCK_RE = re.compile(
    re.escape(BEGIN_MARK) + r".*?" + re.escape(END_MARK) + r"\n?",
    re.DOTALL,
)


def render_block(plan_obj: Plan, module_binary: str) -> str:
    """The AddModule lines: the modules that already exist, then ours.

    Every language is listed, not just the missing ones, because the block
    is rewritten wholesale -- so a language the user has since turned off
    stops costing a module process.

    The modules that were there before are listed first and unchanged.
    They have to be: naming any module explicitly turns Speech Dispatcher's
    auto-discovery off, so a block holding only per-language lines would
    take away the very module Orca is set to use.
    """
    lines = [BEGIN_MARK,
             "# Written by Polyglot. Each line starts one module process that",
             "# stays warm on a single language, so switching language costs a",
             "# routing change instead of an engine reload. Edit freely: this",
             "# block is replaced as a whole, outside lines are left alone.",
             "#",
             "# The first lines below are the modules Speech Dispatcher found",
             "# on its own. They must stay: naming any module here switches",
             "# that automatic discovery off, and without them the module",
             "# your screen reader is set to would simply vanish.",
             ]
    for name in plan_obj.preserved:
        lines.append(f'AddModule "{name}" "{module_binary_for(name)}" "{name}.conf"')
    if plan_obj.preserved:
        lines.append("# ...and one per language, each kept warm:")
    for lang in plan_obj.languages:
        name = module_name(plan_obj.base, lang)
        lines.append(f'AddModule "{name}" "{module_binary}" "{name}.conf"')
    lines.append(END_MARK)
    return "\n".join(lines) + "\n"


def find_module_binary(name: str) -> str | None:
    """The program that runs module ``name``, or None if it is not found."""
    binary = module_binary_for(name)
    for directory in module_binary_dirs():
        candidate = os.path.normpath(os.path.join(directory, binary))
        if os.path.isfile(candidate):
            return candidate
    return None


def render_speechd_conf(existing: str, block: str) -> str:
    """``existing`` with Polyglot's block replaced, or appended if absent.

    Returns the whole file. Idempotent: rendering twice over its own output
    gives the same text, which is what makes "apply" safe to press twice.
    """
    if _BLOCK_RE.search(existing):
        return _BLOCK_RE.sub(block, existing)
    if existing and not existing.endswith("\n"):
        existing += "\n"
    return f"{existing}\n{block}"


def strip_block(existing: str) -> str:
    """``existing`` with Polyglot's block removed, for undoing the change."""
    return _BLOCK_RE.sub("", existing)


def find_template_conf(base: str) -> str | None:
    """The stock configuration file for ``base``, to copy per language."""
    for directory in system_modules_dirs():
        candidate = os.path.join(directory, f"{base}.conf")
        if os.path.isfile(candidate):
            return candidate
    return None


def backup_path(path: str, now: float | None = None) -> str:
    """A dated sibling backup name, so applying never destroys the original."""
    stamp = time.strftime("%Y%m%d-%H%M%S", time.localtime(now or time.time()))
    return f"{path}.polyglot-bak-{stamp}"


def write_module_configs(plan_obj: Plan, template: str, config_dir: str) -> list[str]:
    """Copy ``template`` to one configuration file per language.

    Returns the paths written. An existing file is left alone: the user may
    have tuned a voice there, and clobbering that would be a surprising
    thing for a feature toggle to do.
    """
    target_dir = os.path.join(config_dir, MODULES_SUBDIR)
    os.makedirs(target_dir, exist_ok=True)
    written = []
    for lang in plan_obj.languages:
        name = module_name(plan_obj.base, lang)
        dest = os.path.join(target_dir, f"{name}.conf")
        if os.path.exists(dest):
            continue
        shutil.copyfile(template, dest)
        written.append(dest)
    return written


# --- Routing at speaking time --------------------------------------------


class Router:
    """Holds the language-to-module map and does the switching.

    One rule drives the whole class: *only send a module change when the
    module actually changes*. Orca's ``set_output_module`` clears its
    voice-families cache and recomputes the default voice name on every
    call, so sending it per utterance would trade a 150 ms engine reload
    for a different kind of churn.
    """

    def __init__(self, mapping: dict[str, str], original_module: str) -> None:
        self._mapping = dict(mapping)
        self._original_module = original_module
        self._current = original_module
        self._warmed: set[str] = set()

    @property
    def mapping(self) -> dict[str, str]:
        return dict(self._mapping)

    @property
    def current_module(self) -> str:
        return self._current

    @property
    def original_module(self) -> str:
        """What to put back when routing stops."""
        return self._original_module

    def module_for(self, lang_code: str) -> str | None:
        """The module that speaks ``lang_code``, or None to use a voice."""
        if not lang_code:
            return None
        return self._mapping.get(lang_code) or self._mapping.get(
            lang_code.split("-")[0]
        )

    def needs_switch(self, lang_code: str) -> str | None:
        """The module to switch to, or None if no change is needed.

        None covers both "no module for this language" and "already on it",
        because both mean the caller should send nothing.
        """
        module = self.module_for(lang_code)
        if module is None or module == self._current:
            return None
        return module

    def note_switched(self, module: str) -> None:
        """Record that the switch was sent, so it is not sent again."""
        self._current = module
        self._warmed.add(module)

    def unwarmed(self) -> list[str]:
        """Modules not yet spoken to, in language order.

        The first message to a module is the one that pays the engine load,
        so warming them all at start-up moves that cost off the reader's
        first switch. Measured at about 690 ms for two languages, once.
        """
        return [m for m in dict.fromkeys(self._mapping.values()) if m not in self._warmed]

    def reset_to_original(self) -> str | None:
        """The module to restore on shutdown, or None if already there."""
        if self._current == self._original_module:
            return None
        return self._original_module


class ApplyResult:
    """What :func:`apply_configuration` did, for reporting back to the user."""

    def __init__(self) -> None:
        self.conf_path = ""
        self.backup = ""
        self.module_configs: list[str] = []
        self.added: list[str] = []
        self.error = ""

    @property
    def ok(self) -> bool:
        return not self.error

    def describe(self) -> list[str]:
        """Numbered, speech-friendly lines. Never a table."""
        if self.error:
            return [f"1. Nothing was changed. {self.error}"]
        lines = [f"1. Modules added: {', '.join(self.added) or 'none'}",
                 f"2. Configuration file: {self.conf_path}"]
        if self.backup:
            lines.append(f"3. Previous version saved as: {self.backup}")
        else:
            lines.append("3. No previous file to back up; a new one was created")
        lines.append(f"4. Module settings written: {len(self.module_configs)}")
        return lines


def apply_configuration(
    plan_obj: Plan,
    module_binary: str,
    config_dir: str | None = None,
    template: str | None = None,
    now: float | None = None,
) -> ApplyResult:
    """Write the AddModule block and one module config per language.

    Order matters. The per-language configuration files are written *first*,
    because an ``AddModule`` line naming a file that does not exist stops
    that module loading -- so a crash between the two steps leaves a
    configuration that is merely unchanged rather than broken.

    The original ``speechd.conf`` is copied to a dated sibling before being
    touched, and :func:`strip_block` undoes the edit, so this is reversible
    by hand as well as by the dialog.

    Speech Dispatcher must be restarted to notice any of it. That is
    deliberately not done here: writing files is reversible and quiet,
    restarting someone's speech is neither, so the caller asks first.
    """
    result = ApplyResult()
    directory = config_dir or CONFIG_DIR
    result.conf_path = os.path.join(directory, "speechd.conf")

    if not plan_obj.base:
        result.error = "No speech output module is active, so there is nothing to copy."
        return result
    if not plan_obj.languages:
        result.error = "No languages are enabled, so there is nothing to set up."
        return result

    # Every module the block names must be startable, including the ones
    # carried over. A module configured by hand as, say,
    # AddModule "mary-generic" "sd_generic" "mary-generic.conf" does not
    # follow the sd_<name> convention the block regenerates, so rewriting it
    # would quietly stop it loading. Refusing is the honest answer: the user
    # keeps a working setup and can add the lines themselves.
    unstartable = [
        name for name in plan_obj.preserved if find_module_binary(name) is None
    ]
    if unstartable:
        result.error = (
            "These existing speech modules do not follow the usual naming, so "
            "Polyglot cannot rewrite their lines safely: "
            + ", ".join(unstartable)
            + ". Add the per-language AddModule lines to speechd.conf by hand "
            "instead, keeping your existing lines as they are."
        )
        return result

    source = template or find_template_conf(plan_obj.base)
    if not source or not os.path.isfile(source):
        result.error = (
            f"Could not find a settings file for the speech engine "
            f"{plan_obj.base!r} to copy. Looked for {plan_obj.base}.conf in: "
            + "; ".join(system_modules_dirs())
            + ". This is not about your speechd.conf."
        )
        return result

    try:
        os.makedirs(directory, exist_ok=True)
        result.module_configs = write_module_configs(plan_obj, source, directory)

        existing = ""
        if os.path.exists(result.conf_path):
            with open(result.conf_path, encoding="utf-8") as handle:
                existing = handle.read()
            result.backup = backup_path(result.conf_path, now)
            shutil.copyfile(result.conf_path, result.backup)

        block = render_block(plan_obj, module_binary)
        updated = render_speechd_conf(existing, block)

        # Written via a temporary file in the same directory and moved into
        # place, so a failure part-way cannot leave a half-written
        # speechd.conf -- which would cost the user their speech entirely.
        temporary = result.conf_path + ".polyglot-tmp"
        with open(temporary, "w", encoding="utf-8") as handle:
            handle.write(updated)
        os.replace(temporary, result.conf_path)

        result.added = [module_name(plan_obj.base, lang) for lang in plan_obj.languages]
    except OSError as error:
        result.error = f"{type(error).__name__}: {error}"
    return result


def pid_file() -> str:
    """Where Speech Dispatcher writes its pid."""
    runtime = os.environ.get("XDG_RUNTIME_DIR") or f"/run/user/{os.getuid()}"
    return os.path.join(runtime, "speech-dispatcher", "pid",
                        "speech-dispatcher.pid")


def stop_speech_dispatcher(timeout: float = 5.0):
    """Stop Speech Dispatcher so it will reread speechd.conf. (ok, detail).

    **Not** ``pkill -x speech-dispatcher``. A process's ``comm`` is
    truncated to 15 characters, and "speech-dispatcher" is 17, so ``-x``
    can never match it: pkill exits 1 having done nothing and says so only
    on stderr. That is precisely what went wrong -- the dialog reported the
    configuration written, the restart button reported no error, and Orca
    reconnected to the same long-lived process, which had never reread the
    file. Nothing changed, and nothing said so.

    The pid file is the reliable handle. ``pkill -f``, matching the whole
    command line, is the fallback for a Speech Dispatcher started in a way
    that leaves no pid file.
    """
    import signal
    import subprocess
    import time

    path = pid_file()
    pid = None
    try:
        with open(path, encoding="utf-8") as handle:
            pid = int(handle.read().strip())
    except (OSError, ValueError):
        pid = None

    if pid is not None:
        try:
            os.kill(pid, signal.SIGTERM)
        except ProcessLookupError:
            return True, "Speech Dispatcher was not running."
        except PermissionError:
            return False, f"Not allowed to stop process {pid}."
        deadline = time.time() + timeout
        while time.time() < deadline:
            try:
                os.kill(pid, 0)
            except OSError:
                return True, f"Stopped Speech Dispatcher (pid {pid})."
            time.sleep(0.1)
        return False, f"Process {pid} did not stop within {timeout:g} seconds."

    # No pid file: match the full command line, never the truncated name.
    try:
        completed = subprocess.run(
            ["pkill", "-u", str(os.getuid()), "-f", "bin/speech-dispatcher"],
            check=False, timeout=10)
    except Exception as error:  # pylint: disable=broad-exception-caught
        return False, f"Could not stop Speech Dispatcher: {error}"
    if completed.returncode == 0:
        time.sleep(0.5)
        return True, "Stopped Speech Dispatcher."
    return True, "Speech Dispatcher did not appear to be running."


def module_binary_for(base: str) -> str:
    """The module program name an AddModule line needs for ``base``.

    Speech Dispatcher names the binary ``sd_<engine>``, and the engine here
    is already stripped of any language suffix.
    """
    return f"sd_{base}"

#!/usr/bin/env python3
"""Every Orca method this add-on calls must actually exist.

Written because one did not. Polyglot 3.1.0 called ``AXText.get_text``,
which has never existed -- the method is ``get_all_text`` -- inside a
``try/except`` that logged the AttributeError and carried on. The braille
context window was therefore a silent no-op in a released version, and the
suite missed it because the test that covered that code path stubbed the
very function containing the bad call.

A defensive ``except`` around a call is what makes a wrong method name
survive to a release: the feature is simply absent, with no symptom. These
rows are cheap insurance against the next one, and they must be run after
every Orca upgrade, since the names move.

Usage: python3 tests-orca-api.py
"""

from __future__ import annotations

import sys

rows, fails = [], 0


def check(name, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    rows.append((name, repr(want), repr(got), "ok" if ok else "FAIL"))


def has(module_path: str, attribute: str, member: str | None = None) -> bool:
    """Whether the named attribute (or its member) exists, without calling it."""

    try:
        module = __import__(module_path, fromlist=["_"])
    except Exception:
        return False
    target = getattr(module, attribute, None)
    if target is None:
        return False
    return True if member is None else hasattr(target, member)


# --- the AT-SPI wrappers, where the names actually moved --------------------

check("AXText.get_all_text exists (the real name)",
      has("orca.ax_text", "AXText", "get_all_text"), True)
check("AXText.get_text does NOT exist (the bug)",
      has("orca.ax_text", "AXText", "get_text"), False)
check("AXText.get_character_count exists",
      has("orca.ax_text", "AXText", "get_character_count"), True)
check("AXText.get_caret_offset exists",
      has("orca.ax_text", "AXText", "get_caret_offset"), True)
check("AXText.get_line_at_offset exists",
      has("orca.ax_text", "AXText", "get_line_at_offset"), True)
check("AXText.get_substring exists",
      has("orca.ax_text", "AXText", "get_substring"), True)
check("AXObject.supports_text exists",
      has("orca.ax_object", "AXObject", "supports_text"), True)
check("AXObject.get_role exists",
      has("orca.ax_object", "AXObject", "get_role"), True)


# --- the managers ----------------------------------------------------------

check("focus_manager.get_manager exists",
      has("orca.focus_manager", "get_manager"), True)
check("input_event_manager.get_manager exists",
      has("orca.input_event_manager", "get_manager"), True)
check("presentation_manager.get_manager exists",
      has("orca.presentation_manager", "get_manager"), True)
check("speech_presenter.get_presenter exists",
      has("orca.speech_presenter", "get_presenter"), True)
check("braille.has_braille_device exists",
      has("orca.braille", "has_braille_device"), True)


# --- methods called on manager instances -----------------------------------

def instance_has(module_path: str, getter: str, member: str) -> bool:
    try:
        module = __import__(module_path, fromlist=["_"])
        obj = getattr(module, getter)()
    except Exception:
        return False
    return hasattr(obj, member)


check("the focus manager has get_locus_of_focus",
      instance_has("orca.focus_manager", "get_manager", "get_locus_of_focus"), True)
check("the input event manager has get_last_input_event",
      instance_has("orca.input_event_manager", "get_manager",
                   "get_last_input_event"), True)
check("the presentation manager has speak_message",
      instance_has("orca.presentation_manager", "get_manager", "speak_message"), True)
check("the presentation manager has present_message",
      instance_has("orca.presentation_manager", "get_manager", "present_message"), True)


# --- the rest of the surface Polyglot patches or reads ---------------------

check("EventUtilities.get_text_event_reason exists",
      has("orca.event_utilities", "EventUtilities", "get_text_event_reason"), True)
check("the Extension base class exists",
      has("orca.extension", "Extension"), True)
check("ExtensionPreference exists",
      has("orca.extension_preferences", "ExtensionPreference"), True)
check("command_manager.KeyboardCommand exists",
      has("orca.command_manager", "KeyboardCommand"), True)
check("keybindings.KeyBinding exists",
      has("orca.keybindings", "KeyBinding"), True)
check("VoiceType exists in enums",
      has("orca.enums", "VoiceType"), True)
check("speech_generator.Pause exists",
      has("orca.speech_generator", "Pause"), True)
check("the ACSS class exists", has("orca.acss", "ACSS"), True)
check("VoiceFamily exists", has("orca.speechserver", "VoiceFamily"), True)


# --- and the one Polyglot actually calls, end to end ----------------------
# Not merely "the name exists": the call Polyglot makes must be reachable.

def polyglot_uses_real_names() -> list[str]:
    """Any AXText.<name> Polyglot calls that AXText does not have."""

    import re

    from orca.ax_text import AXText

    source = open("polyglot/speech_interceptor.py", encoding="utf-8").read()
    used = set(re.findall(r"AXText\.(\w+)", source))
    return sorted(name for name in used if not hasattr(AXText, name))


check("every AXText method Polyglot calls exists",
      polyglot_uses_real_names(), [])

# --- the speech-server internals the module routing hangs off -------------
# _set_family is private, and that is exactly why it needs a row: it is the
# method that actually sends set_synthesis_voice, so routing by output
# module patches it. Patching only the public set_voice_family looked right
# and did nothing, because the per-utterance path never goes through it.

check("SpeechServer._set_family exists (routing patches it)",
      has("orca.speechdispatcherfactory", "SpeechServer", "_set_family"), True)
check("SpeechServer.set_voice_family exists (the public path)",
      has("orca.speechdispatcherfactory", "SpeechServer", "set_voice_family"), True)
check("SpeechServer.set_output_module exists (routing calls it)",
      has("orca.speechdispatcherfactory", "SpeechServer", "set_output_module"), True)
check("SpeechServer.list_output_modules exists",
      has("orca.speechdispatcherfactory", "SpeechServer", "list_output_modules"), True)
check("_apply_voice_to_backend still routes through _set_family",
      "_set_family" in open(
          "/usr/share/orca/modules/speechdispatcherfactory.py"
          if __import__("os").path.exists(
              "/usr/share/orca/modules/speechdispatcherfactory.py")
          else __import__("orca.speechdispatcherfactory",
                          fromlist=["_"]).__file__,
          encoding="utf-8").read(), True)

width = max(len(r[0]) for r in rows)
print()
for name, want, got_, status in rows:
    print(f"  {status:4s} {name:<{width}}  want={want}  got={got_}")
print(f"\n{len(rows) - fails}/{len(rows)} rows green")
sys.exit(1 if fails else 0)

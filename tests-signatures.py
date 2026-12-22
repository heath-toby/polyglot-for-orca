#!/usr/bin/env python3
"""Every monkey-patch must still accept what Orca passes its original.

Written because a weekly upstream scan found two add-ons broken by one
change. Orca's ``FocusManager.set_locus_of_focus`` used to be::

    (self, event, obj, notify_script=True, force=False)

and is now::

    (self, event, obj, *, notify_script=True, force=False,
     caret_offset=None, root=None)

Polyglot's replacement named the two old parameters and forwarded them
positionally, which breaks against *both* shapes once they are mixed: the
newer Orca raises TypeError on ``caret_offset`` the web script passes, and
the forwarding call raises because the bare ``*`` refuses positional
arguments. A patch that names Orca's parameters is a patch that breaks
every time Orca adds one.

This is not a style complaint. A patched method that raises TypeError takes
out the feature it belongs to, and for ``set_locus_of_focus`` that is every
focus change -- so a screen reader stops following focus. The weekly scan
catches it a week late and only while someone reads the report; these rows
catch it on the next test run after an Orca upgrade.

Usage: python3 tests-signatures.py
"""

from __future__ import annotations

import ast
import importlib
import inspect
import os
import sys

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))

rows, fails = [], 0


def check(name, got, want):
    global fails
    ok = got == want
    if not ok:
        fails += 1
    rows.append((name, repr(want), repr(got), "ok" if ok else "FAIL"))


SOURCE = "polyglot/speech_interceptor.py"
TREE = ast.parse(open(SOURCE, encoding="utf-8").read())

# The expression each _patch call names, mapped to the real Orca attribute
# it stands for. Written out rather than evaluated: the owners are local
# variables inside a function, so there is nothing to look up at import
# time, and eval of source text from a file is not what a test should do.
OWNERS = {
    "_presenter": ("orca.speech_presenter", "SpeechPresenter"),
    "server": ("orca.speechdispatcherfactory", "SpeechServer"),
    "sg.SpeechGenerator": ("orca.speech_generator", "SpeechGenerator"),
    "DefaultScript": ("orca.scripts.default", "Script"),
    "braille": ("orca.braille", None),
    "focus_manager.FocusManager": ("orca.focus_manager", "FocusManager"),
}


def patch_calls():
    """Every ``_patch(owner, "attr", replacement)`` in the interceptor."""
    found = []
    for node in ast.walk(TREE):
        if (isinstance(node, ast.Call)
                and getattr(node.func, "id", "") == "_patch"
                and len(node.args) == 3
                and isinstance(node.args[1], ast.Constant)):
            found.append((ast.unparse(node.args[0]),
                          node.args[1].value,
                          ast.unparse(node.args[2])))
    return found


def replacement_def(name):
    """The FunctionDef for a replacement, wherever it is nested."""
    for node in ast.walk(TREE):
        if isinstance(node, (ast.FunctionDef, ast.AsyncFunctionDef)) and node.name == name:
            return node
    return None


def accepted_parameters(node):
    """(names it accepts, takes *args, takes **kwargs) for a FunctionDef."""
    a = node.args
    names = [p.arg for p in (*a.posonlyargs, *a.args, *a.kwonlyargs)]
    if names and names[0] == "self":
        names = names[1:]
    return names, a.vararg is not None, a.kwarg is not None


def resolve(owner_expr, attr):
    """The live Orca callable a patch replaces, or None."""
    target = OWNERS.get(owner_expr)
    if target is None:
        return None
    module_name, class_name = target
    try:
        module = __import__(module_name, fromlist=["_"])
    except Exception:
        return None
    holder = module if class_name is None else getattr(module, class_name, None)
    return getattr(holder, attr, None) if holder is not None else None


CALLS = patch_calls()
check("every patch call is discoverable", len(CALLS) > 0, True)

unknown_owners = sorted({o for o, _, _ in CALLS if o not in OWNERS})
check("every patch owner is one this test knows how to resolve",
      unknown_owners, [])

missing_defs = sorted({r for _, _, r in CALLS if replacement_def(r) is None})
check("every replacement function is found in the source", missing_defs, [])

# --- the actual rule -----------------------------------------------------
# A replacement is safe if it can accept any call Orca makes to the
# original. Taking **kwargs (and *args, for the positional callers older
# Orca still has) is what makes that true regardless of what Orca adds
# next, and is the only answer that survives an upgrade untouched.

unresolved = []
unsafe = []
for owner_expr, attr, repl_name in CALLS:
    node = replacement_def(repl_name)
    if node is None:
        continue
    names, takes_args, takes_kwargs = accepted_parameters(node)

    original = resolve(owner_expr, attr)
    if original is None:
        unresolved.append(f"{owner_expr}.{attr}")
        continue

    try:
        signature = inspect.signature(original)
    except (TypeError, ValueError):
        unresolved.append(f"{owner_expr}.{attr} (no signature)")
        continue

    required = [
        p.name for p in signature.parameters.values()
        if p.name != "self"
        and p.kind not in (inspect.Parameter.VAR_POSITIONAL,
                           inspect.Parameter.VAR_KEYWORD)
    ]
    positional_only = any(
        p.kind is inspect.Parameter.POSITIONAL_ONLY
        for p in signature.parameters.values())

    # Anything it cannot name and cannot absorb is a TypeError waiting for
    # the call site that uses it.
    unnamed = [p for p in required if p not in names]
    if unnamed and not takes_kwargs:
        unsafe.append(
            f"{owner_expr}.{attr}: cannot accept {', '.join(unnamed)}")
    elif unnamed and positional_only and not takes_args:
        unsafe.append(
            f"{owner_expr}.{attr}: cannot accept positional {', '.join(unnamed)}")

check("every patched method can accept what Orca passes it", unsafe, [])

# Not a failure in itself: an Orca that has moved a module leaves a target
# unresolvable, and that is worth seeing rather than silently passing.
check("every patched method resolved against the installed Orca",
      unresolved, [])

# --- the other half: what Polyglot CALLS, not just what it accepts -------
# The gap that let the kill_flash break through. This suite compared each
# replacement's signature against Orca's, which was the easy half: a
# replacement only has to be able to *receive* what Orca sends. It must also
# *send* something Orca can receive, and that is where upstream's
# "Make boolean options keyword-only" (431214d02) landed: ``kill_flash``
# grew a bare ``*``, Polyglot still called ``_original_kill_flash(restore_saved)``
# positionally, and every presentation raised
# "kill_flash() takes 0 positional arguments but 1 was given".
#
# A forwarded ``*args``/``**kwargs`` is safe by construction and skipped;
# a named positional is what gets checked.

def original_calls():
    """Every ``_original_*(...)`` / ``_orig_*(...)`` call in the interceptor."""
    found = []
    for node in ast.walk(TREE):
        if not isinstance(node, ast.Call):
            continue
        fname = getattr(node.func, "id", "")
        if not fname.startswith(("_original_", "_orig_")):
            continue
        stripped = fname.replace("_original_", "", 1).replace("_orig_", "", 1)
        found.append((fname, stripped, node))
    return found


def orca_target_for(stripped):
    """The Orca callable a ``_original_<stripped>`` name refers to."""
    best = None
    for owner_expr, attr, _ in CALLS:
        if attr == stripped or attr.startswith(stripped) or stripped.startswith(attr):
            resolved = resolve(owner_expr, attr)
            if resolved is not None and (best is None or attr == stripped):
                best = resolved
                if attr == stripped:
                    break
    return best


ORIGINAL_CALLS = original_calls()
check("outbound calls to Orca originals are discoverable",
      len(ORIGINAL_CALLS) > 0, True)

bad_calls = []
checked_calls = 0
for fname, stripped, node in ORIGINAL_CALLS:
    target = orca_target_for(stripped)
    if target is None:
        continue
    # Blind forwarding cannot drift; only a named positional can.
    if any(isinstance(a, ast.Starred) for a in node.args) or node.keywords and any(
            k.arg is None for k in node.keywords):
        continue
    try:
        sig = inspect.signature(target)
    except (TypeError, ValueError):
        continue
    checked_calls += 1
    params = list(sig.parameters.values())
    kwonly = {pm.name for pm in params
              if pm.kind == inspect.Parameter.KEYWORD_ONLY}
    positional_slots = [pm for pm in params
                        if pm.kind in (inspect.Parameter.POSITIONAL_ONLY,
                                       inspect.Parameter.POSITIONAL_OR_KEYWORD)]
    has_varargs = any(pm.kind == inspect.Parameter.VAR_POSITIONAL
                      for pm in params)
    n_positional = len(node.args)
    if not has_varargs and n_positional > len(positional_slots):
        # Name the parameter that moved, so the failure says what to do.
        overflow = [pm for pm in params
                    if pm.kind == inspect.Parameter.KEYWORD_ONLY][:1]
        moved = overflow[0].name if overflow else "?"
        bad_calls.append(
            f"{fname} passes {n_positional} positional arg(s) but Orca's "
            f"{target.__name__}{sig} accepts {len(positional_slots)}; "
            f"pass {moved}= by keyword")
    for kw in node.keywords:
        if kw.arg and kw.arg not in sig.parameters:
            bad_calls.append(
                f"{fname} passes {kw.arg}=, which Orca's "
                f"{target.__name__}{sig} does not accept")
    # A keyword-only parameter handed over positionally is the exact bug.
    for index, pm in enumerate(positional_slots):
        if index < n_positional and pm.name in kwonly:
            bad_calls.append(
                f"{fname} passes {pm.name} positionally, but Orca now takes "
                f"it keyword-only")

check("every call Polyglot makes to an Orca original is accepted by it",
      bad_calls, [])
check("outbound calls were actually checked, not all skipped",
      checked_calls > 0, True)

# The regression itself, named, so it cannot come back quietly.
kf = [n for f, st, n in ORIGINAL_CALLS if st == "kill_flash"]
check("the kill_flash call exists", len(kf), 1)
check("...and forwards blind rather than naming restore_saved positionally",
      bool(kf) and any(isinstance(a, ast.Starred) for a in kf[0].args), True)

# --- direct calls into Orca modules, not only the patched originals ------
# The second gap. The outbound-call check above only follows
# ``_original_*`` names, which are the methods Polyglot replaced. Polyglot
# also calls straight into Orca's modules -- ``braille.refresh``,
# ``braille.set_contraction_table`` -- and "Make boolean options
# keyword-only" put a bare ``*`` into several of those too
# (``refresh(*, pan_to_cursor, target_cursor_cell, stop_flash)``,
# ``try_reposition_cursor(accessible, *, selection_changed)``). Those calls
# sit in the braille redraw path, so a drift there is a silent display.

DIRECT_MODULES = {"braille": "orca.braille"}

direct_bad = []
direct_checked = 0
for node in ast.walk(TREE):
    if not isinstance(node, ast.Call):
        continue
    func = node.func
    if not (isinstance(func, ast.Attribute) and isinstance(func.value, ast.Name)):
        continue
    mod_alias = func.value.id
    if mod_alias not in DIRECT_MODULES:
        continue
    try:
        module = importlib.import_module(DIRECT_MODULES[mod_alias])
    except Exception:
        continue
    target = getattr(module, func.attr, None)
    if target is None or not callable(target):
        continue
    if any(isinstance(a, ast.Starred) for a in node.args):
        continue
    try:
        sig = inspect.signature(target)
    except (TypeError, ValueError):
        continue
    direct_checked += 1
    args = [object()] * len(node.args)
    kwargs = {k.arg: object() for k in node.keywords if k.arg}
    try:
        sig.bind(*args, **kwargs)
    except TypeError as error:
        direct_bad.append(
            f"{mod_alias}.{func.attr}(...) with {len(node.args)} positional "
            f"and {sorted(kwargs)} keyword: {error} "
            f"-- Orca now has {func.attr}{sig}")

check("every direct call into an Orca module is accepted by it",
      direct_bad, [])
check("direct calls were actually checked, not all skipped",
      direct_checked > 0, True)
check("braille.refresh is called by keyword, as Orca now requires",
      any("refresh" in ast.unparse(n.func) and not n.args
          for n in ast.walk(TREE)
          if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
          and getattr(n.func.value, "id", "") == "braille"
          and n.func.attr == "refresh"), True)

# --- the specific regression --------------------------------------------
# Kept as its own row, naming the method, so the next person reading a
# failure does not have to rediscover why the rule exists.

locus = replacement_def("_patched_set_locus")
check("the set_locus_of_focus patch exists", locus is not None, True)
if locus is not None:
    names, takes_args, takes_kwargs = accepted_parameters(locus)
    check("...takes *args, for the positional callers older Orca has",
          takes_args, True)
    check("...takes **kwargs, for caret_offset and root",
          takes_kwargs, True)
    check("...and names nothing of Orca's beyond event and obj",
          names, ["event", "obj"])

    # Forwarding has to be just as blind as accepting.
    body = ast.unparse(locus)
    check("...and forwards them to the original",
          "*args, **kwargs" in body, True)

width = max(len(r[0]) for r in rows)
print()
for name, want, got_, status in rows:
    print(f"  {status:4s} {name:<{width}}  want={want}  got={got_}")
print(f"\n{len(rows) - fails}/{len(rows)} rows green")
sys.exit(1 if fails else 0)

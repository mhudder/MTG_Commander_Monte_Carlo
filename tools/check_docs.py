#!/usr/bin/env python3
"""Fail when the documentation stops describing the repository.

WHY THIS EXISTS. This project's own standing finding, §0q, says a
hand-maintained name set is a claim and claims rot, and that **the fix is not
vigilance, it is derivation** -- with a check that raises when the derived set
drifts. That discipline was applied to card names five times
(`check_scripted_coverage`, `discover_current_decks`,
`check_land_enabler_coverage`, `check_planeswalker_coverage`,
`check_dynamic_cost_coverage`) and never once to the documentation, which is
the largest hand-maintained name set in the repo.

It was rotting exactly as predicted. When this file was written:

  * seven scripts on disk appeared in none of `CLAUDE.md`'s command lists;
  * 36 of 107 engine knobs were named in no `.md` file at all;
  * `docs/ABLATION_CACHES.md` -- a GENERATED file that says "do not edit by
    hand" -- listed fourteen caches of which four existed, because the commit
    that deleted the other ten did not regenerate it;
  * every surviving cache's recorded fingerprint disagreed with its live one,
    so the repo's own "delete a cache whose fingerprint differs" rule pointed
    at all four.

The last two are the instructive ones: **a generated file is only as current as
the last time someone remembered to generate it.** So the checks below verify
that the generators were RUN, not merely that they exist.

    python -m tools.check_docs             # check; exit 1 on any failure
    python -m tools.check_docs --mutate    # prove the checks can fail

THE MUTATION RUN IS NOT OPTIONAL PRACTICE HERE. `CLAUDE.md` requires it -- "a
check that cannot fail reads like assurance and is worse than none" -- and
§0z15 found four checks in this repo that could not fail, one of which had been
silently broken for days. `--mutate` corrupts the repo in memory, once per
check, and asserts an EXACT set of failures, so a check that stops mattering is
as loud as one that breaks. **Write the expectation before you run it.**
"""

from __future__ import annotations

import os
import re
import subprocess
import sys

from tools._generated import comparable

SECTION_CITE = re.compile(r"§([0-9][0-9a-z]*)")
KNOWN_ISSUES = "KNOWN_ISSUES.md"
CODE_DIRS = ("edhmc", "tools", "diagnostics", "tests")


class Result:
    def __init__(self, name: str, ok: bool, detail: str = ""):
        self.name = name
        self.ok = ok
        self.detail = detail


# This file is excluded from its own scan. It necessarily CONTAINS a bogus
# section id and a bogus doc path -- they are the mutation fixtures below --
# and a checker that reads its own test data as evidence reports a failure it
# invented. Found on the first run, when it flagged `§0zz99` as an unresolved
# citation from code.
SELF = os.path.join("tools", "check_docs.py")


def code_files() -> list[str]:
    out = []
    for d in CODE_DIRS:
        if not os.path.isdir(d):
            continue
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in sorted(files):
                if f.endswith((".py", ".sh")):
                    p = os.path.join(root, f)
                    if os.path.normpath(p) != os.path.normpath(SELF):
                        out.append(p)
    return sorted(out)


def read(path: str) -> str:
    try:
        with open(path, "r", encoding="utf-8", errors="ignore") as fh:
            return fh.read()
    except OSError:
        return ""


# --------------------------------------------------------------------------
# The checks. Each returns a Result and takes its inputs as arguments so the
# mutation run can hand it a corrupted copy.


def check_sections_resolve(code_text: str, issues: str) -> Result:
    """Every §id cited from code resolves to a heading in KNOWN_ISSUES.md.

    The ids are load-bearing precisely because code cites them (the count
    is printed in the result), and nothing had ever checked that they land.
    """
    cited = set(SECTION_CITE.findall(code_text))
    headings = set(re.findall(r"^## ([0-9][0-9a-z]*)\.", issues, re.M))
    missing = sorted(cited - headings)
    return Result(
        f"every §id cited from code resolves ({len(cited)} cited)",
        not missing,
        "unresolved: " + ", ".join("§" + m for m in missing) if missing else "")


def check_doc_sections_resolve(docs: dict[str, str], issues: str) -> Result:
    """Every §id cited from a LIVE DOC resolves to a heading too.

    `check_sections_resolve` above does this for code. The docs cite far more
    of them -- CLAUDE.md alone carries 39, and `.claude/skills/add-card`
    carries 22 pointers that are the whole reason a reader can follow the
    procedure back to the measurement it came from. A pointer to a finding
    that does not exist reads exactly like one that does.

    BLIND TO, said out loud (§0z15): `docs/HISTORY.md`, the dated narrative,
    exempt from the doc checks generally, which carries one bare "§0" naming
    the issues file rather than a section. Nothing else is exempt.
    """
    cited = set()
    for path, body in docs.items():
        if _exempt(path):
            continue
        cited |= {(path, sec) for sec in SECTION_CITE.findall(body)}
    headings = set(re.findall(r"^## ([0-9][0-9a-z]*)\.", issues, re.M))
    missing = sorted({f"{p}: §{sec}" for p, sec in cited if sec not in headings})
    return Result(
        f"every §id cited from a live doc resolves ({len(cited)} citations)",
        not missing, "unresolved: " + ", ".join(missing) if missing else "")


def check_index_matches_headings(issues: str) -> Result:
    """The index table and the headings are the same set, both ways.

    The index is how anyone navigates a file thousands of lines long. A heading with no row
    is invisible; a row with no heading is a dead link.
    """
    headings = set(re.findall(r"^## ([0-9][0-9a-z]*)\.", issues, re.M))
    rows = set(re.findall(r"^\|\s*\[([0-9a-z]+)\]\(#[0-9a-z]+\)\s*\|",
                          issues, re.M))
    only_head = sorted(headings - rows)
    only_row = sorted(rows - headings)
    bits = []
    if only_head:
        bits.append("heading with no index row: "
                    + ", ".join("§" + x for x in only_head))
    if only_row:
        bits.append("index row with no heading: "
                    + ", ".join("§" + x for x in only_row))
    return Result(
        f"KNOWN_ISSUES index matches its headings ({len(headings)} sections)",
        not bits, "; ".join(bits))


# The index is how a session finds a section without reading the file, so it
# is read whole; by 2026-10-10 its rows had grown to a median of 197
# characters and a longest of 945 (45 KB of index). A row is a headline and
# its key number; the rest is the section's job, one `tools.issue <id>` away.
# 250, not 200: the rows between them carry a headline, a number AND the
# consequence, and read well. Raising it is the owner's call, as with
# DOC_BUDGETS.
INDEX_ROW_MAX = 250


def check_index_rows_short(issues: str) -> Result:
    """Every KNOWN_ISSUES index row's finding text is at most INDEX_ROW_MAX.

    BLIND TO, said out loud (§0z15): the id and status columns, which are
    short by construction, and whether a short row is a GOOD summary of its
    section -- only that it is short enough to scan.
    """
    rows = re.findall(r"^\|\s*\[([0-9a-z]+)\]\(#[0-9a-z]+\)\s*\|\s*.*?\s*\|"
                      r"\s*(.*?)\s*\|\s*$", issues, re.M)
    long = [f"§{sid} ({len(txt)})" for sid, txt in rows if len(txt) > INDEX_ROW_MAX]
    return Result(f"KNOWN_ISSUES index rows are at most {INDEX_ROW_MAX} characters",
                  not long,
                  ("too long -- move the detail into the section: "
                   + ", ".join(long)) if long else "")


def check_doc_paths_exist(code_text: str) -> Result:
    """Every `docs/*.md` path named in code exists.

    `edhmc/pending.py` and `edhmc/experiment.py` both cite
    `docs/CANDIDATES_2026-09-04.md`. Moving or archiving a doc that code
    points at breaks a reference nothing would otherwise notice.
    """
    cited = {m for m in re.findall(r"docs/[A-Za-z0-9_\-]+\.md", code_text)}
    missing = sorted(p for p in cited if not os.path.isfile(p))
    return Result(
        f"every docs/ path cited from code exists ({len(cited)} cited)",
        not missing, "missing: " + ", ".join(missing) if missing else "")


# Docs exempt from every check that holds a doc to TODAY'S tree, and WHAT
# THAT MAKES THEM BLIND TO
# -- §0z15's rule, because a checker's exemptions are where its bugs live.
# HISTORY.md is a dated record and legitimately names paths that have since
# moved; holding it to today's tree would flag provenance as breakage. The cost
# is that a genuinely broken link inside HISTORY.md is NOT caught here. Read it
# as a record, and follow its paths with a grep rather than a click.
# ONE list, shared by check_doc_xrefs and check_shell_commands_exist. They had
# separate opinions for about five minutes and immediately disagreed --
# HISTORY.md names the pre-reorganisation `./regen_tables.sh`, which the xref
# check excused and the shell check flagged. That is §0z16 in miniature: the
# same rule, written twice, means two different things. Any future check of
# this shape reads this list.
HISTORICAL = (os.path.join("docs", "HISTORY.md"),)


def _exempt(path: str) -> bool:
    return os.path.normpath(path) in [os.path.normpath(x) for x in HISTORICAL]


def check_doc_xrefs(docs: dict[str, str]) -> Result:
    """Every `docs/...md` path a LIVE doc names actually exists.

    Archiving `docs/DECK_CHANGES.md` broke three references in one move, and
    nothing would have noticed: a wrong path in a doc fails silently, at the
    moment someone is already lost.
    """
    bad = []
    for path, body in docs.items():
        if _exempt(path):
            continue
        for ref in set(re.findall(r"docs/[A-Za-z0-9_\-/]+\.md", body)):
            if not os.path.isfile(ref):
                bad.append(f"{path} -> {ref}")
    return Result("every docs/ path named in a live doc exists",
                  not bad, "; ".join(sorted(set(bad))))


def check_commands_exist(docs: dict[str, str]) -> Result:
    """Every `python -m X.y` in a live doc names a module that exists.

    This is the one that catches the seven scripts `CLAUDE.md` had never heard
    of, from the other direction: a command that cannot run.
    """
    bad = []
    for path, body in docs.items():
        for mod in re.findall(r"python -m ([a-z_]+\.[a-z_0-9]+)", body):
            parts = mod.split(".")
            target = os.path.join(*parts) + ".py"
            pkg = os.path.join(*parts, "__init__.py")
            # A script that finished its question moved to the archive (§0z376).
            old = os.path.join("diagnostics", "archive", parts[-1] + ".py")
            if not (os.path.isfile(target) or os.path.isfile(pkg)
                    or parts[0] in ("diagnostics", "tools")
                    and os.path.isfile(old)):
                bad.append(f"{path}: python -m {mod}")
    return Result("every `python -m` command in the docs resolves",
                  not bad, "; ".join(sorted(set(bad))))


def check_shell_commands_exist(docs: dict[str, str]) -> Result:
    """Every `./path/script.sh` in a live doc exists AND is executable.

    `check_commands_exist` covers `python -m`, and that exemption hid a real
    defect for the life of the repo: `tools/regen_tables.sh` was committed
    mode 100644, so the `./tools/regen_tables.sh` that CLAUDE.md and HANDOFF.md
    both document as THE way to rebuild the tables died with "Permission
    denied" in any fresh clone. It was found by running it, not by reading it.

    An unexecutable script is worse than a missing one: the path resolves, the
    file is right there, and the failure looks like an environment problem
    rather than a repository one. §0z15 -- a check that skips a category is
    blind exactly where the bug is, and "commands" meant "python commands"
    until now.
    """
    bad = []
    for path, body in docs.items():
        if _exempt(path):
            continue
        for cmd in set(re.findall(r"(?<![\w/])\./([A-Za-z0-9_\-./]+\.sh)", body)):
            if not os.path.isfile(cmd):
                bad.append(f"{path}: ./{cmd} does not exist")
            elif not os.access(cmd, os.X_OK):
                bad.append(f"{path}: ./{cmd} is not executable")
    return Result("every `./...sh` command in the docs exists and is executable",
                  not bad, "; ".join(sorted(set(bad))))


ARCHITECTURE = os.path.join("docs", "ARCHITECTURE.md")


DURABLE = ("CLAUDE.md", "HANDOFF.md")
# The phrasings that HAD rotted when this check was written (2026-09-17): a
# §-id range, "all N knobs", a cite count, a line count. It is blind to any
# other way of quoting the same figure (§0z15: an exemption is a blind spot,
# written down) -- the durable rule is "carry no number the repo derives",
# and this pins the four shapes that broke it. A dated finding that quotes
# a fraction ("36 of 107 knobs named in no .md", 2026-09-15) is a measurement
# with its date on it, and is deliberately NOT matched.
DERIVED_COUNT = re.compile(
    r"§0a`?\.\.`?§|"                    # `§0a`..`§0z22`
    r"\ball\s+\d+(?:,\s*GENERATED|\s+(?:simulation\s+)?knobs)\b|"
    r"\b\d+ of them, derived|"
    r"\b\d+ places in the code|"
    r"~\d[\d,]* lines\b")


def check_durable_docs_derive_counts(docs: dict[str, str]) -> Result:
    """CLAUDE.md and HANDOFF.md quote no count that STATUS.md derives.

    CLAUDE.md says of itself that it carries no dated numbers. It carried
    four -- the issue-id range, the knob count, the cite count and its own
    line count -- and every one had drifted from the repo it described.
    `docs/STATUS.md` derives them now; this fails if they are typed back.
    """
    bad = []
    for path in DURABLE:
        text = docs.get(path, "")
        for m in DERIVED_COUNT.finditer(text):
            line = text.count("\n", 0, m.start()) + 1
            bad.append(f"{path}:{line} quotes `{m.group(0)}`")
    return Result("the durable docs quote no count the repo derives",
                  not bad, "; ".join(bad))



# Byte budgets for the docs a session READS WHOLE. CLAUDE.md is loaded into
# every session; ARCHITECTURE.md and the add-card skill are read whenever code
# or a card is touched. CLAUDE.md said of itself "500 lines instead of 1,042"
# and had grown back to 984 lines and 63 KB when it was condensed
# (2026-10-10), because the rule "only a LESSON is promoted" had nothing
# behind it; the other two were growing the same way. BYTES, not lines: a
# line count can be met by rewrapping. When a file reaches its budget,
# condense it or move the evidence under its section. Raising a number is the
# owner's call (CLAUDE.md's was raised to 30,000 by the owner), never a way
# to make the check pass.
ADD_CARD = os.path.join(".claude", "skills", "add-card", "SKILL.md")
DOC_BUDGETS = {
    "CLAUDE.md": 30_000,
    os.path.join("docs", "ARCHITECTURE.md"): 30_000,
    ADD_CARD: 15_000,
}


def check_doc_budgets(docs: dict[str, str]) -> Result:
    """Every budgeted doc stays within its byte budget.

    BLIND TO, said out loud (§0z15): what the bytes SAY -- a file within
    budget can still carry a dated number or a rule stated twice -- and every
    doc not in DOC_BUDGETS. The other skills and STATUS.md are not budgeted:
    STATUS.md is generated, and a generator's output is sized by the repo.
    """
    over = []
    for path, cap in DOC_BUDGETS.items():
        n = len(docs.get(path, "").encode("utf-8"))
        if n > cap:
            over.append(f"{path}: {n:,} of {cap:,} bytes -- condense it; the "
                        f"evidence belongs under its KNOWN_ISSUES section")
    return Result(f"the budgeted docs are within their size budgets "
                  f"({len(DOC_BUDGETS)} docs)",
                  not over, "; ".join(over))


LEDGER_STATES = os.path.join("docs", "LEDGER_STATES.md")

# `edhmc/pending.py` names its lists after the state they hold, with ONE
# historical exception: the STAGED list is called `CHANGES`. That exception is
# the only hand-written part of the derivation below, and it is written here
# rather than inferred so that §0z15 applies -- an exemption is a blind spot,
# and this one is blind to a future list whose name is not its state either.
LEDGER_LIST_STATE = {"CHANGES": "STAGED"}

# And ONE state that is a FLAG, not a list (§0z79): PREPARED is a field on
# Proposal, because a prepared card is still a Proposal until it has a
# number. Derived from the field's declaration, so deleting the field drops
# the state and the doc check follows it.
LEDGER_FLAG_STATE = {"prepared": "PREPARED"}


def ledger_states() -> set[str]:
    """The states the ledger actually IMPLEMENTS: `edhmc/pending.py`'s lists
    and the flag fields of `edhmc/ledger/records.py`.

    Derived rather than typed, because the vocabulary doc is a hand-maintained
    name set describing the repo and §0q says such a set needs its check in
    the same change. The check runs one way only -- every implemented state
    must be in the doc -- and that is the way that rotted. PREPARED and
    SIMULATED were proposals here until §0z79 built them.
    """
    text = read(os.path.join("edhmc", "pending.py"))
    lists = re.findall(r"^([A-Z][A-Z_]+): list\[", text, re.M)
    # The FLAG states are fields of the record types, which moved to
    # edhmc/ledger/records.py when the ledger was split (2026-10-11). This
    # read pending.py alone for a day of that change and derived six states
    # instead of seven -- PREPARED dropped and the check stayed green, which
    # is §0z15 exactly. So it now refuses to derive from a file that does not
    # hold the record types at all.
    records = read(os.path.join("edhmc", "ledger", "records.py"))
    if "class Proposal" not in records:
        raise RuntimeError("edhmc/ledger/records.py does not define Proposal: "
                           "the ledger's flag states cannot be derived")
    flags = {st for f, st in LEDGER_FLAG_STATE.items()
             if re.search(rf"^    {f}: str = ", records, re.M)}
    # And the FUNNEL's states, which include the DERIVED ones no list holds
    # (MOOT, 2026-11-22; REJECTED, a flag's verdict): a state the funnel
    # counts is a state the doc must name.
    m = re.search(r"^FUNNEL = \(([^)]*)\)", text, re.M)
    if m is None:
        raise RuntimeError("edhmc/pending.py has no FUNNEL: the funnel's "
                           "states cannot be derived")
    funnel = set(re.findall(r'"([A-Z]+)"', m.group(1)))
    return {LEDGER_LIST_STATE.get(n, n) for n in lists} | flags | funnel


def check_vocabulary_names_states(docs: dict[str, str],
                                  states: set[str]) -> Result:
    """docs/LEDGER_STATES.md names every state the ledger implements.

    THIS IS THE CHECK HANDOFF.md NEEDED AND DID NOT HAVE. That file enumerated
    the ledger's states by hand, said "three states", and never mentioned
    `PROPOSED` after it landed on 2026-09-16 -- §0q's failure mode in the
    documentation of the ledger itself. The enumeration lives in one file now
    and this fails if a state the code holds goes unnamed there.

    One direction only, on purpose: a state the doc PROPOSES and the code does
    not implement yet is the doc doing its job as a design.
    """
    text = docs.get(LEDGER_STATES, "")
    if not text:
        return Result("docs/LEDGER_STATES.md names every state the ledger "
                      "implements", False, f"{LEDGER_STATES} is missing")
    missing = sorted(st for st in states if st not in text)
    return Result(
        f"docs/LEDGER_STATES.md names every state the ledger implements "
        f"({len(states)} derived)",
        not missing,
        "; ".join(f"{LEDGER_STATES} never names {st}" for st in missing))


def evasion_sets() -> tuple[set[str], set[str]]:
    """(cards the deck modules construct today, cards _evasion.py scanned)."""
    from tools.tag_flying import current_cards
    from edhmc.decks import _evasion
    _creatures, everything = current_cards()
    return set(everything), set(getattr(_evasion, "SCANNED", ()))


def check_evasion_current(live: set[str], scanned: set[str]) -> Result:
    """decks/_evasion.py was regenerated after the last card was added.

    `Card.flying`, `indestructible` and the subtype sets are read from that
    GENERATED file at construction, and the generator needs Scryfall, so
    nothing here can check the TAGS. It can check the coverage: the file
    records every name it scanned, and a card the modules construct that it
    never saw is a card measured with no evasion (§0z29: a 5/5 flier scored
    as a ground creature for a day and a table).
    """
    if not scanned:
        return Result("decks/_evasion.py was regenerated after the last deck change",
                      False, "no SCANNED set -- run `python -m tools.tag_flying --write`")
    missing = sorted(live - scanned)
    stale = sorted(scanned - live)
    bits = []
    if missing:
        bits.append("never scanned: " + ", ".join(missing))
    if stale:
        bits.append("no longer in any module: " + ", ".join(stale))
    return Result("decks/_evasion.py was regenerated after the last deck change",
                  not bits, "; ".join(bits)
                  + ("  -- run `python -m tools.tag_flying --write` (needs Scryfall)"
                     if bits else ""))


def removal_sets() -> tuple[set[str], set[str]]:
    """(nonland cards in the module and staged lists today, cards
    _removal.py's census scanned)."""
    from tools.removal_census import deck_lists
    from edhmc.decks import _removal
    live = {n for ns in deck_lists().values() for n in ns}
    return live, set(getattr(_removal, "SCANNED", ()))


def check_removal_current(live: set[str], scanned: set[str]) -> Result:
    """decks/_removal.py was regenerated after the last card was added.

    The pod's destroy shares are a census of this table's own interaction
    (§0z87), read from Scryfall, so nothing here can re-derive them. It can
    check the census saw every card: a removal spell staged without
    regenerating the file is an answer the shares do not count. The §0z29
    shape, pointed at a second generated file.
    """
    name = "decks/_removal.py was regenerated after the last deck change"
    if not scanned:
        return Result(name, False,
                      "no SCANNED set -- run `python -m tools.removal_census --write`")
    missing = sorted(live - scanned)
    stale = sorted(scanned - live)
    bits = []
    if missing:
        bits.append("never scanned: " + ", ".join(missing))
    if stale:
        bits.append("no longer in any list: " + ", ".join(stale))
    return Result(name, not bits, "; ".join(bits)
                  + ("  -- run `python -m tools.removal_census --write` "
                     "(needs Scryfall)" if bits else ""))


def pod_mana_sets():
    """(committed module lists today, `_pod_mana.MODULE_LISTS`) -- the lists
    the pod's land and ramp counts were read from (§0z235)."""
    from tools.removal_census import module_lists
    try:
        from edhmc.decks import _pod_mana
    except ImportError:
        return module_lists(), {}
    return module_lists(), dict(getattr(_pod_mana, "MODULE_LISTS", {}))


def check_pod_mana_current(mod_live: dict, mod_file: dict, rlive: set[str],
                           pscanned: set[str]) -> Result:
    """decks/_pod_mana.py was regenerated after the last deck change.

    The pod's library (§0z235) counts each COMMITTED list's lands and ramp,
    and its answers' costs read the module-or-staged lists. A card committed
    to a deck, or staged, without `removal_census --write` is a land count
    or a cost the pod does not see. Both halves are compared without the
    network: the module lists name for name, the staged names against the
    file's SCANNED. BLIND TO (§0z15): a card whose oracle text changed on
    Scryfall -- only a rerun reads that."""
    name = "decks/_pod_mana.py was regenerated after the last deck change"
    if not mod_file:
        return Result(name, False, "no MODULE_LISTS -- run "
                      "`python -m tools.removal_census --write`")
    bits = [f"{d}'s committed list changed" for d in sorted(set(mod_live)
            | set(mod_file)) if mod_live.get(d) != mod_file.get(d)]
    if rlive != pscanned:
        bits.append("the staged or module names changed since the costs "
                    "were read")
    return Result(name, not bits, "; ".join(bits)
                  + ("  -- run `python -m tools.removal_census --write` "
                     "(needs Scryfall)" if bits else ""))


def pod_mana_scanned() -> set[str]:
    try:
        from edhmc.decks import _pod_mana
    except ImportError:
        return set()
    return set(getattr(_pod_mana, "SCANNED", ()))


def check_architecture_names_modules(docs: dict[str, str]) -> Result:
    """Every module under edhmc/ and tools/ is named in docs/ARCHITECTURE.md.

    The architecture map is hand-written prose, which is to say a claim. This
    is the §0q rule applied to it: a module can be added to the package
    without the map saying where it sits, and then the map is the thing a new
    agent reads and the module is the thing they never find. Named means the
    file's basename appears anywhere in the doc, with or without `.py`.

    BLIND TO, said out loud (§0z15): deck modules matching `<name>_v<N>.py`
    are documented as a PATTERN and are exempt individually, as is any
    `__init__.py`. `diagnostics/` and `tests/` are inventoried by
    `docs/STATUS.md` per script and are only required here as directories.
    """
    name = "docs/ARCHITECTURE.md names every module in edhmc/ and tools/"
    text = docs.get(ARCHITECTURE) or docs.get(ARCHITECTURE.replace(os.sep, "/"), "")
    if not text:
        return Result(name, False, f"{ARCHITECTURE} is missing")
    versioned = re.compile(r"^[a-z0-9]+_v\d+\.py$")
    missing = []
    for d in ("edhmc", "tools"):
        for root, dirs, files in os.walk(d):
            dirs[:] = [x for x in dirs if x != "__pycache__"]
            for f in sorted(files):
                if not f.endswith((".py", ".sh")) or f == "__init__.py":
                    continue
                if versioned.match(f):
                    continue
                stem = f.rsplit(".", 1)[0]
                # The FILE name, `<stem>.py`, not the bare word: `registry`
                # was matched by the sentence "until a single registry
                # exists" while edhmc/registry.py was unnamed (2026-09-17,
                # §0z32) -- a prose word is not a module mention.
                if not re.search(r"\b" + re.escape(f) + r"\b", text):
                    missing.append(os.path.join(root, f))
    for d in ("diagnostics/", "tests/"):
        if d not in text:
            missing.append(d)
    return Result(name, not missing,
                  "not named: " + ", ".join(missing) if missing else "")


def generated_checks() -> list[Result]:
    """The generated docs were actually REGENERATED.

    `docs/ABLATION_CACHES.md` is the cautionary tale: generated, marked "do not
    edit by hand", and describing ten cache files that a later commit deleted
    without re-running the generator.
    """
    out = []
    # The third field is the function that renders the file: tools.status
    # writes three docs, and checking only the one called `render` would leave
    # docs/COMMANDS.md the generated file nothing checked (§0z15).
    for label, module, fn in (("docs/KNOBS.md", "tools.knobs", "render"),
                              ("docs/STATUS.md", "tools.status", "render"),
                              ("docs/COMMANDS.md", "tools.status",
                               "render_commands"),
                              ("docs/RESULTS.md", "tools.status",
                               "render_results"),
                              ("docs/ABLATION_CACHES.md", "tools.cache_manifest",
                               "render")):
        try:
            mod = __import__(module, fromlist=[fn])
            if hasattr(mod, fn):
                body = getattr(mod, fn)()
            else:  # noqa: RET505
                # cache_manifest.py builds its body inside main() and has no
                # render(). Run it as a subprocess rather than refactor it:
                # SKIPPING was the first version, and a check that skips a
                # category is blind exactly where the bug is (§0z15) -- this
                # was the one generator that turned out to be stale.
                body = subprocess.run(
                    [sys.executable, "-m", module],
                    capture_output=True, text=True, check=True).stdout
            # Normalise BOTH sides identically. The first version rstripped
            # only the file, so a generator whose body ends in a blank line
            # compared unequal to its own output and every generated doc
            # reported stale -- a check that fires when nothing is wrong,
            # which is the failure `cache_manifest.py` warns about by name.
            # Both sides through the SAME normaliser -- see
            # tools/_generated.comparable. It masks the git ref in the
            # provenance line, which otherwise makes every generated doc stale
            # the instant it is committed, and masks nothing else: the cache
            # fingerprints STATUS.md prints are hex too and still compare.
            ok = comparable(have := read(label)) == comparable(body)
            del have
            out.append(Result(
                f"{label} is current",
                ok,
                f"stale -- run `python -m {module} --write`" if not ok else ""))
        except Exception as exc:
            out.append(Result(f"{label} is current", False,
                              f"generator failed: {exc}"))
    return out


def check_caches_recorded() -> Result:
    """Every cache on disk has PROVENANCE, and none is SUSPECT.

    THIS CHECK DELIBERATELY DOES NOT FAIL ON A MOVED FINGERPRINT. It used to,
    and that was §0z23's defect in miniature: `engine.py`, `opponents.py`,
    `experiment.py` and `ablation.py` are in every deck's fingerprint, so any
    shared-file edit turned this red and the only green path was a four-hour
    regeneration. A check whose remedy is unaffordable gets skipped.

    What it fails on now is the thing that is actually wrong:
      UNRECORDED -- a cache nothing knows the origin of;
      SUSPECT    -- the fingerprint moved and NOBODY HAS CHECKED whether the
                    numbers did. The remedy is seconds
                    (`check_unchanged_decks` + `--verified`), not hours.
    CURRENT and VERIFIED both pass. VERIFIED means someone ran the check and
    recorded what it showed, which is a stronger statement than CURRENT.

    SUSPENDED passes too, and THAT IS AN EXEMPTION (§0z15): a deck the owner
    suspended in `edhmc/registry.py` is out of every review, so a moved
    fingerprint on it is expected and nobody will check it. What this check is
    then blind to is whether that deck's numbers still describe HEAD -- which
    the state's own text, in STATUS and ABLATION_CACHES, says they may not.

    AN UNMERGED PROVENANCE SHARD FAILS IT TOO (§0z94): a parallel rebuild
    session stamps its deck into `provenance.<deck>.json`, and until the
    coordinator's `--merge-shards` folds it in, PROVENANCE.json describes the
    cache that run replaced.
    """
    try:
        from tools.cache_manifest import (load_provenance, status_of, caches,
                                          CACHE_DIR, shards)
    except Exception as exc:
        return Result("ablation caches have provenance and none is suspect",
                      False, f"could not import: {exc}")
    if not os.path.isdir(CACHE_DIR):
        return Result("ablation caches have provenance and none is suspect",
                      True, "no caches tracked")
    prov = load_provenance()
    problems, states = [], {}
    for path in shards():
        problems.append(f"{os.path.basename(path)}: an unmerged provenance "
                        f"shard -- run `python -m tools.cache_manifest "
                        f"--merge-shards`")
    for name, _deck, _body in caches():
        st, why = status_of(name, prov)
        states[st] = states.get(st, 0) + 1
        if st in ("SUSPECT", "UNRECORDED"):
            problems.append(f"{name}: {st} -- {why}")
    mix = ", ".join(f"{v} {k}" for k, v in sorted(states.items())) or "none"
    return Result(f"ablation caches have provenance and none is suspect ({mix})",
                  not problems, "; ".join(problems))


def live_docs() -> dict[str, str]:
    """Docs that are meant to be current. `docs/archive/` is excluded on
    purpose -- an archived doc is provenance, and holding it to today's repo
    would be the check crying wolf."""
    out = {}
    for root, dirs, files in os.walk("."):
        dirs[:] = [d for d in dirs
                   if d not in (".git", "__pycache__", "archive")]
        for f in sorted(files):
            if f.endswith(".md"):
                p = os.path.join(root, f)
                out[os.path.relpath(p, ".")] = read(p)
    return out


def run_all() -> list[Result]:
    code_text = "\n".join(read(p) for p in code_files())
    issues = read(KNOWN_ISSUES)
    docs = live_docs()
    live, scanned = evasion_sets()
    rlive, rscanned = removal_sets()
    mlive, mfile = pod_mana_sets()
    pscanned = pod_mana_scanned()
    results = [
        check_evasion_current(live, scanned),
        check_removal_current(rlive, rscanned),
        check_pod_mana_current(mlive, mfile, rlive, pscanned),
        check_sections_resolve(code_text, issues),
        check_doc_sections_resolve(docs, issues),
        check_index_matches_headings(issues),
        check_index_rows_short(issues),
        check_doc_paths_exist(code_text),
        check_doc_xrefs(docs),
        check_commands_exist(docs),
        check_shell_commands_exist(docs),
        check_architecture_names_modules(docs),
        check_durable_docs_derive_counts(docs),
        check_doc_budgets(docs),
        check_vocabulary_names_states(docs, ledger_states()),
        check_caches_recorded(),
    ]
    results.extend(generated_checks())
    return results


def report(results: list[Result]) -> int:
    bad = [r for r in results if not r.ok]
    for r in results:
        mark = "ok  " if r.ok else "FAIL"
        print(f"  [{mark}] {r.name}")
        if r.detail:
            for line in r.detail.split("; "):
                print(f"         {line}")
    print()
    if bad:
        print(f"{len(bad)} of {len(results)} checks FAILED.")
        return 1
    print(f"all {len(results)} checks passed.")
    return 0


# --------------------------------------------------------------------------
# Mutation. THE EXPECTED SET IS WRITTEN HERE, BEFORE THE RUN, and is exact.

MUTATIONS = {
    "cite an unknown section from code":
        lambda code, issues, docs: (code + "\n# see §0zz99\n", issues, docs),
    "drop a heading's index row":
        lambda code, issues, docs: (
            code, re.sub(r"^\|\s*\[0j\]\(#0j\).*$", "", issues, count=1,
                         flags=re.M), docs),
    # The way the index grew: a measurement pasted into its row.
    "an index row grows a paragraph":
        lambda code, issues, docs: (
            code, re.sub(r"^(\|\s*\[0j\]\(#0j\).*?)( \|\s*)$",
                         lambda m: m.group(1) + " and then" * 40 + m.group(2),
                         issues, count=1, flags=re.M), docs),
    "cite a docs/ path that does not exist":
        lambda code, issues, docs: (
            code + "\n# see docs/NO_SUCH_DOC.md\n", issues, docs),
    "document a command that does not exist":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{"FAKE.md":
                                        "run `python -m tools.nonexistent`"})),
    "a live doc points at a moved file":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{"FAKE2.md": "see docs/MOVED_AWAY.md"})),
    "document a shell script that does not exist":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{"FAKE3.md": "run `./tools/nope.sh`"})),
    "a module vanishes from the architecture map":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{ARCHITECTURE:
                                        docs[ARCHITECTURE].replace("voting", "v0ting")})),
    "a knob count is typed back into CLAUDE.md":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{"CLAUDE.md":
                                        docs["CLAUDE.md"] + "\nall 107 knobs\n"})),
    "a doc cites a finding that does not exist":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{"FAKE4.md": "see §0zz98 for the rest"})),
    # Evidence pasted back in, which is how the file grew the first time.
    "CLAUDE.md grows past its budget":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{"CLAUDE.md": docs["CLAUDE.md"]
                                        + "a lesson, retold at length.\n"
                                        * 1000})),
    "the add-card skill grows past its budget":
        lambda code, issues, docs: (
            code, issues, dict(docs, **{ADD_CARD: docs[ADD_CARD]
                                        + "a story behind a step.\n" * 200})),
    # WITHDRAWN is the state the doc carries in PROSE rather than in its table,
    # so it is the one most easily lost -- which makes it the right one to
    # delete here.
    "the vocabulary doc drops a state the ledger implements":
        lambda code, issues, docs: (code, issues, dict(
            docs, **{LEDGER_STATES: docs.get(LEDGER_STATES, "")
                     .replace("WITHDRAWN", "the retired list")})),
}

# Which checks each mutation must break. Written before running it: a
# mutation list composed after reading the output is a transcript, not a test.
EXPECTED = {
    "cite an unknown section from code": {"every §id cited from code resolves"},
    "drop a heading's index row": {"KNOWN_ISSUES index matches its headings"},
    "an index row grows a paragraph":
        {f"KNOWN_ISSUES index rows are at most {INDEX_ROW_MAX} characters"},
    "cite a docs/ path that does not exist": {"every docs/ path cited from code exists"},
    "document a command that does not exist": {"every `python -m` command in the docs resolves"},
    "a live doc points at a moved file": {"every docs/ path named in a live doc exists"},
    "document a shell script that does not exist":
        {"every `./...sh` command in the docs exists and is executable"},
    "a module vanishes from the architecture map":
        {"docs/ARCHITECTURE.md names every module in edhmc/ and tools/"},
    "a knob count is typed back into CLAUDE.md":
        {"the durable docs quote no count the repo derives"},
    "a doc cites a finding that does not exist":
        {"every §id cited from a live doc resolves"},
    "CLAUDE.md grows past its budget":
        {"the budgeted docs are within their size budgets"},
    "the add-card skill grows past its budget":
        {"the budgeted docs are within their size budgets"},
    "a card is added to a deck and _evasion.py is not regenerated":
        {"decks/_evasion.py was regenerated after the last deck change"},
    "a card is staged and _removal.py is not regenerated":
        {"decks/_removal.py was regenerated after the last deck change",
         "decks/_pod_mana.py was regenerated after the last deck change"},
    "a land is committed to a deck and _pod_mana.py is not regenerated":
        {"decks/_pod_mana.py was regenerated after the last deck change"},
    "the vocabulary doc drops a state the ledger implements":
        {"docs/LEDGER_STATES.md names every state the ledger implements"},
}

# Mutations of the coverage sets, evasion then removal then the pod's mana:
# (live, scanned, rlive, rscanned, mlive) -> the same five. A staged card
# reaches both census files, since one command writes both (§0z235).
SET_MUTATIONS = {
    "a card is added to a deck and _evasion.py is not regenerated":
        lambda live, scanned, rl, rs, ml: (live | {"Not A Real Card"},
                                           scanned, rl, rs, ml),
    "a card is staged and _removal.py is not regenerated":
        lambda live, scanned, rl, rs, ml: (live, scanned,
                                           rl | {"Not A Real Card"}, rs, ml),
    "a land is committed to a deck and _pod_mana.py is not regenerated":
        lambda live, scanned, rl, rs, ml: (
            live, scanned, rl, rs,
            {d: (ns + ["Not A Real Land"] if d == "rendmaw" else ns)
             for d, ns in ml.items()}),
}


def mutate() -> int:
    code_text = "\n".join(read(p) for p in code_files())
    issues = read(KNOWN_ISSUES)
    docs = live_docs()
    live, scanned = evasion_sets()
    rlive, rscanned = removal_sets()
    mlive, mfile = pod_mana_sets()
    pscanned = pod_mana_scanned()
    states = ledger_states()

    failures = 0
    for label in list(MUTATIONS) + list(SET_MUTATIONS):
        if label in MUTATIONS:
            c, i, d = MUTATIONS[label](code_text, issues, docs)
            lv, sc, rl, rs, ml = live, scanned, rlive, rscanned, mlive
        else:
            c, i, d = code_text, issues, docs
            lv, sc, rl, rs, ml = SET_MUTATIONS[label](live, scanned, rlive,
                                                      rscanned, mlive)
        results = [
            check_evasion_current(lv, sc),
            check_removal_current(rl, rs),
            check_pod_mana_current(ml, mfile, rl, pscanned),
            check_sections_resolve(c, i),
            check_doc_sections_resolve(d, i),
            check_index_matches_headings(i),
            check_index_rows_short(i),
            check_doc_paths_exist(c),
            check_doc_xrefs(d),
            check_commands_exist(d),
            check_shell_commands_exist(d),
            check_architecture_names_modules(d),
            check_durable_docs_derive_counts(d),
            check_doc_budgets(d),
            check_vocabulary_names_states(d, states),
        ]
        broke = {r.name.split(" (")[0] for r in results if not r.ok}
        want = EXPECTED[label]
        ok = broke == want
        print(f"  [{'ok  ' if ok else 'FAIL'}] {label}")
        print(f"         broke: {sorted(broke) or 'nothing'}")
        if not ok:
            print(f"         EXPECTED: {sorted(want)}")
            failures += 1
    total = len(MUTATIONS) + len(SET_MUTATIONS)
    print()
    if failures:
        print(f"{failures} of {total} mutations did not produce the "
              f"expected failure set.")
        return 1
    print(f"all {total} mutations produced exactly the expected "
          f"failures -- the checks can fail.")
    return 0


def main() -> int:
    if "--mutate" in sys.argv:
        print("MUTATION RUN -- each mutation must break an exact set of checks\n")
        return mutate()
    print("Checking that the documentation still describes the repository\n")
    return report(run_all())


if __name__ == "__main__":
    raise SystemExit(main())

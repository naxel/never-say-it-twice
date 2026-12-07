"""Spot decision-like phrasing in a prompt, deterministically (no model call).

A sentence counts when it has a strong marker ("never", "from now on", "we agreed", "before you …", someone "said"),
or a weaker directive ("don't", "keep", "leave … alone", "no …") together with a reason or a
durability marker ("because", "until", "for now", "in this repo", "every time").
A named file or folder that is forbidden ("don't touch deploy.sh"), frozen, or the only place for something
counts without a reason, and so do a few Ukrainian markers.
Plain requests ("make the weekday full", "don't edit anything") don't count.
"""
import re
from typing import Iterable, List, Optional, Tuple

PHRASE_MAX = 160

# "never"/"always" followed by a third-person verb is a bug report ("the round never ends"), not a rule, and
# "never mind" is not one either. "never --test", "always use X" (a base form or a flag) stay.
_STRONG = re.compile(
    r"(?i)\b(?:(?:never|always)\b(?!\s+mind\b)(?!\s+\w*[^s\W]s\b)|from now on|going forward|we agreed|agreed that|"
    r"we decided|decided that|every time|whenever|as a rule|no longer|not anymore|stick to|"
    r"(?:after|before|when|each time) you\b)")
# "remember" as an instruction ("and remember, rounds are 10 items", "remember that …"), never in a question;
# "let's" only when it carries a durability or change word ("let's bring back …", "let's always …").
_REMEMBER = re.compile(r"(?i)\bremember(?:,|:| that\b| to\b| this\b)")
_LETS = re.compile(r"(?i)\blet['\u2019]?s\s+(?:always|never|keep|stick|go with|switch|bring back|drop|stop|only|not|use (?!the\b))")
# What makes a short prompt that merely talks about an existing instruction a changed decision: a new value
# ("make it 5", "use 8767", "bump X to 5"), "switch to", "bring back", "no more", "instead", "only", "from now on".
_CHANGE = re.compile(
    r"(?i)\b(?:make it|set it|change it|bump \S+ to|use \S*\d\S*|"
    r"bring (?:it |them )?back|no more|instead|only|from now on|no longer|not anymore)\b")
_KEEP_NO = re.compile(r"(?i)\bkeep it\b[^.?!]*\bno\s+\w+")
# A prohibition that opens the message ("no build tools please, vanilla only"), not an answer ("no, the cat …",
# "no I meant …"): the person restates a restriction in new words, so it is a decision even when it shares no word
# with the instruction it restates.
_NO_LEAD = re.compile(
    r"(?i)^\s*no\s+(?!i\b|it\b|the\b|that\b|this\b|not\b|my\b|we\b|you\b|more\b)\w+[^.?!]*\b(?:only|please)\b")
_RELAYED = re.compile(
    r"(?:\b(?!(?:It|This|That|Which|What|Error|Python|Git|The)\b)[A-Z][a-z]+(?: from [A-Za-z]+)?|\b(?:[Tt]he|[Oo]ur|[Mm]y) (?:team ?lead|lead|manager|boss|client|designer|"
    r"cto|pm|product owner|reviewer|team)|\bdesign|\bsecurity|\blegal)"
    r",? (?:said|says|wants|asked|told me|prefers|insists|decided)\b")
_WEAK = re.compile(
    r"(?i)\b(don'?t|do not|doesn'?t|no more|stop|avoid|keep|leave [^.,;]{1,40} alone|only use|use [^.,;]{1,40} instead|"
    r"instead of|prefer|no|must|has to|needs? to stay|stays?|shouldn'?t|should not|without)\b")
_REASON = re.compile(
    r"(?i)(\bbecause\b|\bsince\b|\botherwise\b|\bso that\b|\buntil\b|\bfor now\b|\bin this (?:repo|project|codebase|folder)\b|"
    r"\banymore\b|\bagain\b|\bit (?:breaks|wrecks|kills|paints|sends|messes)|\bevery\b|\bthe history\b|"
    r"[,;]\s*it\s+(?!is\b|was\b|does\b|has\b)\w+s\b|\band it (?:made|broke|killed|cost|sent|painted|wrecked)\b|\bit has to\b|\bit'?s an? [\w -]{0,30}?\b(?:game|app|repo|project|tool|site|library|service)\b|—)")
# Shapes that name a file or folder. A path has a slash, a known extension or a known name; "<name> folder" counts
# as a named folder. "don't worry" and "don't know why" name neither.
_PATH = (r"(?:(?!(?:and/or|yes/no|on/off|read/write|input/output|i/o|ci/cd|n/a|a/b)\b)"
         r"(?=[\w.\-/*~]*[a-z])[~.]?[\w.\-]*/[\w.\-/*]*|"
         r"[\w\-]+(?:\.[\w\-]+)*\.(?:sh|py|js|jsx|ts|tsx|json|html|css|md|txt|ya?ml|toml|ini|cfg|conf|lock|sql|rb|go|rs|"
         r"java|kt|swift|c|h|cpp|php|xml|csv|env|jpe?g|png|svg)\b|"
         r"\.(?:env|gitignore|nvmrc|npmrc|dockerignore|editorconfig)\b|(?:Makefile|Dockerfile|Procfile)\b)")
_NAMED_DIR = (r"(?:(?!(?:same|other|whole|new|old|wrong|right|current|a|an|the|this|that|my|our|your|its|each|every|any)\b)"
              r"[\w\-]+\s+(?:folder|directory)\b)")
_TARGET = (r"(?:(?:the|my|our|this|that|file|folder|anything (?:in|under|inside)|files (?:in|under|inside))\s+)*"
           r"[`'\"]?(?:" + _PATH + r"[`'\"]?(?:\s+(?:folder|directory|file)\b)?|" + _NAMED_DIR + r")")
# The prohibition has to open a clause or follow a lead-in ("btw", "heads up:", "also"), so that a description
# ("the tests don't touch src/") stays out.
_FORBID = re.compile(
    r"(?i)(?:^|[,;:.(]\s*|\s[\u2014\u2013-]\s*|\b(?:and|but|also|btw|fyi|heads[- ]up|oh|so|just|we|you)\b[,:]?\s+)"
    r"(?:please\s+)?(?:don['\u2019]?t|do not|never)(?:\s+(?:ever|please))?\s+"
    r"(?:touch|edit|change|modify|move|rename|delete)\s+" + _TARGET)
_FROZEN = re.compile(
    r"(?i)" + _TARGET + r"\s+(?:is|are|stays?)\s+(?:now\s+|currently\s+)?"
    r"(?:frozen|off[- ]limits|read[- ]only|locked)\b(?!\s+(?:by|up)\b)")
_FROZEN_BUG = re.compile(r"(?i)\b(?:can['\u2019]?t|cannot|can you|errors?|fails?|failed|failing|crash\w*|permission)\b")
_PUT = r"(?:go|goes|belongs?|lives?|put|keep)"
_IN = r"(?:in|into|under|inside)\s+"
_ONLY_IN = re.compile(
    r"(?i)\b(?:only\s+" + _PUT + r"\s+" + _IN + _TARGET + r"|" + _PUT + r"\b[^.?!]{0,60}?\b(?:only\s+" + _IN + _TARGET
    + r"|" + _IN + _TARGET + r"\s+and\s+nowhere\s+else\b))")
# Ukrainian, a minimal set. After "ніколи"/"завжди" the next word has to look like an imperative or an infinitive,
# so "сервер ніколи не стартує" and "воно завжди падає" (bug reports) stay out.
_UK = re.compile(
    r"(?i)\b(?:відтепер|не чіпай(?:те)?|нічого не міняй(?:те)? [ув]|(?:тільки|лише)\b[^.?!]{1,80}?\bі ніде більше|"
    r"(?:ніколи|завжди)(?:\s+не)?\s+\w+(?:й|йся|йте|(?<!л)и|іть|(?<!т)ь|ш|ж|ти|тися))\b(?!\s+не\b)")
_SENT_SPLIT = re.compile(r"(?<=[.!?\n])\s+")
_WORD = re.compile(r"[a-z0-9][a-z0-9_.\-/]{2,}")
STOP = set("""the and for but not you your this that with from have has had was were are will would could should
just also then than them they their there here what when where which while into onto over under about after
before again some any all each only more most very can cant don dont does doesnt did make made like want
need needs use using used keep kept leave alone never always now from going forward agreed decided said says
wants told time every whenever rule stop avoid instead prefer must said btw okay yeah please thanks let lets
it's its i'm im he she we our ours my mine oh and""".split())


def _sentences(text: str) -> List[str]:
    return [s.strip() for s in _SENT_SPLIT.split(text) if s.strip()]


def change_signal(text: str) -> int:
    """How many shared topic words a short prompt needs to count as a changed decision about an existing
    instruction: 1 for "keep it …, no X", 2 for a change word ("make it 5", "use 8767", "instead", "only"),
    0 when it has no change signal at all (a bug report or a plain request that shares topic words)."""
    if _KEEP_NO.search(text):
        return 1
    return 2 if _CHANGE.search(text) else 0


# The wording-free change signal: the prompt states a number and the line it touches holds a different number
# (or "all"). "just for this test", "this time", "for now" say it is not lasting, so they turn it off.
_NUMBER = re.compile(r"(?<![\w.])\d+(?:\.\d+)?(?![\w.])")
_ALL = re.compile(r"(?i)\ball\b")
_ONE_OFF = re.compile(r"(?i)\b(?:just for (?:this|the|a)\b|this time|for now|for today|for the (?:test|demo|moment)|"
                      r"one[- ]?off|temporar(?:y|ily)|only for)\b")


# "round 2", "level 3", "line 14": a number naming a thing is an id, not a value. A bug report ("crashes",
# "doesn't", "broken") that mentions a number is not a changed decision either.
_ID_NUMBER = re.compile(r"(?i)\b[a-z]{3,}\s+#?\d+(?:\.\d+)?\b(?!\s+(?:items?|cards?|rounds?|tiles?|levels?|misses|seconds?|minutes?|tries|times|words?|per)\b)")
_BUG = re.compile(r"(?i)\b(?:broken|breaks?|crash\w*|fails?|failed|failing|errors?|bugs?|wrong|stuck|hangs?|freezes?|"
                  r"(?:doesn|don|isn|won|can)['\u2019]?t|not working|no longer works?)\b")


def one_off(text: str) -> bool:
    return bool(_ONE_OFF.search(text))


def numbers(text: str) -> set:
    return set(_NUMBER.findall(_ID_NUMBER.sub(" ", text)))


def states_number(text: str) -> bool:
    """True when the prompt states a value (not an id) and is neither a one-off nor a bug report."""
    return bool(numbers(text)) and not _ONE_OFF.search(text) and not _BUG.search(text)


def value_differs(text: str, line: str) -> bool:
    """The prompt states a number and the instruction line holds a different number, or "all"."""
    want, have = numbers(text), set(_NUMBER.findall(line))
    if not want:
        return False
    return bool(have and have != want) or (not have and bool(_ALL.search(line)))


def is_decision(sentence: str) -> bool:
    if "?" in sentence:  # a question is not a decision
        return False
    if _NO_LEAD.search(sentence):
        return True
    if _REMEMBER.search(sentence) or _LETS.search(sentence):
        return True
    if _STRONG.search(sentence) or _RELAYED.search(sentence):
        return True
    if _FORBID.search(sentence) or _ONLY_IN.search(sentence) or _UK.search(sentence):
        return True
    if _FROZEN.search(sentence) and not _FROZEN_BUG.search(sentence):
        return True
    return bool(_WEAK.search(sentence) and _REASON.search(sentence))


def notice(prompt: str) -> Optional[str]:
    """The decision-like part of the prompt (sentence plus the next one, which often holds the reason),
    or None. Not yet redacted: callers must redact before showing or storing it."""
    if not prompt:
        return None
    sents = _sentences(prompt)
    for i, s in enumerate(sents):
        if is_decision(s):
            phrase = s if i + 1 >= len(sents) else s + " " + sents[i + 1]
            phrase = " ".join(phrase.split())
            return phrase if len(phrase) <= PHRASE_MAX else phrase[:PHRASE_MAX - 1] + "…"
    return None


_SUFFIXES = ("ing", "ure", "ed", "es", "ly", "s")


def stem(word: str) -> str:
    """A light stem so "failed", "failure" and "fails" meet, and "rounds" meets "round" (never below 4 letters)."""
    for suf in _SUFFIXES:
        if word.endswith(suf) and len(word) - len(suf) >= 4:
            return word[:-len(suf)]
    return word


def topic_words(text: str, stemmed: bool = False) -> set:
    words = set()
    for w in _WORD.findall(text.lower()):
        w = w.strip(".-/")
        for part in re.split(r"[/.]", w) + [w]:
            part = part.strip("-")
            if len(part) >= 4 and part not in STOP:
                words.add(stem(part) if stemmed else part)
    return words


def same_topic(phrase: str, rules: Iterable) -> List[Tuple[str, str]]:
    """(rule id, first body line) for active rules sharing at least one topic word with the phrase."""
    want = topic_words(phrase)
    out = []
    for r in rules:
        meta = r.meta
        hay = " ".join([r.id.replace("-", " "), r.body, " ".join(map(str, meta.get("paths") or [])),
                        " ".join(map(str, meta.get("refs") or [])), str(meta.get("on") or "")])
        if want & topic_words(hay):
            first = next((ln.strip() for ln in r.body.splitlines() if ln.strip()), "")
            out.append((r.id, first[:160]))
    return out[:5]

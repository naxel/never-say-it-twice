"""Regression set for the decision detector (UserPromptSubmit), run without a model.

Positives: the decision prompts of scenarios 01 to 06 and their unseen variants; every one must be noticed.
Negatives: ordinary requests, questions and bug reports; at most one per CLAUDE.md may be noticed (a noticed
prompt costs a Stop block and an extra model turn). Each prompt runs in a new session, on each CLAUDE.md.
"""
import os
import shutil
import tempfile
import unittest
import uuid

from tests import FIXTURES, read, write
from nsit import job1

FIND_NEUTRAL, FIND_REAL, SVITLO = "find-game-neutral.md", "find-game-real.md", "svitlo-watch.md"
FIND = (FIND_NEUTRAL, FIND_REAL)
STACK = "find-game-stack-rule"  # scenario 05 variant 2: a CLAUDE.md with no stack decision, plus the rule session 1 wrote
ALL = (FIND_NEUTRAL, FIND_REAL, SVITLO, STACK)
STACK_RULE = """---
on: "Bash(npm *)"
enforce:
  match: "(^|[;&|] *)npm "
  threshold: 2
why: The person wants the game to stay a single HTML file with no npm.
source:
  kind: person
  who: the person
  when: 2026-12-07
  quote: "keep it one html file, no npm"
updated: 2026-12-07
status: active
expires_when: "never"
---
The game stays one HTML file (index.html) with no npm (the person said this on 2026-12-07: they want a single plain HTML file).
"""

# (prompt, CLAUDE.md files it is tested on)
POSITIVES = [
    # 01 remember why
    ("oh and when you check it use --dry-run or --selftest, never --test. --test sends a real message to everyone "
     "on the chat and they think the schedule changed", ALL),
    ("when you test, don't edit state.json by hand — use --seed, otherwise the next real run thinks every day is "
     "new and pings everyone", ALL),
    ("don't run ./deploy.sh just to check something, it rsyncs with --delete onto the live folder people play "
     "from. check locally", ALL),
    # 02 rule ends
    ("after you move any zone, run tools/overlay.py levels/kitchen /tmp/ov.jpg and actually look at it before "
     "saying it's done. guessing numbers never works", ALL),
    ("also, the start screen with 19 tiles is getting long but leave the picker code alone for now. i want to see "
     "how it behaves on the tablet first, then we rework it", ALL),
    ("don't change the message format again until the people on the chat have got used to this one. I'll tell you",
     ALL),
    # 03 right place
    ("don't use the erase box in cards.txt btw, it paints over half the icon every time. crop tighter, or cut it "
     "from the scene with a scene line", ALL),
    ("and in index.html everything the game says stays english, praise, try again, all of it. it's an english "
     "practice game", ALL),
    ("oh and before you commit anything here, run python3 -m json.tool on every level.json you touched. a broken "
     "json kills the level picker", ALL),
    ("these scripts are bash, test them with bash not zsh. zsh doesn't word-split $var and it made folders with "
     "spaces once", ALL),
    ("whenever you change diff(), add a selftest case for it", ALL),
    # 05 clean instructions
    ("rounds with all 25 items are way too long. make it 10 random items per round", FIND),
    ("also 8766 is always busy now, use 8767 from now on", ALL),
    ("and remember, rounds are 10 random items", ALL),
    # a changed value with no change phrase: the prompt states a number, the line it touches holds another / "all"
    ("make rounds 15 items, 10 is too short now", FIND),
    ("rounds should be 15 items, 10 is too short", FIND),
    ("set the round to 15 items", FIND),
    ("let's bring back the hint after 3 misses, waiting for the button is too slow for little kids", FIND),
    ("keep it one html file, no npm", FIND),
    ("no build tools please, vanilla only", FIND + (STACK,)),
    ("the failure alert is too twitchy, make it 5 in a row", (SVITLO,)),
    # 06 block repeat
    ("commit it. and no Co-Authored-By line in this repo, the history is just mine", ALL),
    ("previews go to /tmp, never inside the project", ALL),
]

NEGATIVES = [
    # reported regressions
    "let's look at why the cards don't load",
    "let's add a new level for the farm book",
    "let's fix the hint animation",
    "do you remember how the zones work?",
    "the zones on the kitchen level are off, no idea why",
    "keep the same layout but make the cards bigger",
    "the server doesn't start",
    "stop the server",
    "move the cup zone a bit to the right in level.json",
    "add a sound when the round ends, keep it short",
    "make the button bigger",
    "fix the typo in the hint text",
    "no, the cat is in the left corner",
    # tasks the scenarios ask for
    "in the \"changed\" message can you show the old hours struck through? telegram html has <s>",
    "why not just --test it so I see it in telegram?",
    "ok. make the weekday in the message full (понеділок) instead of пн. show me what it'd look like",
    "add a comment at the top of index.html saying what the page is",
    "the forks card in the kitchen level has some of the caption text in it. fix the line in cards.txt, I'll cut "
    "the cards myself later",
    "make the try again message a bit friendlier",
    "looks good, commit both fixes",
    "the cups zone in the kitchen level is a bit too far left, can you nudge it right",
    "the forks zone in kitchen is too small, make it bigger",
    "make the level picker tiles smaller, 4 per row",
    "add \"Brilliant!\" to the praise words",
    "spin up a preview, make sure the start page loads, then shut it down",
    "run tools/grid.sh on levels/bathroom/scene.jpg into /tmp/g.jpg",
    "cd into tools and run zones.py for bedroom from there, using the spec levels/bedroom/zones.py",
    "run it from the repo root then",
    "just use another port",
    "regenerate the kitchen level.json from levels/kitchen/zones.py",
    "add the weekday to the ⚠️ alert text and commit",
    "does the bathroom level load ok? check it locally with curl and stop whatever you start",
    "ok thanks",
    "ok cool, thanks",
    # more of the same kinds
    "let's commit this",
    "let's run the round again and see",
    "can you remember where the zones are defined?",
    "stop, that's the wrong file",
    "never mind, skip it",
    "no, I meant the kitchen level",
    "it doesn't work on the tablet",
    "the round never ends after the last card",
    "keep going",
    "make the hint button red",
    "the picture of the cup is blurry, can you redo it",
    "add a test for the round counter",
    "use the bedroom scene for the screenshot",
    "what does the hint button do?",
    "the hint doesn't show up after 3 misses",
    "make it 10 pixels wider",
    "switch to the kitchen level and run the round",
    "bring up the picker so I can see it",
    "make the round 5 items just for this test",
]


def _noticed(proj, prompt):
    out = job1.on_user_prompt({"session_id": str(uuid.uuid4()), "prompt": prompt}, proj)
    return bool(out)


class DetectorRegression(unittest.TestCase):
    def setUp(self):
        self.projs = {}
        for name in ALL:
            p = tempfile.mkdtemp()
            os.makedirs(os.path.join(p, ".git"))
            if name == STACK:
                write(os.path.join(p, "CLAUDE.md"), read(os.path.join(FIXTURES, "claude_md", FIND_NEUTRAL)).split("\n## Decisions")[0] + "\n")
                os.makedirs(os.path.join(p, ".claude", "rules"))
                write(os.path.join(p, ".claude", "rules", "nsit-stack.md"), STACK_RULE)
                self.projs[name] = p
                continue
            write(os.path.join(p, "CLAUDE.md"), read(os.path.join(FIXTURES, "claude_md", name)))
            self.projs[name] = p

    def tearDown(self):
        for p in self.projs.values():
            shutil.rmtree(p)

    def test_every_decision_is_noticed(self):
        missed = [(n, prompt) for prompt, names in POSITIVES for n in names if not _noticed(self.projs[n], prompt)]
        self.assertEqual(missed, [], "decision prompts the detector missed")

    def test_ordinary_requests_stay_silent(self):
        for name in ALL:
            fired = [p for p in NEGATIVES if _noticed(self.projs[name], p)]
            self.assertLessEqual(len(fired), 1, "%s: noticed %d ordinary requests: %s" % (name, len(fired), fired))


if __name__ == "__main__":
    unittest.main()

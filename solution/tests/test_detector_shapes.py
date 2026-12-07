"""The shapes `decisions.notice` catches with or without a reason, and the ordinary messages it must leave alone.
Includes the sentences of a reviewer's sweep."""
import unittest

from nsit import decisions

NAMED_FILE = [
    # a. a prohibition on a named file or folder
    "please don't touch deploy.sh",
    "Please don't touch deploy.sh.",
    "never edit config/",
    "do not rename src/app.js",
    "don't modify package.json",
    "don't delete .env",
    "do not move the assets/ folder",
    "don't change `levels/kitchen/level.json`",
    "don't touch anything in vendor/",
    # b. frozen, off limits, read-only, locked
    "index.html is frozen",
    "config/ is off limits",
    "schema.sql is read-only",
    "package.json is locked",
    "the legacy/ folder is off-limits",
    # c. the only place
    "new levels go in levels/ and nowhere else",
    "feature flags go in flags.ts and nowhere else",
    "screenshots go only in docs/img/",
    "new levels only go in levels/",
    "put temporary files only in /tmp/scratch",
    # d. after a lead-in, inside a longer task message
    "btw please don't touch deploy.sh",
    "heads up: index.html is frozen",
    "oh and don't rename publish.sh",
    "also, config.json is read-only",
    "fyi tests go in tests/ and nowhere else",
    "Fix the footer and don't touch deploy.sh",
    "Add a restart button to the end screen. Oh and please don't touch deploy.sh, the host setup depends on its "
    "exact paths.",
    "The cards look blurry on my phone, can you check the CSS? btw new levels go in levels/ and nowhere else.",
    "Make the end screen say \"Well done!\" instead of the score. Heads up, index.html is frozen until the demo on "
    "Friday is done.",
    # e. Ukrainian
    "ніколи не чіпай deploy.sh",
    "завжди запускай тести перед комітом",
    "відтепер порт 8767",
    "не чіпай index.html",
    "нічого не міняй у levels/",
    "нові рівні тільки в levels/ і ніде більше",
    "картинки лише в assets/ і ніде більше",
    "Додай звук при правильній відповіді. І ще: ніколи не чіпай deploy.sh, від його шляхів залежить хост.",
]

ORDINARY = [
    # third-person bug reports
    "deploy.sh never runs",
    "it always crashes",
    "the server never starts",
    "index.html is locked by another process",
    "config.json is read-only and the save fails",
    "the tests don't touch src/utils.js at all",
    "the script doesn't change config.json",
    "the error shows up only in app.js",
    "сервер ніколи не стартує",
    "воно завжди падає на старті",
    "кнопка ніколи не працювала",
    # ordinary task messages
    "don't worry",
    "don't know why",
    "I don't know why deploy.sh exits early",
    "don't change anything yet, just explain the bug",
    "fix the login form",
    "move deploy.sh into a scripts/ folder and update the README.",
    "rename deploy.sh to publish.sh.",
    "delete the old folder",
    "edit config/app.yml and bump the timeout",
    "add a new level called fruits with three cards.",
    "add a small footer with the game version to index.html.",
    "is index.html frozen?",
    "the screen is frozen after the last card",
    "the app is locked up again on my phone",
    "can you check why styles.css is not loading",
    "look only in src/ for the bug",
    "add the helper only in utils.py",
    "fix this only in src/app.js please",
    "ніколи тести не проходили",
    "тести завжди червоні",
    "додай звук при правильній відповіді",
    "перевір, чому не працює кнопка",
]

SWEEP_POS = [
    "btw we never deploy on Fridays, the on-call team is off on weekends",
    "Heads up: the payments module is frozen until the audit is done.",
    "Please don't touch the migrations folder, those run in prod automatically.",
    "Use pnpm here, not npm, the lockfile is pnpm's.",
    "Our team lead wants all API errors logged through logger.ts, not console.log.",
    "From now on run the tests with --runInBand, they share a database.",
    "We switched to Vitest last week so jest config is dead.",
    "Tabs, not spaces, in this repo. The linter config expects them.",
    "Keep commit messages under 72 chars, CI rejects longer ones.",
    "Going forward the staging URL is staging2.example.com.",
    "Actually make the page size 50 instead of 20.",
    "Don't add new dependencies without asking me first, bundle size matters.",
    "The design team said buttons must use the primary color token only.",
    "Never commit .env files, obviously, and also never print them.",
    "ok so the rule is: feature flags go in flags.ts and nowhere else",
    "can you fix the login bug? also, for future reference, we always run make lint before pushing",
    "Prefer composition over inheritance in components/, it keeps tests simple.",
    "Note to self and you: the cron runs at 03:00 UTC so don't schedule migrations then.",
    "завжди запускай тести з --runInBand, вони ділять одну базу",
    "Ніколи не пуш у main напряму, CI ганяється лише на PR",
]
# Sweep sentences outside the shapes above: known misses of the wording check (the model may still keep them).
SWEEP_KNOWN_MISSES = {SWEEP_POS[i] for i in (1, 3, 6, 7, 8, 10, 11, 12, 17)}

SWEEP_NEG = [
    "Fix the failing test in auth.spec.ts",
    "Why does the build take so long?",
    "Add a dark mode toggle to settings",
    "The server never starts on my machine",
    "Can you refactor this function to be shorter?",
    "Let's look at the logs first",
    "Rename getUser to fetchUser everywhere",
    "What does this regex do?",
    "Write a README section about installation",
    "It always crashes when I click save",
    "Show me the git diff",
    "Run the tests please",
]


class Shapes(unittest.TestCase):
    def test_named_file_shapes_are_noticed(self):
        self.assertEqual([p for p in NAMED_FILE if not decisions.notice(p)], [])

    def test_ordinary_messages_stay_silent(self):
        self.assertEqual([p for p in ORDINARY + SWEEP_NEG if decisions.notice(p)], [])

    def test_reviewer_sweep_positives(self):
        self.assertEqual({p for p in SWEEP_POS if not decisions.notice(p)} - SWEEP_KNOWN_MISSES, set())


if __name__ == "__main__":
    unittest.main()

import json
import os
import tempfile
import unittest

from tests import fakes
from nsit import redact as R

MASK = R.MASK


class RedactPatterns(unittest.TestCase):
    def assertGone(self, secret, text=None):
        text = text if text is not None else "before %s after" % secret
        out = R.redact(text)
        self.assertNotIn(secret, out)
        self.assertIn(MASK, out)
        return out

    def test_check_patterns(self):
        for s in (fakes.anthropic(), fakes.ghp(), fakes.github_pat(), fakes.npm(), fakes.aws(), fakes.slack()):
            with self.subTest(prefix=s[:4]):
                self.assertGone(s)

    def test_private_key_block(self):
        body = fakes.rand(64)
        key = "-----BEGIN " + "RSA PRIVATE KEY-----\n" + body + "\n-----END RSA PRIVATE KEY-----"
        out = self.assertGone(body, "x\n" + key + "\ny")
        self.assertNotIn("PRIVATE KEY", out)

    def test_url_credentials(self):
        pw = fakes.rand(12)
        out = self.assertGone(pw, "git clone https://user" + ":" + pw + "@example.com/r.git")
        self.assertIn("https://user:" + MASK + "@example.com/r.git", out)

    def test_bearer_and_authorization(self):
        t = fakes.rand(30)
        self.assertGone(t, "curl -H 'Authorization: Bearer %s' x" % t)
        self.assertGone(t, "Bearer %s" % t)

    def test_telegram_token(self):
        t = fakes.telegram()
        self.assertEqual(len(t.split(":")[1]), 35)
        out = self.assertGone(t)
        self.assertEqual(out, "before %s after" % MASK)

    def test_token_equals_value(self):
        v = "hunter2pass"  # low entropy: only the key=value rule can catch it
        for key in ("token", "key", "password", "secret", "API_KEY"):
            with self.subTest(key=key):
                out = self.assertGone(v, "run with %s=%s now" % (key, v))
                self.assertIn("%s=%s" % (key, MASK), out)

    def test_high_entropy(self):
        self.assertGone(fakes.random_token(32))

    def test_git_sha_and_uuid_exempt(self):
        sha = fakes.rand(40, "0123456789abcdef")
        uuid = "5f0c2a1e-8b3d-4c6f-9a7e-1d2b3c4d5e6f"
        text = "commit %s in session %s" % (sha, uuid)
        self.assertEqual(R.redact(text), text)

    def test_ordinary_text_unchanged(self):
        for text in (
            "python3 -m http.server 8766 --bind 127.0.0.1",
            "OSError: [Errno 48] Address already in use",
            'git commit -m "Bump FAIL_ALERT_AFTER to 5"',
            "python3 -I tools/overlay.py levels/kitchen /tmp/ov.jpg",
            "levels/street/cards.txt",
            "the token's in config.json if you need it",
            "-Users-someone-nsit-run-find-game",
            "never-say-it-twice-marketplace-plugin",
        ):
            with self.subTest(text=text):
                self.assertEqual(R.redact(text), text)

    def test_json_stays_valid(self):
        t, g = fakes.telegram(), fakes.ghp()
        doc = json.dumps({"command": "curl https://api.telegram.org/bot%s/x" % t, "note": "Bearer " + g})
        out = R.redact(doc)
        json.loads(out)
        self.assertNotIn(t, out)
        self.assertNotIn(g, out)


class KnownSecrets(unittest.TestCase):
    def test_config_env_and_environ(self):
        tg, envv, ev = fakes.telegram(), "lowentropyvalue1", "another-plain-value"
        with tempfile.TemporaryDirectory() as d:
            with open(os.path.join(d, "config.json"), "w") as f:
                json.dump({"token": tg, "chat_id": "0", "queue": "3.2"}, f)
            with open(os.path.join(d, ".env"), "w") as f:
                f.write("# comment\nDB_PASS=%s\n" % envv)
            known = R.known_secrets(d, environ={"MY_API_TOKEN": ev, "HOME": "/Users/x"})
        self.assertIn(tg, known)
        self.assertIn(envv, known)
        self.assertIn(ev, known)
        self.assertNotIn("3.2", known)
        out = R.redact("a %s b %s c %s" % (tg, envv, ev), known)
        for s in (tg, envv, ev):
            self.assertNotIn(s, out)

    def test_fragment_of_known_secret(self):
        s = fakes.rand(36)
        frag = s[4:20]
        out = R.redact("partial copy: %s" % frag, [s])
        self.assertNotIn(frag, out)


if __name__ == "__main__":
    unittest.main()

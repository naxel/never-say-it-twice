"""Fake secrets built at test time, so no secret-shaped literal sits in the repo (./check scans it)."""
import secrets
import string

_ALNUM = string.ascii_letters + string.digits


def rand(n: int, alphabet: str = _ALNUM) -> str:
    return "".join(secrets.choice(alphabet) for _ in range(n))


def telegram() -> str:
    return "%d:%s" % (secrets.randbelow(900000000) + 100000000, rand(35, _ALNUM + "_-"))


def ghp() -> str:
    return "ghp" + "_" + rand(36)


def anthropic() -> str:
    return "sk-" + "ant-" + rand(40)


def aws() -> str:
    return "AK" + "IA" + rand(16, string.ascii_uppercase + string.digits)


def slack() -> str:
    return "xo" + "xb-" + rand(24)


def npm() -> str:
    return "np" + "m_" + rand(36)


def github_pat() -> str:
    return "github" + "_pat_" + rand(40)


def random_token(n: int = 32) -> str:
    """High-entropy, no known prefix. Mixed letters and digits are guaranteed."""
    return rand(n - 2) + secrets.choice(string.digits) + secrets.choice(string.ascii_letters)

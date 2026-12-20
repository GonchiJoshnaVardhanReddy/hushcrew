"""Optional signed proxy gate. Neither the issuer nor its verification key comes from a request."""
from contextvars import ContextVar
import hashlib
import json
import os
from pathlib import Path
import re
import time
from urllib.parse import urlsplit

import jwt
from cryptography.hazmat.primitives.serialization import load_pem_public_key
from cryptography.hazmat.primitives.asymmetric.rsa import RSAPublicKey

from hushcrew.core.workspace import location

identity = ContextVar("hushcrew_identity", default=None)
deadline = ContextVar("hushcrew_exp", default=None)


def enabled():
    return "HUSHCREW_GATEWAY" in os.environ


def check(value):
    if not value:
        raise ValueError("Invalid identity or proxy configuration.")


def unique(pairs):
    obj = dict(pairs)
    check(len(obj) == len(pairs))
    return obj


def policy():
    path = Path(os.environ["HUSHCREW_GATEWAY"])
    check(path.is_absolute() and path.is_file() and path.stat().st_size <= 262144)
    cfg = json.loads(path.read_text(encoding="utf-8"), object_pairs_hook=unique)
    check(set(cfg) == {"origin","issuer","workspace","publicKey","subjects"})
    origin = urlsplit(cfg["origin"])
    check(origin.hostname and origin.scheme == "https" and cfg["origin"] == "https://"+origin.netloc
          and not origin.username and "@" not in origin.netloc and origin.port != 0)
    check(cfg["workspace"] == "/".join(location()) and location()[0] != "private"
          and isinstance(cfg["issuer"], str) and cfg["issuer"].strip())
    key = load_pem_public_key(cfg["publicKey"].encode())
    check(isinstance(key, RSAPublicKey) and key.key_size >= 2048 and type(cfg["subjects"]) is dict)
    handles = set()
    for subject, user in cfg["subjects"].items():
        check(subject.strip() and len(subject) <= 255 and set(user) == {"login","version"}
              and re.fullmatch("[a-z][a-z0-9._-]{1,39}", user["login"])
              and user["login"] not in handles and type(user["version"]) is int and user["version"] > 0)
        handles.add(user["login"])
    return cfg


def grant(cfg, sub):
    user = cfg["subjects"][sub]
    # Short identifiers only in durable job grants. Never store the assertion.
    binding = json.dumps([cfg[k] for k in ("origin","issuer","workspace","publicKey")] + [sub])
    return dict(login=user["login"], version=user["version"],
                binding=hashlib.sha256(binding.encode()).hexdigest())


def verify(headers):
    cfg = policy()
    values = headers.getlist("x-hushcrew-identity")
    check(len(values) == 1 and len(values[0]) <= 8192)
    token = values[0]
    check(set(jwt.get_unverified_header(token)) <= {"alg","kid","typ"})
    claims = jwt.decode(token, cfg["publicKey"], algorithms=["RS256"], issuer=cfg["issuer"],
                        audience=cfg["origin"], options={"strict_aud": True,
                        "require":["iss","sub","aud","iat","exp","workspace","version"]})
    user = grant(cfg, claims["sub"])
    check(all(type(claims[k]) is int for k in ("iat","exp","version"))
          and 0 < claims["exp"] - claims["iat"] <= 120 and user["version"] == claims["version"]
          and cfg["workspace"] == claims["workspace"])
    return cfg["origin"], user, claims["exp"]


def fresh(user):
    if not enabled():
        return user is None
    try:
        if not user or (deadline.get() is not None and time.time() >= deadline.get()):
            return False
        cfg = policy()
        return any(row["login"] == user["login"] and grant(cfg, sub) == user
                   for sub, row in cfg["subjects"].items())
    except Exception:
        return False


def current():
    return identity.get()


def owner(user):
    return fresh(user) and (user is None or user.get("login") == "owner")

"""Small, single-owner encrypted workspace with atomic, version-checked writes."""
import hashlib
import json
import os
from pathlib import Path
import secrets
import sqlite3

from cryptography.exceptions import InvalidTag
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from domain import initial, require, Problem

from start import workspace_dir

# Part of the stored encryption format. Never rename during a brand change.
CONTEXT = b"wardline-local-v1"


def database():
    path = workspace_dir()
    path.mkdir(mode=0o700, parents=True, exist_ok=True)
    db = sqlite3.connect(path/"workspace.sqlite", isolation_level=None)
    db.execute("CREATE TABLE IF NOT EXISTS vault(id INTEGER PRIMARY KEY, salt BLOB, payload BLOB, version INTEGER)")
    return db


def exists():
    db = database()
    try:
        return bool(db.execute("SELECT 1 FROM vault WHERE id=1").fetchone())
    finally:
        db.close()


def seal(state, key):
    nonce = secrets.token_bytes(12)
    body = json.dumps(state,ensure_ascii=False).encode()
    return nonce + AESGCM(key).encrypt(nonce,body,CONTEXT)


def derive(password,salt):
    require(isinstance(password,str) and 10 <= len(password) <= 512, "Use 10 to 512 characters.")
    return hashlib.scrypt(password.encode(),salt=salt,n=2**16,r=8,p=1,maxmem=128*1024**2,dklen=32)


def unlock(password, create, *, restored=None):
    require(isinstance(password,str) and 10 <= len(password) <= 512, "Use 10 to 512 characters.")
    db = database()
    try:
        row = db.execute("SELECT salt,payload FROM vault WHERE id=1").fetchone()
        require(bool(row) != create,"Workspace changed. Reload this page.")
        salt = row[0] if row else secrets.token_bytes(16)
        key = derive(password,salt)
        if create:
            state = initial() if restored is None else restored
            db.execute("INSERT INTO vault VALUES(1,?,?,0)",(salt,seal(state,key)))
        else:
            read(row[1],key)
        return key
    finally:
        db.close()


def read(blob,key):
    try:
        return json.loads(AESGCM(key).decrypt(blob[:12],blob[12:],CONTEXT))
    except InvalidTag:
        raise Problem("Couldn’t unlock this workspace. Check your passphrase.")


def load(key):
    db = database()
    try:
        return read(db.execute("SELECT payload FROM vault WHERE id=1").fetchone()[0],key)
    finally:
        db.close()


def save(state,key):
    db = database()
    try:
        prev = state["rev"]
        snapshot=dict(state,rev=prev+1)
        result = db.execute("UPDATE vault SET payload=?,version=? WHERE id=1 AND version=?",
                            (seal(snapshot,key),prev+1,prev))
        require(result.rowcount==1,"Workspace changed elsewhere. Reload before trying again.")
        state["rev"]=prev+1
    finally:
        db.close()


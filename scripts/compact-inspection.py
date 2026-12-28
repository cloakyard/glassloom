#!/usr/bin/env python3
"""Report duplicate native replay PNGs. Use --apply to share their APFS data blocks."""
import argparse
from collections import Counter
import ctypes
import errno
import fcntl
import hashlib
import json
import os
from pathlib import Path
import re
import secrets
import stat
import struct
import sys
import time

ROOT = Path(__file__).resolve().parents[1]
AGE_NS = 3600 * 10**9
# Darwin O_NOFOLLOW_ANY also protects intermediate path components.
READ = os.O_RDONLY | os.O_NONBLOCK | getattr(os, "O_NOFOLLOW_ANY", 0x20000000)
DIR = READ | os.O_DIRECTORY
STAGE = r"[a-z][a-z0-9-]*\.png"
NATIVE = r"[a-z0-9-]+"
PNG = b"\x89PNG\r\n\x1a\n\x00\x00\x00\rIHDR"
END = b"\x00\x00\x00\x00IEND\xaeB\x60\x82"


def checked(result):
    if result < 0:
        err = ctypes.get_errno()
        raise OSError(err, os.strerror(err))
    return result


class APFS:
    def __init__(self, root):
        self.lib = ctypes.CDLL(None, use_errno=True)
        self.lib.acl_get_fd_np.restype = ctypes.c_void_p
        # Darwin 64-bit struct statfs, through f_fstypename (sys/mount.h).
        buf = ctypes.create_string_buffer(4096)
        checked(self.lib.fstatfs(root, buf))
        if buf.raw[72:77] != b"apfs\0":
            raise OSError("APFS required")

    def idle_generation(self, fd, cutoff):
        # The replay process keeps diagnostics.log open until its workers exit,
        # even when a suite releases the build lock before rendering.
        log = os.stat("diagnostics.log", dir_fd=fd, follow_symlinks=False)
        if not stat.S_ISREG(log.st_mode) or log.st_nlink != 1 or log.st_uid != os.getuid():
            raise ValueError("unsafe")
        if max(log.st_ctime_ns, log.st_mtime_ns) > cutoff:
            raise ValueError("recent")
        path = fcntl.fcntl(fd, 50, bytes(1024)).split(b"\0", 1)[0]  # F_GETPATH
        pids = ctypes.create_string_buffer(4096)
        if checked(self.lib.proc_listpidspath(4, os.getuid(), path + b"/diagnostics.log",
                                             2, pids, len(pids))):  # PROC_UID_ONLY, exclude event monitors
            raise ValueError("busy")

    def clone_id(self, fd):
        # FSOPT_ATTR_CMN_EXTENDED and ATTR_CMNEXT_CLONEID (sys/attr.h).
        attrs = struct.pack("=HH5I", 5, 0, 0, 0, 0, 0, 0x100)
        buf = ctypes.create_string_buffer(12)
        checked(self.lib.fgetattrlist(fd, attrs, buf, len(buf), 0x20))
        length, ident = struct.unpack("=IQ", buf.raw)
        if length != 12 or not ident:
            raise OSError("APFS clone tracking unavailable")
        return ident

    def metadata(self, fd):
        # Do not move custom ACLs, Finder tags or resource forks between files.
        acl = self.lib.acl_get_fd_np(fd, 0x100)
        if acl:
            self.lib.acl_free(ctypes.c_void_p(acl))
            raise ValueError("acl")
        if ctypes.get_errno() != errno.ENOENT:
            raise ValueError("acl")
        buf = ctypes.create_string_buffer(256)
        n = checked(self.lib.flistxattr(fd, buf, len(buf), 0))
        if not n:
            return b""
        if buf.raw[:n] != b"com.apple.provenance\0":
            raise ValueError("attributes")
        n = checked(self.lib.fgetxattr(fd, b"com.apple.provenance", buf, len(buf), 0, 0))
        return buf.raw[:n]

    def clone(self, source, parent, name):
        checked(self.lib.fclonefileat(source, parent, name, 0))

    def swap(self, parent, temp, name):
        checked(self.lib.renameatx_np(parent, temp, parent, name, 2))  # RENAME_SWAP


def identity(info):
    return (info.st_dev, info.st_ino, info.st_size, info.st_mtime_ns, info.st_nlink,
            info.st_mode, info.st_uid, info.st_gid, info.st_flags)


def unchanged(info, current):
    if identity(info) != identity(current) or info.st_ctime_ns != current.st_ctime_ns:
        raise ValueError("changed")


def inspect_file(fd, info, fs):
    if (not stat.S_ISREG(info.st_mode) or info.st_nlink != 1 or info.st_uid != os.getuid()
            or stat.S_IMODE(info.st_mode) != 0o600 or info.st_flags
            or not 45 <= info.st_size <= 64 * 1024 * 1024):
        raise ValueError("unsafe")
    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
    if os.pread(fd, 16, 0) != PNG or os.pread(fd, 12, info.st_size - 12) != END:
        raise ValueError("notPng")
    digest = hashlib.sha256()
    for chunk in iter(lambda: os.read(fd, 512 * 1024), b""):
        digest.update(chunk)
    result = (info.st_gid, fs.metadata(fd), digest.digest()), fs.clone_id(fd)
    unchanged(info, os.fstat(fd))
    return result


def replace(fs, root, source, parent, name, dst, original):
    path, reference = source
    src = os.open(path, READ, dir_fd=root)
    try:
        fcntl.flock(src, fcntl.LOCK_EX | fcntl.LOCK_NB)
        unchanged(reference, os.fstat(src))
        temp = b".compact-" + secrets.token_hex(16).encode()
        fs.clone(src, parent, temp)
        copy = os.open(temp, READ, dir_fd=parent)
        try:
            os.utime(copy, ns=(original.st_atime_ns, original.st_mtime_ns))
            cloned = os.fstat(copy)
            if (cloned.st_ino in (reference.st_ino, original.st_ino)
                    or identity(cloned)[2:] != identity(original)[2:]
                    or fs.clone_id(copy) != fs.clone_id(src)
                    or fs.metadata(copy) != fs.metadata(dst)):
                raise ValueError("cloneMetadata")
            for offset in range(0, original.st_size, 512 * 1024):
                size = min(512 * 1024, original.st_size - offset)
                data = os.pread(dst, size, offset)
                if len(data) != size or data != os.pread(copy, size, offset) or data != os.pread(src, size, offset):
                    raise ValueError("bytes")
            unchanged(reference, os.fstat(src))
            unchanged(cloned, os.stat(temp, dir_fd=parent, follow_symlinks=False))
            unchanged(original, os.stat(name, dir_fd=parent, follow_symlinks=False))
            fs.swap(parent, temp, name)
            # An exchange retains the previous destination until its identity
            # has been checked again. Restore it if a concurrent save won.
            if identity(os.stat(temp, dir_fd=parent, follow_symlinks=False)) != identity(original):
                fs.swap(parent, temp, name)
                raise ValueError("changed")
            if identity(os.stat(name, dir_fd=parent, follow_symlinks=False)) != identity(cloned):
                raise OSError("concurrent edit after swap, original retained at " + os.fsdecode(temp))
            os.unlink(temp, dir_fd=parent)
        finally:
            # Only clean up a failed operation's own clone.
            try:
                if os.path.samestat(os.stat(temp, dir_fd=parent, follow_symlinks=False), os.fstat(copy)):
                    os.unlink(temp, dir_fd=parent)
            except FileNotFoundError:
                pass
            os.close(copy)
    finally:
        os.close(src)


def scan(root, apply):
    fs = APFS(root)
    cutoff = time.time_ns() - AGE_NS
    device = os.fstat(root).st_dev
    counts = Counter(files=0, candidates=0, candidateBytes=0, cloned=0, alreadyShared=0)
    seen = {}

    def visit(parent, prefix, pattern):
        for name in sorted(os.listdir(parent)):
            if not re.fullmatch(pattern, name):
                continue
            path = prefix + name
            try:
                info = os.stat(name, dir_fd=parent, follow_symlinks=False)
                image = pattern == STAGE
                if (info.st_dev != device or info.st_uid != os.getuid()
                        or not (stat.S_ISREG if image else stat.S_ISDIR)(info.st_mode)
                        or info.st_mode & 0o022):
                    raise ValueError("unsafe")
                if max(info.st_mtime_ns, info.st_ctime_ns) > cutoff:
                    raise ValueError("recent")
                fd = os.open(name, READ if image else DIR, dir_fd=parent)
                try:
                    unchanged(info, os.fstat(fd))
                    if not image:
                        depth = path.count("/")
                        if depth == 1:
                            fs.idle_generation(fd, cutoff)
                        if name == "replay" and depth in (2, 6):
                            next_pattern = STAGE
                        else:
                            next_pattern = (r"[1-9][0-9]*", "cases|replay", "native",
                                            NATIVE, NATIVE, "replay")[depth]
                        visit(fd, path + "/", next_pattern)
                        continue
                    key, ident = inspect_file(fd, info, fs)
                    counts["files"] += 1
                    if key not in seen:
                        seen[key] = (ident, (path, info))
                        continue
                    group, source = seen[key]
                    if group == ident:
                        counts["alreadyShared"] += 1
                        continue
                    counts["candidates"] += 1
                    counts["candidateBytes"] += info.st_size
                    if apply:
                        replace(fs, root, source, parent, os.fsencode(name), fd, info)
                        counts["cloned"] += 1
                finally:
                    os.close(fd)
            except ValueError as exc:
                counts[str(exc)] += 1
            except (FileNotFoundError, BlockingIOError):
                counts["busy"] += 1

    visit(root, "", r"session-[a-zA-Z0-9_-]+")
    return dict(apply=apply, **counts)


def main():
    parser = argparse.ArgumentParser(description=__doc__, allow_abbrev=False)
    parser.add_argument("--apply", action="store_true", help="atomically replace verified duplicates with APFS clones")
    args = parser.parse_args()
    if sys.platform != "darwin":
        parser.error("requires macOS and APFS")
    root = os.open(ROOT / "target/inspect", DIR)
    try:
        print(json.dumps(scan(root, args.apply)))
    finally:
        os.close(root)


if __name__ == "__main__":
    main()

"""Initialize only the data mount. Drop all elevated IDs before importing the app."""
import os
import pwd
import sys

if __name__ == "__main__":
    account = pwd.getpwnam("gift")
    if os.geteuid() == 0:
        fd = os.open("/data", os.O_DIRECTORY | os.O_NOFOLLOW | os.O_RDONLY)
        try:
            if os.fstat(fd).st_uid != account.pw_uid:
                os.fchown(fd, account.pw_uid, account.pw_gid)
        finally:
            os.close(fd)
        os.setgroups([])
        os.setresgid(account.pw_gid, account.pw_gid, account.pw_gid)
        os.setresuid(account.pw_uid, account.pw_uid, account.pw_uid)
    if os.getresuid() != (10001, 10001, 10001) or 0 in os.getresgid() or 0 in os.getgroups():
        raise SystemExit("Gift Battle needs the unprivileged gift account")
    os.umask(0o077)
    print("Starting Gift Battle as uid", os.getuid(), flush=True)
    os.execv(sys.executable, [sys.executable, "/app/server.py"])

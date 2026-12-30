#!/usr/bin/env python3
__doc__ = """Keep an index of the chat threads a message is drafted for, for the jsmd roles mod.

A record is an index, never a copy of the thread: its link, when it was last read whole, the newest reply seen
(`last_reply`), the points the user already made or asked there (`said`), and what is pending and from whom
(`pending`). One JSON file per thread, named after a hash of the place, so no channel or person name is in a
file name; the folder is 0700 and each file 0600. While a record is fresh, whoever drafts reads only the
replies after `last_reply`; once it is stale, the thread is read whole again.

Commands (JSON on stdout; an error goes to stderr with exit 1):
  get PLACE [--max-age N]
                       print the record and the `action` to take: `check-new-replies` while it is fresh
                       and has a `last_reply`; `full-read` when there is no record, it is older than the
                       max age, its `read_at` is in the future, its `last_reply` is null, or the file
                       cannot be used (then `found` is false and `problem` says why)
  put PLACE --read full|new
                       store one JSON object read from stdin, with any of the keys `link`, `last_reply`,
                       `said` (a list of one-line points), and `pending` (a list of {"what", "from"}).
                       full: the thread was read whole; the record becomes exactly stdin, read_at is now.
                       new: only new replies were read; stdin must hold their `last_reply`. `said` gains
                       the entries it lacks, `pending` and `link` are replaced when given, and read_at
                       stays. It needs a usable record, so a full read comes first; refused, it writes
                       nothing. Limits, refused rather than cut: 50 `said`, 50 `pending`, each text one
                       non-empty line of at most 300 characters, `link` 2000; no key twice
  list [--max-age N]   print every record, newest read first (`fresh`: younger than the max age), and each
                       file that cannot be used
  drop PLACE | --older-than DAYS
                       delete the place's record, or every record last read whole more than DAYS ago
                       (0 to 36500); never a file that is not a record, never through a link

PLACE names one thread, always in the same form: its permalink when the tool gives one, else its ids joined,
channel first, as `<channel id>/<thread id>`. Up to 500 characters, no control character. Give it as the last
argument; one that starts with `-` goes after `--`, as in `threads.py get --max-age 60 -- -place`.

Every command takes --dir PATH. The settings come from `config.py get mods.roles.settings`: `threads_dir`
(default ${XDG_STATE_HOME:-~/.local/state}/jsmd/threads) and `threads_max_age` in minutes (default 240); --dir
and --max-age override them. Give the records a folder of their own: `put` sets the folder it is given to 0700,
so it refuses a folder that holds anything but records, and every command refuses a folder that is a symbolic
link. Two `put` on one place at once both keep their entries (where Python has no `fcntl`, as on Windows, it
does not lock).
"""

import argparse
import contextlib
import datetime
import hashlib
import json
import os
from pathlib import Path
import re
import stat
import subprocess
import sys
import tempfile

try:
    import fcntl
except ImportError:
    fcntl = None

MOD_DIR = Path(__file__).resolve().parents[1]
CONFIG = MOD_DIR.parents[1] / "scripts" / "config.py"
NO_HOME = 3  # config.py's exit code for a settings path of a user that does not exist
INVALID = 4  # its exit code for a settings file with errors, whose text may end in any words
DEFAULT_MAX_AGE = 240
VERSION = 1
MAX_PLACE = 500
MAX_TEXT = 300
MAX_LINK = 2000
MAX_ENTRIES = 50
MAX_DAYS = 36500
MAX_STDIN = 1 << 20
INPUT_KEYS = ("link", "last_reply", "said", "pending")
RECORD_KEYS = {"version", "place", "link", "read_at", "last_reply", "said", "pending"}
RECORD_NAME = re.compile(r"^[0-9a-f]{32}\.json$")
TEMP_PREFIX, TEMP_SUFFIX = ".tmp-", ".part"
TEMP_NAME = re.compile(r"^\.tmp-[A-Za-z0-9_]+\.part$")
LOCK = ".lock"
STAMP = "%Y-%m-%dT%H:%M:%SZ"
LINE_BREAKS = set("\n\r\x0b\x0c\x1c\x1d\x1e\x85\u2028\u2029")
NO_FOLLOW = getattr(os, "O_NOFOLLOW", 0)
NON_BLOCK = getattr(os, "O_NONBLOCK", 0)


class Refused(Exception):
    """Input that breaks a rule. The message names the key and the limit, never the value."""


class Parser(argparse.ArgumentParser):
    def error(self, message):
        self.print_usage(sys.stderr)
        self.exit(1, f"{self.prog}: error: {message}\n")


def settings(folder: str | None, max_age: int | None) -> tuple[str, int]:
    """The records' folder, as written (not yet expanded), and the max age in minutes."""
    result = subprocess.run([sys.executable, str(CONFIG), "get", "mods.roles.settings"],
                            capture_output=True, encoding="utf-8", timeout=10,
                            env={**os.environ, "PYTHONIOENCODING": "utf-8"})  # else its errors come in the locale's
    if result.returncode == NO_HOME:  # before the words below: the line ends in a path, which may end in them
        sys.exit(result.stderr.removesuffix("\n"))
    # the end of the line, never a part of it: an error of the file quotes its path, which may hold the words
    if result.returncode == INVALID or (
            result.returncode != 0 and not result.stderr.endswith((": not set\n", ": no settings file\n"))):
        sys.exit(f"roles settings could not be read:\n{result.stderr.strip()}")
    found = json.loads(result.stdout) if result.returncode == 0 else {}
    if not isinstance(found, dict):
        sys.exit("roles settings could not be read: mods.roles.settings is not an object")
    if folder is None:
        folder = found.get("threads_dir")
        if folder is not None and not isinstance(folder, str):
            sys.exit("roles settings could not be read: threads_dir must be a path")
    if folder is not None and not folder.strip():
        sys.exit("the records' folder must not be empty: give a path, never the current directory by omission")
    if folder is None:
        state = os.environ.get("XDG_STATE_HOME", "")
        base = Path(state) if state and Path(state).is_absolute() else Path("~/.local/state")
        folder = str(base / "jsmd" / "threads")
    if max_age is None:
        max_age = found.get("threads_max_age", DEFAULT_MAX_AGE)
        if isinstance(max_age, bool) or not isinstance(max_age, int) or max_age < 0:
            sys.exit("roles settings could not be read: threads_max_age must be a whole number of minutes, 0 or more")
    return folder, max_age


def file_name(place: str) -> str:
    return hashlib.sha256(place.encode("utf-8")).hexdigest()[:32] + ".json"


def encodable(text: str) -> bool:
    """False for text holding a lone surrogate, which no file or terminal can take as UTF-8."""
    try:
        text.encode("utf-8")
    except UnicodeEncodeError:
        return False
    return True


def check_place(place: str) -> None:
    if not place or len(place) > MAX_PLACE:
        raise Refused(f"the place must have 1 to {MAX_PLACE} characters")
    if any(ord(c) < 32 or 127 <= ord(c) < 160 for c in place):
        raise Refused("the place must hold no control character")
    if not encodable(place):
        raise Refused("the place must be valid Unicode text")


def check_text(value, where: str, limit: int = MAX_TEXT) -> None:
    if not isinstance(value, str):
        raise Refused(f"{where}: expected text")
    if not value.strip():
        raise Refused(f"{where}: must not be empty")
    if len(value) > limit:
        raise Refused(f"{where}: at most {limit} characters")
    if LINE_BREAKS.intersection(value):
        raise Refused(f"{where}: must be one line")
    if not encodable(value):
        raise Refused(f"{where}: must be valid Unicode text")


def key_name(key) -> str:
    """A key as it may appear in an error: short and plain, or not at all."""
    return f" {key}" if isinstance(key, str) and re.fullmatch(r"[A-Za-z0-9_-]{1,40}", key) else ""


def check_content(content: dict) -> None:
    """Check the keys a record and stdin share, each one that is present."""
    for key in ("link", "last_reply"):
        if content.get(key) is not None:
            check_text(content[key], key, MAX_LINK if key == "link" else MAX_TEXT)
    if "said" in content:
        said = content["said"]
        if not isinstance(said, list):
            raise Refused("said: expected a list")
        if len(said) > MAX_ENTRIES:
            raise Refused(f"said: at most {MAX_ENTRIES} entries")
        for index, entry in enumerate(said):
            check_text(entry, f"said[{index}]")
    if "pending" in content:
        pending = content["pending"]
        if not isinstance(pending, list):
            raise Refused("pending: expected a list")
        if len(pending) > MAX_ENTRIES:
            raise Refused(f"pending: at most {MAX_ENTRIES} entries")
        for index, entry in enumerate(pending):
            where = f"pending[{index}]"
            if not isinstance(entry, dict):
                raise Refused(f"{where}: expected an object with what and from")
            for key in entry:
                if key not in ("what", "from"):
                    raise Refused(f"{where}: unknown key{key_name(key)}")
            for key in ("what", "from"):
                if key not in entry:
                    raise Refused(f"{where}: {key} is missing")
                check_text(entry[key], f"{where}.{key}")


def no_twice(pairs: list) -> dict:
    keys = [key for key, _ in pairs]
    if len(set(keys)) != len(keys):
        twice = next(key for key in keys if keys.count(key) > 1)
        raise Refused(f"key{key_name(twice)} given twice")
    return dict(pairs)


def parse_json(text: str):
    """Parse one JSON document; a key given twice or nesting too deep raises Refused, bad JSON ValueError."""
    try:
        return json.loads(text, object_pairs_hook=no_twice)
    except RecursionError:
        raise Refused("nested too deep") from None


def parse_stamp(value) -> datetime.datetime:
    if not isinstance(value, str) or not re.fullmatch(r"\d{4}-\d\d-\d\dT\d\d:\d\d:\d\dZ", value):
        raise ValueError
    return datetime.datetime.strptime(value, STAMP).replace(tzinfo=datetime.timezone.utc)


def now() -> datetime.datetime:
    return datetime.datetime.now(datetime.timezone.utc)


def read_file(path: Path) -> tuple[str | None, str | None]:
    """The text of a regular file, or None and why not. A link, a FIFO, a socket, or a folder is never opened."""
    try:
        mode = os.lstat(path).st_mode
    except FileNotFoundError:
        return None, "the file is missing"
    except OSError:
        return None, "the file cannot be read"
    if stat.S_ISLNK(mode):
        return None, "the file is a symbolic link"
    if not stat.S_ISREG(mode):
        return None, "the file is not a regular file"
    try:
        handle = os.open(path, os.O_RDONLY | NO_FOLLOW | NON_BLOCK)
    except OSError:
        return None, "the file cannot be read"
    with os.fdopen(handle, "rb") as stream:
        if not stat.S_ISREG(os.fstat(stream.fileno()).st_mode):
            return None, "the file is not a regular file"
        raw = stream.read(2 * MAX_STDIN + 1)
    if len(raw) > 2 * MAX_STDIN:
        return None, "the file is too large for a record"
    try:
        return raw.decode("utf-8"), None
    except UnicodeDecodeError:
        return None, "the file is not UTF-8 text"


def read_record(path: Path, place: str | None) -> tuple[dict | None, str | None]:
    """The record in path and None, or None and what is wrong with it. With place, it must be that place's;
    without, the file name must be its place's."""
    text, problem = read_file(path)
    if problem:
        return None, problem
    try:
        data = parse_json(text)
    except Refused as error:
        return None, f"the file is not usable JSON: {error}"
    except ValueError:
        return None, "the file is not valid JSON"
    if not isinstance(data, dict):
        return None, "the file is not a JSON object"
    if data.get("version") != VERSION or isinstance(data.get("version"), bool):
        return None, f"the record is not version {VERSION}"
    try:
        check_place(data.get("place") if isinstance(data.get("place"), str) else "")
    except Refused:
        return None, "the record has no usable place"
    if place is not None and data["place"] != place:
        return None, "the record is for another place"
    if place is None and file_name(data["place"]) != path.name:
        return None, "the file name does not match the record's place"
    if set(data) != RECORD_KEYS:
        return None, "the record has unknown or missing keys"
    try:
        parse_stamp(data["read_at"])
    except ValueError:
        return None, "read_at is not a UTC time like 2026-01-02T03:04:05Z"
    try:
        check_content(data)
    except Refused as error:
        return None, f"the record breaks a limit: {error}"
    return data, None


def freshness(record: dict, max_age: int) -> tuple[int, bool]:
    """Whole minutes since the last full read, and whether the record is still fresh. A record exactly at the max
    age is stale, so a max age of 0 always asks for a full read; a read_at in the future is stale too."""
    seconds = (now() - parse_stamp(record["read_at"])).total_seconds()
    return int(seconds // 60), 0 <= seconds < max_age * 60


def print_json(value) -> None:
    print(json.dumps(value, separators=(",", ":"), ensure_ascii=False))


def exists(path: Path) -> bool:
    """Whether anything, a dangling link included, has this name."""
    try:
        os.lstat(path)
    except FileNotFoundError:
        return False
    return True


def command_get(folder: Path, place: str, max_age: int) -> int:
    path = folder / file_name(place)
    if not exists(path):
        print_json({"found": False, "action": "full-read", "record": None})
        return 0
    record, problem = read_record(path, place)
    if problem:
        print_json({"found": False, "action": "full-read", "record": None, "problem": problem})
        return 0
    age, fresh = freshness(record, max_age)
    action = "check-new-replies" if fresh and record["last_reply"] is not None else "full-read"
    print_json({"found": True, "action": action, "age_minutes": age, "record": record})
    return 0


def read_input(read: str) -> dict:
    raw = sys.stdin.buffer.read(MAX_STDIN + 1)
    if len(raw) > MAX_STDIN:
        raise Refused(f"stdin: at most {MAX_STDIN} bytes")
    try:
        content = parse_json(raw.decode("utf-8")) if raw.strip() else None
    except Refused as error:
        raise Refused(f"stdin: {error}") from None
    except ValueError:
        raise Refused("stdin: expected one JSON object") from None
    if not isinstance(content, dict):
        raise Refused("stdin: expected one JSON object")
    for key in content:
        if key not in INPUT_KEYS:
            raise Refused(f"stdin: unknown key{key_name(key)} (allowed: {', '.join(INPUT_KEYS)})")
    check_content(content)
    if read == "new" and content.get("last_reply") is None:
        raise Refused("--read new needs the last_reply of the replies it read")
    return content


def own_folder(folder: Path) -> None:
    """Refuse an existing folder that holds anything but records, the lock, and this script's temp files: `put`
    would set it to 0700."""
    if not exists(folder):
        return
    for entry in os.scandir(folder):
        if not (RECORD_NAME.fullmatch(entry.name) or entry.name == LOCK or TEMP_NAME.fullmatch(entry.name)):
            raise Refused("the folder holds other files: give the records a folder of their own")


def private_folder(folder: Path) -> None:
    folder.mkdir(mode=0o700, parents=True, exist_ok=True)
    if os.name == "posix" and folder.stat().st_mode & 0o077:
        os.chmod(folder, 0o700)


@contextlib.contextmanager
def folder_lock(folder: Path, create: bool = True):
    """Hold <folder>/.lock while a record is read and replaced; the system frees it when the process dies. Without
    create, an absent lock is not made and nothing is held. A lock that is a link or not a regular file is
    refused, never followed or waited on."""
    path = folder / LOCK
    if exists(path) and not stat.S_ISREG(os.lstat(path).st_mode):
        raise Refused(f"{LOCK} in the records' folder is not a regular file")
    if not create and not exists(path):
        yield
        return
    flags = os.O_RDWR | NO_FOLLOW | NON_BLOCK | (os.O_CREAT if create else 0)
    handle = os.open(path, flags, 0o600)
    try:
        if not stat.S_ISREG(os.fstat(handle).st_mode):
            raise Refused(f"{LOCK} in the records' folder is not a regular file")
        if fcntl is not None:
            fcntl.flock(handle, fcntl.LOCK_EX)
        yield
    finally:
        os.close(handle)


def write_record(path: Path, record: dict) -> None:
    """Write to a temporary file in the same folder, then replace the record with it."""
    handle, temporary = tempfile.mkstemp(dir=path.parent, prefix=TEMP_PREFIX, suffix=TEMP_SUFFIX)
    try:
        with os.fdopen(handle, "w", encoding="utf-8") as stream:
            if os.name == "posix":
                os.fchmod(stream.fileno(), 0o600)
            stream.write(json.dumps(record, indent=2, ensure_ascii=False) + "\n")
            stream.flush()
            os.fsync(stream.fileno())
        os.replace(temporary, path)
    except BaseException:
        with contextlib.suppress(OSError):
            os.unlink(temporary)
        raise


def merge(old: dict, content: dict) -> dict:
    record = dict(old)
    said = list(old["said"])
    for entry in content.get("said", []):
        if entry not in said:
            said.append(entry)
    record["said"] = said
    for key in ("pending", "link", "last_reply"):
        if key in content:
            record[key] = content[key]
    check_content(record)
    return record


def usable(path: Path, place: str) -> dict:
    old, problem = read_record(path, place) if exists(path) else (None, None)
    if old is None:
        reason = f" ({problem})" if problem else ""
        raise Refused(f"no usable record for this place{reason}: read the thread whole and put --read full first")
    return old


def command_put(folder: Path, place: str, read: str) -> int:
    content = read_input(read)
    own_folder(folder)
    path = folder / file_name(place)
    if read == "new":
        usable(path, place)  # before the folder or the lock is made, so a refusal writes nothing
    private_folder(folder)
    with folder_lock(folder):
        if read == "full":
            record = {"version": VERSION, "place": place, "link": content.get("link"),
                      "read_at": now().strftime(STAMP), "last_reply": content.get("last_reply"),
                      "said": content.get("said", []), "pending": content.get("pending", [])}
        else:
            record = merge(usable(path, place), content)
        write_record(path, record)
    print_json({"file": str(path), "said": len(record["said"]), "pending": len(record["pending"]),
                "read_at": record["read_at"]})
    return 0


def record_files(folder: Path) -> list[Path]:
    if not folder.is_dir():
        return []
    return sorted(folder / entry.name for entry in os.scandir(folder) if RECORD_NAME.fullmatch(entry.name))


def command_list(folder: Path, max_age: int) -> int:
    rows, broken = [], []
    for path in record_files(folder):
        record, problem = read_record(path, None)
        if problem:
            broken.append({"file": path.name, "problem": problem})
            continue
        age, fresh = freshness(record, max_age)
        rows.append({"place": record["place"], "link": record["link"], "read_at": record["read_at"],
                     "age_minutes": age, "fresh": fresh, "said": len(record["said"]),
                     "pending": len(record["pending"])})
    rows.sort(key=lambda row: row["place"])
    rows.sort(key=lambda row: row["read_at"], reverse=True)
    print_json({"threads": rows + broken})
    return 0


def command_drop(folder: Path, place: str | None, days: float | None) -> int:
    if not folder.is_dir():
        print_json({"dropped": 0})
        return 0
    dropped = 0
    with folder_lock(folder, create=False):  # never adds a lock to a folder `put` has not used
        if place is not None:
            path = folder / file_name(place)
            if exists(path) and (stat.S_ISLNK(os.lstat(path).st_mode) or stat.S_ISREG(os.lstat(path).st_mode)):
                path.unlink()  # a link itself, never what it points to
                dropped = 1
        else:
            limit = now() - datetime.timedelta(days=days)
            for path in record_files(folder):
                record, _ = read_record(path, None)  # a link or a file that is not a record is skipped
                if record is not None and parse_stamp(record["read_at"]) < limit:
                    path.unlink()
                    dropped += 1
    print_json({"dropped": dropped})
    return 0


def whole_number(text: str) -> int:
    try:
        value = int(text)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a whole number") from None
    if value < 0:
        raise argparse.ArgumentTypeError("must be 0 or more")
    return value


def days_number(text: str) -> float:
    try:
        value = float(text)
    except ValueError:
        raise argparse.ArgumentTypeError("expected a number of days") from None
    if not 0 <= value <= MAX_DAYS:
        raise argparse.ArgumentTypeError(f"must be from 0 to {MAX_DAYS}")
    return value


def run(args, folder_text: str, max_age: int) -> int:
    folder = Path(folder_text).expanduser()
    if folder.is_symlink():
        raise Refused("the records' folder is a symbolic link: give the records a folder of their own")
    if getattr(args, "place", None) is not None:
        check_place(args.place)
    if args.command == "get":
        return command_get(folder, args.place, max_age)
    if args.command == "put":
        return command_put(folder, args.place, args.read)
    if args.command == "list":
        return command_list(folder, max_age)
    return command_drop(folder, args.place, args.older_than)


def main(argv: list[str] | None = None) -> int:
    if sys.stdout:  # None when it is closed
        sys.stdout.reconfigure(encoding="utf-8", errors="backslashreplace")  # as config.py prints, in any locale
    parser = Parser(description=__doc__.split("\n\n")[0], epilog=__doc__.split("\n\n", 1)[1],
                    formatter_class=argparse.RawDescriptionHelpFormatter)
    common = Parser(add_help=False)
    common.add_argument("--dir", help="folder of the records, instead of the settings")
    aged = Parser(add_help=False)
    aged.add_argument("--max-age", type=whole_number, help="minutes a record stays fresh, instead of the settings")
    commands = parser.add_subparsers(dest="command", required=True)
    get = commands.add_parser("get", parents=[common, aged], help="print a place's record and what to read")
    get.add_argument("place")
    put = commands.add_parser("put", parents=[common], help="store a place's record from stdin")
    put.add_argument("place")
    put.add_argument("--read", required=True, choices=("full", "new"),
                     help="full: the thread was read whole; new: only the replies after last_reply")
    commands.add_parser("list", parents=[common, aged], help="print every record, newest first")
    drop = commands.add_parser("drop", parents=[common], help="delete one record, or the old ones")
    which = drop.add_mutually_exclusive_group(required=True)
    which.add_argument("place", nargs="?")
    which.add_argument("--older-than", type=days_number, metavar="DAYS")
    args = parser.parse_args(argv)

    folder_text, max_age = settings(args.dir, getattr(args, "max_age", None))
    try:
        return run(args, folder_text, max_age)
    except Refused as error:
        print(f"{'refused, nothing written' if args.command == 'put' else 'refused'}: {error}", file=sys.stderr)
    except OSError as error:
        where = f": {error.filename}" if error.filename else ""
        print(f"error: {error.strerror or type(error).__name__}{where}", file=sys.stderr)
    except (RuntimeError, ValueError) as error:
        print(f"error: {error} (folder {folder_text})", file=sys.stderr)
    return 1


if __name__ == "__main__":
    sys.exit(main())

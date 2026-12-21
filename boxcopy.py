"""Copies of a project's files for auto-run in a box, so what a command overwrites in place can be put back (2026-12-20, a review
of the box: its hard links keep a file a command deletes or replaces, but share the content of one it writes into).

One folder of copies lasts as long as the run and is refreshed before each command only where a file changed, so after the first
command it costs little more than a look at each file. Where the file system can (btrfs, XFS) a copy shares the blocks of its
file and takes no room; elsewhere (ext4) files up to FILE_LIMIT are copied, TOTAL_LIMIT in all. state.json, written before the
command starts, is enough to settle it after Studio was killed in the middle.
"""
import errno, fcntl, json, os, shutil, time

FILE_LIMIT = 20 * 2**20
TOTAL_LIMIT = 500 * 2**20
FREE_LEFT = 2 * 2**30              # never fill the disk: without this much room nothing is copied
FICLONE = 0x40049409
TICK = 0.01                        # the kernel stamps files in steps of up to 10 ms: a write in the step of the stamp would not show


def clone(source, dest):
    """Copies a file; True when the copy shares the file's blocks. Permissions and times come along."""
    shared = False
    with open(source, "rb") as src, open(dest, "wb") as out:
        os.fchmod(out.fileno(), 0o600)
        try:
            fcntl.ioctl(out.fileno(), FICLONE, src.fileno())
            shared = True
        except OSError:
            shutil.copyfileobj(src, out, 2**20)
    shutil.copystat(source, dest)
    return shared


def shares_blocks(folder, store):
    """Whether copies from folder to store share blocks (a reflink); False means they take time and room."""
    a, b = os.path.join(folder, ".reflink-a"), os.path.join(store, ".reflink-b")
    try:
        with open(a, "wb") as fh:
            fh.write(b"x" * 8192)
        with open(a, "rb") as src, open(b, "wb") as out:
            fcntl.ioctl(out.fileno(), FICLONE, src.fileno())
        return True
    except OSError:
        return False
    finally:
        for path in (a, b):
            if os.path.lexists(path):
                os.unlink(path)


def same(a, b):
    """Whether two files hold the same bytes. Not filecmp.cmp, which remembers its answers by size and time and so misses a
    write that sets the time back."""
    if os.path.getsize(a) != os.path.getsize(b):
        return False
    with open(a, "rb") as x, open(b, "rb") as y:
        while chunk := x.read(2**20):
            if chunk != y.read(2**20):
                return False
    return True


def stamp(path):
    """What changes when a file is written: its inode, size, time of change, and the kernel's own time, which no program sets."""
    st = os.lstat(path)
    return [st.st_ino, st.st_size, st.st_mtime_ns, st.st_ctime_ns]


class Copies:
    def __init__(self, root, store, shared=False):
        self.root, self.store, self.shared = root, store, shared
        self.have = {}             # path -> the stamp (without the kernel's time, which a hard link changes) its copy was made at
        self.sizes, self.total = {}, 0
        self.unkept = 0            # files too big, or past the total, at the last refresh
        self.unkept_paths = []     # which ones (a box on this machine makes them read-only, so nothing writes into them unkept)

    def copy_of(self, rel):
        return os.path.join(self.store, "files", rel)

    def forget(self, rel):
        self.have.pop(rel, None)
        self.total -= self.sizes.pop(rel, 0)
        if os.path.lexists(self.copy_of(rel)):
            os.unlink(self.copy_of(rel))

    def refresh(self, paths):
        """Makes the copies say what the files say now. Called before a command, after its hard links were made."""
        self.unkept, self.unkept_paths = 0, []
        wanted = set(paths)
        for rel in [r for r in self.have if r not in wanted]:
            self.forget(rel)
        os.makedirs(self.store, mode=0o700, exist_ok=True)
        room = shutil.disk_usage(self.store).free - FREE_LEFT
        for rel in paths:
            full = os.path.join(self.root, rel)
            try:
                now = stamp(full)
                if self.have.get(rel) == now[:3]:
                    continue
                self.forget(rel)
                size = now[1]
                if not self.shared and (size > FILE_LIMIT or self.total + size > min(TOTAL_LIMIT, room)):
                    self.unkept += 1
                    self.unkept_paths.append(rel)
                    continue
                dest = self.copy_of(rel)
                os.makedirs(os.path.dirname(dest), exist_ok=True)
                clone(full, dest)
                if stamp(full)[:3] != now[:3]:           # written while it was read: no copy is better than half of two
                    self.forget(rel)
                    self.unkept += 1
                    self.unkept_paths.append(rel)
                    continue
                self.have[rel], self.sizes[rel] = now[:3], size
                self.total += size
            except OSError as exc:
                self.forget(rel)
                if exc.errno != errno.ENOENT:
                    self.unkept += 1

    def note(self, **more):
        """Writes down what is needed to settle the command that starts now, and returns it."""
        state = {"root": self.root, "before": {}, **more}
        for rel in self.have:
            try:
                state["before"][rel] = stamp(os.path.join(self.root, rel))
            except OSError:
                pass
        path = os.path.join(self.store, "state.json")
        with open(path + ".new", "w") as fh:
            json.dump(state, fh)
        os.replace(path + ".new", path)
        time.sleep(TICK)
        return state

    def settled(self):
        for name in ("state.json", "saved.jsonl"):          # saved.jsonl: files the person saved while the command ran
            try:
                os.unlink(os.path.join(self.store, name))
            except FileNotFoundError:
                pass


def changed(root, store, before):
    """(files overwritten, files gone), of those there is a copy of. A file only touched, or with other permissions, is neither."""
    over, gone = [], []
    for rel, old in before.items():
        full, copy = os.path.join(root, rel), os.path.join(store, "files", rel)
        if not os.path.isfile(copy):
            continue
        try:
            if os.path.islink(full) or not os.path.isfile(full):
                (over if os.path.lexists(full) else gone).append(rel)
            elif stamp(full) != old and not same(full, copy):
                over.append(rel)
        except OSError:
            over.append(rel)
    return over, gone


def left_behind(folder):
    """The stores of runs that ended with Studio: [(store, its state or None)]."""
    out = []
    for name in sorted(os.listdir(folder)) if os.path.isdir(folder) else []:
        store = os.path.join(folder, name)
        try:
            with open(os.path.join(store, "state.json")) as fh:
                out.append((store, json.load(fh)))
        except (OSError, ValueError):
            out.append((store, None))
    return out

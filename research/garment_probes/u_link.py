"""Shared-file link between Houdini and an external cloth solver process (numpy only, no Houdini or Newton imports).

Four files next to each other, named <prefix>.hdr / .pos / .ctl / .tgt:
  hdr  int32[16]    solver -> Houdini.  [0] write counter (odd while the solver is writing), [1] frame, [2] step time in
                    microseconds, [3] control counter that this frame used, [4] point count, [5] edge/rest max * 1000,
                    [6] 1 while the solver runs, 2 after it has ended, [7] checksum of pos (sum of its bits as uint32, & 0x7FFFFFFF)
  pos  float32[N,3] solver -> Houdini.  point positions of frame hdr[1]
  ctl  int32[8+MAXG] Houdini -> solver. [0] write counter (odd while writing), [1] heartbeat, [2] number of grabbed
                    points, [3] 1 = quit, [4] 1 = pause, [5] milliseconds the solver idles after each frame, [8:] grabbed point numbers
  tgt  float32[MAXG,3] Houdini -> solver. target position per grabbed point
The solver creates the files; Houdini attaches.  Both sides read with the counter checked before and after, so a
half-written frame is never used."""
import os, time
import numpy as np

MAXG = 512
HDR, CTL = 16, 8 + MAXG


def paths(prefix):
    return {k: "%s.%s" % (prefix, k) for k in ("hdr", "pos", "ctl", "tgt")}


def create(prefix, n):
    """Solver side: make the four files for n points."""
    p = paths(prefix)
    hdr = np.memmap(p["hdr"], dtype=np.int32, mode="w+", shape=(HDR,))
    pos = np.memmap(p["pos"], dtype=np.float32, mode="w+", shape=(n, 3))
    ctl = np.memmap(p["ctl"], dtype=np.int32, mode="w+", shape=(CTL,))
    tgt = np.memmap(p["tgt"], dtype=np.float32, mode="w+", shape=(MAXG, 3))
    hdr[4] = n
    return hdr, pos, ctl, tgt


def stable(counter_arr, copy):
    """Read with the write counter checked before and after.  Returns (value, retries) or (None, retries)."""
    for retry in range(200):
        a = int(counter_arr[0])
        if a & 1:
            continue
        v = copy()
        if int(counter_arr[0]) == a:
            return v, retry
    return None, 200


class Client:
    """Houdini side (also used by the headless test)."""

    def __init__(self, prefix, wait=20.0):
        p = paths(prefix)
        t0 = time.time()
        while not (os.path.exists(p["tgt"]) and os.path.getsize(p["hdr"]) == HDR * 4):
            if time.time() - t0 > wait:
                raise RuntimeError("solver files not found: " + prefix)
            time.sleep(0.05)
        self.hdr = np.memmap(p["hdr"], dtype=np.int32, mode="r", shape=(HDR,))
        while int(self.hdr[6]) == 0:                       # the solver sets this after its first frame
            if time.time() - t0 > wait:
                raise RuntimeError("solver did not start: " + prefix)
            time.sleep(0.05)
        self.n = int(self.hdr[4])
        self.pos = np.memmap(p["pos"], dtype=np.float32, mode="r", shape=(self.n, 3))
        self.ctl = np.memmap(p["ctl"], dtype=np.int32, mode="r+", shape=(CTL,))
        self.tgt = np.memmap(p["tgt"], dtype=np.float32, mode="r+", shape=(MAXG, 3))
        self.torn = 0                                       # reads that had to be repeated
        self.sent = {}                                      # control counter -> time it was written
        self.latency = []                                   # seconds from a control write to the first frame using it

    def read(self):
        """Returns (header copy, positions copy) of one whole frame, or None."""
        v, retry = stable(self.hdr, lambda: (self.hdr.copy(), np.array(self.pos)))
        self.torn += retry
        if v is None:
            return None
        echo, now = int(v[0][3]), time.perf_counter()
        for s in [s for s in self.sent if s <= echo]:
            self.latency.append(now - self.sent.pop(s))
        return v

    def beat(self):
        self.ctl[1] += 1

    def pace(self, pause=None, throttle_ms=None):
        if pause is not None:
            self.ctl[4] = int(pause)
        if throttle_ms is not None:
            self.ctl[5] = int(throttle_ms)

    def send(self, idx, targets, quit=False):
        """Grab the points idx and pull them to targets (N,3).  An empty idx releases."""
        n = min(len(idx), MAXG)
        self.ctl[0] += 1
        self.ctl[2] = n
        self.ctl[3] = int(quit)
        if n:
            self.ctl[8:8 + n] = np.asarray(idx[:n], dtype=np.int32)
            self.tgt[:n] = np.asarray(targets[:n], dtype=np.float32)
        self.ctl[0] += 1
        self.sent[int(self.ctl[0])] = time.perf_counter()
        return int(self.ctl[0])

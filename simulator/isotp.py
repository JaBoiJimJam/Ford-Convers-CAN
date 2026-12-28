"""One ISO-TP text channel to the cluster: send on one CAN ID, the cluster answers on another."""

from collections import deque

# The factory Bluetooth module's flow control for the cluster's own long requests.
FLOW_CONTROL = bytes.fromhex("3000280000000000")


def pad(data):
    """Fill a frame up to 8 bytes."""
    return bytes(data) + bytes(8 - len(data))


class Channel:
    def __init__(self, tx, blind=False):
        """blind = the cluster gives no flow control here, so send without waiting for it."""
        self.tx, self.blind = tx, blind
        self.out, self.cur, self.inbuf = deque(), None, None

    @property
    def busy(self):
        return bool(self.cur or self.out)

    def queue(self, payload):
        self.out.append(bytes(payload))

    def holds(self, payload):
        """True while this message is waiting or on its way."""
        return bool(self.cur and self.cur["data"] == payload) or payload in self.out

    def feed(self, data, now, send):
        """Take one frame from the cluster. Returns a complete request, or None."""
        if not data:
            return None
        kind = data[0] >> 4
        if kind == 0:  # a request that fits in one frame
            return data[1 : 1 + (data[0] & 15)]
        if kind == 1 and len(data) > 1:  # the first frame of a longer one
            self.inbuf = [((data[0] & 15) << 8) | data[1], bytearray(data[2:])]
            send(self.tx, FLOW_CONTROL)
        elif kind == 2 and self.inbuf:
            self.inbuf[1] += data[1:]
            size, body = self.inbuf
            if len(body) >= size:
                self.inbuf = None
                return bytes(body[:size])
        elif kind == 3 and self.cur and self.cur["wait"]:
            if data[0] == 0x30 and len(data) > 2:  # go on: block size, time between frames
                gap = data[2] / 1000 if data[2] <= 0x7F else 0.001
                self.cur.update(wait=False, left=data[1] or 10**9, gap=gap, next=now)
            elif data[0] == 0x31:  # wait
                self.cur["deadline"] = now + 1
            else:  # refused
                self.cur = None
        return None

    def poll(self, now, send):
        """Send the next frame if one is due. Call this often."""
        if self.cur is None and self.out:
            message = self.out.popleft()
            if len(message) <= 7:
                send(self.tx, pad([len(message), *message]))
                return
            send(self.tx, pad([0x10 | len(message) >> 8, len(message) & 0xFF, *message[:6]]))
            self.cur = dict(data=message, pos=6, seq=1, wait=True, deadline=now + 1)
            if self.blind:
                self.cur.update(wait=False, left=10**9, gap=0.04, next=now + 0.04)
            return
        cur = self.cur
        if cur is None:
            return
        if cur["wait"]:
            if now > cur["deadline"]:
                print(f"  {self.tx:03X}: no flow control from the cluster, message dropped")
                self.cur = None
            return
        if now < cur["next"]:
            return
        part = cur["data"][cur["pos"] : cur["pos"] + 7]
        send(self.tx, pad([0x20 | cur["seq"] & 15, *part]))
        cur["pos"] += 7
        cur["seq"] += 1
        cur["left"] -= 1
        cur["next"] = now + cur["gap"] + 0.003
        if cur["pos"] >= len(cur["data"]):
            self.cur = None
        elif cur["left"] == 0:
            cur.update(wait=True, deadline=now + 1)

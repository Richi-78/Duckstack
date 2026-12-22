"""DuckStack's duck and two stack layers, rendered without image dependencies."""

import struct
import zlib


def _pixel(x, y):
    # Coordinates on a 256-unit tile; antialias when reducing to launcher sizes.
    dx = max(53 - x, x - 203, 0)
    dy = max(53 - y, y - 203, 0)
    if dx * dx + dy * dy > 46 ** 2:
        return (0, 0, 0, 0)

    for top, color in ((205, (60, 129, 244, 255)), (182, (72, 207, 240, 255))):
        if (x - min(204, max(52, x))) ** 2 + (y - top - 8) ** 2 < 8 ** 2:
            return color

    if (x - 172) ** 2 + (y - 73) ** 2 < 8 ** 2:
        return (25, 33, 54, 255)
    if ((x - 208) / 24) ** 2 + ((y - 99) / 11) ** 2 < 1:
        return (255, 131, 43, 255)
    if ((x - 106) / 36) ** 2 + ((y - 139) / 18) ** 2 < 1 and y > 115 + .13 * (x - 70):
        return (248, 169, 36, 255)
    head = (x - 155) ** 2 + (y - 81) ** 2 < 47 ** 2
    body = ((x - 121) / 81) ** 2 + ((y - 142) / 40) ** 2 < 1
    tail = (35 < x < 82 and y > 92 + .67 * (x - 35)
            and ((x - 82) / 47) ** 2 + ((y - 112) / 40) ** 2 < 1)
    if head or body or tail:
        return (255, 213, 67, 255)
    return (20, 33, 58, 255)


def icon_png(size):
    """Return a supersampled RGBA PNG for Tk and the desktop icon theme."""
    def chunk(tag, data):
        return (struct.pack(">I", len(data)) + tag + data
                + struct.pack(">I", zlib.crc32(tag + data)))

    scale = 256 / size
    raw = bytearray()
    for y in range(size):
        raw.append(0)  # unfiltered PNG row
        for x in range(size):
            samples = [_pixel((x + dx) * scale, (y + dy) * scale)
                       for dy in (.25, .75) for dx in (.25, .75)]
            raw.extend((sum(channel) + 2) // 4 for channel in zip(*samples))
    header = struct.pack(">IIBBBBB", size, size, 8, 6, 0, 0, 0)
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", header)
            + chunk(b"IDAT", zlib.compress(raw, 9)) + chunk(b"IEND", b""))

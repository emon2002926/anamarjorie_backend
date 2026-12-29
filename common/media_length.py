"""How long a video or voice recording is, read from the file itself.

Phones save both as MP4 files (.mp4, .mov, .m4a, .3gp). Those are made of parts, each
with its size and name in front, and the part `moov` > `mvhd` holds the length."""


def seconds_of(file):
    """The length of [file] in seconds; None when it doesn't say."""
    try:
        file.seek(0, 2)
        movie = _part(file, b'moov', 0, file.tell())
        header = movie and _part(file, b'mvhd', *movie)
        if not header:
            return None
        file.seek(header[0])
        data = file.read(32)
        # Version 1 has longer numbers, for very long films.
        size, at = (8, 20) if data[0] == 1 else (4, 12)
        per_second = int.from_bytes(data[at:at + 4])
        length = int.from_bytes(data[at + 4:at + 4 + size])
        unknown = length == 0 or length == 256 ** size - 1
        return None if unknown else length / per_second
    except (IndexError, ZeroDivisionError):  # cut off in the middle
        return None
    finally:
        file.seek(0)


def _part(file, name, start, end):
    """(start, end) of what is inside the part [name] between [start] and [end]."""
    while start + 8 <= end:
        file.seek(start)
        head = file.read(16)
        size, inside = int.from_bytes(head[:4]), 8
        if size == 1:  # too big for the short number
            size, inside = int.from_bytes(head[8:16]), 16
        elif size == 0:  # up to the end
            size = end - start
        if size < inside:
            return None
        if head[4:8] == name:
            return start + inside, min(start + size, end)
        start += size
    return None

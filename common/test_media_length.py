"""The length of videos and recordings, read from the file."""

import io
from unittest import TestCase

from .media_length import seconds_of
from .testing import recording


def part(kind, content, *, long=False):
    if long:
        return (1).to_bytes(4) + kind + (len(content) + 16).to_bytes(8) + content
    return (len(content) + 8).to_bytes(4) + kind + content


def header(per_second, length, *, version=0):
    size = 8 if version else 4
    return part(b'mvhd', bytes([version, 0, 0, 0]) + bytes(2 * size) + per_second.to_bytes(4)
                + length.to_bytes(size) + bytes(80))


class MediaLengthTests(TestCase):
    def of(self, *parts):
        return seconds_of(io.BytesIO(b''.join(parts)))

    def test_the_length_before_and_behind_the_picture(self):
        moov, mdat = part(b'moov', part(b'free', b'x') + header(600, 45_300)), part(b'mdat', b'picture' * 50)
        self.assertEqual(self.of(part(b'ftyp', b'isom'), moov, mdat), 75.5)
        self.assertEqual(self.of(part(b'ftyp', b'isom'), mdat, moov), 75.5)

    def test_very_long_and_very_big_films(self):
        self.assertEqual(self.of(part(b'moov', header(90_000, 90_000 * 60_000, version=1))), 60_000)
        self.assertEqual(self.of(part(b'mdat', b'x' * 99, long=True), part(b'moov', header(1000, 1500))), 1.5)

    def test_the_file_is_ready_to_be_stored_afterwards(self):
        file = recording(12)
        self.assertEqual((seconds_of(file), file.tell()), (12, 0))

    def test_a_file_that_does_not_say_it_never_crashes(self):
        whole = part(b'ftyp', b'isom') + part(b'moov', header(1000, 1500))
        for i in range(len(whole) - 80 - 4):  # cut off anywhere before the end of the length
            self.assertIsNone(self.of(whole[:i]), i)
        for odd in (b'', b'ID3 an mp3', bytes(64), b'\xff' * 64, part(b'moov', b''), part(b'moov', header(0, 5)),
                    part(b'moov', header(1000, 0)), part(b'moov', header(1000, 2**32 - 1)),
                    (4).to_bytes(4) + b'moov' + bytes(40)):
            self.assertIsNone(self.of(odd), odd[:20])

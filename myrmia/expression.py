"""Exact streaming integer expressions. No Python evaluation or model calls.

    expression = term (("+" | "-") term)*
    term       = atom ("*" atom)*
    atom       = decimal | "(" expression ")"

Decimals are unsigned ASCII digits. ASCII whitespace may separate tokens.
Every literal and intermediate result must fit max_bits magnitude bits.
"""

from struct import Struct
from tempfile import TemporaryFile

from .exact import chunks

# A frame holds the completed sum, signed multiplier and pending operator.
# The lengths follow the integers to allow backwards reads without an index.
_TAIL = Struct("<IIB")
_PAGE = 65536


class _Frames:
    def __init__(self, stream, limit):
        self.stream = stream
        self.limit = limit
        self.page = bytearray()
        self.offset = 0

    def boundary(self, total, factor, op, value, digits):
        """A persisted fold can inspect the reference state at each cut."""

    def push(self, total, factor, op):
        a, b = (v.to_bytes(v.bit_length() // 8 + 1, "little", signed=True) for v in (total, factor))
        payload = a + b + _TAIL.pack(len(a), len(b), op)
        if self.offset + len(self.page) + len(payload) > self.limit:
            raise OverflowError("Expression stack exceeds scratch byte limit")
        if len(self.page) >= _PAGE:
            self.stream.seek(self.offset)
            if self.stream.write(self.page) != len(self.page):
                raise OSError("Short scratch write")
            self.offset += len(self.page)
            self.page.clear()
        self.page.extend(payload)

    def take(self, n):
        if n > len(self.page):
            if self.offset + len(self.page) < n:
                raise ValueError("Unmatched closing parenthesis")
            size = min(self.offset, max(_PAGE, n - len(self.page)))
            self.offset -= size
            self.stream.seek(self.offset)
            data = self.stream.read(size)
            if len(data) != size:
                raise OSError("Short scratch read")
            self.page[:0] = data
        part = self.page[-n:]
        del self.page[-n:]
        return part

    def pop(self):
        a, b, op = _TAIL.unpack(self.take(_TAIL.size))
        factor = int.from_bytes(self.take(b), "little", signed=True)
        return int.from_bytes(self.take(a), "little", signed=True), factor, op


def evaluate_expression(blocks, *, max_bits=4096, scratch_bytes=1 << 30, directory=None):
    """Evaluate a binary stream or iterable of byte blocks, returning an exact integer.

    No prefix result is returned on malformed input, overflow or failed I/O.
    Scratch storage is private, temporary and allocated only when called.
    """
    return _evaluate(blocks, max_bits=max_bits, scratch_bytes=scratch_bytes, directory=directory)


def _evaluate(blocks, *, max_bits, scratch_bytes, directory=None, frame_factory=_Frames):
    if type(max_bits) is not int or not 1 <= max_bits <= 2**31:
        raise ValueError("Invalid integer bit limit")
    if type(scratch_bytes) is not int or scratch_bytes < 0:
        raise ValueError("Invalid scratch byte limit")

    def checked(x):
        if x.bit_length() > max_bits:
            raise OverflowError("Integer exceeds expression bit limit")
        return x

    plus, minus, multiply = b"+-*"
    with TemporaryFile(dir=directory) as scratch:
        frames = frame_factory(scratch, scratch_bytes)
        total, factor, op = 0, 1, plus
        value = None
        digits = False
        pos = 0
        for block in chunks(blocks) if hasattr(blocks, "read") else blocks:
            if not isinstance(block, (bytes, bytearray)):
                raise TypeError("Expected binary input")
            for token in block:
                pos += 1
                if 48 <= token <= 57:
                    if not digits and value is not None:
                        raise ValueError(f"Missing operator at byte {pos - 1}")
                    value = checked((value or 0) * 10 + token - 48)
                    digits = True
                    continue
                digits = False
                if token in b" \t\r\n\v\f":
                    continue
                if token == 40 and value is None:
                    frames.push(total, factor, op)
                    total, factor, op = 0, 1, plus
                    continue
                if token not in b"+-*)" or value is None:
                    raise ValueError(f"Unsupported or malformed expression at byte {pos - 1}")
                product = checked(factor * value)
                if token == multiply:
                    factor = product
                else:
                    result = checked(total - product if op == minus else total + product)
                    if token == 41:
                        total, factor, op = frames.pop()
                        value = result
                        continue
                    total, factor, op = result, 1, token
                value = None
            frames.boundary(total, factor, op, value, digits)
        if frames.offset or frames.page:
            raise ValueError("Unclosed parenthesis")
        if value is None:
            raise ValueError("Incomplete expression")
        product = checked(factor * value)
        return checked(total - product if op == minus else total + product)

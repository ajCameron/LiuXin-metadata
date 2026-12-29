"""RTF parsing and rewriting extracted from LiuXin's existing codec.

These low-level helpers retain its format behavior; use liuxin_metadata.rtf
for the detached bytes API.
"""

from __future__ import annotations

import codecs
import re
from typing import Any

from ._subjects import join_subjects
from ._text import clean_xml_chars

__license__ = "GPL v3"
__copyright__ = "2008, Kovid Goyal <kovid at kovidgoyal.net>"

_OLD_LIUXIN_AUTHOR_SEPARATOR = re.compile(r"(?<=\S)& ")


def force_unicode(value):
    if isinstance(value, bytes):
        try:
            return value.decode("utf-8")
        except UnicodeDecodeError:
            return repr(value)
    return value


def _closing_brace(text, start: int) -> int:
    r"""
    Find the first ``}`` at or after ``start`` that no backslash precedes.

    This is where an info field's value ends, as the pattern ``(?<!\\)\}`` found it.

    Example:
        >>> _closing_brace(rb"a\}b}", 0), _closing_brace("x", 0)
        (4, -1)


    :param text: The RTF, as bytes or text.
    :param start: Where the field's value starts.
    :return: The brace's index, or ``-1`` when there is none.
    """
    brace, backslash = ("}", "\\") if isinstance(text, str) else (b"}", b"\\")
    end = text.find(brace, start)
    while end > 0 and text[end - 1 : end] == backslash:
        end = text.find(brace, end + 1)
    return end


def info_field(block: bytes, name: bytes) -> bytes | None:
    r"""
    Return the raw value of one ``{\name ...}`` field in an RTF info block.

    The field is the first one after the first ``{\info``, and its value runs to
    the first brace no backslash precedes: what the pattern
    ``\{\\info.*?\{\\name(.*?)(?<!\\)\}`` matched. Searching with ``find`` keeps
    this linear; that pattern backtracked in cubic time, so a 15 kB file of
    repeated, never-closed ``{\info{\title`` groups took nearly a minute.

    Example:
        >>> info_field(rb"{\info{\title A \} B}{\author C}}", b"title")
        b' A \\} B'
        >>> info_field(rb"{\info{\title never closed", b"title") is None
        True


    :param block: The info block, as get_document_info returns it.
    :param name: The field's control word, such as ``b"title"``.
    :return: The value's raw bytes, or ``None`` when the field is absent or open.
    """
    info = block.find(b"{\\info")
    if info < 0:
        return None
    opening = b"{\\" + name
    field = block.find(opening, info + len(b"{\\info"))
    if field < 0:
        return None
    start = field + len(opening)
    end = _closing_brace(block, start)
    return None if end < 0 else block[start:end]


def replace_fields(text: str, name: str, replacement: str) -> tuple[str, int]:
    r"""
    Replace every closed ``{\name ...}`` field, as ``re.subn`` did, in linear time.

    Fields are found left to right and do not overlap. A field whose value has
    no closing brace ends the search, since no later field can have one either.

    Example:
        >>> replace_fields(r"{\title A}{\title B}{\title C", "title", "N")
        ('NN{\\title C', 2)


    :param text: The info block as text.
    :param name: The field's control word, such as ``"title"``.
    :param replacement: The text each field becomes.
    :return: The new text and how many fields were replaced.
    """
    opening = "{\\" + name
    parts: list[str] = []
    count = position = 0
    while True:
        field = text.find(opening, position)
        if field < 0:
            break
        end = _closing_brace(text, field + len(opening))
        if end < 0:
            break
        parts.extend((text[position:field], replacement))
        position = end + 1
        count += 1
    parts.append(text[position:])
    return "".join(parts), count


class RtfFormatError(Exception):
    """
    Signal malformed or unreadable RTF metadata input.

    Example:
        Exercise RtfFormatError with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py
    """
    pass


def _to_bytes(raw: bytes | str) -> bytes:
    """
    Perform the format-specific to bytes operation used by this metadata source.

    Example:
        Exercise  to bytes with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param raw: Raw value or payload to normalize, parse or serialize.
    :return: Parsed, normalized or serialized value described above.
    """
    if isinstance(raw, bytes):
        return raw
    return str(raw).encode("latin-1", "replace")


def _normalize_text(raw: str | None) -> str:
    """
    Collapse whitespace and trim a possibly absent metadata text value.

    Example:
        Exercise  normalize text with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param raw: Raw value or payload to normalize, parse or serialize.
    :return: Parsed, normalized or serialized value described above.
    """
    if not raw:
        return ""
    return re.sub(r"\s+", " ", raw).strip()


def get_document_info(stream):
    """
    Extract the raw RTF info group while respecting nested braces and escaped delimiters.

    Example:
        Exercise get document info with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param stream: Caller-supplied path, path-like object or stream described by this
        operation.
    :return: Parsed, normalized or serialized value described above.
    """
    block_size = 4096
    stream.seek(0)
    found, block = False, b""
    while not found:
        prefix = block[-6:]
        chunk = stream.read(block_size)
        block = prefix + _to_bytes(chunk or b"")
        actual_block_size = len(block) - len(prefix)
        if len(block) == len(prefix):
            break
        idx = block.find(br"{\info")
        if idx >= 0:
            found = True
            pos = stream.tell() - actual_block_size + idx - len(prefix)
            stream.seek(pos)
        elif block.find(br"\sect") > -1:
            break
    if not found:
        return None, 0

    data = bytearray()
    count = 0
    pos = stream.tell()
    while True:
        ch = _to_bytes(stream.read(1))
        if not ch:
            break
        if ch == b"\\":
            data.extend(ch + _to_bytes(stream.read(1)))
            continue
        if ch == b"{":
            count += 1
        elif ch == b"}":
            count -= 1
        data.extend(ch)
        if count == 0:
            break
    return bytes(data), pos


def detect_codepage(stream):
    """
    Infer the RTF ANSI code page from header controls, falling back to cp1252.

    Example:
        Exercise detect codepage with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param stream: Caller-supplied path, path-like object or stream described by this
        operation.
    :return: Parsed, normalized or serialized value described above.
    """
    stream.seek(0)
    sample = _to_bytes(stream.read(512))
    pat = re.compile(br"\\ansicpg(\d+)")
    match = pat.search(sample)
    if match is not None:
        num = match.group(1)
        if num == b"0":
            num = b"1252"
        codec = (b"cp" + num).decode("ascii", "replace")
        try:
            codecs.lookup(codec)
            return codec
        except Exception:
            pass
    return None


def encode(unistr):
    """
    Escape Unicode text into RTF-safe controls and literal bytes.

    Example:
        Exercise encode with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param unistr: Value supplied for unistr.
    :return: Parsed, normalized or serialized value described above.
    """
    if not isinstance(unistr, str):
        unistr = force_unicode(unistr)
    unistr = clean_xml_chars(unistr)
    encoded = []
    for char in unistr:
        codepoint = ord(char)
        if char in "\\{}":
            encoded.append("\\" + char)
        elif codepoint < 128:
            encoded.append(char)
        elif codepoint <= 0xFFFF:
            signed = codepoint - 0x10000 if codepoint >= 0x8000 else codepoint
            encoded.append(f"\\u{signed}?")
        else:
            utf16 = char.encode("utf-16-be")
            for idx in range(0, len(utf16), 2):
                unit = int.from_bytes(utf16[idx : idx + 2], "big")
                signed = unit - 0x10000 if unit >= 0x8000 else unit
                encoded.append(f"\\u{signed}?")
    return "".join(encoded)


def decode(raw, codec):
    """
    Decode RTF escaped bytes, Unicode controls and fallback characters using the selected codec.

    Example:
        Exercise decode with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param raw: Raw value or payload to normalize, parse or serialize.
    :param codec: Name, type or encoding selector used for lookup or interpretation.
    :return: Parsed, normalized or serialized value described above.
    """
    if isinstance(raw, bytes):
        text = raw.decode("ascii", "replace")
    else:
        text = str(raw)

    if codec is not None:
        def codepage(match):
            """
            Perform the format-specific codepage operation used by this metadata source.

            Example:
                Exercise decode.codepage with pytest::

                    python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


            :param match: Value supplied for match.
            :return: Parsed, normalized or serialized value described above.
            """
            try:
                return bytes([int(match.group(1), 16)]).decode(codec)
            except Exception:
                return "?"

        text = re.sub(r"\\'([a-fA-F0-9]{2})", codepage, text)

    def uni(match):
        """
        Perform the format-specific uni operation used by this metadata source.

        Example:
            Exercise decode.uni with pytest::

                python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


        :param match: Value supplied for match.
        :return: Parsed, normalized or serialized value described above.
        """
        try:
            val = int(match.group(1))
            # RTF \u escapes are signed 16-bit values.
            if val < 0:
                val += 65536
            return chr(val)
        except Exception:
            return "?"

    text = re.sub(r"\\u(-?\d{1,6}).", uni, text)
    text = re.sub(r"\\([\\{}])", r"\1", text)
    text = text.encode("utf-16", "surrogatepass").decode("utf-16", "replace")
    return _normalize_text(clean_xml_chars(text))


def _split_authors(raw_author: str) -> list[str]:
    """
    Split an RTF author field into names, as calibre does: on commas.

    Without a comma the field is one name, so "Smith & Sons" stays whole. The one
    exception is the ``"& "`` LiuXin's writer once joined authors with, which no name
    is likely to hold, so books it wrote still read as several authors.

    Example:
        >>> _split_authors("Ann Writer, Smith & Sons")
        ['Ann Writer', 'Smith & Sons']
        >>> _split_authors("Smith & Sons"), _split_authors("Ann Writer& Bob Writer")
        (['Smith & Sons'], ['Ann Writer', 'Bob Writer'])


    :param raw_author: The decoded ``\\author`` field.
    :return: The names, stripped, without empty ones.
    """
    if "," in raw_author:
        parts = raw_author.split(",")
    else:
        parts = _OLD_LIUXIN_AUTHOR_SEPARATOR.split(raw_author)
    return [part.strip() for part in parts if part.strip()]


def _subject_and_comment_fields(options: Any, comment: str | None, subject_mode: str) -> list[tuple[str, str]]:
    """
    Choose the info fields for the subjects and the comments, by the ``read_subject_fields_as`` preference.

    ``\\subject`` holds the subjects and ``\\doccomm`` the comments; under calibre's
    reading, ``\\subject`` holds the comments, as in calibre.

    Example:
        >>> from types import SimpleNamespace
        >>> _subject_and_comment_fields(SimpleNamespace(subjects=["Sea"]), "About") in (
        ...     [("subject", "Sea"), ("doccomm", "About")], [("subject", "About")])
        True


    :param options: The record being written.
    :param comment: The comments, or ``None`` to leave them as they are.
    :return: Each field's control word and text, in writing order.
    """
    fields: list[tuple[str, str]] = []
    as_subjects = subject_mode == "subjects"
    subjects = join_subjects(options.subjects) if as_subjects else ""
    if subjects:
        fields.append(("subject", subjects))
    if comment is not None:
        fields.append(("doccomm" if as_subjects else "subject", comment))
    return fields


def create_metadata(stream, options, subject_mode="subjects"):
    """
    Create a complete RTF info group from supported metadata options.

    Example:
        Exercise create metadata with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param stream: Caller-supplied path, path-like object or stream described by this
        operation.
    :param options: Worker, metadata or control value described by the operation.
    :return: Parsed, normalized or serialized value described above.
    """
    md: list[str] = [r"{\info"]
    if getattr(options, "title", None):
        md.append(r"{\title %s}" % encode(options.title))

    authors = getattr(options, "authors", None)
    if authors:
        au = authors if isinstance(authors, str) else ", ".join(str(x) for x in authors)
        md.append(r"{\author %s}" % encode(au))

    comment = getattr(options, "comment", None)
    if comment is None:
        comment = getattr(options, "comments", None)
    subjects = join_subjects(options.subjects) if subject_mode == "subjects" else ""
    if subjects:
        md.append(r"{\subject %s}" % encode(subjects))
    if comment:
        # \subject holds subjects unless calibre's reading is asked for; then, as in
        # calibre, it holds the comments.
        field = "doccomm" if subject_mode == "subjects" else "subject"
        md.append(rf"{{\{field} {encode(comment)}}}")

    if getattr(options, "publisher", None):
        md.append(r"{\manager %s}" % encode(options.publisher))

    tags = getattr(options, "tags", None)
    if tags:
        if isinstance(tags, str):
            tag_text = tags
        else:
            tag_text = ", ".join(str(x) for x in tags)
        md.append(r"{\category %s}" % encode(tag_text))

    if len(md) > 1:
        md.append("}")
        stream.seek(0)
        src = _to_bytes(stream.read())
        ans = src[:6] + "".join(md).encode("ascii", "replace") + src[6:]
        stream.seek(0)
        stream.truncate()
        stream.write(ans)


def set_metadata(stream, options, subject_mode="subjects"):
    """
    Rewrite supported metadata fields without taking ownership of a caller-supplied stream.

    Example:
        Exercise set metadata with pytest::

            python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


    :param stream: Caller-supplied path, path-like object or stream described by this
        operation.
    :param options: Worker, metadata or control value described by the operation.
    :return: None.
    """

    def add_metadata_item(src: str, name: str, val: str) -> str:
        """
        Perform the format-specific add metadata item operation used by this metadata source.

        Example:
            Exercise set metadata.add metadata item with pytest::

                python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


        :param src: Value supplied for src.
        :param name: Name, type or encoding selector used for lookup or interpretation.
        :param val: Value supplied for val.
        :return: Parsed, normalized or serialized value described above.
        """
        index = src.rindex("}")
        return src[:index] + r"{\ "[:-1] + name + " " + val + "}}"

    def replace_or_create(src: str, name: str, val: str) -> str:
        """
        Perform the format-specific replace or create operation used by this metadata source.

        Example:
            Exercise set metadata.replace or create with pytest::

                python -m pytest -q tests/metadata/file_sources/test_rtf_metadata_source.py


        :param src: Value supplied for src.
        :param name: Name, type or encoding selector used for lookup or interpretation.
        :param val: Value supplied for val.
        :return: Parsed, normalized or serialized value described above.
        """
        val = encode(val)
        replacement = "{\\" + name + " " + val + "}"
        src, num = replace_fields(src, name, replacement)
        if num == 0:
            src = add_metadata_item(src, name, val)
        return src

    src, pos = get_document_info(stream)
    if src is None:
        create_metadata(stream, options, subject_mode)
        return

    src_text = src.decode("ascii", "replace")

    olen = len(src)

    if getattr(options, "title", None) is not None:
        src_text = replace_or_create(src_text, "title", options.title)

    comment = getattr(options, "comment", None)
    if comment is None:
        comment = getattr(options, "comments", None)
    for name, value in _subject_and_comment_fields(options, comment, subject_mode):
        src_text = replace_or_create(src_text, name, value)

    authors = getattr(options, "authors", None)
    if authors is not None:
        # Commas, as calibre writes and reads RTF authors; LiuXin's reader splits on them too.
        author_text = authors if isinstance(authors, str) else ", ".join(str(x) for x in authors)
        src_text = replace_or_create(src_text, "author", author_text)

    tags = getattr(options, "tags", None)
    if tags is not None:
        tag_text = tags if isinstance(tags, str) else ", ".join(str(x) for x in tags)
        src_text = replace_or_create(src_text, "category", tag_text)

    publisher = getattr(options, "publisher", None)
    if publisher is not None:
        src_text = replace_or_create(src_text, "manager", publisher)

    stream.seek(pos + olen)
    after = _to_bytes(stream.read())
    stream.seek(pos)
    stream.truncate()
    stream.write(src_text.encode("ascii", "replace"))
    stream.write(after)

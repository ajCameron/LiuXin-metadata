"""Detached RTF metadata operations, with no application or filesystem state."""

from __future__ import annotations

from dataclasses import dataclass
from io import BytesIO
from typing import Literal

from . import _rtf
from ._subjects import split_subjects

RtfFormatError = _rtf.RtfFormatError


@dataclass(frozen=True)
class RtfOptions:
    subject_mode: Literal["subjects", "calibre"] = "subjects"
    fallback_on_parse_error: bool = False

    def __post_init__(self):
        if self.subject_mode not in ("subjects", "calibre"):
            raise ValueError("subject_mode must be subjects or calibre")
        if not isinstance(self.fallback_on_parse_error, bool):
            raise TypeError("fallback_on_parse_error must be a bool")


@dataclass(frozen=True)
class Diagnostic:
    code: str
    message: str


@dataclass(frozen=True)
class RtfMetadata:
    title: str | None = None
    authors: tuple[str, ...] | None = None
    comments: str | None = None
    subjects: tuple[str, ...] = ()
    tags: tuple[str, ...] | None = None
    publisher: str | None = None
    creators: tuple[tuple[str, str], ...] = ()


@dataclass(frozen=True)
class ReadResult:
    metadata: RtfMetadata
    source_fields: tuple[tuple[str, str], ...] = ()
    diagnostics: tuple[Diagnostic, ...] = ()


@dataclass(frozen=True)
class WriteResult:
    data: bytes
    diagnostics: tuple[Diagnostic, ...] = ()


DEFAULT_OPTIONS = RtfOptions()


def _validate_data(data: bytes) -> None:
    if not isinstance(data, bytes):
        raise TypeError("RTF input must be bytes")


def read_metadata(data: bytes, *, options: RtfOptions = DEFAULT_OPTIONS) -> ReadResult:
    """Read detached values and decoded source fields, without inventing defaults."""
    _validate_data(data)
    if not data.startswith(b"{\\rtf"):
        message = "RTF payload does not start with an RTF header."
        if not options.fallback_on_parse_error:
            raise RtfFormatError(message)
        return ReadResult(RtfMetadata(), diagnostics=(Diagnostic("invalid_header", message),))
    stream = BytesIO(data)
    block, _ = _rtf.get_document_info(stream)
    if not block:
        return ReadResult(RtfMetadata())
    codepage = _rtf.detect_codepage(stream)
    fields = {}
    for name in ("title", "author", "subject", "doccomm", "comment", "category", "keywords", "manager", "company", "operator"):
        raw = _rtf.info_field(block, name.encode("ascii"))
        if raw is not None:
            fields[name] = _rtf.decode(raw.strip(), codepage)
    comments = fields.get("subject") if options.subject_mode == "calibre" else None
    for name in ("doccomm", "comment"):
        if fields.get(name):
            comments = fields[name]
    tags = []
    for name in ("category", "keywords"):
        tags.extend(value.strip() for value in fields.get(name, "").split(",") if value.strip())
    if fields.get("company"):
        tags.append(fields["company"])
    subjects = split_subjects(fields.get("subject", "")) if options.subject_mode == "subjects" else []
    metadata = RtfMetadata(
        title=fields.get("title") or None,
        authors=tuple(_rtf._split_authors(fields["author"])) if fields.get("author") else None,
        comments=comments or None,
        subjects=tuple(subjects),
        tags=tuple(dict.fromkeys(tags)) if tags else None,
        publisher=fields.get("manager") or None,
        creators=(("operator", fields["operator"]),) if fields.get("operator") else (),
    )
    return ReadResult(metadata, tuple(fields.items()))


def write_metadata(
    data: bytes,
    metadata: RtfMetadata,
    *,
    options: RtfOptions = DEFAULT_OPTIONS,
) -> WriteResult:
    """Return rewritten bytes; None fields leave existing fields untouched.

    Empty subjects retain the existing subject, matching the original codec.
    Creator roles are read-only. This operation never opens or replaces a file.
    """
    _validate_data(data)
    if not isinstance(metadata, RtfMetadata):
        raise TypeError("metadata must be RtfMetadata")
    if not data.startswith(b"{\\rtf"):
        raise RtfFormatError("RTF payload does not start with an RTF header.")
    stream = BytesIO(data)
    _rtf.set_metadata(stream, metadata, options.subject_mode)
    return WriteResult(stream.getvalue())

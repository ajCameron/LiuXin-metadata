"""Character sanitation retained from LiuXin cleantext."""

from __future__ import annotations

__license__ = "GPL 3"
__copyright__ = "2010, sengian <sengian1@gmail.com>"

_TextLike = str | bytes | bytearray | memoryview

def _coerce_text(
    txt: _TextLike,
    *,
    encoding: str = "utf-8",
    errors: str = "replace",
) -> str:
    """
    Coerce text under the documented compatibility and safety rules.

    Example:
        Exercise  coerce text through a consuming regression::

            python -m pytest -q tests/scripts/test_docstring_migration.py


    :param txt: Value supplied for txt under the utility contract.
    :param encoding: Value supplied for encoding under the utility contract.
    :param errors: Value supplied for errors under the utility contract.
    :return: The normalized value, metadata record, path, stream result or collection
        described above.
    """
    if isinstance(txt, str):
        return txt
    return bytes(txt).decode(encoding, errors)


def allowed_xml_char(ch: str, *, remove_del: bool = True) -> bool:
    """
    Returns True if `ch` is allowed by XML 1.0 character rules.

    Example:
        Exercise allowed xml char through a consuming regression::

            python -m pytest -q tests/scripts/test_docstring_migration.py


    :param ch: Value supplied for ch under the utility contract.
    :param remove_del: Value supplied for remove del under the utility contract.
    :return: The normalized value, metadata record, path, stream result or collection
        described above.
    """
    cp = ord(ch)
    if remove_del and cp == 0x7F:
        return False
    return (
        cp in (0x9, 0xA, 0xD)
        or (0x20 <= cp <= 0xD7FF)
        or (0xE000 <= cp <= 0xFFFD)
        or (0x10000 <= cp <= 0x10FFFF)
    )


def clean_xml_chars(
    unicode_string: _TextLike,
    *,
    remove_del: bool = True,
    encoding: str = "utf-8",
    errors: str = "replace",
) -> str:
    """
    Remove characters that are not allowed in XML 1.0.

    Example:
        Exercise clean xml chars through a consuming regression::

            python -m pytest -q tests/scripts/test_docstring_migration.py


    :param unicode_string: Value supplied for unicode string under the utility contract.
    :param remove_del: Value supplied for remove del under the utility contract.
    :param encoding: Value supplied for encoding under the utility contract.
    :param errors: Value supplied for errors under the utility contract.
    :return: The normalized value, metadata record, path, stream result or collection
        described above.
    """
    if not unicode_string:
        return ""
    s = _coerce_text(unicode_string, encoding=encoding, errors=errors)
    return "".join(ch for ch in s if allowed_xml_char(ch, remove_del=remove_del))

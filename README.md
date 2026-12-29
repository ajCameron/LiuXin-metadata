# LiuXin-metadata

Standalone ebook-file metadata codecs. The first extraction is **RTF read/write**;
other ebook formats and catalog persistence are not included.

Requires Python 3.11 or newer, with no runtime dependencies. Install locally with
`python -m pip install .`. Run the synthetic test suite with
`python -m unittest discover -s tests`.

```python
from liuxin_metadata.rtf import RtfMetadata, RtfOptions, read_metadata, write_metadata

original = br"{\rtf1\ansi Hello}"
result = write_metadata(original, RtfMetadata(title="Example", authors=("Alice",)))
metadata = read_metadata(result.data).metadata
assert metadata.title == "Example"
```

The public boundary consumes bytes and returns detached frozen records. It does
not open files, access a catalog, configure logging or read LiuXin preferences.
Options are per call: subject mode is `subjects` (default) or `calibre`; explicit
read fallback returns an `invalid_header` diagnostic instead of raising
`RtfFormatError`. Missing values remain missing rather than becoming `Unknown`.
Decoded `source_fields` retain source provenance for compatibility adapters.

Writes accept title, authors, comments, subjects, tags and publisher. Creator roles
are read-only. None fields retain existing values. Empty subjects do not clear an
existing subject. Missing-info creation retains the original codec's truthiness
rules, unlike updates to existing info. Authors are comma-separated; this is not
a lossless encoding for names containing commas. Unknown info bytes may be
re-encoded by the inherited writer; body preservation is tested, not universal
losslessness. This pilot adds no new format-repair guarantees.

Filesystem permissions, resource ownership, safe publication, legacy value
normalization and catalog writes belong to consuming applications. Low-level
helpers in `_rtf` are retained for LiuXin compatibility, not the standalone API.

The RTF implementation and sanitation helpers were extracted from LiuXin-alpha;
existing Calibre/helper attribution is preserved. See COPYRIGHT and LICENSE.

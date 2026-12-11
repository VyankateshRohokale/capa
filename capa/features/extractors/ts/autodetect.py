# Copyright 2022 Google LLC
#
# Licensed under the Apache License, Version 2.0 (the "License");
# you may not use this file except in compliance with the License.
# You may obtain a copy of the License at
#
#     http://www.apache.org/licenses/LICENSE-2.0
#
# Unless required by applicable law or agreed to in writing, software
# distributed under the License is distributed on an "AS IS" BASIS,
# WITHOUT WARRANTIES OR CONDITIONS OF ANY KIND, either express or implied.
# See the License for the specific language governing permissions and
# limitations under the License.

from typing import Literal, Optional
from pathlib import Path

from tree_sitter import Node, Tree, Query, Parser, Language, QueryCursor

from capa.features.extractors.script import EXT_CS, EXT_PY, LANG_CS, LANG_PY, EXT_ASPX, EXT_HTML, LANG_TEM, LANG_HTML
from capa.features.extractors.ts.query import TS_LANGUAGES

# the encodings tree-sitter can parse
Encoding = Literal["utf8", "utf16le", "utf16be"]

ENCODING_UTF8: Encoding = "utf8"
ENCODING_UTF16LE: Encoding = "utf16le"
ENCODING_UTF16BE: Encoding = "utf16be"

# tree-sitter encoding name -> Python codec name
PYTHON_CODECS: dict[Encoding, str] = {
    ENCODING_UTF8: "utf-8",
    ENCODING_UTF16LE: "utf-16-le",
    ENCODING_UTF16BE: "utf-16-be",
}

# number of leading bytes inspected when there is no BOM
ENCODING_SAMPLE_SIZE = 4096
# in BOM-less UTF-16 text made of mostly ASCII, the high byte of most code units is 0x00
UTF16_NULL_RATIO_MIN = 0.3
UTF16_NULL_RATIO_MAX = 0.05


def _null_ratio(chunk: bytes) -> float:
    return chunk.count(0) / len(chunk) if chunk else 0.0


def detect_encoding(buf: bytes) -> Encoding:
    """
    guess the text encoding of the script in `buf`.

    checks for a byte order mark first and, failing that, for the null byte pattern that mostly-ASCII UTF-16 text has.
    returns a tree-sitter encoding name, defaulting to UTF-8.
    """
    if buf.startswith(b"\xef\xbb\xbf"):
        return ENCODING_UTF8
    if buf.startswith(b"\xff\xfe\x00\x00"):
        # UTF-32 LE BOM, which tree-sitter does not support
        return ENCODING_UTF8
    if buf.startswith(b"\xff\xfe"):
        return ENCODING_UTF16LE
    if buf.startswith(b"\xfe\xff"):
        return ENCODING_UTF16BE

    sample = buf[:ENCODING_SAMPLE_SIZE]
    sample = sample[: len(sample) - (len(sample) % 2)]
    even = _null_ratio(sample[0::2])
    odd = _null_ratio(sample[1::2])
    if odd >= UTF16_NULL_RATIO_MIN and even <= UTF16_NULL_RATIO_MAX:
        return ENCODING_UTF16LE
    if even >= UTF16_NULL_RATIO_MIN and odd <= UTF16_NULL_RATIO_MAX:
        return ENCODING_UTF16BE
    return ENCODING_UTF8


def is_script(buf: bytes) -> bool:
    try:
        return bool(get_language_ts(buf))
    except ValueError:
        return False


def _parse(ts_language: Language, buf: bytes) -> Optional[Tree]:
    try:
        parser = Parser(ts_language)
        return parser.parse(buf, encoding=detect_encoding(buf))
    except ValueError:
        return None


def _contains_errors(ts_language, node: Node) -> bool:
    query = Query(ts_language, "(ERROR) @error")
    return bool(QueryCursor(query).captures(node))


def get_language_ts(buf: bytes) -> str:
    for language, ts_language in TS_LANGUAGES.items():
        tree = _parse(ts_language, buf)
        if tree and not _contains_errors(ts_language, tree.root_node):
            return language
    raise ValueError("failed to parse the language")


def get_template_language_ts(buf: bytes) -> str:
    for language, ts_language in TS_LANGUAGES.items():
        if language in [LANG_TEM, LANG_HTML]:
            continue
        tree = _parse(ts_language, buf)
        if tree and not _contains_errors(ts_language, tree.root_node):
            return language
    raise ValueError("failed to parse the language")


def get_language_from_ext(path: str) -> str:
    if path.endswith(EXT_ASPX):
        return LANG_TEM
    if path.endswith(EXT_CS):
        return LANG_CS
    if path.endswith(EXT_HTML):
        return LANG_HTML
    if path.endswith(EXT_PY):
        return LANG_PY
    raise ValueError(f"{path} has an unrecognized or an unsupported extension.")


def get_language(path: Path) -> str:
    try:
        return get_language_from_ext(str(path))
    except ValueError:
        with path.open("rb") as f:
            buf = f.read()
        return get_language_ts(buf)

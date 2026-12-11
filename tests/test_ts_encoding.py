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

import pytest

from capa.features.extractors.script import LANG_CS, LANG_PY
from capa.features.extractors.ts.engine import TreeSitterExtractorEngine
from capa.features.extractors.ts.autodetect import (
    ENCODING_UTF8,
    ENCODING_UTF16BE,
    ENCODING_UTF16LE,
    is_script,
    detect_encoding,
    get_language_ts,
)

PY_SRC = 'import os\nx = "hello"\nos.system("calc")\n'
CS_SRC = 'using System;\nclass A { void M() { System.Diagnostics.Process.Start("cmd"); } }\n'

UTF16LE_BOM = b"\xff\xfe"
UTF16BE_BOM = b"\xfe\xff"
UTF8_BOM = b"\xef\xbb\xbf"


@pytest.mark.parametrize(
    "buf, expected",
    [
        pytest.param(PY_SRC.encode("utf-8"), ENCODING_UTF8, id="utf-8"),
        pytest.param(UTF8_BOM + PY_SRC.encode("utf-8"), ENCODING_UTF8, id="utf-8-bom"),
        pytest.param(UTF16LE_BOM + PY_SRC.encode("utf-16-le"), ENCODING_UTF16LE, id="utf-16-le-bom"),
        pytest.param(UTF16BE_BOM + PY_SRC.encode("utf-16-be"), ENCODING_UTF16BE, id="utf-16-be-bom"),
        pytest.param(PY_SRC.encode("utf-16-le"), ENCODING_UTF16LE, id="utf-16-le-no-bom"),
        pytest.param(PY_SRC.encode("utf-16-be"), ENCODING_UTF16BE, id="utf-16-be-no-bom"),
        pytest.param(b"\xff\xfe\x00\x00a\x00\x00\x00", ENCODING_UTF8, id="utf-32-le-bom-unsupported"),
        pytest.param(b"", ENCODING_UTF8, id="empty"),
        pytest.param(b"a", ENCODING_UTF8, id="single-byte"),
        pytest.param(bytes(range(1, 256)) * 4, ENCODING_UTF8, id="binary-without-null-pattern"),
    ],
)
def test_detect_encoding(buf: bytes, expected: str):
    assert detect_encoding(buf) == expected


@pytest.mark.parametrize(
    "src, language",
    [
        pytest.param(PY_SRC, LANG_PY, id="python"),
        pytest.param(CS_SRC, LANG_CS, id="c_sharp"),
    ],
)
@pytest.mark.parametrize(
    "prefix, codec",
    [
        pytest.param(b"", "utf-8", id="utf-8"),
        pytest.param(UTF8_BOM, "utf-8", id="utf-8-bom"),
        pytest.param(UTF16LE_BOM, "utf-16-le", id="utf-16-le-bom"),
        pytest.param(UTF16BE_BOM, "utf-16-be", id="utf-16-be-bom"),
        pytest.param(b"", "utf-16-le", id="utf-16-le-no-bom"),
        pytest.param(b"", "utf-16-be", id="utf-16-be-no-bom"),
    ],
)
def test_autodetect_utf16(src: str, language: str, prefix: bytes, codec: str):
    buf = prefix + src.encode(codec)
    assert is_script(buf)
    assert get_language_ts(buf) == language


@pytest.mark.parametrize("codec, prefix", [("utf-16-le", UTF16LE_BOM), ("utf-16-be", UTF16BE_BOM), ("utf-8", b"")])
def test_engine_strings_and_addresses_utf16(codec: str, prefix: bytes):
    buf = prefix + PY_SRC.encode(codec)
    engine = TreeSitterExtractorEngine(LANG_PY, buf)

    strings = [engine.get_str(node) for node in engine.get_string_literals(engine.tree.root_node)]
    assert '"hello"' in strings
    assert '"calc"' in strings

    # node offsets are physical byte offsets into the file
    for node in engine.get_string_literals(engine.tree.root_node):
        address = engine.get_address(node)
        assert buf[address.start_byte : address.end_byte].decode(codec) == engine.get_str(node)


def test_get_str_does_not_raise_on_invalid_utf8():
    buf = b'x = "\xff\xfe\xfa"\n'
    engine = TreeSitterExtractorEngine(LANG_PY, buf)
    strings = [engine.get_str(node) for node in engine.get_string_literals(engine.tree.root_node)]
    assert len(strings) == 1
    assert strings[0].startswith('"') and strings[0].endswith('"')

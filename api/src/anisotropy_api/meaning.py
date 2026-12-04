"""Our sections ranked by meaning (ADR-0178, proposed): a small open embedding model run on the CPU in the API's own process, with no
account and no network. The model is a static one, `minishlab/potion-base-32M` (MIT): a text's vector is the mean of the rows of its
word pieces in one table, so a question costs a few look-ups. Its files are fetched by their pinned revision and checksums
(`api/embedding-model.json`, `scripts/fetch-embedding-model.py`): into a fixed folder when the image is built, into
`ANISOTROPY_EMBEDDING_DIR` in CI and on a laptop. The API never downloads them.

A section's meaning is read from its title and the other words it is asked by (its `<!-- also: -->` line), in memory on first use, so
it can never be stale; its text is ranked by words (`theory.py`). Without the files the search ranks by words alone and says so once;
with `ANISOTROPY_EMBEDDING_REQUIRED=1` (CI and the image) a missing or altered file is an error. Nothing here reads a result: meaning
only orders sections, it never changes or supplies their text.
"""

from __future__ import annotations

import hashlib
import json
import os
import re
import struct
import threading
import unicodedata
from dataclasses import dataclass
from pathlib import Path

import numpy as np

REPO = Path(__file__).resolve().parents[3]
PINS = REPO / "api" / "embedding-model.json"  # the model's repository, revision and the checksum of each file
FOLDER_VARIABLE = "ANISOTROPY_EMBEDDING_DIR"  # where the fetched files are: a folder per model and revision under it
REQUIRED_VARIABLE = "ANISOTROPY_EMBEDDING_REQUIRED"  # "1": a model that cannot be read is an error, not a search by words alone
DEFAULT_FOLDER = Path.home() / ".cache" / "anisotropy" / "embedding"  # outside the repository: the weights are never committed
MAX_PIECES = 512  # a text's first 512 word pieces, as the model's own library reads one
MAX_WORD = 100  # a longer word is one unknown piece, as the model's tokenizer reads it
DECIMALS = 6  # a cosine is ranked at this precision, ties by section id, so another processor's last bits change no order


class MeaningMissing(RuntimeError):
    """The model is required and cannot be read."""


def pins() -> dict:
    return json.loads(PINS.read_text(encoding="utf-8"))


def folder(pinned: dict | None = None) -> Path:
    """The folder that holds the pinned model's files: one per model and revision, so a new pin never reads an old file."""
    pinned = pins() if pinned is None else pinned
    root = Path(os.environ.get(FOLDER_VARIABLE) or DEFAULT_FOLDER)
    return root / f"{pinned['repository'].replace('/', '--')}@{pinned['revision']}"


def required() -> bool:
    value = os.environ.get(REQUIRED_VARIABLE, "")
    if value not in ("", "0", "1"):
        raise ValueError(f"{REQUIRED_VARIABLE} is {value!r}; it is 1 (the model is required) or unset")
    return value == "1"


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as file:
        for block in iter(lambda: file.read(1 << 20), b""):
            digest.update(block)
    return digest.hexdigest()


@dataclass(frozen=True)
class Model:
    vocabulary: dict[str, int]  # a word piece and its row
    unknown: int  # the row of a piece the vocabulary does not hold, left out of a text's mean as the model's library leaves it out
    table: np.ndarray  # one row per piece, read from the file as it is needed
    special: dict[str, int]  # a token written as itself ("[CLS]"), matched before any cut, as the tokenizer matches it

    def pieces(self, text: str) -> list[int]:
        """A text's word pieces as the model's tokenizer cuts them (BERT's, lower case and accents dropped), without the unknown ones."""
        found: list[int] = []
        parts = re.split("(" + "|".join(map(re.escape, self.special)) + ")", text) if self.special else [text]
        for part in parts:
            if part in self.special:
                found.append(self.special[part])
                continue
            for word in words(part):
                found.extend(word_pieces(word, self.vocabulary, self.unknown))
        return [piece for piece in found if piece != self.unknown][:MAX_PIECES]

    def vector(self, text: str) -> np.ndarray:
        """The mean of the text's pieces' rows, of length one; zero for a text of no known piece."""
        rows = self.pieces(text)
        if not rows:
            return np.zeros(self.table.shape[1], dtype=np.float32)
        mean = np.asarray(self.table[rows], dtype=np.float32).mean(axis=0)
        length = float(np.linalg.norm(mean))
        return mean / length if length > 0 else mean


def read(where: Path, pinned: dict) -> Model:
    """The model in `where`, after every pinned file's checksum is found equal; the table is mapped from its file, not copied."""
    for name, digest in pinned["files"].items():
        path = where / name
        if not path.is_file():
            raise FileNotFoundError(f"{path} is not there; fetch it with scripts/fetch-embedding-model.py")
        if sha256(path) != digest:
            raise ValueError(f"{path} is not the pinned file: its checksum differs from api/embedding-model.json")
    tokenizer = json.loads((where / "tokenizer.json").read_text(encoding="utf-8"))
    cutter = tokenizer["model"]
    if (cutter["type"], tokenizer["normalizer"]["type"], tokenizer["pre_tokenizer"]["type"]) != ("WordPiece", "BertNormalizer", "BertPreTokenizer") \
            or not tokenizer["normalizer"]["lowercase"] or cutter["continuing_subword_prefix"] != "##":
        raise ValueError(f"{where / 'tokenizer.json'} is not the lower-case word-piece tokenizer this module reads")
    special = {token["content"]: token["id"] for token in tokenizer["added_tokens"] if token["special"]}
    return Model(cutter["vocab"], cutter["vocab"][cutter["unk_token"]], table(where / "model.safetensors", "embeddings"), special)


def table(path: Path, name: str) -> np.ndarray:
    """One float32 tensor of a safetensors file (an 8-byte header length, the header in JSON, then the tensors' bytes), mapped read-only:
    its pages are the file's, which the system may drop and read again, not a copy in the process's own memory."""
    with path.open("rb") as file:
        (size,) = struct.unpack("<Q", file.read(8))
        header = json.loads(file.read(size))
    entry = header[name]
    if entry["dtype"] != "F32" or len(entry["shape"]) != 2:
        raise ValueError(f"{path}: {name} is {entry['dtype']} of shape {entry['shape']}, not a float32 table")
    start, end = entry["data_offsets"]
    rows, columns = entry["shape"]
    if end - start != rows * columns * 4:
        raise ValueError(f"{path}: {name} holds {end - start} bytes, not {rows} by {columns} float32")
    return np.memmap(path, dtype="<f4", mode="r", offset=8 + size + start, shape=(rows, columns))


# --------------------------------------------------------------------------------------- the tokenizer's cut, in the standard library


def is_punctuation(character: str) -> bool:
    code = ord(character)
    return 33 <= code <= 47 or 58 <= code <= 64 or 91 <= code <= 96 or 123 <= code <= 126 or unicodedata.category(character).startswith("P")


def is_cjk(code: int) -> bool:
    return (0x4E00 <= code <= 0x9FFF or 0x3400 <= code <= 0x4DBF or 0x20000 <= code <= 0x2A6DF or 0x2A700 <= code <= 0x2B73F
            or 0x2B740 <= code <= 0x2B81F or 0x2B820 <= code <= 0x2CEAF or 0xF900 <= code <= 0xFAFF or 0x2F800 <= code <= 0x2FA1F)


def words(text: str) -> list[str]:
    """The tokenizer's words: control characters dropped, white space one space, a CJK character and a punctuation mark each a word of
    its own, accents dropped and lower case (the normalizer and pre-tokenizer named in the model's `tokenizer.json`)."""
    kept = []
    for character in text:
        if character in "\t\n\r" or character.isspace() and not unicodedata.category(character).startswith("C"):
            kept.append(" ")
        elif ord(character) in (0, 0xFFFD) or unicodedata.category(character).startswith("C"):
            continue
        elif is_cjk(ord(character)):
            kept.append(f" {character} ")
        else:
            kept.append(character)
    plain = "".join(c for c in unicodedata.normalize("NFD", "".join(kept)) if unicodedata.category(c) != "Mn").lower()
    found: list[str] = []
    for chunk in plain.split():
        word = ""
        for character in chunk:
            if is_punctuation(character):
                found.extend([word, character] if word else [character])
                word = ""
            else:
                word += character
        if word:
            found.append(word)
    return found


def word_pieces(word: str, vocabulary: dict[str, int], unknown: int) -> list[int]:
    """The longest pieces of the vocabulary a word is made of, from its start, a piece after the first written with "##"; a word with any
    part no piece holds is one unknown piece."""
    if len(word) > MAX_WORD:
        return [unknown]
    found, start = [], 0
    while start < len(word):
        end = len(word)
        while end > start:
            piece = word[start:end] if start == 0 else "##" + word[start:end]
            if piece in vocabulary:
                found.append(vocabulary[piece])
                break
            end -= 1
        else:
            return [unknown]
        start = end
    return found


# ------------------------------------------------------------------------------------------------------------- the model, read once

_lock = threading.Lock()
_model: Model | None = None
_off = False  # said once that meaning is off
_vectors: dict[str, np.ndarray] = {}  # a section's meaning by its text, so an edited section is read again


def model() -> Model | None:
    """The pinned model, read once per process; None when it cannot be read, said once, unless it is required (MeaningMissing)."""
    global _model, _off
    with _lock:
        if _model is None and not _off:
            where = folder()
            try:
                _model = read(where, pins())
            except (OSError, ValueError, KeyError) as exc:
                if required():
                    raise MeaningMissing(f"the embedding model is required ({REQUIRED_VARIABLE}=1) and cannot be read: {exc}") from exc
                _off = True
                print(f"meaning is off, so the reference search ranks by words alone: {exc}", flush=True)
        return _model


def forget() -> None:
    """Read the model and the sections' meaning again at the next search (for a test that moves the folder)."""
    global _model, _off
    with _lock:
        _model, _off = None, False
        _vectors.clear()


def text_of(section) -> str:
    """What a section's meaning is read from: its title and the other words it is asked by, never its body, whose many words would
    blur one mean (measured in ADR-0178); its body is the words ranking's."""
    return f"{section.title}. {section.also}" if section.also else section.title


def ranked(question: str, among) -> list | None:
    """The sections `among`, closest in meaning to the question first, ties by id; None when meaning is off."""
    found = model()
    if found is None:
        return None
    asked = found.vector(question)

    def closeness(section) -> float:
        text = text_of(section)
        if text not in _vectors:
            _vectors[text] = found.vector(text)
        return round(float(_vectors[text] @ asked), DECIMALS)

    return sorted(among, key=lambda section: (-closeness(section), section.id))

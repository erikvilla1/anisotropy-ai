"""The sections ranked by meaning (ADR-0178, proposed): the pinned model read with its checksums, its tokenizer's cut, the search by
words alone when the model is not there (said once), a required model that is missing as an error, and the fusion only reordering
what the words found. A test that needs the model is skipped where it was never fetched; CI sets ANISOTROPY_EMBEDDING_REQUIRED=1,
where it fails instead (`scripts/fetch-embedding-model.py`)."""

from __future__ import annotations

import importlib.util
import json
import sys
from pathlib import Path

import numpy as np
import pytest
from fastapi.testclient import TestClient

from anisotropy_api import meaning, theory
from anisotropy_api.main import app
from reference_questions import meaning_in, ranking

REPO = Path(__file__).resolve().parents[2]


def the_model() -> meaning.Model:
    found = meaning.model()  # raises MeaningMissing where the model is required
    if found is None:
        pytest.skip("the embedding model is not fetched here: python3 scripts/fetch-embedding-model.py (ADR-0178)")
    return found


@pytest.fixture
def elsewhere(monkeypatch, tmp_path):
    """The model's folder moved to an empty one, and the model read again afterwards."""
    monkeypatch.setenv(meaning.FOLDER_VARIABLE, str(tmp_path))
    monkeypatch.delenv(meaning.REQUIRED_VARIABLE, raising=False)
    meaning.forget()
    yield tmp_path
    meaning.forget()


def fetch_script():
    spec = importlib.util.spec_from_file_location("fetch_embedding_model", REPO / "scripts" / "fetch-embedding-model.py")
    module = importlib.util.module_from_spec(spec)
    sys.modules[spec.name] = module
    spec.loader.exec_module(module)
    return module


def test_the_model_is_pinned_by_revision_and_checksum_and_its_licence_lets_the_image_carry_it():
    pinned = meaning.pins()
    assert pinned["licence"] in ("MIT", "Apache-2.0") and len(pinned["revision"]) == 40
    assert set(pinned["files"]) == {"model.safetensors", "tokenizer.json", "README.md"}  # the card, with its licence, goes with the weights
    assert all(len(digest) == 64 and int(digest, 16) >= 0 for digest in pinned["files"].values())
    assert meaning.folder().name == f"{pinned['repository'].replace('/', '--')}@{pinned['revision']}"
    assert fetch_script().folder(pinned) == meaning.folder()  # the script writes where the API reads


def test_the_tokenizer_cuts_a_text_as_the_models_own_tokenizer_does():
    model = the_model()
    # the ids the model's `tokenizer.json` gives through the tokenizers library, without the special tokens it adds around a text
    assert model.pieces("What ply-drop ratio should I use?") == [1060, 31510, 17, 3536, 5469, 1329, 51, 1230, 35]
    assert model.pieces("Héllo wörld: ±45° plies, σ₁ [CLS] tapering") == [6598, 1094, 30, 87, 18967, 6743, 57636, 16, 179, 10877, 2, 41607]
    assert meaning.words("a\u00a0b\x0bc\u200bd \u4e2d\u6587") == ["a", "bcd", "\u4e2d", "\u6587"]  # a control character is dropped, as there
    assert model.pieces("x" * 101) == [] and model.pieces("") == []  # one unknown piece, left out


def test_a_texts_meaning_is_one_long_and_the_same_every_time():
    model = the_model()
    one, again = model.vector("why stagger the ply drops?"), model.vector("why stagger the ply drops?")
    assert np.array_equal(one, again) and abs(float(np.linalg.norm(one)) - 1) < 1e-5
    assert not model.vector("x" * 101).any()  # no known piece: no direction
    wing = theory.wing_sections()
    assert [s.id for s in meaning.ranked("how long should a ply drop taper be", wing)] == \
        [s.id for s in meaning.ranked("how long should a ply drop taper be", wing)]


def test_meaning_reorders_the_sections_the_words_found_and_adds_none():
    the_model()
    wing = theory.wing_sections()
    assert {s.subject for s in wing} <= theory.MEANING_SUBJECTS  # the wing's chat ranks by both (ADR-0178)
    for question in ("can I put a 0 right next to a 90", "should the outer plies be 45s", "what taper ratio?"):
        words, both = ranking(question, wing, False), ranking(question, wing, True)
        assert sorted(words) == sorted(both) and both == [s.id for s, _ in theory.find(question, among=wing, limit=len(wing))]
    assert ranking("could the ailerons reverse at high speed", wing, False)[0] == "engine:13-wing-load-cases"
    assert ranking("could the ailerons reverse at high speed", wing, True)[0] == "engine:13-wing-divergence-and-aileron-reversal"
    assert theory.find("why is it?", among=wing) == [] and theory.find("zzz qqq", among=wing) == []  # no shared word, nothing found


def test_a_coupons_and_a_repairs_search_stay_words_alone():
    # their questions lost a section the tests pin, or one of the first three, by meaning (ADR-0178)
    assert not {s.subject for s in theory.of_subject("")} <= theory.MEANING_SUBJECTS
    assert not {s.subject for s in theory.repair_sections()} <= theory.MEANING_SUBJECTS
    question = "explain why the coupon holds"
    assert [s.id for s, _ in theory.find(question, limit=10)] == ranking(question, theory.of_subject(""), False)[:10]


def test_without_the_model_the_search_ranks_by_words_alone_and_says_so_once(elsewhere, capsys):
    wing = theory.wing_sections()
    question = "can I put a 0 right next to a 90"
    first = [s.id for s, _ in theory.find(question, among=wing, limit=5)]
    again = [s.id for s, _ in theory.find(question, among=wing, limit=5)]
    told = capsys.readouterr().out
    assert first == again and told.count("meaning is off") == 1 and str(elsewhere) in told
    with meaning_in(()):
        assert first == [s.id for s, _ in theory.find(question, among=wing, limit=5)]  # what the words alone find


def test_a_required_model_that_is_not_there_is_an_error_and_the_api_does_not_start(elsewhere, monkeypatch):
    monkeypatch.setenv(meaning.REQUIRED_VARIABLE, "1")
    with pytest.raises(meaning.MeaningMissing, match="ANISOTROPY_EMBEDDING_REQUIRED=1"):
        theory.find("what taper ratio?", among=theory.wing_sections())
    assert theory.find("what is the Tsai-Hill failure index?")  # a coupon's search does not read the model
    monkeypatch.setenv("ANISOTROPY_RUN_RECORDS", "off")
    monkeypatch.delenv("DATABASE_URL", raising=False)
    with pytest.raises(meaning.MeaningMissing):
        with TestClient(app):
            pass
    monkeypatch.setenv(meaning.REQUIRED_VARIABLE, "yes")
    with pytest.raises(ValueError, match="1 .the model is required. or unset"):
        meaning.required()


def test_a_file_that_is_not_the_pinned_one_is_refused(elsewhere, capsys):
    pinned = meaning.pins()
    where = meaning.folder()
    where.mkdir(parents=True)
    for name in pinned["files"]:
        (where / name).write_bytes(b"not the pinned file")
    assert meaning.model() is None and "is not the pinned file" in capsys.readouterr().out
    with pytest.raises(ValueError, match="checksum differs"):
        meaning.read(where, pinned)


def test_the_fetch_script_checks_without_fetching(elsewhere, monkeypatch, capsys):
    script = fetch_script()
    monkeypatch.setattr(sys, "argv", ["fetch-embedding-model.py", "--check"])
    assert script.main() == 1 and "missing or different: model.safetensors, tokenizer.json, README.md" in capsys.readouterr().out
    assert not any(elsewhere.iterdir())  # nothing fetched, nothing written


def test_the_table_is_read_from_its_file_one_row_per_piece_and_never_written():
    model = the_model()
    vocabulary = json.loads((meaning.folder() / "tokenizer.json").read_text(encoding="utf-8"))["model"]["vocab"]
    assert model.table.dtype == np.float32 and model.table.shape[0] == len(vocabulary) and not model.table.flags.writeable

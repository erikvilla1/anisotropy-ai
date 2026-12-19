"""Durable outputs (ADR-0050 amendment 2): a done job's files by key, its package zip and the coupon's folder in an object store,
and the folder back from the store into a new container. A dictionary stands in for R2; the live round trip against a real
S3-compatible store (a local MinIO, or R2) runs only when TEST_S3_ENDPOINT, TEST_S3_BUCKET, TEST_S3_ACCESS_KEY_ID and
TEST_S3_SECRET_ACCESS_KEY are set."""

import gzip
import hashlib
import json
import os
import urllib.request
import uuid
from pathlib import Path, PurePosixPath

import pytest

from anisotropy_api import storage
from anisotropy_api.settings import StorageSettings
from memory_store import FailingStore, MemoryStore

LIVE = {name: os.environ.get(f"TEST_S3_{name}", "").strip() for name in ("ENDPOINT", "BUCKET", "ACCESS_KEY_ID", "SECRET_ACCESS_KEY")}
needs_live_store = pytest.mark.skipif(not all(LIVE.values()), reason="TEST_S3_ENDPOINT, TEST_S3_BUCKET, TEST_S3_ACCESS_KEY_ID and TEST_S3_SECRET_ACCESS_KEY not all set")


def test_content_types_and_what_a_browser_saves():
    assert storage.content_type(Path("a/fields.json")) == "application/json"
    assert storage.content_type(Path("a/report.PDF")) == "application/pdf"
    assert storage.content_type(Path("a/deck.inp")).startswith("text/plain")
    assert storage.content_type(Path("a/unknown.bin")) == "application/octet-stream"
    assert storage.disposition(Path("a/report.pdf")) == 'attachment; filename="report.pdf"'
    assert storage.disposition(Path("a/fields.json")) is None  # the viewer fetches it


def test_the_layout_under_one_prefix_per_coupon():
    assert storage.file_key("IM7-UNT-L1", "attempt-02_2026-10-30", "fields", "IM7-UNT-L1-fields.json") == \
        "coupons/IM7-UNT-L1/attempt-02_2026-10-30/files/fields/IM7-UNT-L1-fields.json"
    assert storage.package_key("IM7-UNT-L1", "attempt-02_2026-10-30") == "coupons/IM7-UNT-L1/attempt-02_2026-10-30/package.zip"
    assert storage.folder_key("IM7-UNT-L1", PurePosixPath("ours/IM7-UNT-L1.toml")) == "coupons/IM7-UNT-L1/folder/ours/IM7-UNT-L1.toml"


def test_a_jobs_files_go_by_key_and_the_zip_stands_for_the_package_folder(tmp_path):
    fields = tmp_path / "IM7-UNT-L1-fields.json"
    fields.write_text('{"a": 1}', encoding="utf-8")
    pdf = tmp_path / "IM7-UNT-L1.pdf"
    pdf.write_bytes(b"%PDF")
    package = tmp_path / "2026-10-30_IM7-UNT-L1"
    package.mkdir()
    archive = tmp_path / "2026-10-30_IM7-UNT-L1.zip"
    archive.write_bytes(b"PK\x03\x04")
    store = MemoryStore()
    stored = storage.store_job(store, "IM7-UNT-L1", "attempt-02", {"fields": fields, "document": pdf, "package": package, "gone": tmp_path / "gone.txt"}, archive)
    assert stored == {"document": "coupons/IM7-UNT-L1/attempt-02/files/document/IM7-UNT-L1.pdf",
                      "fields": "coupons/IM7-UNT-L1/attempt-02/files/fields/IM7-UNT-L1-fields.json",
                      "package": "coupons/IM7-UNT-L1/attempt-02/package.zip"}
    assert store.objects[stored["fields"]] == (b'{"a": 1}', "application/json", None)
    # the JSON the page fetches is stored gzipped, the files a browser saves as they are (ADR-0050 amendment 4)
    assert store.encodings == {stored["fields"]: "gzip"}
    assert store.objects[stored["document"]][1:] == ("application/pdf", 'attachment; filename="IM7-UNT-L1.pdf"')
    assert store.objects[stored["package"]] == (b"PK\x03\x04", "application/zip", 'attachment; filename="2026-10-30_IM7-UNT-L1.zip"')


def test_a_folder_uploaded_again_sends_only_what_changed(tmp_path):
    """The upload at a job's end (ADR-0056 amendment 5): a file the store holds unchanged, by its tag, is not sent again."""
    folder = tmp_path / "fea" / "IM7-UNT-L1"
    (folder / "ours").mkdir(parents=True)
    (folder / "README.md").write_text("# IM7-UNT-L1\n", encoding="utf-8")
    (folder / "ours" / "IM7-UNT-L1.toml").write_text("[coupon]\n", encoding="utf-8")
    store = MemoryStore()
    assert storage.store_folder(store, folder, "IM7-UNT-L1") == 2
    assert storage.store_folder(store, folder, "IM7-UNT-L1") == 0  # nothing changed, nothing sent
    (folder / "README.md").write_bytes(b"# IM7-UNT-L1\n\n| 02 |\n")  # bytes: the store compares content, not the platform's line ends
    (folder / "ours" / "runs").mkdir()
    (folder / "ours" / "runs" / "attempt-02.txt").write_text("ok\n", encoding="utf-8")
    assert storage.store_folder(store, folder, "IM7-UNT-L1") == 2  # the changed file and the new one
    assert store.objects["coupons/IM7-UNT-L1/folder/README.md"][0] == b"# IM7-UNT-L1\n\n| 02 |\n"
    store.objects["coupons/IM7-UNT-L1/folder/README.md"] = (b"other", "text/markdown", None)  # a quoted tag, as R2 returns it, reads the same
    store.tags = lambda prefix, _tags=store.tags: {key: f'"{tag}"' for key, tag in _tags(prefix).items()}
    assert storage.store_folder(store, folder, "IM7-UNT-L1") == 1


def test_the_coupon_folder_round_trips_and_a_restore_fills_only_what_the_disk_lacks(tmp_path):
    folder = tmp_path / "fea" / "IM7-UNT-L1"
    (folder / "ours" / "runs" / "attempt-01").mkdir(parents=True)
    (folder / "README.md").write_text("# IM7-UNT-L1\n", encoding="utf-8")
    (folder / "ours" / "IM7-UNT-L1.toml").write_text("[coupon]\n", encoding="utf-8")
    (folder / "ours" / "runs" / "attempt-01" / "summary.txt").write_text("ok\n", encoding="utf-8")
    store = MemoryStore()
    assert storage.store_folder(store, folder, "IM7-UNT-L1") == 3
    assert store.keys("coupons/IM7-UNT-L1/folder/") == ["coupons/IM7-UNT-L1/folder/README.md", "coupons/IM7-UNT-L1/folder/ours/IM7-UNT-L1.toml",
                                                          "coupons/IM7-UNT-L1/folder/ours/runs/attempt-01/summary.txt"]
    # a second coupon, and a few keys that are not a coupon's folder or would leave it
    other = tmp_path / "other.toml"
    other.write_text("x", encoding="utf-8")
    store.put("coupons/OTHER-1/folder/ours/OTHER-1.toml", other, "text/plain")
    store.put("coupons/IM7-UNT-L1/attempt-02/files/fields/f.json", other, "application/json")
    store.put("coupons/IM7-UNT-L1/folder/../escape.txt", other, "text/plain")
    store.put("coupons/a/b/folder/deep.txt", other, "text/plain")
    store.put("coupons//folder/x.txt", other, "text/plain")
    fresh = tmp_path / "fresh"
    (fresh / "IM7-UNT-L1").mkdir(parents=True)
    (fresh / "IM7-UNT-L1" / "README.md").write_text("kept as it is\n", encoding="utf-8")  # already on the disk: not overwritten
    files, coupons = storage.restore(store, fresh)
    assert (files, coupons) == (3, 2)
    assert (fresh / "IM7-UNT-L1" / "README.md").read_text(encoding="utf-8") == "kept as it is\n"
    assert (fresh / "IM7-UNT-L1" / "ours" / "runs" / "attempt-01" / "summary.txt").read_text(encoding="utf-8") == "ok\n"
    assert (fresh / "OTHER-1" / "ours" / "OTHER-1.toml").is_file()
    assert not (fresh / "escape.txt").exists() and not (tmp_path / "escape.txt").exists() and not (fresh / "a").exists()
    assert storage.restore(store, fresh) == (0, 2)  # everything there now


def put_text(store: MemoryStore, tmp_path: Path, key: str, text: str) -> None:
    source = tmp_path / "source.txt"
    source.write_bytes(text.encode("utf-8"))
    store.put(key, source, "text/plain")


def test_a_warm_solver_fetches_only_what_changed_and_keeps_nothing_the_store_does_not_hold(tmp_path):
    """A warm solver's start (ADR-0056 amendment 9): the disk ends as a fresh restore would leave it, the store's coupons and nothing
    else, having fetched only the files that are missing or differ."""
    store, root = MemoryStore(), tmp_path / "fea"
    put_text(store, tmp_path, "coupons/A-1/folder/README.md", "# A-1\n")
    put_text(store, tmp_path, "coupons/A-1/folder/ours/A-1.toml", "[coupon]\n")
    put_text(store, tmp_path, "coupons/B-1/folder/ours/B-1.toml", "[coupon]\n")
    put_text(store, tmp_path, "coupons/A-1/folder/ours/runs/attempt-01/run/A-1.frd", "left out of the folder's copy")
    assert storage.sync(store, root, prune=True) == (3, 2)
    assert storage.sync(store, root, prune=True) == (0, 2)  # warm: nothing changed, nothing fetched
    assert not (root / "A-1" / "ours" / "runs").exists()  # a file the folder's copy leaves out is never fetched

    # what a job on this container wrote and the store never got: a changed case page, a new attempt, a run's big file, a new coupon
    (root / "A-1" / "README.md").write_bytes(b"# A-1\n\n| 02 | stopped |\n")
    attempt = root / "A-1" / "ours" / "runs" / "attempt-02_2026-11-14" / "run" / "kernel"
    attempt.mkdir(parents=True)
    (attempt / "A-1-fields.json").write_text("{}", encoding="utf-8")
    (root / "C-1" / "ours").mkdir(parents=True)
    (root / "C-1" / "ours" / "C-1.toml").write_text("[coupon]\n", encoding="utf-8")
    store.delete("coupons/B-1/folder/ours/B-1.toml")  # a coupon the store no longer holds
    put_text(store, tmp_path, "coupons/A-1/folder/ours/A-1.toml", "[coupon]\nname = 'A-1'\n")  # changed by another solver
    assert storage.sync(store, root, prune=True) == (2, 1)  # the case page fetched back and the changed spec; nothing else
    assert (root / "A-1" / "README.md").read_bytes() == b"# A-1\n"
    assert (root / "A-1" / "ours" / "A-1.toml").read_text(encoding="utf-8") == "[coupon]\nname = 'A-1'\n"
    assert sorted(p.relative_to(root).as_posix() for p in root.rglob("*")) == [
        storage.TAGS, "A-1", "A-1/README.md", "A-1/ours", "A-1/ours/A-1.toml"]  # no empty attempt folder is left to be counted

    # without pruning, as the API's container keeps its disk level, a file the store does not hold stays
    (root / "A-1" / "notes.txt").write_text("mine\n", encoding="utf-8")
    assert storage.sync(store, root) == (0, 1) and (root / "A-1" / "notes.txt").is_file()


def test_a_warm_solver_judges_an_object_put_in_parts_by_the_tag_it_kept(tmp_path):
    """An object uploaded in parts has a tag that is not its content's MD5: the disk's copy is judged by the tag it was fetched under."""
    store, root = MemoryStore(), tmp_path / "fea"
    put_text(store, tmp_path, "coupons/A-1/folder/ours/decks/A-1-abaqus.inp", "*Heading\n")
    tags = {"coupons/A-1/folder/ours/decks/A-1-abaqus.inp": '"0123456789abcdef0123456789abcdef-3"'}
    store.tags = lambda prefix: {key: tag for key, tag in tags.items() if key.startswith(prefix)}
    assert storage.sync(store, root, prune=True) == (1, 1)
    assert storage.sync(store, root, prune=True) == (0, 1)
    tags["coupons/A-1/folder/ours/decks/A-1-abaqus.inp"] = '"fedcba9876543210fedcba9876543210-3"'
    assert storage.sync(store, root, prune=True) == (1, 1)


def test_many_files_go_at_once_and_a_failure_still_fails_the_upload(tmp_path):
    outputs = {}
    for index in range(20):
        path = tmp_path / f"file-{index:02d}.json"
        path.write_text(str(index), encoding="utf-8")
        outputs[f"key{index:02d}"] = path
    store = MemoryStore()
    stored = storage.store_job(store, "A-1", "attempt-02", outputs, None)
    assert len(stored) == 20 and all(store.objects[key][0] == outputs[name].read_bytes() for name, key in stored.items())
    with pytest.raises(OSError, match="AccessDenied"):
        storage.store_job(FailingStore(), "A-1", "attempt-02", outputs, None)
    folder = tmp_path / "fea" / "A-1"
    folder.mkdir(parents=True)
    for index in range(12):
        (folder / f"f{index}.toml").write_text(str(index), encoding="utf-8")
    assert storage.store_folder(store, folder, "A-1") == 12
    with pytest.raises(OSError, match="AccessDenied"):
        storage.store_folder(FailingStore(), folder, "A-1")



def test_a_copy_told_to_stop_makes_no_call_it_has_not_begun_and_keeps_what_it_fetched(tmp_path):
    """ADR-0056 amendment 17: `at_once` and `sync` with `stop` end with `Stopped` once it says so; a call under way ends as it would,
    and `sync` marks the files fetched until then, so the next sync fetches only the rest."""
    made, asked = [], {"stop": False}

    def call(index):
        def run():
            made.append(index)
            if index == 2:
                asked["stop"] = True
        return run

    storage.TRANSFERS, transfers = 1, storage.TRANSFERS  # one at a time, so the order is known
    try:
        with pytest.raises(storage.Stopped):
            storage.at_once([call(index) for index in range(6)], lambda: asked["stop"])
        assert made == [0, 1, 2]
        store, root = MemoryStore(), tmp_path / "coupons"
        for index in range(4):
            source = tmp_path / f"f{index}.toml"
            source.write_text(f"file {index}", encoding="utf-8")
            store.put(f"coupons/A-1/folder/ours/f{index}.toml", source, "text/plain")
        fetched = []
        real = store.get

        def get(key, path):
            fetched.append(key)
            real(key, path)

        store.get = get
        with pytest.raises(storage.Stopped):
            storage.sync(store, root, prune=True, stop=lambda: len(fetched) >= 2)
        assert len(fetched) == 2 and all((root / "A-1" / "ours" / PurePosixPath(key).name).is_file() for key in fetched)
        assert storage.sync(store, root, prune=True) == (2, 1)  # the two not fetched, and only they
    finally:
        storage.TRANSFERS = transfers

def test_the_r2_client_is_built_from_the_settings_without_the_network():
    client = storage.R2Store(StorageSettings("coupons", "https://account.r2.cloudflarestorage.com", "id", "secret"))
    assert client.bucket == "coupons" and client.client.meta.endpoint_url == "https://account.r2.cloudflarestorage.com"
    assert client.client.meta.config.s3["addressing_style"] == "path" and client.client.meta.config.signature_version == "s3v4"
    assert client.client.meta.config.request_checksum_calculation == "when_required"
    with pytest.raises(ValueError, match="off"):
        storage.R2Store(StorageSettings(None, None, None, None))
    named = client.link("coupons/A/attempt-01/files/document/A.pdf", 60, filename="D3039_[0-90]2s_report.pdf")  # signed offline (ADR-0091)
    assert "response-content-disposition=attachment" in named and "D3039_" in named
    assert "response-content-disposition" not in client.link("coupons/A/attempt-01/files/document/A.pdf", 60)


def test_a_download_name_is_letters_digits_and_a_few_marks_with_the_files_suffix():
    assert storage.download_name(None, ".pdf") is None
    assert storage.download_name("D3039_[45-0--45-90]s_report.pdf", ".pdf") == "D3039_[45-0--45-90]s_report.pdf"
    for bad in ("report.zip", "../x.pdf", "a b.pdf", 'a"b.pdf', ".pdf", "r;x.pdf"):
        with pytest.raises(ValueError):
            storage.download_name(bad, ".pdf")


def test_a_json_file_fetched_gzipped_is_given_back_as_json_and_nothing_else_is_touched(tmp_path):
    """ADR-0050 amendment 4: a store hands a gzipped JSON file back as stored or decoded, as it pleases; the disk then holds the JSON."""
    text = b'{"reaction": 1.0, "elements": [1, 2, 3]}'
    packed = tmp_path / "fields.json"
    packed.write_bytes(gzip.compress(text))
    storage.ungzip_in_place(packed)
    assert packed.read_bytes() == text and list(tmp_path.iterdir()) == [packed]
    storage.ungzip_in_place(packed)  # already plain: left as it is
    assert packed.read_bytes() == text
    bundle = tmp_path / "bundle.zip"  # a file of another kind that happens to begin as gzip does is never opened
    bundle.write_bytes(gzip.compress(b"not ours to open"))
    storage.ungzip_in_place(bundle)
    assert bundle.read_bytes()[:2] == storage.GZIP_MAGIC
    assert storage.encoding_of(Path("a/IM7-OHT-L1-fields.json")) == "gzip"
    assert storage.encoding_of(Path("a/report.pdf")) is None and storage.encoding_of(Path("a/deck.inp")) is None


@pytest.fixture
def s3_server():
    """moto's S3 server on a free port of this machine, with a bucket: the S3 API as R2 speaks it, for the store's own round trip."""
    import socket

    import boto3
    from moto.server import ThreadedMotoServer

    with socket.socket() as probe:
        probe.bind(("127.0.0.1", 0))
        port = probe.getsockname()[1]
    server = ThreadedMotoServer(ip_address="127.0.0.1", port=port, verbose=False)
    server.start()
    try:
        endpoint = f"http://127.0.0.1:{port}"
        boto3.client("s3", endpoint_url=endpoint, region_name="us-east-1", aws_access_key_id="test-only",
                     aws_secret_access_key="test-only").create_bucket(Bucket="anisotropy-test")
        yield StorageSettings("anisotropy-test", endpoint, "test-only", "test-only")
    finally:
        server.stop()


def test_a_jobs_fields_are_stored_gzipped_and_a_link_serves_them_to_a_browser_that_asks_for_gzip(tmp_path, s3_server):
    """ADR-0050 amendment 4: the fields go to the store compressed, with `Content-Encoding: gzip`, under their own key and content type;
    the link a browser follows serves them compressed with that header, which a browser opens itself, and `get` gives back the JSON."""
    client = storage.R2Store(s3_server)
    fields = tmp_path / "IM7-OHT-L1-fields.json"
    text = json.dumps({"elements": [{"id": n, "stress": [n * 1.5, -n * 0.25, 0.0]} for n in range(20_000)]}).encode("utf-8")
    fields.write_bytes(text)
    key = storage.store_file(client, "IM7-OHT-L1", "attempt-01", "fields", fields)
    held = client.client.get_object(Bucket=client.bucket, Key=key)
    assert held["ContentEncoding"] == "gzip" and held["ContentType"] == "application/json"
    body = held["Body"].read()
    assert body[:2] == storage.GZIP_MAGIC and len(body) < len(text) / 4 and gzip.decompress(body) == text
    back = tmp_path / "back" / fields.name
    client.get(key, back)
    assert back.read_bytes() == text and list(back.parent.iterdir()) == [back]
    request = urllib.request.Request(client.link(key, seconds=60), headers={"Accept-Encoding": "gzip"})
    with urllib.request.urlopen(request, timeout=30) as response:
        assert response.headers.get("Content-Encoding") == "gzip" and response.headers.get("Content-Type", "").startswith("application/json")
        assert gzip.decompress(response.read()) == text
    pdf = tmp_path / "IM7-OHT-L1.pdf"  # a file a browser saves is stored as it is
    pdf.write_bytes(b"%PDF-1.7 " + b"x" * 1000)
    document = storage.store_file(client, "IM7-OHT-L1", "attempt-01", "document", pdf)
    held = client.client.get_object(Bucket=client.bucket, Key=document)
    assert "ContentEncoding" not in held and held["Body"].read() == pdf.read_bytes()


@needs_live_store
def test_the_live_store_round_trips_and_its_link_serves_the_file(tmp_path):
    client = storage.R2Store(StorageSettings(LIVE["BUCKET"], LIVE["ENDPOINT"], LIVE["ACCESS_KEY_ID"], LIVE["SECRET_ACCESS_KEY"]))
    key = f"coupons/TEST-{uuid.uuid4().hex[:8]}/attempt-01/files/fields/fields.json"
    source = tmp_path / "fields.json"
    source.write_text('{"reaction": 1.0}', encoding="utf-8")
    client.put(key, source, "application/json")
    assert key in client.keys(key.rsplit("/", 3)[0])
    back = tmp_path / "back" / "fields.json"
    client.get(key, back)
    assert back.read_bytes() == source.read_bytes()
    with urllib.request.urlopen(client.link(key, seconds=60), timeout=30) as response:
        assert response.status == 200 and response.headers.get("Content-Type", "").startswith("application/json")
        assert response.read() == source.read_bytes()
    client.delete(key)  # an upload's bundle goes when its owner asks (ADR-0094 part 6); a key that is gone is not an error
    assert key not in client.keys(key.rsplit("/", 3)[0])
    client.delete(key)


def test_an_uploads_bundle_has_a_prefix_of_its_own_outside_every_coupons():
    key = storage.upload_key("0b6f6f0e-9d0a-4f43-8a52-3f6a6f2c1d11")
    assert key == "uploads/0b6f6f0e-9d0a-4f43-8a52-3f6a6f2c1d11/bundle.zip" and not key.startswith(f"{storage.COUPONS}/")
    assert storage._coupon_path(key) is None  # never restored into a coupon's folder


def test_a_folder_on_the_disk_keeps_the_same_keys_and_deletes_one(tmp_path):
    store = storage.FolderStore(tmp_path / "kept")
    assert store.keys("") == []
    source = tmp_path / "bundle.zip"
    source.write_bytes(b"PK-a-bundle")
    for key in ("uploads/a/bundle.zip", "uploads/b/bundle.zip"):
        store.put(key, source, "application/zip")
    assert store.keys("uploads/") == ["uploads/a/bundle.zip", "uploads/b/bundle.zip"] and store.keys("uploads/a/") == ["uploads/a/bundle.zip"]
    assert store.path("uploads/a/bundle.zip") == tmp_path / "kept" / "uploads" / "a" / "bundle.zip" and set(store.tags("uploads/")) == set(store.keys(""))
    store.get("uploads/a/bundle.zip", tmp_path / "back" / "bundle.zip")
    assert (tmp_path / "back" / "bundle.zip").read_bytes() == b"PK-a-bundle"
    store.delete("uploads/a/bundle.zip")
    store.delete("uploads/a/bundle.zip")  # gone already: not an error
    assert store.keys("") == ["uploads/b/bundle.zip"] and not (tmp_path / "kept" / "uploads" / "a").exists()
    for bad in ("", "../outside.zip", "uploads/../../outside.zip", "/etc/passwd", "uploads//bundle.zip", "uploads\\a"):
        with pytest.raises(ValueError):
            store.path(bad)
    with pytest.raises(NotImplementedError):
        store.link("uploads/b/bundle.zip")


def test_the_folder_copy_leaves_the_big_run_files_out(tmp_path):
    # the frd, dat, vtu, fields, PDF, LaTeX and package folders are filed by the job's keys and read by no later job (ADR-0056 amendment 6)
    from anisotropy_api.storage import kept_in_folder, store_folder

    folder = tmp_path / "IM7-UNT-L1"
    kept = ["README.md", "ours/IM7-UNT-L1.toml", "ours/decks/IM7-UNT-L1-abaqus.inp", "ours/verification/IM7-UNT-L1-calculix.toml",
            "ours/runs/attempt-02_2026-11-08/run/kernel/summary.txt", "ours/runs/attempt-02_2026-11-08/run/studio/checklist.json",
            "ours/runs/attempt-02_2026-11-08/run/calculix/IM7-UNT-L1-nodal-ccx.inp", "team/2026-11-08/values.json"]
    left = ["ours/runs/attempt-02_2026-11-08/run/calculix/IM7-UNT-L1-nodal-ccx.frd", "ours/runs/attempt-02_2026-11-08/run/calculix/IM7-UNT-L1-nodal-ccx.dat",
            "ours/runs/attempt-02_2026-11-08/run/kernel/IM7-UNT-L1.vtu", "ours/runs/attempt-02_2026-11-08/run/kernel/IM7-UNT-L1-fields.json",
            "documents/2026-11-08_IM7-UNT-L1/IM7-UNT-L1.pdf", "documents/2026-11-08_IM7-UNT-L1/README.md", "ours/latex/IM7-UNT-L1.tex"]
    for relative in kept + left:
        path = folder / relative
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(relative, encoding="utf-8")
    assert all(kept_in_folder(Path(r).parts) for r in kept) and not any(kept_in_folder(Path(r).parts) for r in left)
    store = MemoryStore()
    assert store_folder(store, folder, "IM7-UNT-L1") == len(kept)
    assert sorted(store.objects) == sorted(f"coupons/IM7-UNT-L1/folder/{r}" for r in kept)


# ------------------------------------------------------------------------------------------- one prefix per person (ADR-0106)

MINE, THEIRS = storage.owner_key("a.engineer@example.com"), storage.owner_key("other.engineer@example.com")


def test_an_owners_key_is_a_name_made_from_the_email_and_holds_none_of_it():
    assert MINE == hashlib.sha256(b"a.engineer@example.com").hexdigest()[:32] and MINE != THEIRS
    assert storage.owner_key("A.Engineer@example.com") != MINE  # the email to the letter, as the records compare it (ADR-0104)
    with pytest.raises(ValueError, match="there is none"):
        storage.owner_key("  ")
    assert storage.coupons_prefix() == "coupons/" and storage.coupons_prefix(MINE) == f"owners/{MINE}/coupons/"
    for not_a_key in ("a.engineer@example.com", "../coupons", "", MINE.upper(), MINE + "0"):
        with pytest.raises(ValueError, match="not an owner's key"):
            storage.coupons_prefix(not_a_key)
    assert storage.file_key("C-1", "attempt-01", "fields", "f.json", MINE) == f"owners/{MINE}/coupons/C-1/attempt-01/files/fields/f.json"
    assert storage.package_key("C-1", "attempt-01", MINE) == f"owners/{MINE}/coupons/C-1/attempt-01/package.zip"
    assert storage.folder_key("C-1", PurePosixPath("ours/C-1.toml"), MINE) == f"owners/{MINE}/coupons/C-1/folder/ours/C-1.toml"


def test_each_persons_coupons_are_stored_restored_and_pruned_apart(tmp_path):
    store = MemoryStore()
    put_text(store, tmp_path, "coupons/C-1/folder/ours/C-1.toml", "the shared one")
    for owner, words in ((MINE, "mine"), (THEIRS, "theirs")):
        folder = tmp_path / "made" / owner / "C-1"
        (folder / "ours").mkdir(parents=True)
        (folder / "ours" / "C-1.toml").write_text(words, encoding="utf-8")
        assert storage.store_folder(store, folder, "C-1", owner) == 1 and storage.store_folder(store, folder, "C-1", owner) == 0
        fields = folder / "fields.json"
        fields.write_text("{}", encoding="utf-8")
        assert storage.store_job(store, "C-1", "attempt-01", {"fields": fields}, None, owner) == {"fields": f"owners/{owner}/coupons/C-1/attempt-01/files/fields/fields.json"}
        assert storage.store_file(store, "C-1", "attempt-01", "preview", fields, owner) == f"owners/{owner}/coupons/C-1/attempt-01/files/preview/fields.json"
    put_text(store, tmp_path, f"owners/{MINE}/coupons/../folder/escape.txt", "left out")
    put_text(store, tmp_path, "owners/not-a-key/coupons/C-9/folder/ours/C-9.toml", "left out")

    # one person's folder: their coupon, and nothing of the other's or of the shared ones
    mine = tmp_path / "disk" / "owners" / MINE
    assert storage.sync(store, mine, prune=True, owner=MINE) == (1, 1)
    assert (mine / "C-1" / "ours" / "C-1.toml").read_text(encoding="utf-8") == "mine"
    assert sorted(p.relative_to(mine).as_posix() for p in mine.rglob("*") if p.is_file()) == [".store-tags.json", "C-1/ours/C-1.toml"]
    (mine / "C-1" / "ours" / "stray.toml").write_text("made here, never sent", encoding="utf-8")
    assert storage.sync(store, mine, prune=True, owner=MINE) == (0, 1) and not (mine / "C-1" / "ours" / "stray.toml").exists()

    # the shared folder is as before: `coupons/` alone
    shared = tmp_path / "disk" / "shared"
    assert storage.sync(store, shared, prune=True) == (1, 1) and (shared / "C-1" / "ours" / "C-1.toml").read_text(encoding="utf-8") == "the shared one"
    assert storage.restore(store, tmp_path / "fresh" / "shared") == (1, 1)

    # a container that runs the jobs itself brings every person's coupons back at its start
    owners = tmp_path / "fresh" / "owners"
    assert storage.restore_owners(store, owners) == (2, 2)
    assert {p.name: (p / "C-1" / "ours" / "C-1.toml").read_text(encoding="utf-8") for p in owners.iterdir()} == {MINE: "mine", THEIRS: "theirs"}
    assert storage.restore_owners(store, owners) == (0, 2) and not list((tmp_path / "fresh").rglob("escape.txt"))
    assert storage.restore_owners(MemoryStore(), tmp_path / "none") == (0, 0)


def test_one_file_fetched_by_several_readers_at_once_is_found_whole_or_not_at_all(tmp_path):
    # ADR-0181 amendment 3: places asked of one result at once each fetched its fields onto the same name; one fetch's decoded copy was
    # moved away under another, which then found no file (a 404 for a result that was there)
    import gzip as gz
    import threading
    import time

    from anisotropy_api.storage import fetch_whole

    whole = json.dumps({"values": list(range(20000))}).encode()

    class SlowGzipStore(MemoryStore):
        def get(self, key, path):  # the bytes as stored, gzipped, written in two halves with a pause between
            packed = gz.compress(self.objects[key][0])
            path.parent.mkdir(parents=True, exist_ok=True)
            with path.open("wb") as out:
                out.write(packed[: len(packed) // 2])
                out.flush()
                time.sleep(0.05)
                out.write(packed[len(packed) // 2:])

    store = SlowGzipStore()
    store.objects["coupons/a/jobs/b/fields.json"] = (whole, "application/json", None)
    cached = tmp_path / "stored" / "fields" / "fields.json"
    seen, failed = [], []

    def reader():
        try:
            if not cached.is_file():
                fetch_whole(store, "coupons/a/jobs/b/fields.json", cached)
            seen.append(cached.read_bytes())
        except Exception as exc:  # noqa: BLE001  (any failure is the fault this test guards against)
            failed.append(exc)

    threads = [threading.Thread(target=reader) for _ in range(6)]
    for t in threads:
        t.start()
    for t in threads:
        t.join()
    assert not failed and len(seen) == 6 and all(s == whole for s in seen)
    assert sorted(p.name for p in cached.parent.iterdir()) == ["fields.json"]  # no part left beside it

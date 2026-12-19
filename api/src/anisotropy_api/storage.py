"""Durable outputs (ADR-0056, ADR-0050 amendment 2): the files a coupon job makes go to an object store through the S3 API, R2 in
the hosted tier, when the settings name a bucket; a browser gets them from the store by a short-lived link. Nothing here computes.

The layout, under one prefix per coupon:

    coupons/<coupon>/<attempt>/files/<key>/<file name>     every file the tool reported, by its key (fields, decks, the record, ...)
    coupons/<coupon>/<attempt>/package.zip                  the package folder as the zip the API hands out
    coupons/<coupon>/folder/<path under .local/fea/<coupon>/>   the coupon's whole folder, so a new container restores it at
                                                            startup and the coupon list, a coupon's values and the next attempt's
                                                            number are what they were; the latest job's copy wins
    jobs/<job id>/input/<file name>                         with the job queue, the form or the values as sent, for the solver
                                                            container that runs the job (ADR-0056 amendment 3)
    uploads/<upload id>/bundle.zip                          a bundle a user sent from their own Abaqus (ADR-0094 part 6): private, read
                                                            only through the API's owner check, never restored to a coupon's folder
    uploads/<upload id>/compared-<time>.pdf                 the document of that upload's comparison made at <time> (step 7), written when
                                                            its owner first asks for it and deleted with the upload
    owners/<owner>/coupons/<coupon>/...                     behind the sign-in, a person's coupons, laid out as `coupons/` is, under a
                                                            prefix of their own (ADR-0106); <owner> is `owner_key` of their signed-in
                                                            email, so no key holds an address. `coupons/` at the top keeps the coupons
                                                            made with no sign-in, and those made before each person had a folder

Without the settings nothing is stored or restored: the files stay where the tool wrote them, as before, and an upload's bundle is
kept in a folder of the local disk under the same key (`FolderStore`).

A job's JSON files, the fields above all, are stored gzipped with `Content-Encoding: gzip` (`encoding_of`, ADR-0050 amendment 4): the
browser that follows a link asks for gzip and opens it itself, as it opens the API's own gzipped answers, and `R2Store.get` gives the
file back as it was. The fields of an open-hole coupon on its settled mesh are 45 MB, 7 MB gzipped.
"""

from __future__ import annotations

import datetime as dt
import gzip
import hashlib
import json
import re
import shutil
import tempfile
import uuid
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path, PurePosixPath
from typing import Callable, Protocol

from .settings import StorageSettings

COUPONS = "coupons"
OWNERS = "owners"
FOLDER = "folder"
JOBS = "jobs"
UPLOADS = "uploads"
TAGS = ".store-tags.json"  # in the coupons' root: each restored file's object key and the store's tag for it when it was fetched
LINK_SECONDS = 600  # a download link lives ten minutes: long enough to open, short enough not to be worth passing around
MEDIA_TYPES = {".json": "application/json", ".txt": "text/plain; charset=utf-8", ".inp": "text/plain; charset=utf-8", ".toml": "text/plain; charset=utf-8",
               ".md": "text/markdown; charset=utf-8", ".tex": "text/plain; charset=utf-8", ".csv": "text/csv; charset=utf-8", ".vtu": "application/xml",
               ".pdf": "application/pdf", ".frd": "text/plain; charset=utf-8", ".dat": "text/plain; charset=utf-8", ".zip": "application/zip",
               ".png": "image/png", ".xlsx": "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"}
ATTACHMENTS = {".pdf", ".zip", ".xlsx", ".inp", ".frd", ".vtu"}  # what a browser should save rather than show
GZIPPED = {".json"}  # a job's files stored gzipped: what the page fetches and reads, never a file a browser saves (ADR-0050 amendment 4)
GZIP_MAGIC = b"\x1f\x8b"  # how a gzip stream begins; JSON never does


def content_type(path: Path) -> str:
    return MEDIA_TYPES.get(path.suffix.lower(), "application/octet-stream")


DOWNLOAD_NAME = re.compile(r"[A-Za-z0-9_.,()\[\]+-]{1,120}")  # what the page may ask a file to be saved as (lib/studio-copy.ts downloadName)


def download_name(name: str | None, suffix: str) -> str | None:
    """The name a file is handed out under, when the page asks for one (ADR-0091): letters, digits and `_ . , ( ) [ ] + -` only, and the
    file's own suffix; anything else is refused, so a header never carries what the page did not mean."""
    if name is None:
        return None
    if not DOWNLOAD_NAME.fullmatch(name) or not name.lower().endswith(suffix.lower()) or name.startswith("."):
        raise ValueError(f"a download name is letters, digits and _ . , ( ) [ ] + - ending in {suffix}")
    return name


def encoding_of(path: Path) -> str | None:
    """`gzip` for a job's file stored compressed (`GZIPPED`), None for one stored as it is."""
    return "gzip" if path.suffix.lower() in GZIPPED else None


def ungzip_in_place(path: Path) -> None:
    """A file fetched from the store as it was written: a JSON file stored gzipped comes back as stored from a store that hands out the
    bytes it holds (moto, or R2 to a client that asks for gzip) and decoded from one that decodes it on the way (R2 to a client that
    does not); either way the disk then holds the JSON."""
    if path.suffix.lower() not in GZIPPED:
        return
    with path.open("rb") as handle:
        if handle.read(2) != GZIP_MAGIC:
            return
    plain = path.with_name(f"{path.name}.plain")
    try:
        with gzip.open(path, "rb") as packed, plain.open("wb") as out:
            shutil.copyfileobj(packed, out)
        plain.replace(path)
    finally:
        plain.unlink(missing_ok=True)


def fetch_whole(store: "ObjectStore", key: str, path: Path) -> None:
    """An object fetched to a name of its own beside `path`, decoded there and only then moved onto `path`, so readers that ask for the
    same file at once each find it whole or not at all: a file fetched straight onto a shared name could be read half written, or lose its
    decoded copy to another fetch's (ADR-0181 amendment 3)."""
    part = path.with_name(f".{uuid.uuid4().hex}-{path.name}")  # its suffix kept, so a gzipped JSON file is still decoded
    try:
        store.get(key, part)
        ungzip_in_place(part)
        part.replace(path)
    finally:
        part.unlink(missing_ok=True)


def disposition(path: Path) -> str | None:
    """`attachment` for the files a browser should save; None lets the browser decide (the viewer fetches the JSON ones)."""
    return f'attachment; filename="{path.name}"' if path.suffix.lower() in ATTACHMENTS else None


class ObjectStore(Protocol):
    """What the jobs and the uploads need of a store: upload a file, download one, list a prefix, make a short-lived link, and delete
    one object (an upload's bundle, when its owner asks)."""

    def put(self, key: str, path: Path, content_type: str, disposition: str | None = None, encoding: str | None = None) -> None: ...

    def get(self, key: str, path: Path) -> None: ...

    def keys(self, prefix: str) -> list[str]: ...

    def tags(self, prefix: str) -> dict[str, str]: ...

    def link(self, key: str, seconds: int = LINK_SECONDS, filename: str | None = None) -> str: ...

    def delete(self, key: str) -> None: ...


class R2Store:
    """R2, or any S3-compatible store such as a local MinIO, through boto3: path-style addresses, SigV4, and checksums only where
    the API requires them (R2 lists the newer checksum headers as unsupported). Credentials never leave the settings."""

    def __init__(self, settings: StorageSettings):
        import boto3
        from botocore.config import Config

        if not settings.on:
            raise ValueError("the object store is off: no bucket in the settings")
        self.bucket = settings.bucket
        self.client = boto3.client("s3", endpoint_url=settings.endpoint, aws_access_key_id=settings.access_key_id,
                                   aws_secret_access_key=settings.secret_access_key, region_name="auto",
                                   config=Config(signature_version="s3v4", s3={"addressing_style": "path"}, request_checksum_calculation="when_required",
                                                 response_checksum_validation="when_required", retries={"max_attempts": 3, "mode": "standard"},
                                                 connect_timeout=10, read_timeout=30))  # a bucket that does not answer gives a try up within a minute (ADR-0056 amendment 5)

    def put(self, key: str, path: Path, content_type: str, disposition: str | None = None, encoding: str | None = None) -> None:
        """With `encoding` "gzip", the file is compressed on the way and stored with `Content-Encoding: gzip`, under the same key and
        content type: a link then serves the compressed bytes to a browser, which asks for gzip and opens them itself."""
        extra = {"ContentType": content_type}
        if disposition is not None:
            extra["ContentDisposition"] = disposition
        if encoding is None:
            self.client.upload_file(str(path), self.bucket, key, ExtraArgs=extra)
            return
        if encoding != "gzip":
            raise ValueError(f"the store compresses with gzip only, not {encoding!r}")
        with tempfile.TemporaryDirectory() as folder:
            packed = Path(folder) / f"{path.name}.gz"
            with path.open("rb") as plain, gzip.open(packed, "wb", compresslevel=6) as out:
                shutil.copyfileobj(plain, out)
            self.client.upload_file(str(packed), self.bucket, key, ExtraArgs={**extra, "ContentEncoding": "gzip"})

    def get(self, key: str, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.client.download_file(self.bucket, key, str(path))
        ungzip_in_place(path)

    def keys(self, prefix: str) -> list[str]:
        pages = self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix)
        return [item["Key"] for page in pages for item in page.get("Contents", [])]

    def tags(self, prefix: str) -> dict[str, str]:
        """Every key under the prefix with the store's tag for its content (the ETag), which changes when the object does."""
        pages = self.client.get_paginator("list_objects_v2").paginate(Bucket=self.bucket, Prefix=prefix)
        return {item["Key"]: item["ETag"] for page in pages for item in page.get("Contents", [])}

    def link(self, key: str, seconds: int = LINK_SECONDS, filename: str | None = None) -> str:
        """A short-lived link; with `filename`, the store answers it as an attachment under that name (S3's response-content-disposition)."""
        params = {"Bucket": self.bucket, "Key": key}
        if filename is not None:
            params["ResponseContentDisposition"] = f'attachment; filename="{filename}"'
        return self.client.generate_presigned_url("get_object", Params=params, ExpiresIn=seconds)

    def delete(self, key: str) -> None:
        """One object gone; a key the bucket does not hold is not an error (S3 answers both the same)."""
        self.client.delete_object(Bucket=self.bucket, Key=key)


class FolderStore:
    """The same keys as files under one folder of the local disk: where an upload's bundle is kept when no bucket is named, so the
    local API stores and deletes as the hosted one does. It makes no links: `path` gives the file, which the API serves itself."""

    def __init__(self, root: Path):
        self.root = Path(root)

    def path(self, key: str) -> Path:
        parts = key.split("/")
        if not key or any(part in ("", ".", "..") or "\\" in part for part in parts):
            raise ValueError(f"{key!r} is not a key of plain names")
        return self.root.joinpath(*parts)

    def put(self, key: str, path: Path, content_type: str, disposition: str | None = None, encoding: str | None = None) -> None:
        # kept as it is whatever the encoding: the API serves a file on its disk itself, compressed on the way (GZipMiddleware)
        target = self.path(key)
        target.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(path, target)

    def get(self, key: str, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        shutil.copyfile(self.path(key), path)

    def keys(self, prefix: str) -> list[str]:
        if not self.root.is_dir():
            return []
        found = (p.relative_to(self.root).as_posix() for p in self.root.rglob("*") if p.is_file())
        return sorted(key for key in found if key.startswith(prefix))

    def tags(self, prefix: str) -> dict[str, str]:
        return {key: hashlib.md5(self.path(key).read_bytes()).hexdigest() for key in self.keys(prefix)}

    def link(self, key: str, seconds: int = LINK_SECONDS, filename: str | None = None) -> str:
        raise NotImplementedError("a folder on the disk hands out no links; the API serves the file itself")

    def delete(self, key: str) -> None:
        """The file gone, and its folder when that left it empty; a key that is not there is not an error."""
        target = self.path(key)
        target.unlink(missing_ok=True)
        try:
            target.parent.rmdir()
        except OSError:
            pass


# ------------------------------------------------------------------------------------------------------------- the layout

OWNER_KEY = re.compile(r"[0-9a-f]{32}")


def owner_key(user_email: str) -> str:
    """The name of a person's folder of coupons, on the disk and in the store (ADR-0106): the first 32 hex digits of the SHA-256 of
    their signed-in email as Access states it, to the letter, as the records compare it (ADR-0104). Neither a path nor a key holds
    the address. It is a name, not a secret: who may read a folder is decided by the sign-in, never by knowing its name."""
    if not user_email.strip():
        raise ValueError("an owner's key is made from their signed-in email; there is none")
    return hashlib.sha256(user_email.encode("utf-8")).hexdigest()[:32]


def coupons_prefix(owner: str | None = None) -> str:
    """Where the coupons are kept, with its closing slash: `coupons/` for those made with no sign-in, `owners/<owner>/coupons/` for a
    person's, by their `owner_key`."""
    if owner is None:
        return f"{COUPONS}/"
    if not OWNER_KEY.fullmatch(owner):
        raise ValueError(f"{owner!r} is not an owner's key")
    return f"{OWNERS}/{owner}/{COUPONS}/"


def attempt_prefix(coupon: str, attempt: str, owner: str | None = None) -> str:
    return f"{coupons_prefix(owner)}{coupon}/{attempt}"


def file_key(coupon: str, attempt: str, key: str, filename: str, owner: str | None = None) -> str:
    return f"{attempt_prefix(coupon, attempt, owner)}/files/{key}/{filename}"


def package_key(coupon: str, attempt: str, owner: str | None = None) -> str:
    return f"{attempt_prefix(coupon, attempt, owner)}/package.zip"


def folder_key(coupon: str, relative: PurePosixPath, owner: str | None = None) -> str:
    return f"{coupons_prefix(owner)}{coupon}/{FOLDER}/{relative.as_posix()}"


def input_key(job_id: str, filename: str) -> str:
    return f"{JOBS}/{job_id}/input/{filename}"


def job_output_key(job_id: str, filename: str) -> str:
    """A file a job made that belongs to no coupon (a wing's check, ADR-0119): beside its input, under the job's own key."""
    return f"{JOBS}/{job_id}/output/{filename}"


def upload_prefix(upload_id: str) -> str:
    """Everything kept for one upload (ADR-0094 part 6): a prefix of its own, outside every coupon's."""
    return f"{UPLOADS}/{upload_id}/"


def upload_key(upload_id: str) -> str:
    """Where an upload's bundle is kept."""
    return upload_prefix(upload_id) + "bundle.zip"


UPLOAD_DOCUMENT = "compared-"  # how the name of an upload's document begins


def upload_document_key(upload_id: str, compared_at: dt.datetime) -> str:
    """Where the document of one comparison of an upload is kept (ADR-0094 step 7): beside the bundle, named by the time of the
    comparison it prints, so a document of an earlier comparison is never handed out for a later one."""
    return upload_prefix(upload_id) + f"{UPLOAD_DOCUMENT}{compared_at.astimezone(dt.timezone.utc):%Y%m%dT%H%M%S%f}Z.pdf"


def store_file(store: ObjectStore, coupon: str, attempt: str, key: str, path: Path, owner: str | None = None) -> str:
    """One reported file by its key, as `store_job` keeps it; returns the object key. For a running job's files (the queue)."""
    object_key = file_key(coupon, attempt, key, path.name, owner)
    store.put(object_key, path, content_type(path), disposition(path), encoding_of(path))
    return object_key


def store_job(store: ObjectStore, coupon: str, attempt: str, outputs: dict[str, Path], package_zip: Path | None,
              owner: str | None = None) -> dict[str, str]:
    """Upload every file the tool reported, by its key, and the package zip; returns key -> object key, what the status keeps so a
    later process can hand out links. A reported folder (the package itself) is left out: the zip stands for it. With `owner`, under
    that person's prefix (ADR-0106)."""
    stored: dict[str, str] = {}
    puts: list[Callable[[], None]] = []
    for key, path in sorted(outputs.items()):
        if path.is_file():
            object_key = file_key(coupon, attempt, key, path.name, owner)
            puts.append(lambda k=object_key, p=path: store.put(k, p, content_type(p), disposition(p), encoding_of(p)))
            stored[key] = object_key
    if package_zip is not None and package_zip.is_file():
        object_key = package_key(coupon, attempt, owner)
        puts.append(lambda k=object_key: store.put(k, package_zip, "application/zip", disposition(package_zip)))
        stored["package"] = object_key
    at_once(puts)
    return stored


TRANSFERS = 8  # files sent or fetched at once: one at a time, a job's end waited on each round trip in turn (ADR-0056 amendment 9)


class Stopped(Exception):
    """A copy given up part way because the job it was for was stopped (`at_once`'s and `sync`'s `stop`)."""


def at_once(calls: list[Callable[[], None]], stop: Callable[[], bool] | None = None) -> None:
    """Every call, up to TRANSFERS at a time; every one is waited for, and the first failure is raised after they have all ended, so
    a failed upload still fails the job as one call at a time did. With `stop`, a call not yet begun once it says so is not made and
    the copy ends with `Stopped`: a stopped job no longer waits for the rest of its files (ADR-0056 amendment 17)."""
    if stop is not None:
        def guarded(call: Callable[[], None]) -> Callable[[], None]:
            def run() -> None:
                if stop():
                    raise Stopped("the job was stopped while its files were copied")
                call()
            return run
        calls = [guarded(call) for call in calls]
    if len(calls) <= 1:
        for call in calls:
            call()
        return
    with ThreadPoolExecutor(max_workers=min(TRANSFERS, len(calls))) as pool:
        futures = [pool.submit(call) for call in calls]
    for future in futures:
        future.result()


# What the coupon folder's copy in the store leaves out (ADR-0056 amendment 6): the big files a run makes, which the job's own keys
# already hold (`store_job`) and no later job reads: CalculiX's results and scratch files, the ParaView and fields files, the PDF, the
# LaTeX and the package folders. The specs, decks, records, case page, team files, the attempt folders' small files stay, so the next
# solver numbers attempts and builds packages as before.
SKIPPED_SUFFIXES = (".frd", ".dat", ".12d", ".cvg", ".sta", ".vtu", "-fields.json", ".pdf", ".tex", ".log")
SKIPPED_FOLDERS = (("documents",), ("ours", "latex"))


def kept_in_folder(parts: tuple[str, ...] | list[str]) -> bool:
    """Whether a file at this path under a coupon's folder belongs in the store's copy of the folder."""
    parts = tuple(parts)
    if any(parts[:len(skipped)] == skipped for skipped in SKIPPED_FOLDERS):
        return False
    return not parts[-1].endswith(SKIPPED_SUFFIXES)


def store_folder(store: ObjectStore, folder: Path, coupon: str, owner: str | None = None) -> int:
    """Upload the coupon's whole folder (specs, decks, runs, verification, documents, the case page) under its `folder/` prefix, apart
    from a file the store holds unchanged: its tag is the content's MD5 for an object put in one piece, as these are (ADR-0056
    amendment 5, so the upload at a job's end does not grow with the coupon's attempts). Returns the number of files uploaded. With
    `owner`, under that person's prefix (ADR-0106)."""
    held = store.tags(f"{coupons_prefix(owner)}{coupon}/{FOLDER}/")
    puts: list[Callable[[], None]] = []
    for path in sorted(p for p in folder.rglob("*") if p.is_file()):
        if not kept_in_folder(path.relative_to(folder).parts):
            continue
        key = folder_key(coupon, PurePosixPath(path.relative_to(folder).as_posix()), owner)
        if held.get(key, "").strip('"') == hashlib.md5(path.read_bytes()).hexdigest():
            continue
        puts.append(lambda k=key, p=path: store.put(k, p, content_type(p)))
    at_once(puts)
    return len(puts)


def restore(store: ObjectStore, root: Path, owner: str | None = None) -> tuple[int, int]:
    """Every coupon's folder from the store into root/<coupon>/, downloading only the files the disk lacks; returns the number of
    files downloaded and of coupons seen. A key that would leave its coupon's folder is skipped. With `owner`, that person's coupons
    (ADR-0106), `root` being their folder."""
    prefix = coupons_prefix(owner)
    files, coupons = 0, set()
    for key in store.keys(prefix):
        found = _coupon_path(key, prefix)
        if found is None:
            continue
        coupon, parts = found
        coupons.add(coupon)
        if not kept_in_folder(parts):  # a copy filed before the folder's scope was narrowed
            continue
        target = root.joinpath(coupon, *parts)
        if target.is_file():
            continue
        store.get(key, target)
        files += 1
    return files, len(coupons)


def restore_owners(store: ObjectStore, owners_root: Path) -> tuple[int, int]:
    """Every person's coupons from the store into owners_root/<owner>/<coupon>/ (ADR-0106), as `restore` does for one; returns the
    number of files downloaded and of people seen. A prefix that is not an owner's key is skipped."""
    owners = sorted({key.split("/")[1] for key in store.keys(f"{OWNERS}/") if key.count("/") >= 2})
    files = 0
    for owner in owners:
        if OWNER_KEY.fullmatch(owner):
            files += restore(store, owners_root / owner, owner)[0]
    return files, sum(1 for owner in owners if OWNER_KEY.fullmatch(owner))


def _coupon_path(key: str, prefix: str = f"{COUPONS}/") -> tuple[str, list[str]] | None:
    """A key under a coupon's folder prefix as (coupon, parts of the path under it), or None for any other key or one that would leave
    the coupon's folder. `prefix` is where the coupons are kept (`coupons_prefix`)."""
    if not key.startswith(prefix):
        return None
    coupon, found, relative = key.removeprefix(prefix).partition(f"/{FOLDER}/")
    parts = relative.split("/") if found else []
    if not coupon or "/" in coupon or coupon in (".", "..") or not parts or any(part in ("", ".", "..") for part in parts):
        return None
    return coupon, parts


def _held_here(target: Path, key: str, tag: str, marks: dict[str, str]) -> bool:
    """Whether the disk's copy is the store's: by its content where the store's tag is the content's MD5 (an object put in one piece,
    as `store_folder` puts them), so a file a job changed here and never sent is fetched again; for a tag that is not an MD5 (an object
    put in parts), by the tag this root kept when it last fetched the file."""
    if not target.is_file():
        return False
    plain = tag.strip('"')
    if "-" not in plain:
        return hashlib.md5(target.read_bytes()).hexdigest() == plain
    return marks.get(key) == tag


def sync(store: ObjectStore, root: Path, prune: bool = False, owner: str | None = None, stop: Callable[[], bool] | None = None) -> tuple[int, int]:
    """Every coupon's folder under root/<coupon>/ brought level with the store (the job queue, ADR-0056 amendment 3): a file is fetched
    when the disk lacks it or holds other content than the store (`_held_here`), up to TRANSFERS at a time. With `prune`, every other
    file under root is deleted and every folder left empty, so the disk holds the store's coupons and nothing else, as a fresh restore
    would, having fetched only what changed (a warm solver's start, ADR-0056 amendment 9); without it, a file the store does not hold is
    left alone. Returns the number of files fetched and of coupons seen. Where `restore` fills a fresh disk once, this keeps a
    long-lived container's coupons current while other containers solve them. With `owner`, that person's coupons (ADR-0106), `root`
    being their folder: nothing of anyone else's is listed, fetched or pruned. With `stop`, the fetches end with `Stopped` once it says
    so (`at_once`); the files fetched until then are kept and marked, so the next sync fetches only the rest."""
    prefix = coupons_prefix(owner)
    marks_path = root / TAGS
    try:
        marks = json.loads(marks_path.read_text(encoding="utf-8")) if marks_path.is_file() else {}
    except (OSError, json.JSONDecodeError):
        marks = {}
    coupons: set[str] = set()
    wanted: set[Path] = {marks_path}
    fetches: list[tuple[str, str, Path]] = []
    listed = store.tags(prefix)
    for key, tag in sorted(listed.items()):
        found = _coupon_path(key, prefix)
        if found is None:
            continue
        coupon, parts = found
        coupons.add(coupon)
        if not kept_in_folder(parts):  # a copy filed before the folder's scope was narrowed
            continue
        target = root.joinpath(coupon, *parts)
        wanted.add(target)
        if not _held_here(target, key, tag, marks):
            fetches.append((key, tag, target))
    fetched: list[tuple[str, str]] = []

    def fetch(key: str, tag: str, target: Path) -> None:
        store.get(key, target)
        fetched.append((key, tag))  # list.append holds under the threads of `at_once`

    try:
        at_once([lambda k=key, g=tag, t=target: fetch(k, g, t) for key, tag, target in fetches], stop)
    except Stopped:
        marks.update(dict(fetched))
        root.mkdir(parents=True, exist_ok=True)
        marks_path.write_text(json.dumps(marks, sort_keys=True), encoding="utf-8")
        raise
    marks.update({key: tag for key, tag, _ in fetches})
    if prune and root.is_dir():
        for path in sorted(root.rglob("*"), reverse=True):  # a folder's files and folders come before it
            if path.is_dir() and not path.is_symlink():
                if not any(path.iterdir()):
                    path.rmdir()
            elif path not in wanted:
                path.unlink()
        marks = {key: tag for key, tag in marks.items() if key in listed}
    root.mkdir(parents=True, exist_ok=True)
    marks_path.write_text(json.dumps(marks, sort_keys=True), encoding="utf-8")
    return len(fetches), len(coupons)

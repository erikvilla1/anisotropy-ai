# syntax=docker/dockerfile:1
# The solver image (ADR-0056): the API and every program a coupon job needs, in one plain Docker image with nothing
# platform-specific inside, so the same image runs on Cloudflare Containers, Cloud Run, a customer's servers or a laptop.
#
#   docker build --build-arg GIT_COMMIT=$(git rev-parse HEAD) -t anisotropy-solver .
#   docker run --rm -p 8080:8080 -e ANISOTROPY_RUN_RECORDS=off anisotropy-solver
#
# docker/README.md explains the pieces; docker/check-image.py runs one public coupon job inside the image with the network off.

ARG UBUNTU=24.04
ARG TECTONIC_VERSION=0.17.0

# ---- Tectonic: the static build from its GitHub release, the same one CI installs (.github/workflows/tests.yml, job manual).
FROM ubuntu:${UBUNTU} AS tectonic
ARG TECTONIC_VERSION
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl && rm -rf /var/lib/apt/lists/* \
 && curl -fsSL "https://github.com/tectonic-typesetting/tectonic/releases/download/tectonic%40${TECTONIC_VERSION}/tectonic-${TECTONIC_VERSION}-x86_64-unknown-linux-musl.tar.gz" \
    | tar -xz -C /usr/local/bin \
 && /usr/local/bin/tectonic --version

# ---- CalculiX with PARDISO (ADR-0056 amendment 15): Ubuntu's own CalculiX 2.21 source, built as Ubuntu builds it (debian/rules) with
# one thing added, the PARDISO equation solver from Intel's MKL, taken from its two PyPI wheels by address and checksum. It is kept
# beside Ubuntu's `ccx`, not in its place: nothing runs it unless ANISOTROPY_CCX names it.
FROM ubuntu:${UBUNTU} AS calculix
ARG MKL_VERSION=2025.3.1
ARG MKL_WHEEL=https://files.pythonhosted.org/packages/b3/ee/76755ca0ec9626835e0d024c369b968f24eadce2106a7884404720670623/mkl-2025.3.1-py2.py3-none-manylinux_2_28_x86_64.whl
ARG MKL_WHEEL_SHA256=db31e59fa368dd4fa45b494351f4b7e0e6204b08d7db27836118c4e1370eb011
ARG MKL_INCLUDE_WHEEL=https://files.pythonhosted.org/packages/a6/43/7c107c3b05da5590797d34a48666b235b05265398feb48984a14dd1b458b/mkl_include-2025.3.1-py2.py3-none-manylinux_2_28_x86_64.whl
ARG MKL_INCLUDE_WHEEL_SHA256=b81b08dfd64901a398bd1a751783e9a4de53d9e2ba2e019438dab9e3f8c7e1ea
RUN sed -i 's/^Types: deb$/Types: deb deb-src/' /etc/apt/sources.list.d/ubuntu.sources \
 && apt-get update && apt-get install -y --no-install-recommends ca-certificates curl dpkg-dev gcc gfortran make patch unzip \
      libspooles-dev libarpack2-dev liblapack-dev libblas-dev \
 && rm -rf /var/lib/apt/lists/*
WORKDIR /build
RUN curl -fsSL -o mkl.whl "$MKL_WHEEL" && echo "$MKL_WHEEL_SHA256  mkl.whl" | sha256sum -c - \
 && curl -fsSL -o mkl-include.whl "$MKL_INCLUDE_WHEEL" && echo "$MKL_INCLUDE_WHEEL_SHA256  mkl-include.whl" | sha256sum -c - \
 && unzip -q mkl.whl -d mkl && unzip -q mkl-include.whl -d mkl-include && mkdir -p /opt/calculix-pardiso/lib \
 && for name in rt core gnu_thread intel_lp64 def mc3 avx2 avx512; do \
      cp "mkl/mkl-${MKL_VERSION}.data/data/lib/libmkl_${name}.so.2" /opt/calculix-pardiso/lib/ || exit 1; done \
 && ln -s libmkl_rt.so.2 /opt/calculix-pardiso/lib/libmkl_rt.so \
 && cp mkl/mkl-${MKL_VERSION}.dist-info/LICENSE.txt /opt/calculix-pardiso/MKL-LICENSE.txt
RUN apt-get update && apt-get source calculix-ccx=2.21-1 && rm -rf /var/lib/apt/lists/* \
 && cd calculix-ccx-2.21/ccx_2.21/src \
 && make -j"$(nproc)" \
      CFLAGS="-Wall -O2 -fopenmp -I/usr/include/spooles -I/build/mkl-include/mkl_include-${MKL_VERSION}.data/data/include -DARCH=\"Linux\" -DSPOOLES -DARPACK -DMATRIXSTORAGE -DUSE_MT=1 -DPARDISO" \
      FFLAGS="-O2 -fopenmp -fallow-argument-mismatch" \
      LIBS="-lspooles -lpthread -larpack -llapack -lblas -L/opt/calculix-pardiso/lib -lmkl_rt -Wl,-rpath,/opt/calculix-pardiso/lib -lm -lc" \
 && cp ccx_2.21 /opt/calculix-pardiso/ccx

# ---- CHOLMOD for a repair's plies run (ADR-0141 amendment 9): scikit-sparse is published as source only, so it is built here, at the
# version and checksum fea/uv.lock names, against Ubuntu's SuiteSparse and OpenBLAS. auditwheel puts those libraries inside the wheel under
# names of their own, so the image gains no system BLAS: Ubuntu's `ccx` keeps the one it always had.
FROM ubuntu:${UBUNTU} AS cholmod
ARG SCIKIT_SPARSE=https://files.pythonhosted.org/packages/57/d1/8456849062eb0fa5bcede0d3ca867abd03bde960c47563677ebf32b134bd/scikit_sparse-0.5.1.tar.gz
ARG SCIKIT_SPARSE_SHA256=4adece3f378ac9185d17ba93482ea19ba87e55b1088d385f0c24bca8984afc08
RUN apt-get update && apt-get install -y --no-install-recommends ca-certificates curl gcc g++ libc6-dev libsuitesparse-dev libopenblas0-pthread \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /uvx /usr/local/bin/
ENV UV_PYTHON_PREFERENCE=only-managed
WORKDIR /build
RUN curl -fsSL -o scikit_sparse-0.5.1.tar.gz "$SCIKIT_SPARSE" && echo "$SCIKIT_SPARSE_SHA256  scikit_sparse-0.5.1.tar.gz" | sha256sum -c - \
 && uv python install 3.12 && uv build --wheel --python 3.12 -o built scikit_sparse-0.5.1.tar.gz \
 && uvx --python 3.12 --with patchelf==0.19.3.0 auditwheel==6.8.2 repair -w /wheels built/*.whl

# ---- The image.
FROM ubuntu:${UBUNTU}
# CalculiX 2.21 from Ubuntu, as CI runs it; the libraries the Gmsh wheel links (`ldd libgmsh.so`: GL, GLU, X11 pieces, fontconfig,
# OpenMP), which CI's runner has and a bare image does not; certificates for the database's and the assistant's TLS.
RUN apt-get update && apt-get install -y --no-install-recommends calculix-ccx ca-certificates \
      libgl1 libglu1-mesa libgomp1 libfontconfig1 libxcursor1 libxfixes3 libxft2 libxinerama1 libxrender1 \
 && rm -rf /var/lib/apt/lists/*
COPY --from=ghcr.io/astral-sh/uv:0.13.0 /uv /uvx /usr/local/bin/
COPY --from=tectonic /usr/local/bin/tectonic /usr/local/bin/tectonic
COPY --from=calculix /opt/calculix-pardiso /opt/calculix-pardiso

# One managed Python 3.12 for the three environments, outside any home folder so the service user can read it. The service
# user owns /app: a coupon job writes its files under /app/.local/fea/ (fea/src/anisotropy_fea/paths.py), as on a laptop, or under
# /app/.local/fea-owners/<key>/ for a signed-in person (ADR-0106).
ENV UV_PYTHON_INSTALL_DIR=/opt/uv/python UV_PYTHON_PREFERENCE=only-managed UV_LINK_MODE=copy UV_COMPILE_BYTECODE=1
RUN uv python install 3.12 && useradd --create-home --uid 1001 app && mkdir /app && chown app:app /app
WORKDIR /app

# The reference search's embedding model (ADR-0178): its pinned files, fetched here by revision and checksum into a fixed folder, so a
# running container never downloads them; with ANISOTROPY_EMBEDDING_REQUIRED=1 the API does not start without them.
ENV ANISOTROPY_EMBEDDING_DIR=/opt/anisotropy/embedding ANISOTROPY_EMBEDDING_REQUIRED=1
COPY --chown=app:app api/embedding-model.json api/
COPY --chown=app:app scripts/fetch-embedding-model.py scripts/
RUN uv run --no-project python scripts/fetch-embedding-model.py

# The dependencies first, so a code change does not install them again: the three lockfiles, and the engine, which the
# api and fea projects depend on by path.
COPY --chown=app:app engine/ engine/
COPY --chown=app:app api/pyproject.toml api/uv.lock api/
COPY --chown=app:app fea/pyproject.toml fea/uv.lock fea/
USER app
RUN --mount=type=cache,target=/home/app/.cache/uv,uid=1001,gid=1001 \
    uv sync --locked --no-dev --project engine \
 && uv sync --locked --no-dev --no-install-project --project api \
 && uv sync --locked --extra mesh --no-install-project --project fea

# The code. .dockerignore keeps out .local/, node_modules/, out/, the website and every secret. The fea environment keeps its
# dev group: matplotlib draws the document's figures.
COPY --chown=app:app . .
RUN --mount=type=cache,target=/home/app/.cache/uv,uid=1001,gid=1001 \
    uv sync --locked --no-dev --project api && uv sync --locked --extra mesh --project fea

# CHOLMOD beside the locked packages, for the runs of hundreds of solves, a repair's plies and a part's followed to failure, and nothing
# else (ADR-0141 amendment 9, ADR-0205 amendment 13): `ANISOTROPY_FACTOR`, which a part's one solve reads, stays unset. The build stops here if it cannot be loaded, since a run would otherwise fall back to SuperLU without a word.
COPY --from=cholmod /wheels /tmp/wheels
RUN uv pip install --no-deps --python fea/.venv /tmp/wheels/*.whl
ENV ANISOTROPY_REPAIR_FACTOR=cholmod
RUN fea/.venv/bin/python -c "from anisotropy_fea.factoring import chosen; assert (chosen(), chosen(repairs=True)) == ('superlu', 'cholmod')"

# Nothing syncs at run time: `uv run` starts the environment it finds (the API starts the coupon tool with it, ADR-0050).
ENV UV_NO_SYNC=1 UV_FROZEN=1
# Tectonic's TeX packages and fonts, fetched once here into the service user's cache by building the public coupon's document,
# so a running container never downloads any. The coupon's files are removed again; the image carries no run.
RUN uv run --project fea python docker/warm-tectonic.py

# The commit the image was built from, for the run records (records.git_commit): there is no .git inside the image.
ARG GIT_COMMIT=""
ENV ANISOTROPY_GIT_COMMIT=${GIT_COMMIT}

EXPOSE 8080
CMD ["/app/api/.venv/bin/uvicorn", "anisotropy_api.main:app", "--host", "0.0.0.0", "--port", "8080"]

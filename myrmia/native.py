"""On-demand local GGUF evaluation with receipts at the llama_decode boundary."""

import ctypes as C
import hashlib
import hmac
import os
import platform
import secrets
import threading
from pathlib import Path

from .delivery import Llama, canonical, digest

WEIGHTS = "dde5aa3fc5ffc17176b5e8bdc82f587b24b2678c6c66101bf7da77af9f7ccdff"
BUILD = "llama.cpp-mac-arm64-apple-metal-advsimd-2.86.1"
LIBRARIES = {
    "libllama": "91c43780b578867026cb0d1ca8ca5cbaff4d27d2cc9d9402b126bd0d30308647",
    "libggml-base": "41c698e207630c235605c64236639805e0d0bf3eae8fc041e600d2df9a3197bb",
    "libggml-blas": "7132eefad555968cb98dd7b6b91353c4c2daea4b7c71084fc34c46272b0e9110",
    "libggml-cpu": "26059729c1b6c86947ecb81bd9d97f30ff475a3ae9dceadb5d2a662b8821d51a",
    "libggml-metal": "fd9b4f1d9d0826ee3b996269413ee2bb102be32c69849134cd03db7548beaef0",
    "libggml_llamacpp": "e9fce6b08f224d24c8aaaadccc760e1616922dc920caa5670cae1bfea247fe71",
}
P, Int, B, S = C.c_void_p, C.c_int32, C.c_bool, C.c_char_p
Ints = C.POINTER(Int)


def require(ok, problem):
    if not ok:
        raise ValueError(problem)


def checksum(path):
    h = hashlib.sha256()
    with path.open("rb") as f:
        for block in iter(lambda: f.read(1024**2), b""):
            h.update(block)
    return h.hexdigest()


class ModelParams(C.Structure):
    # The fixed offsets below are specific to BUILD. Never load an unknown ABI.
    _fields_ = [("devices", P), ("overrides", P), ("gpu", Int), ("rest", C.c_char * 60)]


class ContextParams(C.Structure):
    _fields_ = [
        ("context", Int),
        ("batch", Int),
        ("micro", Int),
        ("rest", C.c_char * 132),
        ("embed", B),
        ("offload", B),
        ("no_perf", B),
        ("op_offload", B),
        ("tail", C.c_char * 28),
    ]


class Batch(C.Structure):
    _fields_ = [
        ("n", Int),
        ("tokens", Ints),
        ("embeddings", P),
        ("pos", Ints),
        ("seq_count", Ints),
        ("seq", C.POINTER(Ints)),
        ("logits", P),
    ]


class Bindings:
    """Use the matching upstream ctypes declarations for the portable runtime."""

    def __init__(self, path):
        import sys

        sys.path.insert(0, path)
        from llama_cpp import llama_cpp

        self.api = llama_cpp
        self.fingerprint = checksum(Path(llama_cpp._lib._name))
        llama_cpp.llama_backend_init()

    def __getattr__(self, key):
        return getattr(self.api, "llama_" + key)

    def sampler_chain_init(self, no_perf):
        opts = self.api.llama_sampler_chain_default_params()
        opts.no_perf = no_perf
        return self.api.llama_sampler_chain_init(opts)


def library():
    if "MYRMIA_BINDINGS" in os.environ:
        return Bindings(os.environ["MYRMIA_BINDINGS"])

    folder = Path.home() / ".lmstudio/extensions/backends" / BUILD
    require(
        platform.system() == "Darwin" and platform.machine() == "arm64" and folder.is_dir(),
        "Pinned native Llama runtime unavailable",
    )
    for name, sha in LIBRARIES.items():
        require(checksum(folder / (name + ".dylib")) == sha, "Incompatible local Llama runtime")
    dll = C.CDLL(str(folder / "libllama.dylib"))

    def bind(name, result, *args):
        f = getattr(dll, "llama_" + name)
        f.argtypes = list(args)
        f.restype = result
        setattr(dll, name, f)

    bind("backend_init", None)
    bind("model_default_params", ModelParams)
    bind("context_default_params", ContextParams)
    bind("model_load_from_file", P, S, ModelParams)
    bind("model_get_vocab", P, P)
    bind("init_from_model", P, P, ContextParams)
    bind("set_n_threads", None, P, Int, Int)
    bind("n_ctx", Int, P)
    bind("n_batch", Int, P)
    bind("free", None, P)
    bind("model_free", None, P)
    bind("tokenize", Int, P, S, Int, Ints, Int, B, B)
    bind("token_to_piece", Int, P, Int, P, Int, Int, B)
    bind("vocab_is_eog", B, P, Int)
    bind("get_memory", P, P)
    bind("memory_clear", None, P, B)
    bind("memory_seq_pos_max", Int, P, Int)
    bind("batch_get_one", Batch, Ints, Int)
    bind("decode", Int, P, Batch)
    bind("synchronize", None, P)
    bind("sampler_chain_init", P, B)
    bind("sampler_chain_add", None, P, P)
    bind("sampler_init_grammar", P, P, S, S)
    bind("sampler_init_greedy", P)
    bind("sampler_sample", Int, P, P, Int)
    bind("sampler_free", None, P)
    dll.fingerprint = LIBRARIES
    dll.backend_init()
    return dll


class Runtime:
    """One set of immutable weights, with a private KV context for each active slot."""

    def __init__(self, context, slots, key):
        self.key = key
        self.slots = slots
        self.context = context
        path = Path(
            os.environ.get(
                "MYRMIA_GGUF", Path.home() / ".ollama/models/blobs" / ("sha256-" + WEIGHTS)
            )
        )
        require(
            path.is_file() and checksum(path) == WEIGHTS,
            "Need the pinned Llama 3.2 3B Instruct GGUF",
        )
        self.path = path
        self.stat = path.stat()
        self.lib = lib = library()
        params = lib.model_default_params()
        if isinstance(lib, Bindings):
            params.n_gpu_layers = 0
        else:
            params.gpu = 0
            devices = (P * 1)()
            params.devices = C.cast(devices, P)
        self.model = lib.model_load_from_file(os.fsencode(path), params)
        require(self.model, "Failed to load GGUF")
        self.vocab = lib.model_get_vocab(self.model)
        self.epoch = secrets.token_hex(16)
        threads = max(1, int(os.environ.get("MYRMIA_CPU_THREADS", "8")) // slots)
        require(threads <= 64, "Invalid thread budget")
        self.identity = digest(
            canonical(
                [WEIGHTS, lib.fingerprint, context, slots, threads, self.epoch, Llama.template]
            )
        )
        self.ctx = []
        self.locks = []
        try:
            for _ in range(slots):
                cfg = lib.context_default_params()
                if isinstance(lib, Bindings):
                    cfg.n_ctx = context
                    cfg.n_batch = cfg.n_ubatch = min(context, 256)
                    cfg.offload_kqv = False
                else:
                    cfg.context = context
                    cfg.batch = cfg.micro = min(context, 256)
                    cfg.offload = cfg.op_offload = False
                ctx = lib.init_from_model(self.model, cfg)
                require(ctx, "Insufficient native context")
                self.ctx.append(ctx)
                self.locks.append(threading.Lock())
                lib.set_n_threads(ctx, threads, threads)
                require(
                    lib.n_ctx(ctx) >= context and lib.n_batch(ctx) >= 256,
                    "Smaller context than requested",
                )
            self.check()
            require(
                self.encode(Llama.before, True) == [128000, 128006, 882, 128007, 271]
                and self.encode(Llama.after, True) == [128009, 128006, 78191, 128007, 271],
                "Unexpected tokenizer",
            )
        except BaseException:
            self.close()
            raise

    def check(self):
        st = self.path.stat()
        require(
            self.model
            and (st.st_ino, st.st_size, st.st_ctime_ns)
            == (self.stat.st_ino, self.stat.st_size, self.stat.st_ctime_ns),
            "Weights changed. Start a new reading.",
        )

    def close(self):
        for ctx in self.ctx:
            self.lib.free(ctx)
        self.ctx.clear()
        if self.model:
            self.lib.model_free(self.model)
            self.model = None

    def encode(self, text, special=False):
        raw = text.encode()
        ids = (Int * (len(raw) + 16))()
        n = self.lib.tokenize(self.vocab, raw, len(raw), ids, len(ids), False, special)
        require(
            n >= 0 and (special or all(0 <= t < 128000 for t in ids[:n])), "Tokenization failed"
        )
        return ids[:n]

    def decode(self, ids):
        buf = C.create_string_buffer(1024)
        pieces = bytearray()
        for t in ids:
            n = self.lib.token_to_piece(self.vocab, t, buf, len(buf), 0, True)
            require(0 <= n <= len(buf), "Invalid token piece")
            pieces.extend(buf.raw[:n])
        return pieces.decode()

    def prepare(self, text, limit):
        tokens = (
            self.encode(Llama.before, True) + self.encode(text) + self.encode(Llama.after, True)
        )
        require(self.decode(tokens) == Llama.before + text + Llama.after, "Lossy prompt")
        require(len(tokens) + limit + 8 <= self.context, "Request exceeds context")
        return tokens

    def _evaluate(self, ctx, ids, offset):
        # Retain the actual native batch until evaluation has completed.
        data = (Int * len(ids))(*ids)
        lib = self.lib
        batch = lib.batch_get_one(data, len(data))
        require(lib.decode(ctx, batch) == 0, "Native decode failed")
        lib.synchronize(ctx)
        n, received = (
            (batch.n_tokens, batch.token) if isinstance(lib, Bindings) else (batch.n, batch.tokens)
        )
        require(
            n == len(ids) and lib.memory_seq_pos_max(lib.get_memory(ctx), 0) == offset + n - 1,
            "Bad KV extent",
        )
        return received[:n]

    def infer(self, slot, request, permit=lambda: None):
        with self.locks[slot]:
            self.check()
            lib = self.lib
            ctx = self.ctx[slot]
            tokens = self.prepare(request["text"], request["limit"])
            mem = lib.get_memory(ctx)
            lib.memory_clear(mem, True)
            require(lib.memory_seq_pos_max(mem, 0) == -1, "Stale slot")
            actual = []
            for start in range(0, len(tokens), 256):
                permit()
                actual.extend(self._evaluate(ctx, tokens[start : start + 256], start))
            require(actual == tokens, "Evaluated token mismatch")
            chain = lib.sampler_chain_init(True)
            emitted = []
            try:
                if request.get("grammar"):
                    grammar = lib.sampler_init_grammar(
                        self.vocab, request["grammar"].encode(), b"root"
                    )
                    require(grammar, "Invalid grammar")
                    lib.sampler_chain_add(chain, grammar)
                lib.sampler_chain_add(chain, lib.sampler_init_greedy())
                for i in range(request["limit"]):
                    permit()
                    t = lib.sampler_sample(chain, ctx, -1)
                    if lib.vocab_is_eog(self.vocab, t):
                        break
                    require(0 <= t < 128000, "Unexpected control token")
                    emitted.append(t)
                    require(self._evaluate(ctx, [t], len(tokens) + i) == [t], "Decode drift")
                else:
                    raise ValueError("Output truncated")
            finally:
                lib.sampler_free(chain)
            self.check()
            answer = self.decode(emitted)
            proof = dict(
                backend=self.identity,
                epoch=self.epoch,
                slot=slot,
                request=digest(canonical(request)),
                tokens=actual,
                observed=digest(canonical(actual)),
                submitted=digest(canonical(tokens)),
                prefill=len(actual),
                generated=len(emitted) + 1,
                output=digest(answer.encode()),
            )
            proof["mac"] = hmac.digest(self.key, canonical(proof), "sha256").hex()
            return answer, proof

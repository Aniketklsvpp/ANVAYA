"""Local-first deterministic embedding adapters for approved knowledge chunks and queries."""

from __future__ import annotations

import asyncio
import logging
import math
import threading
from dataclasses import dataclass
from typing import Protocol
from urllib.parse import urlparse

import httpx
import numpy as np

from app.core.config import Settings, get_settings

logger = logging.getLogger("anvaya.knowledge.embeddings")

_LOOPBACK_HOSTS = {"127.0.0.1", "localhost", "::1"}
_SINGLETON_LOCK = threading.Lock()
_ONNX_RUNTIME_CACHE: dict[tuple[str, str], tuple[object, object]] = {}


class EmbeddingProviderError(RuntimeError):
    """Raised cleanly when local embeddings cannot be initialized or computed."""


@dataclass(frozen=True)
class EmbeddingResult:
    """Normalized dense vector produced by an explicit configured model version."""

    vector: list[float]
    model_id: str
    dimensions: int


class EmbeddingProviderPort(Protocol):
    """Port implemented by local ONNX, loopback Ollama, or test embedding providers."""

    @property
    def model_id(self) -> str: ...

    @property
    def dimensions(self) -> int: ...

    def is_available(self) -> bool: ...

    async def embed_documents(self, texts: list[str]) -> list[EmbeddingResult]: ...

    async def embed_query(self, query: str) -> EmbeddingResult: ...


def validate_embedding_vector(vector: list[float], expected_dimensions: int) -> list[float]:
    """Ensure finite non-zero L2-normalized embedding dimensions match expected version."""
    if len(vector) != expected_dimensions:
        raise EmbeddingProviderError(
            f"Embedding dimension mismatch: expected {expected_dimensions}, got {len(vector)}."
        )
    if any(not math.isfinite(val) for val in vector):
        raise EmbeddingProviderError("Embedding contains NaN or Inf values.")
    norm = math.sqrt(sum(v * v for v in vector))
    if norm <= 1e-12:
        raise EmbeddingProviderError("Embedding norm is zero; cannot normalize.")
    return [float(v / norm) for v in vector]


def _format_e5_text(model_id: str, text: str, *, is_query: bool) -> str:
    lowered = model_id.lower()
    if "e5" in lowered:
        prefix = "query: " if is_query else "passage: "
        return f"{prefix}{text.strip()}"
    return text.strip()


class LocalOnnxEmbeddingProvider:
    """CPU-compatible ONNX Runtime embedding provider (strictly offline unless setup ran)."""

    def __init__(
        self,
        *,
        model_id: str = "Xenova/multilingual-e5-small",
        onnx_filename: str = "onnx/model_int8.onnx",
        dimensions: int = 384,
        max_length: int = 256,
        timeout_seconds: float = 10.0,
        allow_remote_download: bool = False,
    ) -> None:
        self._model_id = model_id
        self._onnx_filename = onnx_filename
        self._dimensions = dimensions
        self._max_length = max_length
        self._timeout_seconds = timeout_seconds
        self._allow_remote_download = allow_remote_download

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def _load_cached_runtime(self) -> tuple[object, object]:
        cache_key = (self._model_id, self._onnx_filename)
        cached = _ONNX_RUNTIME_CACHE.get(cache_key)
        if cached is not None:
            return cached

        with _SINGLETON_LOCK:
            cached = _ONNX_RUNTIME_CACHE.get(cache_key)
            if cached is not None:
                return cached
            try:
                import onnxruntime as ort
                from huggingface_hub import hf_hub_download
                from tokenizers import Tokenizer
            except ImportError as exc:
                raise EmbeddingProviderError(
                    f"Missing ONNX embedding runtime dependencies: {exc}"
                ) from exc

            try:
                tok_path = hf_hub_download(
                    repo_id=self._model_id,
                    filename="tokenizer.json",
                    local_files_only=not self._allow_remote_download,
                )
                model_path = hf_hub_download(
                    repo_id=self._model_id,
                    filename=self._onnx_filename,
                    local_files_only=not self._allow_remote_download,
                )
            except Exception as exc:
                raise EmbeddingProviderError(
                    f"Local ONNX model '{self._model_id}' is not cached locally. "
                    "Run `python -m app.knowledge.cli download-model` first."
                ) from exc

            tokenizer = Tokenizer.from_file(tok_path)
            tokenizer.enable_padding(pad_id=0, pad_token="<pad>")
            tokenizer.enable_truncation(max_length=self._max_length)

            sess_opts = ort.SessionOptions()
            sess_opts.intra_op_num_threads = 2
            sess_opts.inter_op_num_threads = 1
            session = ort.InferenceSession(
                model_path,
                sess_options=sess_opts,
                providers=["CPUExecutionProvider"],
            )
            _ONNX_RUNTIME_CACHE[cache_key] = (tokenizer, session)
            return tokenizer, session

    def is_available(self) -> bool:
        try:
            self._load_cached_runtime()
            return True
        except EmbeddingProviderError:
            return False

    def _encode_batch_sync(self, texts: list[str], *, is_query: bool) -> list[EmbeddingResult]:
        if not texts:
            return []
        tokenizer, session = self._load_cached_runtime()
        formatted = [_format_e5_text(self._model_id, t, is_query=is_query) for t in texts]
        encoded = tokenizer.encode_batch(formatted)  # type: ignore[attr-defined]

        input_ids = np.asarray([e.ids for e in encoded], dtype=np.int64)
        attention_mask = np.asarray([e.attention_mask for e in encoded], dtype=np.int64)
        ort_inputs: dict[str, np.ndarray] = {
            "input_ids": input_ids,
            "attention_mask": attention_mask,
        }
        input_names = {inp.name for inp in session.get_inputs()}  # type: ignore[attr-defined]
        if "token_type_ids" in input_names:
            ort_inputs["token_type_ids"] = np.zeros_like(input_ids, dtype=np.int64)

        outputs = session.run(None, ort_inputs)  # type: ignore[attr-defined]
        token_embeddings = outputs[0]
        if token_embeddings.ndim == 2:
            pooled = token_embeddings
        else:
            mask_expanded = np.expand_dims(attention_mask, axis=-1).astype(np.float32)
            summed = np.sum(token_embeddings.astype(np.float32) * mask_expanded, axis=1)
            counts = np.clip(np.sum(mask_expanded, axis=1), a_min=1e-9, a_max=None)
            pooled = summed / counts

        results: list[EmbeddingResult] = []
        for row in pooled:
            normalized = validate_embedding_vector(row.astype(float).tolist(), self._dimensions)
            results.append(
                EmbeddingResult(
                    vector=normalized,
                    model_id=self._model_id,
                    dimensions=self._dimensions,
                )
            )
        return results

    async def embed_documents(self, texts: list[str], *, batch_size: int = 16) -> list[EmbeddingResult]:
        if not texts:
            return []
        all_results: list[EmbeddingResult] = []
        for start in range(0, len(texts), batch_size):
            batch = texts[start : start + batch_size]
            try:
                res = await asyncio.wait_for(
                    asyncio.to_thread(self._encode_batch_sync, batch, is_query=False),
                    timeout=self._timeout_seconds,
                )
            except TimeoutError as exc:
                raise EmbeddingProviderError("Local ONNX document embedding timed out.") from exc
            all_results.extend(res)
        return all_results

    async def embed_query(self, query: str) -> EmbeddingResult:
        try:
            res = await asyncio.wait_for(
                asyncio.to_thread(self._encode_batch_sync, [query], is_query=True),
                timeout=self._timeout_seconds,
            )
        except TimeoutError as exc:
            raise EmbeddingProviderError("Local ONNX query embedding timed out.") from exc
        if not res:
            raise EmbeddingProviderError("Empty embedding output for query.")
        return res[0]


class OllamaEmbeddingProvider:
    """Loopback-only Ollama `/api/embed` provider for local CPU/GPU embedding models."""

    def __init__(
        self,
        *,
        base_url: str = "http://127.0.0.1:11434",
        model_id: str = "nomic-embed-text",
        dimensions: int = 768,
        timeout_seconds: float = 10.0,
    ) -> None:
        parsed = urlparse(base_url)
        if (parsed.hostname or "").lower() not in _LOOPBACK_HOSTS:
            raise EmbeddingProviderError(
                "OllamaEmbeddingProvider requires a loopback host (127.0.0.1 or localhost)."
            )
        self._base_url = base_url.rstrip("/")
        self._model_id = model_id
        self._dimensions = dimensions
        self._timeout_seconds = timeout_seconds

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def is_available(self) -> bool:
        try:
            with httpx.Client(timeout=2.0) as client:
                resp = client.get(f"{self._base_url}/api/tags")
                if resp.status_code != 200:
                    return False
                models = resp.json().get("models", [])
                return any(
                    str(m.get("name", "")).split(":")[0] == self._model_id.split(":")[0]
                    or str(m.get("name", "")) == self._model_id
                    for m in models
                )
        except (httpx.HTTPError, ValueError, OSError):
            return False

    async def embed_documents(self, texts: list[str]) -> list[EmbeddingResult]:
        if not texts:
            return []
        try:
            async with httpx.AsyncClient(timeout=self._timeout_seconds) as client:
                resp = await client.post(
                    f"{self._base_url}/api/embed",
                    json={"model": self._model_id, "input": texts},
                )
        except (httpx.HTTPError, TimeoutError) as exc:
            raise EmbeddingProviderError(f"Ollama embedding request failed: {exc}") from exc
        if resp.status_code != 200:
            raise EmbeddingProviderError(f"Ollama embedding error HTTP {resp.status_code}.")
        raw_vecs = resp.json().get("embeddings") or []
        return [
            EmbeddingResult(
                vector=validate_embedding_vector([float(x) for x in vec], self._dimensions),
                model_id=self._model_id,
                dimensions=self._dimensions,
            )
            for vec in raw_vecs
        ]

    async def embed_query(self, query: str) -> EmbeddingResult:
        res = await self.embed_documents([query])
        if not res:
            raise EmbeddingProviderError("Ollama returned no embeddings.")
        return res[0]


class DisabledEmbeddingProvider:
    """Explicit no-op provider used when vector embeddings are intentionally disabled."""

    def __init__(self, *, model_id: str = "disabled", dimensions: int = 384) -> None:
        self._model_id = model_id
        self._dimensions = dimensions

    @property
    def model_id(self) -> str:
        return self._model_id

    @property
    def dimensions(self) -> int:
        return self._dimensions

    def is_available(self) -> bool:
        return False

    async def embed_documents(self, texts: list[str]) -> list[EmbeddingResult]:
        raise EmbeddingProviderError("Embeddings are disabled by configuration.")

    async def embed_query(self, query: str) -> EmbeddingResult:
        raise EmbeddingProviderError("Embeddings are disabled by configuration.")


def build_embedding_provider(settings: Settings | None = None) -> EmbeddingProviderPort:
    """Construct the configured local-first embedding adapter without remote startup side effects."""
    cfg = settings or get_settings()
    mode = cfg.embedding_provider.strip().lower()
    if mode == "disabled":
        return DisabledEmbeddingProvider(
            model_id=cfg.embedding_model_id,
            dimensions=cfg.embedding_dimensions,
        )
    if mode == "ollama":
        return OllamaEmbeddingProvider(
            base_url=cfg.local_llm_base_url,
            model_id=cfg.embedding_model_id,
            dimensions=cfg.embedding_dimensions,
            timeout_seconds=cfg.embedding_timeout_seconds,
        )
    return LocalOnnxEmbeddingProvider(
        model_id=cfg.embedding_model_id,
        onnx_filename=cfg.embedding_onnx_filename,
        dimensions=cfg.embedding_dimensions,
        max_length=cfg.embedding_max_length,
        timeout_seconds=cfg.embedding_timeout_seconds,
        allow_remote_download=cfg.embedding_allow_remote_download,
    )

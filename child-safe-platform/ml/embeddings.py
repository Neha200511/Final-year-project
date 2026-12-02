"""
ONNX-based Sentence Embedder for Child Safety Classification.

Uses quantized `all-MiniLM-L6-v2` (~23 MB ONNX, 384-dim dense embeddings)
via ONNX Runtime + Hugging Face `tokenizers` so inference requires no PyTorch
dependency, fits comfortably within 512 MB RAM tiers, and runs in ~2-5 ms on CPU.

Usage to download/verify model files:
    python -m ml.embeddings
"""

import os
import shutil
import logging
from typing import Iterable, Optional

import numpy as np
from sklearn.base import BaseEstimator, TransformerMixin

logger = logging.getLogger(__name__)

HF_MODEL_ID = "sentence-transformers/all-MiniLM-L6-v2"
DEFAULT_EMBEDDER_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "model", "embedder_onnx"
)
EMBEDDING_DIM = 384


def ensure_embedder_files(model_dir: Optional[str] = None) -> str:
    """
    Ensure the quantized ONNX embedder and tokenizer files exist locally
    and match HF_MODEL_ID. Downloads them from Hugging Face Hub if missing/stale.
    """
    target_dir = model_dir or DEFAULT_EMBEDDER_DIR
    os.makedirs(target_dir, exist_ok=True)

    marker_path = os.path.join(target_dir, "model_id.txt")
    onnx_candidates = ("model_quint8_avx2.onnx", "model_quantized.onnx", "model.onnx")
    has_onnx = any(os.path.exists(os.path.join(target_dir, f)) for f in onnx_candidates)
    has_tokenizer = os.path.exists(os.path.join(target_dir, "tokenizer.json"))
    marker_matches = (
        os.path.exists(marker_path)
        and open(marker_path, "r", encoding="utf-8").read().strip() == HF_MODEL_ID
    )

    if has_onnx and has_tokenizer and marker_matches:
        return target_dir

    try:
        from huggingface_hub import hf_hub_download
    except ImportError as exc:
        if has_onnx and has_tokenizer:
            return target_dir
        raise FileNotFoundError(
            f"ONNX embedder files missing in {target_dir} and huggingface-hub is not installed."
        ) from exc

    logger.info("Downloading quantized ONNX embedder (%s) to %s...", HF_MODEL_ID, target_dir)
    files_to_fetch = [
        "onnx/model_quint8_avx2.onnx",
        "tokenizer.json",
        "tokenizer_config.json",
    ]
    for repo_file in files_to_fetch:
        cached_path = hf_hub_download(HF_MODEL_ID, repo_file)
        shutil.copy2(cached_path, os.path.join(target_dir, os.path.basename(repo_file)))

    with open(marker_path, "w", encoding="utf-8") as f:
        f.write(HF_MODEL_ID + "\n")

    return target_dir


class OnnxSentenceEmbedder(BaseEstimator, TransformerMixin):
    """Scikit-learn transformer producing L2-normalized 384-d sentence embeddings via ONNX Runtime."""

    def __init__(
        self,
        model_dir: Optional[str] = None,
        max_length: int = 128,
        batch_size: int = 64,
        num_threads: int = 4,
    ):
        self.model_dir = model_dir
        self.max_length = max_length
        self.batch_size = batch_size
        self.num_threads = num_threads
        self._session = None
        self._tokenizer = None
        self._input_names = None

    def _resolve_model_dir(self) -> str:
        return self.model_dir or DEFAULT_EMBEDDER_DIR

    def _resolve_onnx_path(self, model_dir: str) -> str:
        for fname in ("model_quint8_avx2.onnx", "model_quantized.onnx", "model.onnx"):
            candidate = os.path.join(model_dir, fname)
            if os.path.exists(candidate):
                return candidate
        ensure_embedder_files(model_dir)
        for fname in ("model_quint8_avx2.onnx", "model_quantized.onnx", "model.onnx"):
            candidate = os.path.join(model_dir, fname)
            if os.path.exists(candidate):
                return candidate
        raise FileNotFoundError(f"No ONNX model file found in {model_dir}")

    def warmup(self) -> None:
        """Eagerly load ONNX session and tokenizer (called at startup)."""
        if self._session is not None and self._tokenizer is not None:
            return

        import onnxruntime as ort
        from tokenizers import Tokenizer

        model_dir = self._resolve_model_dir()
        onnx_path = self._resolve_onnx_path(model_dir)
        tokenizer_path = os.path.join(model_dir, "tokenizer.json")
        if not os.path.exists(tokenizer_path):
            ensure_embedder_files(model_dir)

        sess_opts = ort.SessionOptions()
        sess_opts.intra_op_num_threads = min(self.num_threads, os.cpu_count() or self.num_threads)
        sess_opts.inter_op_num_threads = 1
        sess_opts.enable_mem_pattern = True
        sess_opts.enable_cpu_mem_arena = True
        sess_opts.graph_optimization_level = ort.GraphOptimizationLevel.ORT_ENABLE_ALL

        self._session = ort.InferenceSession(
            onnx_path, sess_options=sess_opts, providers=["CPUExecutionProvider"]
        )
        self._input_names = {inp.name for inp in self._session.get_inputs()}

        tok = Tokenizer.from_file(tokenizer_path)
        tok.enable_truncation(max_length=self.max_length)
        pad_id = tok.token_to_id("<pad>")
        if pad_id is not None:
            tok.enable_padding(pad_id=pad_id, pad_token="<pad>")
        else:
            tok.enable_padding()
        self._tokenizer = tok

    def fit(self, X: Iterable[str], y=None):
        """Stateless transformer; returns self."""
        return self

    def transform(self, X: Iterable[str]) -> np.ndarray:
        """Encode texts into L2-normalized float32 embeddings of shape (N, 384)."""
        texts = [str(t) if t is not None else "" for t in X]
        if not texts:
            return np.zeros((0, EMBEDDING_DIM), dtype=np.float32)

        self.warmup()

        all_embeddings = []
        for start in range(0, len(texts), self.batch_size):
            batch = texts[start : start + self.batch_size]
            encs = self._tokenizer.encode_batch(batch)

            input_ids = np.array([e.ids for e in encs], dtype=np.int64)
            attention_mask = np.array([e.attention_mask for e in encs], dtype=np.int64)

            feeds = {
                "input_ids": input_ids,
                "attention_mask": attention_mask,
            }
            if "token_type_ids" in self._input_names:
                feeds["token_type_ids"] = np.array([e.type_ids for e in encs], dtype=np.int64)

            token_embeddings = self._session.run(None, feeds)[0]

            # Mean pooling masked by attention_mask
            mask = attention_mask[..., None].astype(np.float32)
            summed = (token_embeddings * mask).sum(axis=1)
            counts = np.clip(mask.sum(axis=1), 1e-9, None)
            pooled = summed / counts

            # L2 normalization
            norms = np.linalg.norm(pooled, axis=1, keepdims=True)
            normalized = pooled / np.clip(norms, 1e-9, None)
            all_embeddings.append(normalized.astype(np.float32))

        return np.vstack(all_embeddings)

    def __getstate__(self):
        state = self.__dict__.copy()
        state["_session"] = None
        state["_tokenizer"] = None
        state["_input_names"] = None
        return state

    def __setstate__(self, state):
        self.__dict__.update(state)
        self._session = None
        self._tokenizer = None
        self._input_names = None


if __name__ == "__main__":
    logging.basicConfig(level=logging.INFO)
    path = ensure_embedder_files()
    embedder = OnnxSentenceEmbedder(model_dir=path)
    vecs = embedder.transform(["Hello, how are you?", "I will hurt you if you tell anyone"])
    print(f"Embedder ready at {path}. Sample shape: {vecs.shape}")

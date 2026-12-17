"""Model C: PyTorch Temporal Transformer with Market Regime & Multi-Horizon Projection."""

from typing import List, Tuple
import joblib
import numpy as np
import pandas as pd
from sklearn.linear_model import LogisticRegression, Ridge

try:
    import torch
    import torch.nn as nn
    from torch.utils.data import DataLoader, TensorDataset

    TORCH_AVAILABLE = True
except ImportError:  # pragma: no cover - slim serverless fallback
    torch = None  # type: ignore
    nn = None  # type: ignore
    DataLoader = None  # type: ignore
    TensorDataset = None  # type: ignore
    TORCH_AVAILABLE = False

from app.indicators.features import FEATURE_COLUMNS


if TORCH_AVAILABLE:
    class _TemporalTransformerNet(nn.Module):
        def __init__(
            self,
            input_dim: int,
            d_model: int = 48,
            nhead: int = 4,
            num_layers: int = 2,
            seq_len: int = 20,
            dropout: float = 0.15,
        ) -> None:
            super().__init__()
            self.proj = nn.Linear(input_dim, d_model)
            self.pos_emb = nn.Parameter(torch.randn(1, seq_len, d_model) * 0.02)
            enc_layer = nn.TransformerEncoderLayer(
                d_model=d_model,
                nhead=nhead,
                dim_feedforward=96,
                dropout=dropout,
                activation="gelu",
                batch_first=True,
            )
            self.encoder = nn.TransformerEncoder(enc_layer, num_layers=num_layers)
            self.norm = nn.LayerNorm(d_model)
            self.dir_head = nn.Linear(d_model, 1)
            self.ret_head = nn.Linear(d_model, 1)
            self.regime_head = nn.Linear(d_model, 3)  # 0: Bear/High-Vol, 1: Sideways, 2: Bull/Trend

        def forward(self, x: "torch.Tensor") -> Tuple["torch.Tensor", "torch.Tensor", "torch.Tensor"]:
            seq_len = x.size(1)
            h = self.proj(x) + self.pos_emb[:, :seq_len, :]
            # Causal attention mask so position t only attends to <= t
            mask = torch.triu(torch.ones(seq_len, seq_len, device=x.device), diagonal=1).bool()
            h = self.encoder(h, mask=mask)
            last = self.norm(h[:, -1, :])
            return (
                self.dir_head(last).squeeze(-1),
                self.ret_head(last).squeeze(-1),
                self.regime_head(last),
            )
else:  # pragma: no cover
    _TemporalTransformerNet = None  # type: ignore


class TransformerPredictor:
    REGIME_LABELS = ("BEAR_VOLATILE", "SIDEWAYS_RANGE", "BULL_TREND")

    def __init__(
        self,
        feature_cols: List[str] | None = None,
        seq_len: int = 20,
        epochs: int = 16,
        batch_size: int = 32,
        lr: float = 1e-3,
        seed: int = 42,
    ) -> None:
        self.feature_cols = feature_cols or FEATURE_COLUMNS
        self.seq_len = seq_len
        self.epochs = epochs
        self.batch_size = batch_size
        self.lr = lr
        self.seed = seed
        self.mean_: np.ndarray | None = None
        self.std_: np.ndarray | None = None
        self.net: _TemporalTransformerNet | None = None
        self.is_fitted = False

    def _build_seqs(
        self,
        normed: np.ndarray,
        y_dir: np.ndarray | None = None,
        y_ret: np.ndarray | None = None,
    ) -> Tuple[np.ndarray, np.ndarray | None, np.ndarray | None, np.ndarray | None]:
        n = len(normed)
        seqs, dirs, rets, regimes = [], [], [], []
        for i in range(self.seq_len - 1, n):
            seqs.append(normed[i - self.seq_len + 1 : i + 1])
            if y_dir is not None and y_ret is not None:
                dirs.append(y_dir[i])
                rets.append(y_ret[i])
                r = float(y_ret[i])
                regimes.append(2 if r > 0.004 else (0 if r < -0.004 else 1))
        return (
            np.asarray(seqs, dtype=np.float32),
            np.asarray(dirs, dtype=np.float32) if y_dir is not None else None,
            np.asarray(rets, dtype=np.float32) if y_ret is not None else None,
            np.asarray(regimes, dtype=np.int64) if y_ret is not None else None,
        )

    def fit(self, X_train: pd.DataFrame, y_dir_train: pd.Series, y_ret_train: pd.Series) -> None:
        raw = X_train[self.feature_cols].values.astype(np.float32)
        self.mean_ = raw.mean(axis=0)
        self.std_ = np.where(raw.std(axis=0) < 1e-6, 1.0, raw.std(axis=0))
        normed = np.clip((raw - self.mean_) / self.std_, -5.0, 5.0)

        if not TORCH_AVAILABLE:  # pragma: no cover - slim serverless fallback
            clf = LogisticRegression(max_iter=300, C=0.5, random_state=self.seed)
            reg = Ridge(alpha=5.0)
            clf.fit(normed, y_dir_train.values.astype(int))
            reg.fit(normed, y_ret_train.values.astype(float))
            self.net = {"clf": clf, "reg": reg}  # type: ignore[assignment]
            self.is_fitted = True
            return

        torch.manual_seed(self.seed)
        seqs, dirs, rets, regimes = self._build_seqs(normed, y_dir_train.values, y_ret_train.values)
        ds = TensorDataset(
            torch.from_numpy(seqs),
            torch.from_numpy(dirs),
            torch.from_numpy(rets),
            torch.from_numpy(regimes),
        )
        loader = DataLoader(ds, batch_size=self.batch_size, shuffle=False)

        self.net = _TemporalTransformerNet(input_dim=len(self.feature_cols), seq_len=self.seq_len)
        optimizer = torch.optim.AdamW(self.net.parameters(), lr=self.lr, weight_decay=1e-4)
        bce = nn.BCEWithLogitsLoss()
        huber = nn.HuberLoss(delta=0.02)
        ce = nn.CrossEntropyLoss()

        self.net.train()
        for _ in range(self.epochs):
            for bx, bd, br, breg in loader:
                optimizer.zero_grad()
                logit, pred_ret, reg_logits = self.net(bx)
                loss = bce(logit, bd) + 5.0 * huber(pred_ret, br) + 0.25 * ce(reg_logits, breg)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.net.parameters(), 1.0)
                optimizer.step()
        self.is_fitted = True

    def predict_with_regime(self, X: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray, List[str]]:
        if not self.is_fitted or self.net is None or self.mean_ is None or self.std_ is None:
            raise RuntimeError("TransformerPredictor is not fitted.")

        raw = X[self.feature_cols].values.astype(np.float32)
        normed = np.clip((raw - self.mean_) / self.std_, -5.0, 5.0)

        if not TORCH_AVAILABLE or isinstance(self.net, dict):  # pragma: no cover
            probs = self.net["clf"].predict_proba(normed)[:, 1]  # type: ignore[index]
            rets_np = self.net["reg"].predict(normed)  # type: ignore[index]
            regimes = [
                "BULL_TREND" if r > 0.004 else ("BEAR_VOLATILE" if r < -0.004 else "SIDEWAYS_RANGE")
                for r in rets_np
            ]
            return np.clip(probs, 0.01, 0.99), np.clip(rets_np, -0.25, 0.25), regimes

        if len(normed) < self.seq_len:
            pad = np.repeat(normed[:1], self.seq_len - len(normed), axis=0)
            normed = np.vstack([pad, normed])

        seqs, _, _, _ = self._build_seqs(normed)
        self.net.eval()
        with torch.no_grad():
            logits, rets, reg_logits = self.net(torch.from_numpy(seqs))
            probs = torch.sigmoid(logits).numpy()
            rets_np = rets.numpy()
            reg_idx = torch.argmax(reg_logits, dim=-1).numpy()

        regimes = [self.REGIME_LABELS[int(i)] for i in reg_idx]
        if len(probs) < len(X):
            pad_n = len(X) - len(probs)
            probs = np.concatenate([np.full(pad_n, 0.5), probs])
            rets_np = np.concatenate([np.zeros(pad_n), rets_np])
            regimes = ["SIDEWAYS_RANGE"] * pad_n + regimes
        return np.clip(probs, 0.01, 0.99), np.clip(rets_np, -0.25, 0.25), regimes

    def predict(self, X: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        probs, rets, _ = self.predict_with_regime(X)
        return probs, rets

    def save(self, path: str) -> None:
        if not TORCH_AVAILABLE or isinstance(self.net, dict):  # pragma: no cover
            joblib.dump(
                {
                    "fallback": self.net,
                    "mean": self.mean_,
                    "std": self.std_,
                    "feature_cols": self.feature_cols,
                    "seq_len": self.seq_len,
                },
                path,
            )
            return
        torch.save(
            {
                "state_dict": self.net.state_dict() if self.net else None,
                "mean": self.mean_,
                "std": self.std_,
                "feature_cols": self.feature_cols,
                "seq_len": self.seq_len,
            },
            path,
        )

    @classmethod
    def load(cls, path: str) -> "TransformerPredictor":
        if not TORCH_AVAILABLE:  # pragma: no cover
            ckpt = joblib.load(path)
            obj = cls(feature_cols=ckpt["feature_cols"], seq_len=ckpt["seq_len"])
            obj.mean_ = ckpt["mean"]
            obj.std_ = ckpt["std"]
            obj.net = ckpt["fallback"]
            obj.is_fitted = True
            return obj
        ckpt = torch.load(path, map_location="cpu", weights_only=False)
        obj = cls(feature_cols=ckpt["feature_cols"], seq_len=ckpt["seq_len"])
        obj.mean_ = ckpt["mean"]
        obj.std_ = ckpt["std"]
        obj.net = _TemporalTransformerNet(input_dim=len(obj.feature_cols), seq_len=obj.seq_len)
        obj.net.load_state_dict(ckpt["state_dict"])
        obj.net.eval()
        obj.is_fitted = True
        return obj

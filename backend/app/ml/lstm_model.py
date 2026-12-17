"""Model B: PyTorch LSTM/GRU Sequential Time-Series Predictor."""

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
    class _SequentialNet(nn.Module):
        def __init__(self, input_dim: int, hidden_dim: int = 48, num_layers: int = 2, dropout: float = 0.2) -> None:
            super().__init__()
            self.norm = nn.LayerNorm(input_dim)
            self.gru = nn.GRU(
                input_size=input_dim,
                hidden_size=hidden_dim,
                num_layers=num_layers,
                batch_first=True,
                dropout=dropout if num_layers > 1 else 0.0,
            )
            self.head = nn.Sequential(
                nn.Linear(hidden_dim, 32),
                nn.GELU(),
                nn.Dropout(dropout),
            )
            self.dir_out = nn.Linear(32, 1)
            self.ret_out = nn.Linear(32, 1)

        def forward(self, x: "torch.Tensor") -> Tuple["torch.Tensor", "torch.Tensor"]:
            x = self.norm(x)
            out, _ = self.gru(x)
            last = out[:, -1, :]
            h = self.head(last)
            return self.dir_out(h).squeeze(-1), self.ret_out(h).squeeze(-1)
else:  # pragma: no cover
    _SequentialNet = None  # type: ignore


class LSTMSequencePredictor:
    def __init__(
        self,
        feature_cols: List[str] | None = None,
        seq_len: int = 20,
        epochs: int = 18,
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
        self.net: _SequentialNet | None = None
        self.is_fitted = False

    def _make_sequences(
        self,
        X_arr: np.ndarray,
        y_dir: np.ndarray | None = None,
        y_ret: np.ndarray | None = None,
    ) -> Tuple[np.ndarray, np.ndarray | None, np.ndarray | None]:
        n = len(X_arr)
        if n < self.seq_len:
            raise ValueError(f"Need at least {self.seq_len} rows to construct sequences, got {n}")
        seqs = []
        dirs = []
        rets = []
        for i in range(self.seq_len - 1, n):
            seqs.append(X_arr[i - self.seq_len + 1 : i + 1])
            if y_dir is not None and y_ret is not None:
                dirs.append(y_dir[i])
                rets.append(y_ret[i])
        return (
            np.asarray(seqs, dtype=np.float32),
            np.asarray(dirs, dtype=np.float32) if y_dir is not None else None,
            np.asarray(rets, dtype=np.float32) if y_ret is not None else None,
        )

    def fit(self, X_train: pd.DataFrame, y_dir_train: pd.Series, y_ret_train: pd.Series) -> None:
        np.random.seed(self.seed)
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
        seqs, dirs, rets = self._make_sequences(normed, y_dir_train.values, y_ret_train.values)
        ds = TensorDataset(torch.from_numpy(seqs), torch.from_numpy(dirs), torch.from_numpy(rets))
        loader = DataLoader(ds, batch_size=self.batch_size, shuffle=False)

        self.net = _SequentialNet(input_dim=len(self.feature_cols))
        optimizer = torch.optim.AdamW(self.net.parameters(), lr=self.lr, weight_decay=1e-4)
        bce = nn.BCEWithLogitsLoss()
        huber = nn.HuberLoss(delta=0.02)

        self.net.train()
        for _ in range(self.epochs):
            for bx, bd, br in loader:
                optimizer.zero_grad()
                logit, pred_ret = self.net(bx)
                loss = bce(logit, bd) + 5.0 * huber(pred_ret, br)
                loss.backward()
                torch.nn.utils.clip_grad_norm_(self.net.parameters(), 1.0)
                optimizer.step()
        self.is_fitted = True

    def predict(self, X: pd.DataFrame) -> Tuple[np.ndarray, np.ndarray]:
        if not self.is_fitted or self.net is None or self.mean_ is None or self.std_ is None:
            raise RuntimeError("LSTMSequencePredictor is not fitted.")

        raw = X[self.feature_cols].values.astype(np.float32)
        normed = np.clip((raw - self.mean_) / self.std_, -5.0, 5.0)

        if not TORCH_AVAILABLE or isinstance(self.net, dict):  # pragma: no cover
            probs = self.net["clf"].predict_proba(normed)[:, 1]  # type: ignore[index]
            rets_np = self.net["reg"].predict(normed)  # type: ignore[index]
            return np.clip(probs, 0.01, 0.99), np.clip(rets_np, -0.25, 0.25)

        if len(normed) < self.seq_len:
            pad = np.repeat(normed[:1], self.seq_len - len(normed), axis=0)
            normed = np.vstack([pad, normed])

        seqs, _, _ = self._make_sequences(normed)
        self.net.eval()
        with torch.no_grad():
            logits, rets = self.net(torch.from_numpy(seqs))
            probs = torch.sigmoid(logits).numpy()
            rets_np = rets.numpy()

        # Align length with X by padding initial seq_len - 1 entries if needed
        if len(probs) < len(X):
            pad_n = len(X) - len(probs)
            probs = np.concatenate([np.full(pad_n, 0.5), probs])
            rets_np = np.concatenate([np.zeros(pad_n), rets_np])
        return np.clip(probs, 0.01, 0.99), np.clip(rets_np, -0.25, 0.25)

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
    def load(cls, path: str) -> "LSTMSequencePredictor":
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
        obj.net = _SequentialNet(input_dim=len(obj.feature_cols))
        obj.net.load_state_dict(ckpt["state_dict"])
        obj.net.eval()
        obj.is_fitted = True
        return obj

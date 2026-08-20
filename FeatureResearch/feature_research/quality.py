"""데이터 소스별 품질·실패 기록."""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path

import pandas as pd


@dataclass
class DataQualityLog:
    rows: list[dict[str, object]] = field(default_factory=list)

    def add(
        self,
        source: str,
        status: str,
        rows: int = 0,
        first_date: object = "",
        last_date: object = "",
        message: str = "",
    ) -> None:
        self.rows.append(
            {
                "source": source,
                "status": status,
                "rows": rows,
                "first_date": str(first_date) if first_date != "" else "",
                "last_date": str(last_date) if last_date != "" else "",
                "message": message,
            }
        )

    def success(self, source: str, data: pd.DataFrame, message: str = "") -> None:
        dates = pd.to_datetime(data.index if data.index.name else data.get("date"))
        self.add(
            source,
            "ok",
            len(data),
            dates.min() if len(dates) else "",
            dates.max() if len(dates) else "",
            message,
        )

    def failure(self, source: str, error: Exception | str) -> None:
        self.add(source, "failed", message=str(error))

    def skipped(self, source: str, message: str) -> None:
        self.add(source, "skipped", message=message)

    def to_frame(self) -> pd.DataFrame:
        return pd.DataFrame(self.rows)

    def save(self, path: Path) -> None:
        path.parent.mkdir(parents=True, exist_ok=True)
        self.to_frame().to_csv(path, index=False)

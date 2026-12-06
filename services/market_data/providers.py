"""Provider boundary and strict CSV adapter. Never repairs, sorts, or imputes data."""

import csv
import io
from collections.abc import Iterator
from datetime import timedelta
from typing import Protocol

from pydantic import ValidationError

from services.market_data.schemas import OHLC, TIMEFRAMES, Candle, Manifest, Tick

MAX_FILE_BYTES = 25 * 1024 * 1024
MAX_ROWS = 100_000


class ProviderError(ValueError):
    def __init__(self, code: str, row: int | None = None) -> None:
        self.code, self.row = code, row
        super().__init__(code)


class HistoricalProvider(Protocol):
    def observations(self, raw: bytes, manifest: Manifest) -> Iterator[Candle | Tick]: ...


class CSVProvider:
    def observations(self, raw: bytes, manifest: Manifest) -> Iterator[Candle | Tick]:
        if len(raw) > MAX_FILE_BYTES:
            raise ProviderError("FILE_SIZE_LIMIT")
        if manifest.kind == "TICKS":
            expected = {"observed_at", "available_at", "bid", "ask"}
        else:
            prefixes = ["bid_", "ask_"] if manifest.price_basis == "BID_ASK" else [""]
            expected = {"opened_at", "available_at", "completed"} | {
                f"{p}{n}" for p in prefixes for n in ("open", "high", "low", "close")
            }
        try:
            reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig")), strict=True)
            if (
                reader.fieldnames is None
                or len(reader.fieldnames) != len(set(reader.fieldnames))
                or set(reader.fieldnames) != expected
            ):
                raise ProviderError("CSV_HEADERS_INVALID")
            for index, row in enumerate(reader, 2):
                if index - 1 > MAX_ROWS:
                    raise ProviderError("ROW_LIMIT", index)
                if set(row) != expected or any(
                    value is None or not value.strip() for value in row.values()
                ):
                    raise ProviderError("CSV_MISSING_OR_EXTRA_VALUES", index)
                try:
                    if manifest.kind == "TICKS":
                        yield Tick.model_validate(row)
                    else:
                        if row["completed"] not in {"true", "false"}:
                            raise ProviderError("COMPLETION_FLAG_INVALID", index)
                        # Parsing timestamps through the validated row model preserves UTC requirements.
                        from datetime import datetime

                        opened = datetime.fromisoformat(row["opened_at"])
                        duration = timedelta(seconds=TIMEFRAMES[manifest.timeframe or "M1"])
                        prices: dict[str, OHLC] = {}
                        bases = (
                            ("bid", "ask")
                            if manifest.price_basis == "BID_ASK"
                            else (manifest.price_basis.lower(),)
                        )
                        for basis in bases:
                            prefix = basis + "_" if manifest.price_basis == "BID_ASK" else ""
                            prices[basis] = OHLC.model_validate(
                                {
                                    name: row[prefix + name]
                                    for name in ("open", "high", "low", "close")
                                }
                            )
                        yield Candle.model_validate(
                            {
                                "opened_at": opened,
                                "closed_at": opened + duration,
                                "available_at": row["available_at"],
                                "completed": row["completed"] == "true",
                                **prices,
                            }
                        )
                except (ValidationError, ValueError, OverflowError) as exc:
                    if isinstance(exc, ProviderError):
                        raise
                    raise ProviderError("OBSERVATION_INVALID", index) from None
        except (UnicodeDecodeError, csv.Error):
            raise ProviderError("CSV_ENCODING_OR_FORMAT_INVALID") from None

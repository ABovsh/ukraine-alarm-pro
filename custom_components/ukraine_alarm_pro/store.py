"""A Store whose save reports a failed write."""

from __future__ import annotations

from typing import Any

from homeassistant.exceptions import HomeAssistantError
from homeassistant.helpers.storage import Store


class StoreWriteFailed(HomeAssistantError):
    """The data did not reach the disk."""


class CheckedStore(Store):
    """`Store.async_save` that raises when the write failed.

    Home Assistant logs a WriteError or a serialization error and returns
    normally, so a caller that marks its data saved after the await would
    trust a write that never happened and skip the retry.
    """

    _write_error: BaseException | None = None

    async def _async_write_data(self, *args: Any) -> None:
        # The arguments differ between Home Assistant versions (path, data / data).
        try:
            await super()._async_write_data(*args)
        except Exception as err:
            self._write_error = err
            raise

    async def async_save(self, data: Any) -> None:
        self._write_error = None
        await super().async_save(data)
        err, self._write_error = self._write_error, None
        if err is not None:
            raise StoreWriteFailed(f"could not write {self.key}: {err}") from err

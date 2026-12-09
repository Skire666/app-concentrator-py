"""Reader and writer of the ``SiteLock`` singleton of the store."""

from typing import Final, override

from concentrator.application.ports.site_lock_reader_port import SiteLockReaderPort
from concentrator.application.ports.site_lock_writer_port import SiteLockWriterPort
from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.domain.site_lock.site_lock import SiteLock
from concentrator.infrastructure.persistence.user_data_store import UserDataStore

SITE_LOCK_FIELD: Final = "site_lock"
ID_FIELD: Final = "site_lock.id"


class StoreSiteLockReader(SiteLockReaderPort):
    """Reads ``UserData.site_lock``."""

    def __init__(self, store: UserDataStore) -> None:
        """Create the reader.

        Args:
            store: In-memory store.
        """
        self._store = store

    @override
    def read(self) -> DataResult[SiteLock]:
        site_lock = self._store.current().site_lock
        if site_lock is None:
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.ENTITY_NOT_FOUND, field=SITE_LOCK_FIELD))
        return DataResult.ok(site_lock)


class StoreSiteLockWriter(SiteLockWriterPort):
    """Replaces ``UserData.site_lock``."""

    def __init__(self, store: UserDataStore) -> None:
        """Create the writer.

        Args:
            store: In-memory store.
        """
        self._store = store

    @override
    def update(self, site_lock: SiteLock) -> DataResult[SiteLock]:
        data = self._store.current()
        if data.site_lock is None or site_lock.id != data.site_lock.id:
            return DataResult.fail(ValidationResult.failure(ErrorCodeEnum.ENTITY_NOT_FOUND, field=ID_FIELD))
        self._store.apply(data.with_site_lock(site_lock))
        return DataResult.ok(site_lock)

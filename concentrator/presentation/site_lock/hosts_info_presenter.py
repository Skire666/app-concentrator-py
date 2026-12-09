"""The hosts file block of the Lock page: path, last change, lock and copy."""

from concentrator.application.ports.translator_port import TranslatorPort
from concentrator.application.site_lock.site_lock_engine import SiteLockEngine
from concentrator.presentation.common.date_time_formatter import DateTimeFormatter
from concentrator.presentation.site_lock.lock_snapshots import HostsInfoSnapshot


class HostsInfoPresenter:
    """Builds ``LOCK_HOSTS`` from the last reading of the hosts file; the state block requests its renders."""

    def __init__(self, translator: TranslatorPort, engine: SiteLockEngine, formatter: DateTimeFormatter) -> None:
        """Create the presenter.

        Args:
            translator: Current-language translator.
            engine: Last known state of the hosts file.
            formatter: Local date and time.
        """
        self._translator = translator
        self._engine = engine
        self._formatter = formatter

    def build_snapshot(self) -> HostsInfoSnapshot:
        """Describe the hosts file.

        Returns:
            The snapshot; every value reads "Not read yet" before the first reading.
        """
        tr = self._translator.tr
        status = self._engine.view().status
        labels = (tr("lock.hosts.path"), tr("lock.hosts.modified"), tr("lock.hosts.lock"), tr("lock.hosts.backup"))
        if status is None:
            unknown = tr("lock.hosts.unknown")
            return HostsInfoSnapshot(title=tr("lock.hosts.title"), rows=tuple((label, unknown) for label in labels))
        lock = (
            self._translator.tr_plural("lock.hosts.lock.on", len(status.blocked_hosts))
            if status.has_block
            else tr("lock.hosts.lock.off")
        )
        values = (
            status.path.as_posix(),
            self._formatter.date_time_minutes(status.modified_at),
            lock,
            status.backup_path.as_posix(),
        )
        return HostsInfoSnapshot(title=tr("lock.hosts.title"), rows=tuple(zip(labels, values, strict=True)))

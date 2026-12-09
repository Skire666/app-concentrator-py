"""The elevated side: applies one request to the hosts file, then writes the answer next to the request."""

import logging
from collections.abc import Callable
from pathlib import Path
from typing import Final

from concentrator.domain.common.data_result import DataResult
from concentrator.domain.common.error_code_enum import ErrorCodeEnum
from concentrator.domain.common.validation_result import ValidationResult
from concentrator.infrastructure.hosts.hosts_action_enum import HostsActionEnum
from concentrator.infrastructure.hosts.hosts_exchange import HostsExchange, result_path_for
from concentrator.infrastructure.hosts.hosts_file_editor import HostsFileEditor

_logger = logging.getLogger(__name__)

EXIT_ANSWERED: Final = 0
EXIT_NO_ANSWER: Final = 1
EXIT_USAGE: Final = 2


def _is_link(path: Path) -> bool:
    """Tell whether a path is a symbolic link or a junction (never followed with administrator rights).

    Args:
        path: Folder or file.

    Returns:
        Whether it redirects elsewhere.
    """
    return path.is_symlink() or path.is_junction()


class HostsHelper:
    """Runs in the process started elevated by Concentrator, once per change of the hosts file."""

    def __init__(self, hosts_path: DataResult[Path], flush_dns: Callable[[], ValidationResult]) -> None:
        """Create the helper.

        Args:
            hosts_path: The hosts file of Windows (from the registry), or why it is unknown.
            flush_dns: Empties the DNS cache after a change.
        """
        self._hosts_path = hosts_path
        self._flush_dns = flush_dns

    def run(self, request_path: Path) -> int:
        """Apply the request, then write the answer ``<name>.result.json`` next to it.

        Args:
            request_path: ``<name>.request.json`` written by Concentrator.

        Returns:
            ``EXIT_ANSWERED``, or ``EXIT_NO_ANSWER`` when no answer could be written (Concentrator then
            reports ``LOCK_HELPER_FAILED``).
        """
        result_path = result_path_for(request_path)
        if _is_link(request_path.parent) or _is_link(result_path):
            _logger.warning("Hosts helper refused a request in a redirected folder")
            return EXIT_NO_ANSWER
        outcome = self._apply(request_path)
        try:
            with result_path.open("xb") as stream:
                stream.write(HostsExchange.encode_result(outcome))
        except OSError as error:
            _logger.warning("Hosts helper cannot write its answer: %s", error)
            return EXIT_NO_ANSWER
        return EXIT_ANSWERED

    def _apply(self, request_path: Path) -> ValidationResult:
        """Read the request and change the hosts file.

        Args:
            request_path: Request file.

        Returns:
            The outcome sent back to Concentrator.
        """
        try:
            content = request_path.read_bytes()
        except OSError as error:
            _logger.warning("Hosts helper cannot read its request: %s", error)
            return ValidationResult.failure(ErrorCodeEnum.LOCK_HELPER_REQUEST_INVALID)
        request = HostsExchange.decode_request(content)
        if request.data is None:
            return request.validation
        if self._hosts_path.data is None:
            return self._hosts_path.validation
        editor = HostsFileEditor(self._hosts_path.data, request.data.retry)
        locks = request.data.action is HostsActionEnum.LOCK
        changed = editor.lock(request.data.hosts) if locks else editor.unlock()
        if changed.data is None:
            return changed.validation
        return changed.validation.merge(self._flush_dns())

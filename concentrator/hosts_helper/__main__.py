"""Entry point of the hosts helper: ``ConcentratorHostsHelper.exe <request>``, or ``-m concentrator.hosts_helper``.

Concentrator starts it with administrator rights (one UAC request) for one change of the hosts file. It
takes the path of a request file and writes its answer next to it; it shows no window and opens no log file.
"""

import logging
import sys
from pathlib import Path

from concentrator.infrastructure.hosts.hosts_helper import EXIT_USAGE, HostsHelper
from concentrator.infrastructure.hosts.system_hosts_path import system_hosts_path
from concentrator.infrastructure.system.windows_dns import flush_dns_cache


def main(arguments: list[str] | None = None) -> int:
    """Apply one request.

    Args:
        arguments: Command-line arguments without the program (``sys.argv[1:]`` by default).

    Returns:
        The process exit code.
    """
    logging.getLogger().addHandler(logging.NullHandler())
    values = sys.argv[1:] if arguments is None else arguments
    if len(values) != 1:
        return EXIT_USAGE
    return HostsHelper(system_hosts_path(), flush_dns_cache).run(Path(values[0]))


if __name__ == "__main__":
    sys.exit(main())

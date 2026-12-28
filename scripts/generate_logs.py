"""Compatibility wrapper. The simulator now lives in logsim.generate."""

from logsim.generate import append_tick, boot_cluster, generate, main, watch

boot_services = boot_cluster

if __name__ == "__main__":
    main()

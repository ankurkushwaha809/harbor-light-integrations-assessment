"""Logging setup. In Azure this output goes to Application Insights."""
import logging
import sys

_configured = False


def get_logger(name):
    global _configured
    if not _configured:
        logging.basicConfig(stream=sys.stdout, level=logging.INFO,
                            format="%(asctime)s %(levelname)-7s %(name)s: %(message)s")
        _configured = True
    return logging.getLogger(name)

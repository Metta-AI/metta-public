import functools
import logging
import sys

from ddtrace.handler import DatadogHandler
from ddtrace.trace import tracer
from pythonjsonlogger import jsonlogger

from metta.common.datadog.config import datadog_config

logger = logging.getLogger(__name__)


@functools.cache
def init_tracing():
    if datadog_config.DD_TRACE_ENABLED:
        if datadog_config.DD_LOGS_INJECTION:
            # Inject trace identifiers into stdlib logging records for log/trace correlation
            from ddtrace import patch

            patch(logging=True)
        logger.info(
            f"Datadog tracing enabled: service={datadog_config.DD_SERVICE}, "
            f"env={datadog_config.DD_ENV}, agent={datadog_config.DD_AGENT_HOST}"
        )
        tracer.enabled = True
    else:
        logger.info("Datadog tracing disabled")
        tracer.enabled = False


def get_dd_specific_logger(name: str) -> logging.Logger:
    """
    Configures and returns a logger that sends logs directly to the Datadog agent
    via DatadogHandler, bypassing stdout.
    """
    logger = logging.getLogger(name)
    logger.propagate = False  # Prevent logs from going to the root logger (and thus stdout)

    # Check if a DatadogHandler is already attached to avoid duplicates
    if not any(isinstance(handler, DatadogHandler) for handler in logger.handlers):
        # Default Datadog log collection port is 10518 (UDP/TCP)
        # We need to get DD_AGENT_HOST from datadog_config
        # Assuming datadog_config has DD_AGENT_HOST and potentially DD_LOGS_AGENT_PORT
        host = datadog_config.DD_AGENT_HOST
        port = datadog_config.DD_LOGS_AGENT_PORT if hasattr(datadog_config, "DD_LOGS_AGENT_PORT") else 10518
        handler = DatadogHandler(host=host, port=port)
        formatter = jsonlogger.JsonFormatter()
        handler.setFormatter(formatter)
        logger.addHandler(handler)

    logger.setLevel(logging.INFO)
    return logger


def init_logging():
    # Configure root logger
    logger = logging.getLogger()
    logger.setLevel(logging.INFO)
    handler = logging.StreamHandler(sys.stdout)
    # See https://docs.datadoghq.com/tracing/other_telemetry/connect_logs_and_traces/python/
    formatter = jsonlogger.JsonFormatter()
    handler.setFormatter(formatter)

    # remove existing handlers
    for h in logger.handlers:
        logger.removeHandler(h)
    logger.addHandler(handler)

    logging.getLogger("httpx").setLevel(logging.WARNING)


def trace(name: str):
    def decorator(func):
        import asyncio

        if asyncio.iscoroutinefunction(func):

            async def async_wrapper(*args, **kwargs):
                with tracer.trace(name):
                    return await func(*args, **kwargs)

            return async_wrapper
        else:

            def sync_wrapper(*args, **kwargs):
                with tracer.trace(name):
                    return func(*args, **kwargs)

            return sync_wrapper

    return decorator

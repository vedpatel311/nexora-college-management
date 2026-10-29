"""Value-free exception locations: no messages, source text, SQL, or locals."""
import logging
import re


def log_failure(exc, stage):
    logger = logging.getLogger('nexora.runtime')
    logger.error('Startup failed; stage=%s exception=%s', stage, type(exc).__name__)
    seen = set()
    while exc is not None and id(exc) not in seen:
        seen.add(id(exc))
        logger.error('Exception type=%s', type(exc).__name__)
        tb = exc.__traceback__
        while tb is not None:
            module = tb.tb_frame.f_globals.get('__name__', '')
            function = tb.tb_frame.f_code.co_name
            # Only identifiers are logged; never paths or exception values.
            if not isinstance(module, str) or not re.fullmatch(r'[A-Za-z_][\w.]*', module):
                module = 'unknown'
            if not re.fullmatch(r'[A-Za-z_][\w]*|<module>', function):
                function = 'unknown'
            logger.error('  at %s:%d function=%s', module, tb.tb_lineno, function)
            tb = tb.tb_next
        exc = exc.__cause__ or (None if exc.__suppress_context__ else exc.__context__)

"""Compatibility facade for the relocated CV extraction pipeline.

New code should import from :mod:`cv_extraction.pipeline.document`.
"""

from .pipeline.document import *  # noqa: F403

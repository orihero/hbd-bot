"""The Bayram call-to-action band drawn on every generated New Year video and card.

Deliberately empty of imports (NEW_YEAR_NAME_VIDEO_SPEC §2.1): ``bayram.cta.copy`` is light and
is imported by the bot, worker and webapi; ``band`` (Pillow) and ``overlay`` (Pillow, the
engine's encoder settings, subprocess) are imported only inside render children.
"""

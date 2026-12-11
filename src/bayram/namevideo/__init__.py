"""New Year name videos: the product layer around the ``bayram.newyear`` render engine.

Deliberately empty of imports (NEW_YEAR_NAME_VIDEO_SPEC §2.1): the webapi and the bot import
the light submodules directly, and the heavy ones (``render_child``, ``previews``,
``preflight``) run only as child processes.
"""

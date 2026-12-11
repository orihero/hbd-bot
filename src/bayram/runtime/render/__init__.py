"""The render job, split by where the finished kit goes (WEB_AND_MINI_APP_BUILD_PLAN §4.3).

* :mod:`bayram.runtime.render.core` — :func:`~bayram.runtime.render.core.run_order`: the retry
  ladder, the settlement, the correlation and usage scopes and the cancellation path. No
  ``aiogram``.
* :mod:`bayram.runtime.render.telegram` — :class:`TelegramDeliverer` and the
  ``generate_and_deliver`` job the bot has always queued.
* :mod:`bayram.runtime.render.library` — :class:`LibraryDeliverer` and the
  ``deliver_to_library`` job for web and Mini App orders. No ``aiogram``.
* :mod:`bayram.runtime.render.targets` — where a submitted order should end up.

Deliberately empty of imports: ``runtime.submitter`` reads :mod:`.targets`, and importing the
job modules from here would pull the container and the bot into every importer of a target.
"""

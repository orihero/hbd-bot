"""New Year name-videos: pre-produced templates where only the recipient's name changes.

Research and owner decisions: ``docs/research/new-year-name-videos-2026-12.md`` (on the
``cover`` branch until filed here), §5 pipeline, §7 slate, §12 decisions.

The shape, per template:

* **Static segments** (name-free) are built ONCE by :mod:`bayram.newyear.cli` ``build`` and
  stored outside git under ``var/newyear/<template>/<version>/<lang>/``.
* **Dynamic segments** (the name window, the end card) are drawn per order with Pillow and
  piped to ffmpeg, encoded with exactly the static segments' parameters.
* The final file is a concat-demuxer stream copy of all segments plus the master audio, so
  the per-order cost is the dynamic seconds only.

Pillow does all typesetting: the host ffmpeg has no ``drawtext`` (no libfreetype).
"""

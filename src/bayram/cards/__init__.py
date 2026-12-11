"""New Year 2027 cards (NEW_YEAR_CARDS_SPEC §2).

**This file imports nothing, on purpose** (NEW_YEAR_CARDS_SPEC §2.1). The web API imports the
light submodules — ``catalogue``, ``copy``, ``text``, ``ports``, ``policy``, ``wire``,
``service`` and ``queue`` — and a re-export here would drag the renderer, and with it Pillow
and numpy, into the most exposed process (§5.8). Import submodules by their full path.
"""

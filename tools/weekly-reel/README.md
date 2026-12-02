# Weekly giving update Reel

Makes the ~35-second vertical video (1080x1920, silent) for the Monday giving update on the
Seek to Save Ministry Facebook Page. Music ("I Will Exalt You (Fijian)", Hillsong Chapel) is added
in Facebook's Reel editor from its licensed music library, not baked into the file.

    python3 tools/weekly-reel/make_reel.py spec.json out.mp4

See the docstring in make_reel.py for the spec fields. Needs Python 3 with Pillow, and ffmpeg.
Fonts: Young Serif and Figtree (SIL Open Font License), in ./fonts.

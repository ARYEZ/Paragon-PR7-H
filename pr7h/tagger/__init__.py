"""The TAGS section and the one tag engine of PR7-H: Paragon PR7-L (the family's Mp3tag-style tag editor), moved
into PR7-H in 0.8.0.

No Qt: tags (reading and writing every format in Mp3tag's field names, Picard's for MusicBrainz; snapshots for
Undo), musicbrainz / discogs (tag sources), script (Mp3tag format strings), convert (Tag - Filename and the rest),
actions, export, filter (Mp3tag's filter language), cache (the file cache). Qt: page (the section: tag panel, cover,
file grid, menus), dialogs, musicbrainz_dialog, actions_dialog, convert_dialog, export_dialog, widgets (the
toolbar). pr7h/tags.py is the music section's view of the same engine."""

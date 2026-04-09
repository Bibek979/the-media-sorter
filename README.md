# Media Sorter

Sort photos and videos into year/month folders and remove duplicates.

You can run it either with:

- Command-line interface (CLI)
- Desktop frontend (GUI) with folder pickers and summary cards

## What it does

- Scans a source folder recursively for common photo/video formats.
- Detects the best timestamp using this order:
  1. Image EXIF metadata (`DateTimeOriginal`, `DateTimeDigitized`, `DateTime`)
  2. Timestamp in file name (common patterns like `20240318_142200`, `2024-03-18`)
  3. File modification time
- Moves files into `destination/YYYY/MM/` folders.
- Detects duplicates with SHA-256 content hash.
- Deletes duplicates by default.

## Setup

1. Optional but recommended for EXIF metadata support:

   ```bash
   pip install Pillow
   ```

2. Run the script:

   ```bash
   python media_sorter.py /path/to/source /path/to/destination
   ```

## Desktop Frontend (GUI)

Launch the GUI app:

```bash
python media_sorter_gui.py
```

If you get "No module named tkinter" on Ubuntu/Debian:

```bash
sudo apt update && sudo apt install -y python3-tk
```

In the GUI you can:

- Select source and destination folders using Browse buttons.
- Select a dedicated duplicates folder.
- Enable dry run mode.
- Choose whether duplicates should be deleted or moved to the duplicates folder.
- See a report at the end with:
   - Moved files count
   - Deleted duplicate files count
   - Kept duplicate files count
   - Scanned files count
   - Skipped files count

## Safe first run

Preview everything without changing files:

```bash
python media_sorter.py /path/to/source /path/to/destination --dry-run
```

## Keep duplicates instead of deleting

```bash
python media_sorter.py /path/to/source /path/to/destination --keep-duplicates
```

Move kept duplicates into a separate folder:

```bash
python media_sorter.py /path/to/source /path/to/destination --keep-duplicates --duplicates-dir /path/to/duplicates
```

## Notes

- If destination is inside source, destination is automatically excluded from scanning.
- If a target file name already exists but content is different, a suffix like `_1` is added.
- Duplicate detection is content-based, not name-based.
- In keep mode, duplicates can be moved into a separate duplicates folder.

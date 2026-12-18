"""Capture actual files after every Folio action, including cancellations."""


def record_files(out, step):
    with (out / "disk.tsv").open("a", encoding="utf-8") as log:
        for folder in ("Inbox", "Shelf", "Archive"):
            for path in sorted((out / "sample" / folder).iterdir()):
                assert path.is_file() and not path.is_symlink()
                print(step, folder + "/" + path.name, path.read_bytes().hex(), sep="\t", file=log)

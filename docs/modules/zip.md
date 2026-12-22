# std/zip

Zip archives: read, unpack, write.

```
unzip(path str, dir str) !                    unpacks an archive into dir, which is made when missing
zip_dir(dir str, path str) !                  packs a directory with all below it
zip_files(files map[str]str) !str             an archive in memory; a name that ends in / is a directory

z := zip_open(path)?                          or zip_from(data)?
z.entries                                     ZipEntry{name, size, packed, time, ...}
zip_read(z, name) !str                        one file
zip_extract(z, dir) !                         all of them
zip_close(z)

w := zip_create(path)?                        to write one file after the other
zip_add(w, name, data)?                       zip_add_file(w, name, path)? reads it in pieces
zip_finish(w)?
```

An archive from outside is not trusted:

- **Names.** An archive with a name that would leave the directory (`../x`, `/x`, `C:x`, a part that is empty, `.` or `..`) or that holds a control byte is refused when it is opened, before anything is written. On Windows, unpacking also refuses device names (`CON`, `NUL`), `: * ? " < > |`, and parts that end with a dot or a space. A backslash separates directories, as old programs wrote it.
- **Links.** Unpacking does not write through a symbolic link, and a link inside an archive becomes no link. `zip_dir` leaves links out.
- **Size.** Everything together may unpack to 1 GB, and `zip_read` gives at most 100 MB; `z.max = n` changes both. A file larger than its entry says is an error.
- **Lies.** Files that share their bytes (the trick of small archives that unpack to petabytes), two entries of one name, a wrong checksum and a list that does not fit the archive are errors.

It reads stored and deflated files, zip64, and names in UTF-8 or in the letters of the first PCs. It does not read encrypted archives or other methods, and says so. It writes neither zip64 (so 4 GB and 65,535 files are the most) nor permissions, and unpacking sets neither permissions nor times. `tests/tools/diff_zip.py` compares it with Python's `zipfile` and tries archives made to do harm.

# Database

`std/db` was measured against SQLite 3.50.4 driven by Python 3.13's `sqlite3` module, on the same laptop and disk. Both sides wait for the disk on every commit (SQLite with `synchronous=FULL`). SQLite uses its default page cache of 2 MB and std/db its cache of 16 MB; SQLite reads run inside one transaction so that its cache stays valid between statements. The programs are [docs/bench/db.lych](../bench/db.lych) and [docs/bench/db_sqlite.py](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/db_sqlite.py). Keys are 10 bytes in a scrambled order, values about 25 bytes. Times are medians of three runs, in milliseconds; the machine was busy with other work and single runs varied by up to a factor of three.

Called from C, SQLite is much faster than the tables below show, which include what Python spends on each call. On 25 December 2026, on a desktop with a Ryzen 5 5600GT, Linux (WSL 2), one core, SQLite 3 compiled with `gcc -O2`, prepared statements, WAL with `synchronous=FULL`; the medians of std/db are of four runs in turns, in milliseconds:

| 100,000 keys or rows | std/db 0.44 | std/db after it | SQLite from C, 16 MB of cache | with its 2 MB |
|---|---|---|---|---|
| Insert in one transaction | 95 | 97 | 105 | 282 |
| Point reads | 36 | 37 | 59 to 63 | 154 |
| Full scan | 14 | 11 | 15 to 17 | |
| 1,000 scans of 100 keys | 12 | 10 | 11 to 12 | |
| 1,000 inserts, one commit each | 491 | 484 | 569 to 600 | |
| Indexed rows, one transaction | 141 | 117 | 108 to 111 | 108 to 115 |
| 1,000 indexed queries, 100 rows | 66 | 40 | 33 to 34 | 34 to 35 |
| 10,000 rows read by id | 8 | 5 | 5 to 6 | 13 to 14 |
| Query on a field without index | 5 | 4 | 2.9 | 3.7 |

Rows into an indexed table, counted for one of 100,000 in one transaction (26 December 2026, the same machine, busy; the rows are made by the program in both):

| | std/db 0.47 | std/db after it | SQLite from C, 16 MB of cache |
|---|---|---|---|
| Instructions, without the system | 9,150 | 8,800 | 9,840 |
| Bytes written, log and file | 261 | 225 | 119 |
| System calls, all rows | 118 | 126 | 6,075 |
| Time, all rows, best of 25 in turns | 117 ms | 113 ms | 122 ms |

The two are level there. std/db writes more, since a row of its file has the names of its fields and an entry of an index the names of table and field. After 0.47 a page that keys fill in order stays full wherever it stands in the tree, not only at the end of it: files of tables are 14 to 32% smaller, and 14% larger with a million random values in an index.

So SQLite was ahead by 5 to 10% on 25 December where rows go into an indexed table, by about a fifth in queries through an index, where std/db makes a map of texts for each row, and by about a quarter in a query that has to look at every row.

With 0.35.0 on 24 December 2026, on a desktop with a Ryzen 5 5600GT and nothing else running, Linux (WSL 2), SQLite 3.46.1, medians of five runs in turns, in milliseconds:

| 100,000 keys or rows | std/db | SQLite, WAL | SQLite, default journal |
|---|---|---|---|
| Insert in one transaction | 91 | 321 | 288 |
| Point reads | 34 | 292 | 293 |
| Full scan | 12 | 43 | 46 |
| 1,000 scans of 100 keys | 11 | 34 | 34 |
| 1,000 inserts, one commit each | 487 | 480 | 2,154 |
| Indexed rows, one transaction | 133 | 167 | 156 |
| 1,000 indexed queries, 100 rows | 63 | 73 | 75 |
| 10,000 rows read by id | 7 | 30 | 30 |
| Query on a field without index | 5 | 4 | 3 |

The commits one by one follow the 100,000 inserts, when the WAL file of SQLite has grown. In a new database with 1,000 keys SQLite took 1,127 ms for them and std/db 501 (medians of 15): probably since its file grows then with every commit, while std/db keeps the place of its log. The chart has the figure that is better for SQLite.

Where each insert is synced on its own the two are level since 0.21, which keeps the place of its log and syncs it with `fdatasync` on Linux (medians of 15 runs in turns); the last row takes too little time to tell them apart. Every other row includes what Python spends on each call. Before, on the laptop:

| 100,000 keys or rows | std/db | SQLite, WAL | SQLite, default journal |
|---|---|---|---|
| Insert in one transaction | 309 | 1,539 | 1,278 |
| Point reads | 113 | 1,704 | 1,501 |
| Full scan | 40 | 133 | 122 |
| 1,000 scans of 100 keys | 31 | 118 | 126 |
| 1,000 inserts, one commit each | 986 | 887 | 3,107 |
| Rows with an indexed field, inserted in one transaction | 582 | 479 | 361 |
| 1,000 queries on the indexed field, 100 rows each | 167 | 213 | 193 |
| 10,000 rows read by id | 19 | 149 | 150 |
| Query on a field without an index | 10 | 11 | 9 |

The rows with an indexed field were measured again after 0.14, when the entries of an index began to be written in order (medians of three runs on a desktop, 100,000 rows): 245 ms, against 343 ms with 0.14 and 326 ms with SQLite in WAL mode.

After 0.18 rows are read into structs without a map and without JSON in between, and the log grows ahead of its records, so that most syncs find a file that has not grown. The machine was in use by others (load 6 to 12), so where it is given the cycles of the program say more than the time:

| Linux, desktop, medians in turns | 0.17 | after 0.18 | SQLite 3.46, WAL |
|---|---|---|---|
| 1,000 inserts, one commit each, in a small database | 2,818 ms | 1,249 ms | |
| the same at the end of db.lych | 2,553 ms | 1,795 ms | 500 to 740 ms |
| 100,000 rows with an indexed field in one transaction | 191 ms | 175 ms | 210 ms |
| 100,000 keys in one transaction | 148 ms | 111 ms | 400 ms |
| 100,000 rows as structs, 5 times (million cycles) | 5,685 | 843 | |
| 100,000 queries for 3 rows through an index, as structs | 6,740 | 2,360 | |
| 100,000 rows ordered by a field, the first 20, 5 times | 4,015 | 1,065 | |

A commit for each insert is where SQLite is still about twice as fast or more. A page of `web_serve` that reads three rows through an index costs the server 65,000 cycles, of which an empty page takes 30,000, and 60 to 75 microseconds of the system for sockets and for waking threads; with 0.17 it was 111,000 cycles.

With a million keys (one run each, WAL for SQLite): inserting in one transaction took 2.8 s against 26.6 s, point reads 8.2 s against 22.5 s, the indexed table insert 7.1 s against 21.5 s, 1,000 indexed queries of 1,000 rows 3.6 s against 9.2 s, and the query without an index 0.34 s against 0.12 s.

What the numbers mean, and what they do not:

- Every SQLite call goes through Python, which costs about 2.7 microseconds per statement on this machine (measured with `select ?`). Point reads and reads by id are dominated by it, so the distance to SQLite called from C or Rust is smaller than the table shows. That comparison is at the top of this page.
- SQLite's default cache of 2 MB is smaller than these databases, which hurts its large inserts. With a 64 MB cache SQLite inserted the 100,000 keys in 0.63 s and read them in 1.0 s.
- std/db keeps the pages changed by a transaction in memory until they take a quarter of what the machine has, and writes them to the log from then on. On a desktop with 32 GB the transaction of a million random keys peaked at 204 MB and one of four million at 765 MB, as with 0.15 and in about the same time (11 to 14 s for the four million). With the limit forced down to 32,768 pages the four million took 18 to 25 s and 683 MB at the peak, which includes deleting nine tenths of them afterwards. Loading the same million keys in commits of 1,000 keys used 61 MB but took 77 s, because every commit of scattered keys rewrites about a thousand pages. SQLite took 17 to 18 s for 200,000 keys that way, std/db 12.7 s.
- Commit times depend on how fast the disk confirms a sync, which varied a lot between runs.

Crash safety was tested in two ways. The suite in [tests/db.lych](../../tests/db.lych) restores the files to their state at chosen moments (log synced but main file not written, log cut at a dozen points, a byte of the log flipped, half-written pages in the main file, a log that is garbage) and checks that each transaction is fully there or fully absent. [docs/bench/db_crash.sh](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/db_crash.sh) kills a writer process ([db_crash.lych](../bench/db_crash.lych)) at random moments and checks after each kill that the database holds exactly the last committed transaction, its keys, its rows and its index. On Windows [docs/bench/db_crash.ps1](https://github.com/martindevbr/lychee-comparisons/blob/main/docs/bench/db_crash.ps1) does the same with `Stop-Process -Force`. Both passed 200 kills, on Windows and on Linux (WSL 2, ext4), in each of several runs. Power loss was not tested: it depends on the disk honoring the sync.

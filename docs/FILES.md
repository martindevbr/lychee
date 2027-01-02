# Files of the compiler, the library and the website

One line per file, from the first comment of each. [ARCHITECTURE.md](ARCHITECTURE.md) says how they are layered and which to open for a change.

<!-- map: written by tools/repo_map.lych -->

| `compiler/` | Lines | What it is |
|---|---|---|
| android/app | 510 | An app for Android around a page: what lychee.mod says about it, its manifest, its page and its picture, put together and signed |
| android/behind | 210 | Work of an app while it is closed, with `app allow background` (phone_background of std/phone): the system wakes the class Behind now and then, which runs ... |
| android/blob | 80 | A file that a page made, at a blob: address, on its way to the user (save.lych): only the page has it, so the app reads it from there in pieces, by ... |
| android/bundle | 140 | An app as an Android App Bundle (.aab), the form that Google Play takes, which makes the APKs of it |
| android/dex | 570 | A small assembler for Android's bytecode: classes written as lines of text to the bytes of a classes.dex |
| android/find | 120 | Finding a server in the network of the phone, for std/peer: which of its addresses has something at a port |
| android/gifts | 370 | What other programs share with an app that has `app receive`: std/phone asks for it with the order `received` (phone.lych) |
| android/guest | 480 | Whom an app with std/peer (peer.lych) may speak to: the class Guard for its own connections, and Guest for the page of a server |
| android/hear | 160 | Hearing what programs in the network of the phone call out by UDP, for std/peer: most servers that want to be found send a few words to everybody every ... |
| android/live | 150 | The live picture of the camera and the sound of the microphone in a page (navigator.mediaDevices), in an app with `app allow camera` or `app allow ... |
| android/notes | 400 | Notifications of an app with `app allow notifications`: at once, or later with the app closed |
| android/outside | 230 | Links out of an app that may not use the internet: the address alone can carry something away, so the page does not open one by itself |
| android/pack | 100 | The archive of an app: a zip whose plain files begin at round addresses, so that Android can use them where they are |
| android/peer | 400 | Servers whose certificate a person has accepted, in an app with `app allow peers` (std/peer): what one shows, a request to it, and its page in full screen |
| android/phone | 200 | What std/phone asks of an app: the share sheet, a short touch, a screen that stays on, and what other programs share with it |
| android/pick | 410 | What `<input type=file>` opens in an app: the choice of files that the phone has, and its camera |
| android/place | 120 | Where the phone is, in an app with `app allow location`: the page asks the browser view as in a browser (std/phone, or navigator.geolocation of a page of ... |
| android/save | 570 | Files that a page gives to the user, in an app with `app allow downloads`: <a download> with a data: or blob: address, and what its server sends as a file |
| android/shell | 460 | The shell of an app: one screen with the browser view of the system, which gets its page from the APK itself |
| android/sign | 200 | The signature of an app, APK Signature Scheme v2 (Android 7) and v3 (Android 9), and the key for it |
| android/table | 300 | The two binary forms that Android keeps its descriptions in: a table of texts, AndroidManifest.xml, and resources.arsc, which gives other values at night or ... |
| android/upload | 210 | The key for Google Play and the signature that it makes on a bundle: that of a JAR file |
| android/visit | 230 | The page of a server with `app allow peers` in the screen of the app: how it comes, how it ends, and that only one server at a time has its page open in all ... |
| android/whole | 50 | An app over the whole screen (`app screen full`), as games want it: no bars of the system, until somebody draws them in from the edge |
| android_tests | 380 | Tests of the apps for Android that the compiler writes, by reading them again without Android. lychee test compiler/android_tests.lych ... |
| android_verify | 260 | What a phone checks before it runs the bytecode of an app, as far as it can be seen in the text that compiler/android writes: that every register holds a ... |
| arm64/arm64 | 380 | Intermediate form to ARM64 machine code, for Linux and macOS |
| arm64/asm | 470 | Encoding of ARM64 (AArch64) instructions, 4 bytes each, and the registers of that processor for the allocator |
| arm64/chacha | 180 | ARM64 machine code for ChaCha20 with vectors, and for Poly1305 with numbers of 64 bits |
| arm64/clib | 400 | C libraries on ARM64: calls of C functions, the ways in for callbacks, and the start of a program that has the C library |
| arm64/crypto | 440 | ARM64 machine code for std/crypto and std/hash with the instructions for AES, for products of polynomials and for SHA-256 |
| arm64/emit | 350 | The state of the ARM64 emitter of a function, and where its values are: registers, stack slots, memory |
| arm64/func | 310 | An ARM64 function as a whole: its frame, the code out of line, calls |
| arm64/inst | 490 | Instructions of the intermediate form as ARM64 instructions |
| arm64/lib | 180 | The ways into a library made of Lychee (`lychee build --lib`) on ARM64, as compiler/x64/lib.lych has them |
| arm64/macho | 440 | Writes a macOS executable or library for ARM64 (Mach-O) directly, without a linker, and signs it |
| arm64/numbers | 320 | ARM64 machine code for the long numbers of std/crypto: products and sums modulo a prime or an RSA modulus |
| arm64/stubs | 280 | ARM64 machine code of the primitives that Lychee cannot express, on Linux |
| arm64/sums | 70 | ARM64 machine code of __sum_run: the sum of a list of ints, 32 at a time (opt/sums.lych) |
| arm64/sys | 90 | Linux system calls for ARM64: std/os_linux*.lych name them by their numbers on x86-64, and here those become the ones of ARM64 |
| arm64/vec | 480 | Programs for vectors (ir/vectors.lych) as ARM64 machine code: eight or four lanes in as many turns of the loop for as long as there are so many, then two |
| arm64/vec_bytes | 370 | Programs for vectors over bytes (opt/bytes.lych) as ARM64 machine code: 32 lanes in two registers for as long as there are so many, then 16 |
| arm64/x25519 | 340 | ARM64 machine code for X25519 (RFC 7748), with the arithmetic of numbers.lych |
| arm64_sim/bytes | 90 | A simulator of ARM64 programs: the instructions on 16 lanes of one byte, and those that add or fold lanes |
| arm64_sim/decode | 430 | Decodes ARM64 instructions, for the simulator |
| arm64_sim/host | 490 | A simulator of ARM64 programs: system calls, threads and signals |
| arm64_sim/memory | 280 | A simulator of ARM64 programs: its state, its memory, and the order in which threads see it |
| arm64_sim/sim | 520 | A simulator of ARM64 programs for Linux on another processor: the instructions |
| arm64_sim/start | 170 | A simulator of ARM64 programs: loads one, and runs its threads in turns until it ends |
| arm64_sim/vector | 590 | A simulator of ARM64 programs: the instructions on registers of 128 bits, with those for AES, for products of polynomials and for SHA-256 |
| arm_crypto_tests | 160 | Tests of the ARM64 machine code for ciphers and hashes, beside what tests/tools/crypto_edges.lych compares: that neither its path nor the places it reads ... |
| arm_numbers_tests | 220 | Tests of the ARM64 machine code for long numbers against std/big, most of all where a carry is rare: numbers full of ones or zeros, and those next to the ... |
| arm_run | 70 | Runs a program for Linux on ARM64 on Linux on another processor: arm_run [weak] file [arguments] |
| arm_sum_tests | 70 | Tests of the ARM64 machine code that adds the numbers of a list (arm64/sums.lych), against a loop |
| arm_tests | 570 | Tests of the ARM64 back end and of its simulator |
| arm_vec_tests | 560 | Tests of vector programs on ARM64: random ones with every operation, over words and over bytes, run by the simulator and compared with a plain reading of ... |
| ask/answer | 90 | `edit`: a request from its text to the files and the answer, in as few words as say it all |
| ask/apply | 440 | Applies the steps of a request to the texts of a project, in memory |
| ask/context | 380 | `context NAME...`: what a change of these definitions needs, the most useful first, cut at a number of tokens |
| ask/index | 350 | The files below a directory and the definitions in them, found by their tokens: that works for a program with errors and for files that no program reaches |
| ask/rename | 130 | `@rename OLD NEW`: every place that the checker connects with a definition, in all programs that have it |
| ask/request | 120 | The text of a request to change a program: its steps, in order |
| ask/verify | 180 | Which programs have to be checked after a change, what the checker says about them, and which tests reach the change |
| ask/write | 110 | Writes the files of an edit so that all of them are changed or none, also when the power fails between two: what is to be written stands in one file first, ... |
| ask_tests | 170 | Tests of `context` and `edit`, on programs in memory: tests/tools/edit_check.lych tries the command with files and random requests. lychee test ... |
| back/back | 320 | From the lowered program to the homes of its registers: what comes before machine code |
| back/parts | 450 | Which parts of the runtime a program can do without: facts about the whole program, from its calls and its globals |
| back/regalloc | 500 | Register allocation by linear scan over live ranges |
| back/regalloc_live | 210 | Which virtual registers are live where: per block as sets of bits, and per register as the ranges of positions between its writes and the reads that need them |
| back/texts | 200 | Constant texts that end the output of a program are written at once, by one call of the system, so that the buffer and the heap under it are not used |
| back/twins | 250 | The second copy of the code that the helpers of a `parallel for` run (std/prelude_parallel.lych) |
| beside_tests | 230 | Tests of the decision which sites may answer several requests at the same time (check/beside.lych): lychee test compiler/beside_tests.lych |
| check/apart | 590 | Whether the turns of a `parallel for` may run at the same time: nothing that one turn changes may be seen by another. parallel_body.lych has looked at the ... |
| check/apart_facts | 90 | Whether the lists of apart_says.lych tell the truth about the library: what they say of a function is worked out here from its body, down to the raw memory |
| check/apart_flow | 150 | Where the values of a function come from, for apart.lych |
| check/apart_says | 100 | What apart.lych knows of the library by name, and how it says why a loop cannot run on several threads |
| check/app_functions | 140 | `app_functions[Desk](db, user)` of std/app: the struct whose functions are those of the program with the same names |
| check/assign | 240 | Checks assignments and the forms that change a value in place |
| check/beside | 260 | Which sites may answer several requests at the same time: `web_serve` of std/web |
| check/call | 550 | Checks calls: the builtins, methods of other languages, and plain functions |
| check/callbacks | 60 | Functions of a program that the system calls: what may be given to an `extern` function |
| check/check | 520 | Name resolution and type checking |
| check/consts | 190 | Checks the constants of a program: literals, and lists of literals and of other constants |
| check/cuts | 400 | `p := split(s, sep)` without the texts of the pieces, where a function only asks for len(p) and p[i] |
| check/defer | 80 | `defer` and `errdefer` |
| check/dyn | 420 | Dyn of std/json, a JSON value without a declared type: its fields, and what it becomes where another type is needed |
| check/expr | 480 | Checks expressions: names, literals, indexing, error handling |
| check/fields_from | 110 | `Row{...e, mine: true}`: a new struct that takes from e every field it has with the same name and type and that is not written. e runs once and its fields ... |
| check/firsts | 190 | `struct Look { rough float = 0.5 }`: the value of a field that a literal leaves out |
| check/foreign | 470 | `extern struct` and `out`: where C has each field, and the functions, written as source text, that copy a struct into the memory of a C library and back |
| check/generic | 590 | Checks function literals and calls of generic functions, variants and structs |
| check/gives_nothing | 40 | `db_transaction(db, () => { ... })?` with a function that returns nothing, where a generic function takes a `fn() !T` and gives that T: the function gets a ... |
| check/hints | 250 | What to write in place of a slip that the checker finds: lists joined with `+`, a byte compared with a text, one list n times, `match` on a number, and a ... |
| check/json | 540 | Calls with type arguments written, and the JSON and database conversions made for each type |
| check/key_types | 250 | Which types can be the key of a map, and the functions of the library that are written for each form of a key |
| check/keyed | 500 | Maps whose keys are structs, enums, bools or bytes: their operations become calls of the functions that key_types.lych writes for each form of a key |
| check/keys | 30 | Checks the key that sort_by orders by |
| check/map_literal | 100 | Map literals: the types of their keys and values, and the literals whose values have several types, which are JSON values |
| check/markup | 290 | The text of html("...") of std/ui: which elements it has, whether they are closed, and where each value stands. std/ui.lych says what a shape is |
| check/markup_rules | 200 | Where HTML lets a tag stand |
| check/match | 360 | Checks `match` and `assert`, with the text that a failed assert shows |
| check/match_values | 120 | Checks `match` on a number or a text |
| check/names | 400 | Which definition a name means in a file, private names, and `did you mean` |
| check/natural | 280 | Types of the library whose values have a text of their own: str(), "${x}" and print give it, also inside a list or a struct |
| check/needs | 380 | What the type parameters of a generic function need: `fn best[T](xs []T) T` that compares two of them needs `<` |
| check/open | 260 | `x := []` and `x := {}`: a variable whose type comes from the first use that shows it |
| check/ops | 390 | Checks `make`, fields, struct literals and operators |
| check/order | 170 | Finds the key in the function that `sort` gets |
| check/ors | 250 | Checks `value or default`, `value or return` and `error_of(call)` |
| check/own_names | 40 | How messages name a type where two files have one of the same name, and how a fix writes it |
| check/own_types | 400 | The types that a program makes over a number or a text: `type Cents int` |
| check/page | 170 | Pages of std/template |
| check/parallel | 430 | `parallel for`: from the loop as written to a function for a block of its turns and a call of __par_run (std/prelude_parallel.lych) |
| check/parallel_body | 490 | The body of a `parallel for` as written: which numbers from outside its turns add to, which elements of lists they own, and errors for what turns that run ... |
| check/pieces | 100 | The pieces of split and lines without the list of them, where a program only walks, counts or picks them |
| check/ranges | 70 | Checks what changes many elements at once: `clear(xs)` and `xs[a..b] = ys`. std/prelude_ranges.lych does it |
| check/ready | 470 | Bodies of library functions that were checked when the compiler was built: reads them from the data that ready_write.lych makes. load/prepared.lych says ... |
| check/ready_write | 540 | Writes the checked bodies of library functions for ready.lych: when the compiler is built, for every function whose check leaves nothing behind but types ... |
| check/record | 270 | What a check records for the language server: every local declaration, every checked expression with its type and what its name refers to, and the types of ... |
| check/repairs | 130 | The exact text to write in place of three mistakes: `x or "" != y`, `if n := parse_int(s)`, and a function that an imported module does not have |
| check/rows | 90 | The rows of a database read straight into structs: the functions that std/json_rows needs for each type |
| check/schema | 90 | The JSON Schema of a type, for the descriptions of tools and answers in std/ai |
| check/scope | 300 | Locals: scopes and slots, what function literals capture, and which values end up inside others |
| check/shown | 100 | What the program needs to print and compare a value: the descriptor of its type and the layouts of the structs and enums in it, two texts for __show, __eq ... |
| check/sift | 60 | `xs = filter(xs, f)`: the elements that stay move together in the list that is there, when nobody else holds it |
| check/slices | 50 | `s[a..b] == t` and `contains(xs, s[a..b])` without making a text of the slice: the library compares the bytes where they are (__slice_is and __slice_in in ... |
| check/state | 460 | What the checker works on: the program before checking, the state of the checker, and errors |
| check/stmt | 500 | Checks statements: blocks, conditions and loops, and which of them end a function |
| check/threads | 290 | Checks what goes to other threads: `spawn`, channels, and the functions that the library runs on threads of its own |
| check/tree | 370 | The parser's tree to the untyped tree that the checker reads |
| check/types | 600 | Types as written to types of the table, and generic types: substitution, instances, unification |
| check/ui | 310 | Calls of std/ui that the checker takes apart: html("..."), and when() |
| check/values | 480 | Typed nodes, and conversions between types |
| check/wire | 360 | The functions of std/wire that depend on a type: a value as bytes and back, the functions of an interface called by their number, and the struct through ... |
| check/wire_kept | 200 | The types of an interface of std/wire as a text, and the versions of it that were released: a file beside the source, `files.wire` for files.lych, which ... |
| check_cases | 1110 | Erroneous programs for check_tests.lych, each checked as t.lych, and the standard modules checked as user files |
| check_tests | 370 | Tests of the type checker written in Lychee |
| chip_sim/cores | 160 | The two processors of the simulated ESP32-S3 |
| chip_sim/riscv | 530 | A simulator of the ESP32-C3 for tests: its processor (RV32IMC), its memories, and the few devices that std/os_chip.lych and std/chip.lych use |
| chip_sim/riscv_bus | 120 | What hangs on the pins of the simulated chips, for tests of std/chip: a device with 256 registers on I2C (pins 8 and 9, address 0x50), and an SPI bus that ... |
| chip_sim/riscv_decode | 220 | Decodes instructions of RV32IMC, for the simulator |
| chip_sim/riscv_start | 80 | The time of the simulated chip, its watchdogs, and how it starts anew |
| chip_sim/sleep | 160 | Sleep on both simulated chips: the clock that goes on, deep sleep with what wakes from it, light sleep |
| chip_sim/xtensa | 490 | A simulator of the ESP32-S3 for tests without a board: one processor (the instructions of xtensa_decode.lych), its memories, and the devices of riscv.lych |
| chip_sim/xtensa_decode | 320 | Decodes instructions of Xtensa LX7, for the simulator |
| chip_stack_tests | 100 | How much stack the heap of a chip asks for before it changes anything (std/os_chip_heap.lych) was measured, and a change of the compiler can make its ... |
| chip_threads_tests | 500 | Threads on the two processors of the simulated ESP32-S3 (std/os_chip_threads.lych, compiler/xtensa/threads.lych) |
| commands/android | 210 | `build --target android`: the page of a program as an app for a phone, signed with the key of its maker |
| commands/ask | 80 | The commands `summary`, `context` and `edit`: what a change needs to know, and the change, by name |
| commands/can | 100 | `lychee can`: what a program can do at all, and what each of its packages can, as lines for lychee.mod |
| commands/changed | 60 | `lychee test --changed COMMIT [file\|dir...]`: runs the tests that reach what changed since a commit, and names the changed functions that no test reaches |
| commands/chip | 160 | What `build`, `run` and `test` do with a program for a chip: an image or an ELF file, and the simulator |
| commands/commands | 600 | The commands: what each word after `lychee` does, their options, and the way of a program through the stages |
| commands/cover_report | 100 | The report of `lychee test --coverage`: from what test programs noted, the lines that did not run |
| commands/dev | 530 | `lychee dev main.lych`: runs a program and starts it anew when its files change |
| commands/externs | 60 | Which functions of C libraries a program may call on the system it is built for |
| commands/flash | 260 | `lychee flash`: builds a program for a chip and writes it into the one on a serial port; `build` and `run` for chips |
| commands/fmt | 220 | `fmt`: files in the canonical layout, in place, and `fmt --check` for CI |
| commands/ios | 130 | `build --target ios`: the page of a program as an app for iPhone and iPad, a directory NAME.app for the simulator, or NAME.ipa for a phone |
| commands/library | 170 | `lychee build --lib`: a .dll, .so or .dylib, with a header for C and a module for Python beside it |
| commands/library_python | 210 | The module for Python that `lychee build --lib` writes beside a library: ctypes, and nothing to install |
| commands/limits | 90 | The limits of a program, from lychee.mod and from `lychee run --only`, in every compilation of a project that sets some |
| commands/monitor | 110 | `lychee monitor`: shows what the program on a chip prints, sends it the lines that are typed, and says how it ended |
| commands/new | 100 | `new <template> <dir>`: writes a working project from a template inside the compiler |
| commands/package_look | 430 | What a package can do by itself, whoever calls it and on whatever system: for `lychee add`, `get` and `review` |
| commands/profile | 100 | `lychee profile`: builds a program, runs it and says in which lines its time goes, or with --memory which lines make its objects |
| commands/profile_perf | 200 | The counters of the Linux kernel for `lychee profile`: samples of a program from outside of it |
| commands/profile_read | 490 | The samples of `lychee profile` (std/profile.lych says how they are written), and the report: the lines of the program's own files that cost most, with all ... |
| commands/profile_wasm | 200 | `lychee profile --target wasm`: the program runs in node, whose own profiler takes the samples |
| commands/reach | 180 | Which tests reach a changed function, by the names in the sources: for `lychee review` and `lychee test --changed` |
| commands/record | 140 | `--record` of run, test and build: a program that writes down all that comes from outside (std/os_linux_record.lych). replay.lych repeats it |
| commands/replay | 560 | `lychee replay`: runs a program again from its recording (interp/repeat.lych), and answers questions about that run |
| commands/replay_spots | 290 | The statements of a program's own files as places for questions (replay.lych), and the code that is put there: before a statement, or in the body of a loop, ... |
| commands/replay_why | 130 | `lychee replay RECORDING --why`: the error that a recorded run ended with, or that a server reported or a test failed with, the values of the variables on ... |
| commands/review | 360 | `lychee review COMMIT [file]`: what somebody who has to approve a change should look at, in at most 40 lines: what the program can reach that it could not ... |
| commands/review_diff | 280 | Part of `lychee review`: what a change does to the sources, by their definitions: which are new, altered or gone, and which lines of code are new |
| commands/review_pick | 270 | Which tests run for a change, for `lychee review` and `lychee test --changed`: first those that are new or altered, then for each changed function the ... |
| commands/review_run | 180 | Part of `lychee review`: the tests that reach a change, what they can do that they could not before, what they say, and the new lines that none of them ran |
| commands/run | 220 | Part of the commands: the files of programs that were just compiled: written for `build`, and run from a temporary one |
| commands/since | 140 | `lychee can --since COMMIT`: what a change lets a program do that it could not do before |
| commands/size_map | 110 | What the bytes of an executable are: the functions with their size and who calls them first, and the tables |
| commands/test | 110 | Part of the commands: `test` and `check`, for one file or directory or for several |
| commands/test_options | 310 | The options of `lychee test`: which tests run, how often, what they cost and which lines they leave out |
| commands/upgrade | 190 | `upgrade`: replaces the running compiler with the latest GitHub release |
| commands/usage | 40 | What `lychee` prints when it is called without a command, or with one that it does not know |
| commands/wasm | 140 | What `build`, `run` and `test` do with a WebAssembly module: it is written with its loader and runs in node |
| commands/wire | 150 | `lychee wire`: the released versions of the interfaces of std/wire, and the messages of a connection in words |
| constants_tests | 100 | What stands in a program as a constant lies where nothing can write: the headers of the files say so, on every system. tests/windows/constants.lych tries it |
| cycles_tests | 90 | Tests of which types can be part of a cycle of references (lower/cycles.lych): the types that it names, for small programs |
| dev/files | 90 | The site of a program with std/ui that has no server of its own: the files beside it |
| dev/front | 300 | The front of `lychee dev`: it has the ports that the program asks for, for as long as `lychee dev` runs, and passes each request on to the program, which ... |
| dev/watch | 100 | What `lychee dev` watches: the files of the program, and below its directory those that a page is made of |
| doors_tests | 280 | Tests that `lychee can` knows every way out of the library (compiler/powers/doors.lych): a function of std/ that calls the system, another language or an ... |
| events_tests | 310 | Handlers for pins and times on the simulated chips: on_pin, on_button, every, after (std/chip.lych), and the machine code of their interrupt ... |
| flash/false_chip | 240 | A false chip for tests: the boot code of an ESP32 as far as `lychee flash` uses it, with a flash memory, the lines of a board, a clock that only it moves ... |
| flash/ports | 40 | Which of the serial ports of this machine has a chip behind it |
| flash/rom | 270 | The boot code in the ROM of the ESP32 chips, over a serial port: into it, who the chip is, its registers |
| flash/wire | 110 | What stands between this computer and the chip: a few functions, so that a serial port and the false chip of the tests look the same, and the frames that ... |
| flash/write | 110 | Writes an image into the flash memory of a chip, as little of it as is needed, and checks it |
| flash_tests | 110 | `lychee flash` against a false chip: who is it, what is written and what is not, and what disturbs. lychee test compiler/flash_tests.lych |
| hardware/boards | 70 | What a chip and the boards with it have: which pins there are and what holds them |
| hardware/deaf | 80 | Loops that never wait, in a program with handlers for pins and times |
| hardware/hardware | 260 | What a program for a chip does with pins, buses and memory, held against what the chip and its board have. docs/EMBEDDED.md, "What the compiler checks" |
| hardware/uses | 560 | What a program does with the hardware, found by following its calls from main with the constants that it passes on |
| hardware_tests | 130 | Tests of what the compiler says about pins, buses and memory of a chip (compiler/hardware). lychee test compiler/hardware_tests.lych |
| interp/call | 380 | Part of interp: calls, the functions that the interpreter answers itself, runtime errors and stack traces |
| interp/check | 290 | Part of interp: the allocator of the checking mode, and how a program that it caught ends |
| interp/code | 290 | Part of interp: the optimized form of a function as words that are quick to run |
| interp/files | 460 | Part of interp: the system that a program sees when it does not meet the real one: that of the playground, and of LYCHEE_INTERP=1 |
| interp/host | 430 | Part of interp: system calls of the checking mode, which on Linux go to the real system, so that programs with files, sockets and other programs can be ... |
| interp/interp | 230 | Runs a program without machine code, by interpreting its optimized form |
| interp/repeat | 410 | Part of interp: runs a program again from its recording (tape) |
| interp/run | 450 | Part of interp: runs the instructions of the current thread |
| interp/secret | 160 | Part of interp: follows secrets through a program, in the checking mode |
| interp/shadow | 380 | Part of interp: the checking mode (LYCHEE_INTERP=check): what each byte of the program's memory may be used for |
| interp/state | 370 | Part of interp: what a running program is made of: its memory, threads and frames, and how memory is reached |
| interp/tape | 260 | Part of interp: reads a recording, which std/os_linux_record.lych has written. docs/RECORDING.md describes the file |
| interp_tests | 180 | Tests of the interpreter written in Lychee: whole programs, by their exit code, and the map of the checking mode |
| ios/app | 130 | An app for iOS around a page: its Info.plist and the files of its directory |
| ios/icon | 160 | The picture of an app for iOS: in the sizes of the system and on a ground, because iOS shows no hole in it but black |
| ios/plist | 160 | Property lists, the form in which iOS reads what an app says of itself: written as XML, read from a provisioning profile, and written as DER for the rights ... |
| ios/shell/dialogs | 150 | Part of the shell of an app for iOS: alert(), confirm() and prompt() of the page, and what stands there when it does not come |
| ios/shell/files | 50 | Part of the shell of an app for iOS: files that the page gives to the user (`app allow downloads`), who chooses the place |
| ios/shell/main | 210 | Part of the shell of an app for iOS: its start, its one screen with the browser view, its colours, and the links that open it |
| ios/shell/notes | 80 | Part of the shell of an app for iOS: notifications (`app allow notifications`), at once or later with the app closed |
| ios/shell/objc | 130 | Part of the shell of an app for iOS: Objective-C by the functions of its runtime, for what the other files do with the system |
| ios/shell/page | 260 | Part of the shell of an app for iOS: the class LycheePage, which the browser view asks for files, about links, and for dialogs |
| ios/shell/phone | 50 | Part of the shell of an app for iOS: what std/phone asks of the app by prompt("lychee:phone", ORDER): to share a text or a file, a screen that stays on, a ... |
| ios/shell | 10 | The shell of an app for iOS as one program: the files of ios/shell, which the compiler builds for iOS with each app |
| ios/sign | 260 | The signature of an app for iOS: the list of its files with their sums, and in the program the sums of its own pages, of its Info.plist, of that list and of ... |
| ios_tests | 300 | Tests of the apps for iOS that the compiler writes, by reading them again without a Mac. lychee test compiler/ios_tests.lych .github/workflows/ios.yml tries ... |
| ir/ir | 410 | The intermediate form between the typed tree and machine code |
| ir/single | 50 | Floats of 32 bits, worked out with ints: what IU_F2S and IU_S2F do, for the interpreter and the proofs |
| ir/vectors | 280 | Programs for vectors: their operations, and which register each value gets. opt/vec.lych makes them, x64/vec.lych writes them out |
| ir_tests | 520 | Tests of the back end written in Lychee, from the lowering to the executable files |
| layers_tests | 50 | Tests that the packages of the compiler are layers: each uses only those before it in the list. lychee test compiler/layers_tests.lych The language allows ... |
| limits_tests | 180 | Tests of limits for one run (`lychee run --only`), of `allow time` and `allow memory`, and of `lychee can --since` |
| load/dir | 230 | Directories as packages (docs/PACKAGES.md): which files belong to one, how it is loaded, and when a file given alone is read again with the files beside it |
| load/entry | 70 | The function with which a program starts: it calls main or the tests, and lets go of what libraries keep |
| load/fetch | 400 | `lychee add` and `lychee get`: packages from git repositories into the cache, lychee.mod and lychee.lock |
| load/library | 330 | The functions that a library made by `lychee build --lib` gives to programs in other languages |
| load/limited | 40 | The library for a program with limits: std/limits stands between it and the system |
| load/limits | 220 | The `allow` lines of lychee.mod: what a program and its packages may reach at most |
| load/load | 590 | The loader: it reads the main file, the prelude, the operating system layer and every import, and combines them into one program with the generated entry ... |
| load/names | 330 | The names each file sees: private names, clashes, `import as` |
| load/parse | 70 | Part of load: the parse of each file, which one command or the language server keeps for the next program |
| load/pkg | 380 | Packages: libraries kept in git repositories |
| load/pkg_hash | 30 | The SHA-256 of the files of a package, which lychee.lock pins |
| load/prepare | 390 | Makes the data that prepared.lych reads, when the compiler compiles itself: library.dat beside this file is empty, and `prepare` puts the data in its place |
| load/prepared | 240 | The standard library as the compiler holds it beside its source: what a file defines, without reading it, and the checked bodies of most functions ... |
| load/squeeze | 140 | Makes the source of the standard library shorter inside the compiler, about half, and long again when something reads it, which prepared.lych makes rare |
| load/std_files | 420 | The standard library inside the compiler: each file of std/ as it is when the compiler is built |
| load/std_names | 30 | The names of the standard files: those that every program starts with, and the modules |
| load/systems | 180 | A file for one system: `page.windows.lych` stands in for `page.lych` in a program for Windows |
| load/target | 390 | What the compiler knows about each system it builds for, besides the code generator itself. docs/BACKEND.md, "Adding a target", says what a new one must supply |
| looks_tests | 140 | What `lychee add` says of a package (commands/package_look.lych): nothing that it can do stays unsaid, whatever files stand in on which system |
| lookup_tests | 60 | `lychee doc` with all that a task needs: what it finds for names, modules and plain words, and how long it is |
| lower/borrow | 450 | Which references need no count of their own |
| lower/call | 460 | Lowers calls and intrinsics |
| lower/cycles | 570 | Which types of a program can form cycles of references, so that only these pay for finding them |
| lower/defer | 220 | `defer` and `errdefer`: what runs when a block is left |
| lower/emit | 310 | Writes blocks and instructions, and the reference counting of values |
| lower/expr | 510 | Lowers expressions |
| lower/facts | 440 | Facts about the program that the lowering needs: reachable functions, what each may change, slots that own their value |
| lower/fields | 280 | Fields that no program text ever gives another value than the empty one: a read of them is that value |
| lower/keep | 220 | References that a function may borrow, because something else keeps them alive |
| lower/layouts | 80 | The text that says how the structs and enums of a copied value are laid out (check.copy_defs), as the program has it: with places instead of names, so that ... |
| lower/lower | 240 | Typed tree to intermediate form |
| lower/missing | 90 | What a program reaches that its target does not have: threads, files, a network |
| lower/onto | 500 | `out += x` for texts: the longer text goes into the memory of the old one when nobody else holds that |
| lower/state | 370 | What the lowering works on: constants, the state of a function, static objects |
| lower/stmt | 520 | Lowers statements |
| lower/systems | 270 | Code for another system |
| lower/table | 80 | What every generator and the interpreter put into a program besides its code: the table of its types, and the header of an object that is never freed |
| lower/tables | 250 | Lists of constants that are only read: one object in the data of the program, for every use |
| lower/walk | 110 | `for k, v in m` over the map itself |
| lsp_tests | 260 | Tests of the language server written in Lychee: positions, parsing that goes on after errors, what the checker records, and the answers about a small document |
| lyc | 20 | The Lychee compiler written in Lychee |
| macho_tests | 140 | Tests of the files for macOS (compiler/arm64/macho.lych), on every system |
| native/bytes | 120 | Machine code while it is written, for x86-64 and ARM64: its bytes, labels, and the places to fill in |
| native/c_table | 40 | What the back ends share for programs that call C libraries: the table that the start reads, and the list of the ways in |
| native/elf | 140 | Writes a static Linux x86-64 executable (ELF64) directly, without a linker |
| native/elf_dyn | 290 | Writes the files for Linux that the loader of a C library works on: programs that call C libraries, and shared libraries |
| native/func | 90 | A function in machine code, for x86-64 and ARM64: where an operand can be, the code placed after the body, and what an emitter has to know before it starts |
| native/native | 230 | A whole program in machine code, for x86-64 and ARM64: what a generator collects and the file writers (pe.lych, elf.lych) take |
| native/pe | 320 | Writes a Windows x86-64 executable (PE32+) directly, without a linker |
| native/trace | 160 | The table for stack traces of a program for Windows or Linux, which __trace in std/prelude_trace.lych reads |
| opt/ask_first | 90 | Pass: a function that calls itself asks its own first question before the call |
| opt/bytes | 540 | Pass: loops over bytes and flags, 16 or 32 turns at a time |
| opt/bytes_ends | 220 | What a group of turns over bytes leaves behind (bytes.lych): the values that it gathers, those that the next turn or the code behind the loop reads, and ... |
| opt/bytes_enter | 310 | The way into a program for vectors over bytes (bytes.lych): what is asked before it, and what follows it |
| opt/bytes_facts | 220 | All that a program for vectors over bytes takes for granted (bytes.lych), and all that it owes the loop that it stands before |
| opt/bytes_values | 550 | What a register holds in a loop over bytes (bytes.lych): bytes, conditions as masks, places, and what is gathered; and the operations on them |
| opt/flow | 190 | Pass: control flow cleanup; and changes to lists of instructions |
| opt/fold | 480 | Passes: constants and copies, and dead code |
| opt/found | 110 | Passes: what tools/superopt found by search and proved for all values |
| opt/guards | 550 | Pass: one look before a loop in place of a check in every turn |
| opt/guards_copy | 150 | Part of the pass guards: writes the copy of the loop and the look before it |
| opt/hoist | 320 | Pass: work moved out of loops; the loops of a function, and the lists that it makes itself |
| opt/hold | 120 | Pass: constants of a loop, in registers: floats, and ints of more than 32 bits |
| opt/inline | 180 | Pass: inlining |
| opt/limits | 200 | What the ends of operands say about a result, and a test about its operands |
| opt/objects | 500 | Pass: objects that never leave their function live in registers, one for each field |
| opt/opt | 510 | Passes over the intermediate form |
| opt/proven | 120 | The check of loops that got another form: proof.compare runs both, and a loop that differs is made again without that form |
| opt/ranges | 390 | Pass: overflow and bounds checks that the values prove unnecessary |
| opt/rc | 90 | Pass: reference counts that cancel out |
| opt/renew | 160 | Pass: a new object that takes the place of an old one uses its memory, when nothing else holds that |
| opt/reuse | 360 | Pass: values already at hand |
| opt/search | 100 | Pass: four turns at a time of a loop that looks for something |
| opt/select | 230 | Pass: values chosen without a jump |
| opt/states | 410 | Pass: a copy of a loop for each state of a flag that its turns hand on |
| opt/strength | 310 | Passes: strength reduction, address folding and local rewrites |
| opt/strides | 260 | Pass: addresses that a loop steps instead of adding them up in each turn |
| opt/sums | 110 | Pass: sums of lists, many numbers at a time |
| opt/thread | 160 | Pass: ways into a test that settle it go straight on to where it leads |
| opt/turns | 300 | Pass: a loop with a few turns, always as many, becomes its turns, one after the other |
| opt/unroll | 230 | Pass: four turns of a short loop at a time |
| opt/values | 510 | Which values a register may hold at a place: what its writes allow, narrowed by the tests on the way |
| opt/vec | 590 | Pass: loops over lists, two or four turns at a time |
| opt_bytes_tests | 110 | Tests of the pass for loops over bytes (opt/bytes.lych), on instructions written by hand like those of opt_tests.lych: which loops it takes, and what stands ... |
| opt_loops_tests | 210 | Tests of the passes that change the shape of loops: opt/states.lych, opt/strides.lych and opt/unroll.lych |
| opt_make | 60 | Instructions and functions of the intermediate form in short, for the tests opt_*_tests.lych |
| opt_ranges_tests | 200 | Tests of the pass that takes checks away because of what is known of the numbers (opt/ranges.lych, opt/values.lych), on instructions written by hand: which ... |
| opt_tests | 500 | Tests of the passes over the intermediate form and of the register allocator, one at a time on instructions written by hand |
| opt_vec_tests | 260 | Tests of the passes about vectors, floats and calls that change nothing, on instructions written by hand like those of opt_tests.lych |
| parallel_tests | 180 | Tests of what a turn of `parallel for` may do (check/parallel_body.lych, check/apart.lych): lychee test compiler/parallel_tests.lych |
| paths/paths | 200 | Paths, directories and the encoding of text, for the parts of the compiler that read and write files |
| pkg_tests | 270 | Tests of packages and of the versions that `upgrade` compares |
| playground | 80 | The compiler of the playground on the website: checks main.lych and writes it as main.wasm |
| powers/all | 250 | The program and each of its packages, looked at together |
| powers/copies | 190 | The limits of packages while the program runs |
| powers/doors | 120 | Where a program reaches what is outside of it: the functions of the library that read a file, open a connection, start a program and so on, with the ... |
| powers/look | 480 | What a program can reach, found by following its calls backwards from the doors of doors.lych |
| powers/report | 190 | What a program can do, in lines for lychee.mod, and what of it goes beyond the limits there |
| powers/since | 50 | What a program and its packages can do that an earlier version of it could not |
| powers/targets | 170 | The targets of powers in words, and whether the limits of lychee.mod cover them |
| powers_tests | 460 | Tests of `lychee can` and of the limits in lychee.mod: what a program is said to do, what the compiler refuses, and what is refused while it runs |
| prepared_tests | 170 | Tests of the library as data (load/prepared.lych): what the compiler makes with it is what it makes from the source, for each target, and the data is there ... |
| proof/aims | 230 | What a loop compares and changes, and the inputs that are aimed at that (inputs.lych): every number that turns begin with against every element that ... |
| proof/cover | 180 | What a comparison has shown: which way each condition of the loop went in turns that the vectors made, and which of them needs more inputs, made for it by ... |
| proof/facts | 250 | What is known about the registers of a function before a loop, read from its instructions: where each one is written, which blocks every way to the loop ... |
| proof/form | 220 | What a comparison is about as plain bytes: a function before and after a pass, and its loops |
| proof/inputs | 600 | Made-up registers and memory for a loop, as they could be when the program comes to it (proof.lych) |
| proof/machine | 390 | A small machine that runs the blocks of a loop in the intermediate form, on made-up registers and memory |
| proof/numbers | 300 | The numbers of made-up inputs (inputs.lych): ints and floats near what matters, lists and their elements |
| proof/proof | 290 | Whether a loop and what a pass made of it do the same: both run on a small machine with made-up inputs |
| proof/smaller | 190 | A loop over a block of 4,096 elements is run with a smaller block: the numbers of both forms that are large become smaller ones in the same way |
| proof/steer | 420 | Inputs that are made for a way of a condition that seldom comes (cover.lych) |
| proof/team | 130 | The comparison on threads beside the passes: a pass goes on with what it made, and hears at the end which loops were wrong |
| proof/vectors | 350 | The same machine for a program for vectors (ir/vectors.lych): lane by lane, as its operations are described there, and with nothing of the generators, which ... |
| proof_tests | 220 | Tests of the check of loops that got another form (proof): it lets a right one pass and finds faults in a wrong one, written by hand here, so that no pass ... |
| proved/proved | 100 | Fills opt/known.dat, when the compiler compiles itself: the names of the comparisons of loops (proof) that found nothing wrong |
| proved_tests | 110 | The comparisons of loops that a compiler knows from its own build (compiler/proved): what a name depends on, and that a name is found when it is there and ... |
| replay_tests | 290 | Tests of `run --record` and `replay`: programs that are recorded in machine code and repeated by the interpreter, questions about them, and damaged recordings |
| review_tests | 180 | Tests of `lychee review`: what it says of a change in a small repository, and what it does not run |
| riscv/alloc | 270 | Machine registers of RISC-V for the values of a function, by linear scan as in back/regalloc.lych |
| riscv/arith | 490 | Arithmetic and comparisons of 64-bit values with RISC-V instructions of 32 bits |
| riscv/depth | 80 | The most stack that a program can take, along its calls |
| riscv/elf | 70 | The ELF file of a chip image, for debuggers, disassemblers and tools that write flash memory |
| riscv/emit | 410 | Machine code of one RISC-V function: frame, moves around calls, and jumps of the right size |
| riscv/enc | 210 | Encodes instructions of RV32IMC: 4 bytes, or 2 where the compressed set has the same instruction |
| riscv/flow | 220 | Which values of a RISC-V function are needed later, and what can go away because of it |
| riscv/lir | 200 | Instructions of RISC-V (RV32IM) before registers are chosen: a flat list per function, on values of 32 bits |
| riscv/range | 230 | Which values fit in 32 bits: ranges of every register, through the whole program, for chips of 32 bits |
| riscv/riscv | 490 | RISC-V (RV32IMC) for chips without an operating system: from the lowered program to the image for the flash memory |
| riscv/select | 490 | From the optimized form to RISC-V instructions on halves of 32 bits: operands, control flow, memory and calls |
| riscv/stubs | 420 | Machine code for a RISC-V chip that is not a function of the program: start, exceptions, and the primitives of std/os_chip*.lych |
| riscv/trace | 60 | The table for stack traces on a chip, which std/os_chip_trap.lych reads and describes |
| rv_tests | 500 | Tests of the RISC-V back end for chips, and of its simulator |
| server/doc | 190 | `doc`: public names with the comments above them, as text: of a file, a package or a module, or of single functions of the library, wherever they are |
| server/json | 60 | Reading and building the JSON messages of `mcp` and `lsp` |
| server/lookup | 450 | `doc` for all that a task needs in one call: names, modules and plain words such as "child process" |
| server/lsp | 450 | The language server: `lychee lsp` speaks the Language Server Protocol 3.17 on standard input and output |
| server/lsp_check | 340 | Part of lsp: one check of a document with everything it imports, and the tables that the queries read |
| server/lsp_complete | 500 | Part of lsp: what can be written at a cursor: completion, and the help on the call around it |
| server/lsp_names | 490 | Part of lsp: what the name at a place of the source refers to, from the notes of the checker and, where it left none, from the tokens around the name |
| server/lsp_refs | 170 | Part of lsp: where a symbol is defined and every place it is written, for "go to definition", "find references" and "rename" |
| server/lsp_show | 430 | Part of lsp: a symbol as text: the labels of functions, the page of a hover, the diagnostics and the outline of a document |
| server/lsp_text | 160 | Part of lsp: positions, ranges and addresses of files as the protocol writes them |
| server/mcp | 390 | `mcp`: the compiler as a Model Context Protocol server on stdin and stdout, one JSON-RPC message per line |
| server/needs | 40 | What the type parameters of generic functions need, for the signatures that `summary` and `doc` print |
| server/start | 230 | `start`: for the words of a task, the example that fits best and the signatures of the library that go with it, to follow instead of working out how a ... |
| server/summary | 320 | `summary <file\|dir\|module>`: the public signatures of a file, a package, a standard module or the core library |
| shape/fit | 180 | Whether a program with one set of types can talk to a program with another: the rule for released versions, used when a program is compiled and when a ... |
| shape/shape | 190 | The types that two programs exchange (std/wire) as a text, and that text read again |
| shape/show | 130 | Messages of std/wire as a person reads them: `lychee wire read` |
| shape/turn | 230 | Values as bytes (docs/WIRE.md): read by their types, written as another version of these types has them, and shown |
| shape_tests | 390 | Tests of compiler/shape: the types of std/wire as a text, whether two versions fit, and values turned from one into the other.   lychee test ... |
| slips_tests | 140 | Slips from other languages: the fix of each message, done as it says, gives a program that does what was meant |
| spec_tests | 150 | What `lychee spec` leaves out, and why that is safe |
| stage1 | 50 | The first stage of a build from a released compiler (tools/build.lych): only `build`, for Windows and Linux |
| start_tests | 100 | `lychee start`: which example it picks for a task, how long its answer is, and that every example compiles |
| syntax/ast | 340 | Syntax tree of a Lychee file, as built by parser.lych and printed by printer.lych |
| syntax/fixes | 320 | The fix of a diagnostic as changes to the text, where it is mechanical, and diagnostics as JSON |
| syntax/lexer | 500 | Source text to tokens |
| syntax/lexer_texts | 120 | Lexer of texts and characters: escapes, and the code inside `${ }` |
| syntax/parser | 540 | Tokens to syntax tree, or error messages with fix hints |
| syntax/parser_c | 190 | Part of parser: structs, and what only declarations for C have: `extern struct`, `out`, blocks of functions of one library |
| syntax/parser_expr | 490 | Parser of expressions and calls |
| syntax/parser_literal | 260 | Parser of the literals of structs and functions, and of the tokens that tell them apart |
| syntax/parser_own | 30 | Part of parser: `type Cents int`, a type of its own over a number or a text |
| syntax/parser_stmt | 400 | Parser of statements and blocks |
| syntax/parser_tokens | 310 | What the parser is made of: reading tokens, layout of bracketed items, node ids and comments |
| syntax/printer | 540 | Syntax tree back to canonical Lychee source |
| syntax/printer_items | 180 | Part of printer: functions, structs, enums, the other items of a file, and types |
| syntax/slips | 560 | Slips: forms of other languages that the parser stumbles over, said with the text to write in their place |
| syntax/words | 90 | The words and symbols of the language, for the lexer |
| systems_tests | 130 | A file for one system: `page.windows.lych` in the place of `page.lych`, in an import and in a package. lychee test compiler/systems_tests.lych |
| tests | 380 | Tests of the Lychee front end written in Lychee |
| tools_tests | 130 | Tests of the commands fmt and doc and of the options of test |
| tree/tast | 570 | The typed, lowered program that check/check.lych produces for the code generator |
| tree/tast_walk | 200 | Walks over the typed tree |
| wasm/cfg | 340 | The shape of a function's blocks as WebAssembly wants it: from a graph with jumps to nested blocks and loops |
| wasm/code | 210 | What the generator of WebAssembly knows about the module: shapes of functions, numbers as bytes, static data |
| wasm/emit | 440 | Pushes values in WebAssembly: operands, memory operands, conditions and instructions without effects |
| wasm/func | 390 | One function in WebAssembly: its blocks as nested code, its locals, and the values that need none |
| wasm/inst | 350 | Instructions with effects in WebAssembly: checked arithmetic, traps, reference counts, calls, stores |
| wasm/keeps | 130 | Calls that let go of what they were given, in a page |
| wasm/loops | 170 | Loops of functions that run once, as functions of their own |
| wasm/texts | 80 | The texts of a page: they come without what every text object has in memory, which __wasm_texts of std/os_wasm.lych adds before the program starts |
| wasm/waits | 220 | Functions that can wait, for WebAssembly programs with threads: code to leave them in the middle and to come back |
| wasm/wasm | 590 | WebAssembly: from the optimized form (ir/ir.lych) to a module, encoded here byte by byte |
| wasm_tests | 450 | Tests of the WebAssembly back end |
| x64/arith | 420 | Machine code of arithmetic: checked, integer, division, floats |
| x64/asm | 340 | Encoding of x86-64 instructions, labels and jumps |
| x64/callback | 80 | What stands between the system and a function of the program that it calls: the ways in for callbacks |
| x64/clib | 320 | Calls of C functions through a piece of code of their own, which turns the convention of Lychee functions into that of the system; and the start of a ... |
| x64/crypto_code | 1120 | Written by tools/gen_stubs.py; do not edit |
| x64/func | 420 | A function as a whole: prologue, epilogue, early returns, the code out of line, calls |
| x64/inst | 410 | Instructions of the intermediate form to machine code |
| x64/lib | 120 | The ways into a library made of Lychee (`lychee build --lib`): from C and whatever speaks its language |
| x64/operands | 380 | The state of the emitter of a function, and where its values are: registers, stack slots, memory |
| x64/shrink | 140 | Jumps in their short form: the code of a function as it would be if it had been written with them from the start |
| x64/vec | 440 | Programs for vectors (ir/vectors.lych) to machine code: with AVX2 four lanes at a time, and with SSE2, which every processor has, two |
| x64/vec_bytes | 130 | Programs for vectors over bytes (opt/bytes.lych) to machine code: 32 lanes with AVX2, then 16 with SSE2 for what is left, or for all where the processor has ... |
| x64/x64 | 320 | Intermediate form to x86-64 machine code, the same for Windows and Linux |
| xt_tests | 490 | Tests of the Xtensa back end for the ESP32-S3, and of its simulator |
| xtensa/emit | 530 | Machine code of one Xtensa function: frame, moves around calls, constants, and jumps of the right size |
| xtensa/enc | 290 | Encodes instructions of Xtensa LX7, the processor of the ESP32-S3: 3 bytes, or 2 where a short form exists |
| xtensa/image | 40 | The file format that the boot code of the ESP32-S3 loads into RAM, from the serial port or from the start of the flash memory |
| xtensa/legal | 360 | From the instructions that RISC-V and Xtensa share to those that Xtensa has: carries, constants, comparisons, addresses |
| xtensa/stubs | 290 | Machine code for the ESP32-S3 that is not a function of the program: start, exceptions, and the primitives of std/os_chip*.lych |
| xtensa/threads | 260 | Machine code for threads on the two processors of the ESP32-S3: std/os_chip_threads.lych says what is where in memory, and in which order the locks come |
| xtensa/xtensa | 320 | Xtensa LX7 for the ESP32-S3: from the optimized program to the image for the flash memory or for RAM |

| `std/` | Lines | What it is |
|---|---|---|
| ai | 320 | Language models of any provider, over the two forms of request that nearly all of them take |
| ai_call | 240 | Part of std/ai: a request sent, waited for within its time, and sent again after errors that pass |
| ai_read | 400 | Part of std/ai: an answer put together from the pieces in which it comes, in both forms |
| ai_send | 230 | Part of std/ai: messages and tools, and the text of a request in both forms |
| app | 100 | One project that is a server, a page and an app for phones |
| app_accounts | 250 | Part of std/app: accounts with a name and a password, and the sessions of the devices |
| app_files | 130 | Part of std/app: the page around a program, its look, and what makes it start without a network |
| app_later | 230 | Part of std/app: changes that wait for a connection. app_later writes a change on the device and sends it when it can |
| app_page | 600 | Part of std/app: the side of the page |
| app_serve | 560 | Part of std/app: the side of the server: accounts, the files of the page, and the functions for it |
| app_view | 110 | Part of std/app: what the user sees around the page of a program: the form for signing in, the head, and the words at the bottom |
| app_wires | 20 | Part of std/app: the way to std/app.js, which the loader of a page with std/app has |
| args | 320 | Command-line arguments as a struct or an enum, read by the usage text that --help prints |
| big | 230 | Whole numbers of any size, and exact fractions |
| big_div | 280 | Part of std/big: division, square root and greatest common divisor of magnitudes |
| big_frac | 170 | Part of std/big: exact fractions |
| big_mod | 120 | Part of std/big: powers and inverses modulo a number |
| big_mul | 400 | Part of std/big: sizes, sums and products of magnitudes |
| big_ntt | 200 | Part of std/big: products of thousands of limbs by number-theoretic transforms |
| big_text | 160 | Part of std/big: decimal text to magnitudes and back |
| bmi270 | 110 | Driver of the motion sensor BMI270 on I2C: identity, clock and temperature; acceleration and rotation once it has its program |
| bus | 190 | I2C and SPI for sensors and displays: the same driver on a microcontroller, on Linux, and against a recording on any computer |
| bus_chip | 260 | The wires of std/bus on a microcontroller: I2C at any two pins, SPI by a controller of the chip |
| bus_linux | 110 | The wires of std/bus on Linux: the devices /dev/i2c-* and /dev/spidev*, by calls of the system |
| bus_none | 30 | The wires of std/bus where a system has none for programs: Windows and WebAssembly |
| bus_tape | 190 | Recordings of std/bus: what went over a bus as lines of text, and the same lines in the place of the device |
| chip | 410 | The pins and device registers of a microcontroller, for programs built with --target esp32c3 or esp32s3 |
| chip_sleep | 200 | Part of std/chip: the watchdog, sleep, and why the program started |
| complex | 10 | The complex number that std/linalg and std/solve return |
| compress | 150 | Compressed data: gzip, zlib and bare deflate, whole or in pieces |
| compress_deflate | 540 | Part of std/compress: packing into deflate (RFC 1951), whole or in pieces |
| compress_formats | 150 | Part of std/compress: gzip and zlib, what they put around deflate data, whole and in pieces |
| compress_huffman | 100 | Part of std/compress: Huffman codes for the numbers that deflate has to write |
| compress_inflate | 430 | Part of std/compress: unpacking deflate (RFC 1951) in pieces of any size |
| compress_sums | 60 | Part of std/compress: the checksums at the end of gzip, zlib and zip data |
| crypto | 140 | Cryptography |
| crypto_aes | 250 | Part of std/crypto: the AES block cipher, in constant time without its instructions |
| crypto_bignum | 250 | Part of std/crypto: big numbers and arithmetic modulo a number |
| crypto_chacha | 480 | Part of std/crypto: ChaCha20 and Poly1305 |
| crypto_ecdsa | 400 | Part of std/crypto: the curves P-256 and P-384, and ECDSA signature checks |
| crypto_gcm | 310 | Part of std/crypto: AES-GCM |
| crypto_inverse | 130 | Part of std/crypto: 1/x modulo an odd number of 256 bits, in constant time |
| crypto_password | 230 | Part of std/crypto: password hashing, PBKDF2 and scrypt |
| crypto_rsa | 190 | Part of std/crypto: RSA signature checks |
| crypto_rsa_sign | 240 | Part of std/crypto: making RSA signatures (PSS and PKCS #1 v1.5), in constant time |
| crypto_sha512 | 110 | Part of std/crypto: SHA-512 and SHA-384 |
| crypto_sign | 410 | Part of std/crypto: ECDSA signatures and keys, and ECDH, in constant time |
| crypto_x25519 | 290 | Part of std/crypto: X25519 |
| csv | 120 | CSV text as rows of fields, following RFC 4180 |
| csv_read | 400 | Part of std/csv: rows read one at a time, from a file or from any source of pieces |
| db | 460 | Embedded database in one file, with a write-ahead log |
| db_again | 160 | Part of std/db: a database that an error of the system has closed is opened again, for a site that goes on (std/web_many) |
| db_aside | 420 | Part of std/db: pages as they were for readers of an older state, and the shared block of an open database (std/db_share) |
| db_check | 150 | Part of std/db: whether a file is sound |
| db_compact | 170 | Part of std/db: giving free pages back, by moving the last pages of the file into them |
| db_decimal | 260 | Part of std/db: the order of values in a program that uses std/decimal, where 9.5 comes before 12.50 and both before any text |
| db_found | 140 | Part of std/db: the rows that a query finds, kept as they are stored until it is known which of them are wanted, and read from there into structs |
| db_group | 210 | Part of std/db: queries with `join`, `group` or `sum` |
| db_holds | 120 | Part of std/db: the list of what a thread holds of the shared databases, turns and slots, so that a runtime error or the end of the thread can give all of ... |
| db_log | 410 | Part of std/db: transactions, the write-ahead log and recovery |
| db_pages | 550 | Part of std/db: bytes, the frame cache, pages and overflow values |
| db_request | 300 | Part of std/db: the requests of a server that run beside each other on one database |
| db_rows | 320 | Part of std/db: rows to bytes and back |
| db_scan | 330 | Part of std/db: the conditions of a query, prepared once for a whole scan, and what a scan does with a row where it lies: test it, add it up, or keep it ... |
| db_search | 120 | Part of std/db: finding a key in a page, decoded or as it lies in its image |
| db_share | 600 | Part of std/db: one database, several threads |
| db_spill | 180 | Part of std/db: transactions larger than memory, whose pages go to the log before the commit |
| db_tables | 520 | Part of std/db: tables, indexes and queries |
| db_test | 40 | Part of std/db: a database for a test |
| db_tree | 440 | Part of std/db: the tree of keys: find, set, split, unset, walk |
| decimal | 460 | Exact decimal numbers, for money |
| decimal_long | 220 | Part of std/decimal: whole numbers of any length, for amounts of more than 18 digits |
| deque | 70 | A queue with two ends: push and pop at the front and at the back |
| encoding | 200 | Hex and base64 text encodings of bytes |
| fourier | 270 | The Fourier transform, convolution and spectra |
| fourier_run | 490 | Part of std/fourier: the transform itself, on addresses |
| fourier_signal | 130 | Part of std/fourier: windows, power spectra and filters |
| fs | 330 | File access |
| fs_path | 110 | Part of std/fs: paths as text |
| fs_tree | 180 | Part of std/fs: copies of files and directories, directories with all that is in them, and temporary ones |
| hash | 150 | Hash functions |
| heap | 110 | A priority queue: items come out smallest key first |
| host | 190 | What the interpreter of the compiler needs from the machine: words in a list of bytes, and on Linux the calls of the system with buffers in such a list |
| html_tag | 190 | Part of std/template and std/web: one tag of HTML as a browser reads it, entities, and whether an address stays on the site |
| http | 430 | Minimal blocking HTTP/1.1 server |
| http_acme | 540 | Part of std/http: certificates asked for and renewed by the server itself, with ACME (RFC 8555) |
| http_client | 580 | HTTP/1.1 client, loaded by import "std/http" |
| http_conn | 580 | Part of std/http: one connection of http_serve, from the bytes read to the answer sent |
| http_dev | 20 | Part of std/http: what is otherwise for a server under `lychee dev`, which here is nothing |
| http_dev_on | 40 | Part of std/http, for programs that `lychee dev` builds, in the place of std/http_dev: `lychee dev` has the port that the program asks for and passes on ... |
| http_file | 120 | Part of std/http: files as answers, ranges and content types |
| http_gzip | 210 | Part of std/http: answers packed with gzip, when that is safe and pays, and the client that unpacks them |
| http_loop | 180 | Part of std/http: the event loop of a worker of http_serve |
| http_open | 280 | Part of std/http: servers that are opened before they serve, on an address of their own, and that end alone; and the end of every server |
| http_pieces | 290 | Part of std/http: answers that come bit by bit, and how a handler learns that its client has left |
| http_seats | 280 | Part of std/http: the threads of http_serve, which change places when a handler takes long |
| http_serve | 490 | Part of std/http: http_serve, its workers and the event loop |
| http_stream | 220 | Part of std/http: answers that the client reads piece by piece, and server-sent events |
| http_tls | 230 | Part of std/http: https for http_serve, and the redirect to it |
| http_try | 80 | Part of std/http: a request that is sent again after an error that may pass (http_try) |
| http_typed | 50 | Part of std/http: requests as values of a declared type, and errors that carry their status |
| http_upload | 390 | Part of std/http: large uploads that go to files |
| http_url | 100 | Part of std/http: the URL of a request, taken apart |
| jobs | 330 | Work for later, kept in a table of std/db until it is done |
| jobs_times | 90 | Part of std/jobs: jobs that come again and again |
| js | 60 | JavaScript around a program built with --target wasm: a page, or node |
| json | 380 | JSON values, parsing and writing, and typed conversion |
| json_dyn | 520 | Part of std/json: Dyn, a JSON value without a declared type |
| json_rows | 210 | Part of std/json: rows of a database read straight into structs |
| json_text | 430 | Part of std/json: texts and whole numbers of JSON, eight bytes at a time |
| json_typed | 590 | Part of std/json: json_decode, json_encode and form_decode for any type |
| limits | 510 | The limits of a program (`allow` in its lychee.mod) while it runs |
| linalg | 250 | Vectors and matrices of floats |
| linalg_deflate | 210 | Part of std/linalg: finds eigenvalues at the end of a Hessenberg matrix before the shifted QR steps have isolated them (aggressive early deflation, Braman, ... |
| linalg_divide | 220 | Part of std/linalg: eigenvalues and vectors of a large symmetric tridiagonal matrix by divide and conquer (Cuppen; Gu and Eisenstat 1995; dstedc of LAPACK) |
| linalg_divide_svd | 170 | Part of std/linalg: singular values and vectors of a large bidiagonal matrix by divide and conquer (Gu and Eisenstat 1995; dbdsdc of LAPACK), with the tools ... |
| linalg_eig | 320 | Part of std/linalg: eigenvalues and eigenvectors of any square matrix |
| linalg_eigen | 170 | Part of std/linalg: eigenvalues of symmetric matrices |
| linalg_expm | 40 | Part of std/linalg: the exponential of a matrix |
| linalg_house | 110 | Part of std/linalg: reflections of Householder, one at a time and many at once |
| linalg_loops | 460 | Part of std/linalg: the loops everything else is made of, on addresses |
| linalg_qr | 170 | Part of std/linalg: QR factors and least squares |
| linalg_schur | 500 | Part of std/linalg: the real Schur form of a square matrix, a = z t z^T with z orthogonal and t upper triangular but for 2x2 blocks on its diagonal, one for ... |
| linalg_solve | 380 | Part of std/linalg: linear systems, LU and Cholesky |
| linalg_svd | 460 | Part of std/linalg: singular values, and what is read from them |
| linalg_waves | 180 | Part of std/linalg: many rotations of the rows of a matrix, saved and then done together |
| log | 380 | Log lines with a level and fields, counters and times |
| log_metrics | 350 | Part of std/log: counters and times, given out as text for Prometheus |
| mail | 130 | Sending mail through a mail server |
| mail_dkim | 100 | Part of std/mail: signing a message for a domain (DKIM, RFC 6376), with rsa-sha256 |
| mail_form | 270 | Part of std/mail: a message as a struct becomes the text that travels (RFC 5322 and MIME) |
| mail_smtp | 380 | Part of std/mail: the address of a mail server, and the conversation with it (SMTP, RFC 5321; submission, RFC 6409 and 8314) |
| mail_text | 310 | Part of std/mail: the text of a message in the forms that mail can carry: addresses, header lines, quoted-printable and base64 |
| math | 510 | Floating point math in pure Lychee |
| math_fma | 160 | Part of std/math: a * b + c rounded once |
| math_int | 150 | Part of std/math: functions over ints |
| math_trig | 440 | Part of std/math: trigonometric and hyperbolic functions |
| net | 290 | Connections over TCP and TLS, and datagrams over UDP, for programs that speak a protocol of their own |
| net_bytes | 70 | Part of std/net: whole numbers of 2, 4 and 8 bytes inside binary data |
| net_conn | 400 | Part of std/net: a connection from the inside, with or without TLS, and how long it may take |
| net_served | 130 | Part of std/net: the server side of TLS |
| net_udp | 100 | Part of std/net: datagrams over UDP |
| notify | 60 | Notifications in an app for a phone, `lychee build --target android` with `app allow notifications` |
| oauth | 230 | Sign in with others: any OpenID Connect provider (Google, Microsoft, Keycloak, Auth0 ...), GitHub, and passkeys |
| oauth_fetch | 250 | Part of std/oauth: what is asked of the provider: its addresses, its keys, tokens |
| oauth_token | 210 | Part of std/oauth: ID tokens (OpenID Connect Core 3.1.3.7, RFC 7515 to 7519) and the keys that sign them |
| os_chip | 490 | System layer for a chip without an operating system: what the ESP32-C3 and the ESP32-S3 share |
| os_chip_c3 | 190 | The ESP32-C3: its serial ports, pins and exceptions, for os_chip.lych and std/chip |
| os_chip_float | 320 | Floats of 64 bits without hardware (IEEE 754, to the nearest, ties to even), with the results of x86-64 |
| os_chip_heap | 600 | The heap of a chip: a fixed piece of memory, blocks in steps of 16 bytes, neighbours joined when it is full |
| os_chip_lacks | 90 | What a chip without an operating system does not have, for std modules that name it: files and sockets |
| os_chip_math | 170 | Arithmetic that a 32-bit chip lacks: division of 64-bit numbers and checked products |
| os_chip_parallel | 250 | `parallel for` on the two processors of the ESP32-S3; std/prelude_parallel.lych has the rest |
| os_chip_s3 | 320 | The ESP32-S3: its serial ports, pins and exceptions, for os_chip.lych and std/chip |
| os_chip_text | 160 | Text functions of the prelude for a chip of 32 bits, which reads words only at multiples of four |
| os_chip_threads | 570 | Threads on the two processors of the ESP32-S3 |
| os_chip_trap | 600 | The report of errors on a chip: the message, the line and the calls, sent to the serial port |
| os_lib | 390 | Libraries made of Lychee (`lychee build --lib`): what stands between the program that loads one and its functions |
| os_linux | 580 | Operating system layer for Linux x86-64 |
| os_linux_arm64 | 200 | Operating system layer for Linux on ARM64: what differs from x86-64 |
| os_linux_clib | 310 | Programs for Linux that call C libraries: the loader is found, the libraries are opened, threads are made as C makes them |
| os_linux_dirs | 280 | Operating system layer for Linux: what a path is, whole directories, processes and memory |
| os_linux_files | 360 | Operating system layer for Linux: files |
| os_linux_lib | 140 | Libraries made of Lychee, for Linux: threads of the host, faults, the environment |
| os_linux_net | 580 | Operating system layer for Linux: sockets, for std/http and its client |
| os_linux_proc | 590 | Operating system layer for Linux: programs that std/proc starts, watches and ends |
| os_linux_profile | 70 | Operating system layer for Linux: the clock of `lychee profile` where the counters of the kernel are forbidden, and its file (std/profile.lych) |
| os_linux_record | 490 | Operating system layer for Linux: what a program built with --record adds to itself |
| os_linux_record_calls | 260 | Part of os_linux_record: which system calls of a recorded program are written down, and how, and its environment |
| os_linux_run | 590 | Operating system layer for Linux: running other programs |
| os_macos | 340 | Operating system layer for macOS on Apple silicon: what differs from Linux |
| os_macos_calls | 380 | Part of std/os_macos.lych: the system calls that std/os_linux*.lych make, by their numbers there, as functions of libSystem |
| os_macos_lib | 110 | Libraries made of Lychee, for macOS: threads of the host, faults, the environment |
| os_macos_net | 300 | Part of std/os_macos.lych: sockets, names of hosts, and waiting for many descriptors with kqueue |
| os_macos_proc | 540 | Part of std/os_macos.lych: other programs, and what the system knows about them |
| os_macos_profile | 80 | Operating system layer for macOS: the clock of `lychee profile` and its file (std/profile.lych) |
| os_wasm | 600 | Operating system layer for WebAssembly, over WASI preview 1: the process, memory, clocks and what WebAssembly lacks. std/os_windows.lych and ... |
| os_wasm_files | 540 | Operating system layer for WebAssembly: files, for std/fs and std/db |
| os_wasm_threads | 220 | Threads and channels for WebAssembly, for programs that call spawn: each thread is an instance of the module |
| os_windows | 600 | Operating system layer for Windows |
| os_windows_dirs | 290 | Operating system layer for Windows: what a path is, whole directories, processes and memory |
| os_windows_files | 510 | Operating system layer for Windows: files |
| os_windows_lib | 60 | Libraries made of Lychee, for Windows: threads of the host, faults, memory for results |
| os_windows_net | 460 | Operating system layer for Windows: sockets, for std/http and its client |
| os_windows_proc | 380 | Operating system layer for Windows: programs that std/proc starts, watches and ends |
| os_windows_profile | 150 | Operating system layer for Windows: the clock of `lychee profile` and its file (std/profile.lych) |
| os_windows_run | 590 | Operating system layer for Windows: running other programs, and threads that only compute |
| pack | 140 | Numbers as the bytes that a graphics card, a sound device or a file wants: 32-bit floats, 32-bit and 16-bit whole numbers |
| passkey | 200 | Part of std/oauth: passkeys (WebAuthn Level 2): signing in with the lock of a phone or computer |
| passkey_read | 160 | Part of std/oauth: what an authenticator says: CBOR (RFC 8949), COSE keys (RFC 9053) and its data (WebAuthn 6.1) |
| pdf | 440 | PDF files: invoices, reports, receipts |
| pdf_file | 190 | Part of std/pdf: the file, its objects and the table of their places |
| pdf_image | 470 | Part of std/pdf: reads JPEG and PNG as far as a PDF needs it |
| pdf_metrics | 80 | Part of std/pdf: how wide the letters of the 14 standard fonts are, which every reader of PDF has, in thousandths of the size |
| pdf_table | 200 | Part of std/pdf: tables |
| pdf_text | 380 | Part of std/pdf: from a text to lines of a font, and these onto the page |
| pdf_ttf | 310 | Part of std/pdf: reads a TrueType font, and makes a smaller one of the letters that a document uses |
| peer | 180 | Servers whose certificate a person has accepted, for an app with `app allow peers` (docs/ANDROID.md) |
| phone | 140 | What a phone has around its page, for an app (docs/ANDROID.md); in a browser as far as that has it |
| postgres | 160 | A client for PostgreSQL |
| postgres_conn | 340 | Part of std/postgres: the address of a database, opening a connection, and who is who |
| postgres_md5 | 70 | Part of std/postgres: MD5 (RFC 1321), which only old servers ask for, and the boot code of chips (host_md5 of std/host) |
| postgres_pool | 300 | Part of std/postgres: the pool of connections that threads share, and transactions |
| postgres_values | 190 | Part of std/postgres: values between the text of PostgreSQL and that of programs |
| postgres_wire | 470 | Part of std/postgres: messages of the protocol (version 3.0), queries and their answers |
| prelude | 410 | Lychee runtime and core library |
| prelude_berths | 160 | Core library: system threads that wait for the next `spawn` |
| prelude_c | 250 | Core library: values of `extern struct` in the memory of a C library, and what `out` parameters bring back |
| prelude_channels | 350 | Core library: channels, and select over several of them |
| prelude_copies | 320 | Core library: copies of values between threads |
| prelude_cuts | 130 | Core library: the pieces of a text that a program only looks at (compiler/check/cuts.lych): `p := split(s, sep)` as the list of where the pieces end. step ... |
| prelude_cycles | 420 | Core library: values that refer to each other: the state of the search for them, and when it runs |
| prelude_cycles_groups | 360 | Core library: steps 3 to 5 of the search for values that only refer to each other (its beginning is in std/prelude_cycles_search.lych): their groups, the ... |
| prelude_cycles_objects | 320 | Core library: what a search for cycles may know of the objects of the heap (std/prelude_cycles.lych says when there is one): how it goes through them, what ... |
| prelude_cycles_search | 440 | Core library: the search for values that only refer to each other: its steps, and what is in use |
| prelude_decimals | 340 | Core library: whole numbers of any length in base 10^9, for the exact text of floats |
| prelude_find | 220 | Core library: the place of a text inside another one, from the start and from the end |
| prelude_floats | 530 | Core library: floats to text and back, exactly |
| prelude_format | 310 | Core library: rounding, fmt, repeat and padding |
| prelude_handover | 350 | Core library: what the helpers of a `parallel for` give to the thread that has the loop, and how that thread finds out that it had better run the loop alone |
| prelude_heap | 450 | Core library: the heap |
| prelude_keys | 360 | Core library: maps whose keys are structs, enums, bools or bytes, stored as plain words |
| prelude_large | 240 | Core library: large blocks of the heap, which grow in place |
| prelude_lists | 570 | Core library: what the compiler calls for lists and texts: make, join, slice, grow, append, remove |
| prelude_longer | 110 | Core library: `out += x` on texts, where the longer text goes into the memory of the old one (compiler/lower/onto.lych) |
| prelude_maps | 540 | Core library: maps, an insertion-ordered hash table |
| prelude_order | 140 | Core library: `sort(xs, (a, b) => a.k < b.k)`, which the compiler sees to be a sort by a key (compiler/check/order.lych): the keys side by side are sorted ... |
| prelude_parallel | 580 | Core library: `parallel for`, a loop whose turns run on all processors at the same time |
| prelude_ranges | 140 | Core library: what changes many elements of a list or a map at once: `clear(xs)` and `xs[a..b] = ys` |
| prelude_show | 230 | Core library: text form and equality of any value, guided by type descriptors |
| prelude_sort | 580 | Core library: map, filter, fold and sorting |
| prelude_system | 370 | Core library: arguments, input, time, random numbers, environment and other programs |
| prelude_text | 530 | Core library: functions over texts, and small ones over numbers and lists |
| prelude_threads | 470 | Core library: threads, spawn and wait, and the memory that threads share |
| prelude_trace | 520 | Core library: recover points and stack traces |
| proc | 150 | Programs that are started without waiting for them: how they are doing, what they use, and an end that reaches all they started |
| proc_open | 530 | Part of std/proc: programs whose input and outputs are channels |
| profile | 80 | What `lychee profile` puts into a program besides itself: samples of where it is, written to the file that LYCHEE_PROFILE names |
| regex | 580 | Regular expressions without backtracking blowup |
| regex_back | 260 | Part of std/regex_full: the run that tries one path after the other and goes back |
| regex_full | 210 | Regular expressions with everything, and with a limit of steps |
| regex_letters | 200 | Part of std/regex: the letters of a text, one by one, and the sets of them that a class stands for |
| regex_parse | 440 | Part of std/regex: the pattern to a tree |
| regex_quick | 230 | Part of std/regex: the short way for patterns and texts that need no more, which is nearly all of them |
| regex_run | 580 | Part of std/regex: runs a compiled pattern over a text |
| replay | 30 | What `lychee replay` puts into a program that it repeats to answer a question (compiler/commands/ replay_spots.lych) |
| serial | 290 | Serial ports: boards, sensors, modems and everything behind a USB cable that is one |
| serial_linux | 130 | The wires of std/serial on Linux: terminals like /dev/ttyACM0 and /dev/ttyUSB0, by calls of the system (termios2, which takes any speed) |
| serial_macos | 200 | The wires of std/serial on macOS: terminals like /dev/cu.usbmodem1101, by calls of libSystem |
| serial_none | 20 | The wires of std/serial where a system gives programs no serial ports: WebAssembly and chips |
| serial_windows | 200 | The wires of std/serial on Windows: COM ports, by calls of the system, which gets lists of bytes that are as large as it is told |
| solve | 430 | Equations, integrals, differential equations, minima, splines, curve fitting |
| solve_calculus | 210 | Part of std/solve: integrals and differential equations |
| solve_fit | 390 | Part of std/solve: fitting a formula to data, minima with bounds, integrals over areas |
| solve_linprog | 350 | Part of std/solve: linear programming |
| solve_minima | 210 | Part of std/solve: minima of functions |
| solve_spline | 170 | Part of std/solve: curves through points |
| solve_stiff | 340 | Part of std/solve: stiff differential equations, and stopping at an event |
| sparse | 140 | Sparse matrices: those with so many zeros that only the other numbers are kept |
| sparse_direct | 260 | Part of std/sparse: linear systems by elimination, in an order that keeps most zeros |
| sparse_solve | 230 | Part of std/sparse: linear systems by steps that come closer to the solution, each of which costs little more than a product with the matrix |
| special | 270 | The error function, gamma and beta |
| special_inc | 300 | Part of std/special: the incomplete gamma and beta functions and their inverses |
| st7789 | 90 | Driver of the display controller ST7789, colour screens of up to 240 by 320 dots on SPI |
| stats | 410 | Statistics: what data says, distributions, tests |
| stats_dist | 320 | Part of std/stats: distributions, their densities, their parts and the inverse |
| stats_random | 160 | Part of std/stats: random numbers of the distributions |
| stats_sums | 100 | Part of std/stats: sums that carry their rounding errors along |
| stats_tests | 210 | Part of std/stats: tests of hypotheses and confidence intervals |
| template | 430 | A small text template engine for HTML |
| template_html | 210 | Part of std/template: how a value is escaped. std/template_place.lych says where it stands |
| template_place | 570 | Part of std/template: where each value of a template stands in the HTML, which says how it is escaped |
| template_script | 190 | Part of std/template: where a value stands in JavaScript, and how it is written there |
| template_url | 110 | Part of std/template: what is known of the start of an address while a template is read |
| time | 210 | Dates and time zones, proleptic Gregorian calendar |
| time_dates | 80 | Part of std/time: sums, differences and weeks of dates |
| time_text | 320 | Part of std/time: ISO 8601, RFC 2822, and dates in a form of your own |
| time_zone | 100 | Part of std/time: time zones, and the calendar of a zone |
| time_zone_data | 320 | Part of std/time: where the data of a time zone comes from |
| tls12 | 250 | Part of std/tls_own: the client for servers that know no TLS 1.3, by TLS 1.2 (RFC 5246) |
| tls13 | 350 | TLS 1.3 (RFC 8446): the server side for std/http, the same on both systems, and the pieces of the key schedule that the client for Linux (std/tls) shares |
| tls13_handshake | 560 | Part of std/tls13: the handshake of the server, and session tickets |
| tls13_records | 540 | Part of std/tls13: the block of a connection, and records in and out |
| tls_client | 360 | Part of std/tls_own: the handshake of the TLS 1.3 client (RFC 8446) |
| tls_linux | 100 | TLS for std/net and std/http_client on Linux and macOS, by the client of std/tls_own |
| tls_own | 340 | Lychee's own TLS client (1.3, and 1.2 for older servers), written in Lychee (RFC 8446): the state of a connection, records and data |
| tls_trust | 110 | Part of std/tls: authorities that a program names itself for a host (net_trust of std/net) |
| tls_wasm | 20 | std/tls for WebAssembly, which has no sockets (compiler/load/target.lych). std/http_client needs these names to compile; a program that reaches them is ... |
| tls_windows | 360 | TLS for std/net and std/http_client on Windows, through SChannel |
| tls_windows_shared | 270 | Part of std/tls on Windows: a connection of SChannel that several threads use |
| ui | 260 | Interactive pages without JavaScript, for programs built with --target wasm |
| ui_draw | 460 | Part of std/ui: finds what changed between two values of a view and sends it to the page |
| ui_heap | 200 | Core of a page (std/ui): the search for values that refer to each other, in few bytes |
| ui_none | 20 | Part of std/ui, in place of std/ui_wires: a program that is not built for a browser has views as text (html_text), and stops when it wants a page |
| ui_short | 60 | Core of a page (std/ui): short forms of functions of the library that are long because they are quick for large data |
| ui_wires | 40 | Part of std/ui: the way to the JavaScript of the page (std/ui.js), which the loader of a program with std/ui has |
| url | 250 | URLs, percent-encoding and query strings |
| web | 400 | Websites on top of std/http, safe by default |
| web_answer | 340 | Part of std/web: answers, forms with files and static files |
| web_guest | 140 | Part of std/web: a visitor for tests, who talks to the handler of a site without a server |
| web_many | 490 | Part of std/web: web_serve with a handler that answers many requests at once |
| web_session | 250 | Part of std/web: sessions, logins and cookies |
| wire | 500 | Functions of another program called like one's own, with types that the compiler checks |
| wire_bytes | 240 | Part of std/wire: values as bytes, as docs/WIRE.md says |
| wire_line | 250 | Part of std/wire: messages as lines of a serial port or a pipe, and the side that offers functions there, in one thread: what a microcontroller needs |
| wire_net | 20 | Part of std/wire: a connection to a server, outside of a browser |
| wire_page | 80 | Part of std/wire: a connection to a server from a page, over the WebSocket of the browser (or of node) |
| wire_serve | 540 | Part of std/wire: a program that offers functions to others over the network, with threads |
| wire_shape | 600 | Part of std/wire: the types of another version of a program, whether they fit, and values turned from one into the other |
| ws | 330 | WebSockets (RFC 6455): the server side on top of http_serve, and a client for ws:// and wss:// |
| ws_held | 140 | Part of std/ws: how much memory the connections hold whose other side is a stranger. std/wire keeps the count, and refuses what goes beyond it |
| ws_receive | 400 | Part of std/ws: input, frames and their checks |
| ws_send | 510 | Part of std/ws: output of a connection, and rooms |
| x509 | 350 | X.509 certificates: DER parsing, signature checks and chain validation for https on Linux (std/tls), and the PEM files of servers (std/tls13) |
| x509_pem | 120 | Part of std/x509: PEM files, certificates and private keys |
| x509_request | 160 | Part of std/x509: writing keys as PEM, requests for a certificate (PKCS #10), and certificates that sign themselves |
| x509_verify | 240 | Part of std/x509: chains of certificates up to a root, and name constraints |
| xlsx | 150 | Spreadsheets of Excel, LibreOffice and others: .xlsx files |
| xlsx_read | 320 | Part of std/xlsx: from the archive to sheets of text |
| xlsx_values | 150 | Part of std/xlsx: numbers, dates, and the formats that tell them apart |
| xlsx_write | 280 | Part of std/xlsx: from sheets of text to the archive |
| xlsx_xml | 240 | Part of std/xlsx: a small reader of XML, one tag or text at a time |
| zip | 100 | Zip archives: reading, unpacking and writing them |
| zip_read | 280 | Part of std/zip: reading an archive and unpacking it |
| zip_write | 160 | Part of std/zip: writing an archive |

| `site/` | Lines | What it is |
|---|---|---|
| browser/find | 120 | Which sections of the documentation answer a question, and the marks in their text |
| browser/index | 160 | The index of the search as a file: site/search.lych writes it when the site is built, and the program in the page (search.lych beside this) reads it |
| browser/search | 80 | The search of the documentation |
| build | 130 | Builds the website of Lychee: the home page, the playground and the documentation, all from files of this repository |
| contents | 90 | What is on the site: the pages of the documentation and the examples of the playground |
| documents | 260 | The documentation: Markdown files of the repository as pages, with the menu and the contents of each page |
| files | 70 | Files, directories and programs, as the generator of the site uses them |
| frame | 100 | The site as it is built, and the frame that all of its pages have in common |
| highlight | 180 | Colors Lychee source when the site is built, with the classes that static/lychee.js gives in the editor, so that a page is readable without JavaScript and ... |
| home | 180 | The home page |
| markdown/blocks | 540 | The blocks of a Markdown text: paragraphs, headings, lists, quotes, code, HTML and tables |
| markdown/inline | 560 | What stands inside a paragraph: emphasis, code, links, pictures and HTML |
| markdown/markdown | 180 | Markdown to HTML: CommonMark with the tables of GitHub. import "markdown" |
| markdown/markdown_tests | 70 | Markdown to HTML: one case for each rule that a document of ours uses or that went wrong once, text of strangers, and texts that would take for ever if a ... |
| markdown/text | 260 | The signs of a text: escapes, entities, tags of HTML, and which signs are letters, spaces and punctuation |
| notes | 100 | Blocks of code that explain: a call or a command at the left, what it does at the right |
| palettes | 110 | Reads a palette of the site and refuses one that is incomplete or hard to read |
| search | 150 | Makes the index of the search over the documentation, which the program of the search reads in the page (browser/) |
| wasm | 50 | Programs in Lychee as files of the site: what `lychee build --target wasm` writes, without the parts that only an error report needs |

<!-- end of map -->

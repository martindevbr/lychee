<p align="center">
  <picture>
    <source media="(prefers-color-scheme: dark)" srcset="assets/banner-dark.svg">
    <source media="(prefers-color-scheme: light)" srcset="assets/banner-light.svg">
    <img alt="Lychee" src="assets/banner-light.svg" width="720">
  </picture>
</p>

# Lychee Lang

[![CI](https://github.com/martindevbr/lychee/actions/workflows/ci.yml/badge.svg)](https://github.com/martindevbr/lychee/actions/workflows/ci.yml)

**[Try it in the browser](https://martindevbr.github.io/lychee/play/)** · [Website and documentation](https://martindevbr.github.io/lychee/)

Lychee is a small compiled language designed to be written by AI coding agents. A model that has never seen it reads one short specification (about 1,500 tokens, printed by `lychee spec`) and writes working programs, and every compiler error says what to change. The compiler writes native Windows and Linux executables, and WebAssembly, by itself: no LLVM, no C compiler, no linker, no C runtime.

![Where Lychee stands](docs/charts/summary.svg)

Each row sets Lychee against the best other language or library measured for that task: blue where Lychee is ahead, orange where it is behind, gray within 10%. The speed rows were measured with versions 0.20 to 0.29 on one quiet desktop (AMD Ryzen 5 5600GT). They are small programs: across all of them Lychee is about level with C and Rust, not ahead of them in general. How each number was taken, and its limits: [docs/MEASUREMENTS.md](docs/MEASUREMENTS.md).

**Status: version 0.46, an early base.** It is not faster than Rust in general, and a whole session of a small model costs [1.5 to 2 times](docs/measurements/models.md#whole-sessions-of-a-model) one in Python. Read [what works](docs/STATUS.md) and the [limits](docs/LIMITS.md) before using it.

## A program

```
struct Item {
	name str
	qty int
}

fn parse_item(line str) !Item {
	parts := split(line, "=")
	if len(parts) != 2 { fail "bad line: ${line}" }
	return Item{name: trim(parts[0]), qty: parse_int(trim(parts[1]))?}
}

fn main() ! {
	for line in ["bolts = 9", "nuts"] {
		item := parse_item(line) catch e {
			println("ignored: ${e}")
			continue
		}
		println(item)
	}
}

test "parse" {
	assert parse_item("x = 7")?.qty == 7
}
```

`!` marks a function that can fail, and a call that ignores the error does not compile. There is no null, no exception, no global variable and no garbage collector. Without the `?` after `parse_int`, the compiler says:

<!-- output after: parse_int(trim(parts[1]))? => parse_int(trim(parts[1])) -->
```
demo.lych:9:41 E020 the error of 'parse_int' is not handled | fix: add `?` to pass it up, `or default` for a fallback value, or `catch e { ... }`: `parse_int(...)?`
```

## Install

Windows (PowerShell, x86-64), then Linux (x86-64 or ARM64) and macOS (Apple silicon):

<!-- text -->
```
irm https://raw.githubusercontent.com/martindevbr/lychee/main/install.ps1 | iex
```

<!-- text -->
```
curl -fsSL https://raw.githubusercontent.com/martindevbr/lychee/main/install.sh | sh
```

The compiler is written in Lychee, so building it from source starts from a release: `lychee run tools/build.lych`; see [docs/INSTALL.md](docs/INSTALL.md).

## First commands

<!-- text -->
```
lychee new site mysite     start a project: app, site, api, cli or worker
lychee run main.lych       compile and run
lychee test main.lych      run the test blocks
lychee check main.lych     report errors only
lychee profile main.lych   which lines take the time
lychee build main.lych     write the executable
lychee spec                print the specification
```

To use it with a coding agent, tell the agent: "Run `lychee spec` and read it. Write the program in Lychee, then use `lychee test` and `lychee run` until it works. Apply the `fix:` text of each error." `lychee mcp` offers the same as tools, and [SKILLS/](SKILLS) teaches an agent how to work with the language, which lowers the cost of a session by about a fifth; see [docs/AI-AGENTS.md](docs/AI-AGENTS.md).

## Where everything is

| To | Read |
|---|---|
| learn the language | [Tour](docs/TOUR.md), [specification](SPEC.md), [reference](docs/REFERENCE.md), [examples/](examples) |
| look up a library function | [Standard modules](docs/MODULES.md), or `lychee summary std/http` |
| set up an editor or an agent | [Editors](editors/README.md), [AI agents](docs/AI-AGENTS.md) |
| know what to expect | [What works and the roadmap](docs/STATUS.md), [limits](docs/LIMITS.md), [measurements](docs/MEASUREMENTS.md), [changelog](CHANGELOG.md), [what is missing](TODO.md) |
| know the reasons | [Why another language](docs/WHY.md), [how models write code](docs/AI-STUDY.md), [research notes](docs/RESEARCH.md), [model trials](docs/trials/README.md) |
| know the systems it runs on | [Linux](docs/LINUX.md), [Linux on ARM64](docs/ARM64.md), [macOS](docs/MACOS.md), [WebAssembly](docs/WASM.md), [the browser playground](docs/PLAYGROUND.md), [microcontrollers](docs/EMBEDDED.md) |
| understand or change the compiler | [How it works](docs/HOW-IT-WORKS.md), [repository map](docs/ARCHITECTURE.md), [code generator](docs/BACKEND.md), [the compiler in Lychee](docs/SELFHOST.md), [contributing](CONTRIBUTING.md) |

The compiler, in `compiler/`, is written in Lychee and builds itself. The standard library in `std/` is written in Lychee. GitHub does not know `.lych` yet, so its language bar leaves that code out.

## License

MIT. See [LICENSE](LICENSE).

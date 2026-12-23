"""What is on the site: the pages of the documentation and the examples of the playground."""

from pathlib import Path

REPO = Path(__file__).resolve().parent.parent

# Pages of the documentation: slug, source file, title in the menu, one-line summary.
DOCS = [
    ("The language", [
        ("tour", "docs/TOUR.md", "Tour", "The language in five minutes, with the errors the compiler gives."),
        ("spec", "SPEC.md", "Specification", "The whole language on one page, as a model reads it: `lychee spec`."),
        ("reference", "docs/REFERENCE.md", "Reference", "The long form: every rule, builtin and module with examples, `lychee spec full`."),
        ("modules", "docs/MODULES.md", "Standard modules", "The library: http, web, ws, db, json, time, csv, zip, crypto, math and the rest."),
    ]),
    ("Using it", [
        ("tutorial", "docs/TUTORIAL.md", "Tutorial", "A shared shopping list, step by step: accounts, a database, a live page and photos."),
        ("install", "docs/INSTALL.md", "Installing", "Releases, building from source, the commands and the editors."),
        ("ai-agents", "docs/AI-AGENTS.md", "With an AI agent", "What to tell a coding agent, and the compiler as tools: `lychee mcp`."),
        ("status", "docs/STATUS.md", "What works today", "Each area, its state and the test file that covers it."),
        ("limits", "docs/LIMITS.md", "Limits", "What Lychee does not do, or does slowly."),
        ("playground", "docs/PLAYGROUND.md", "The playground", "How the browser runs Lychee, and what it cannot do."),
        ("editors", "editors/README.md", "Editors", "VS Code, Vim, Neovim and any editor that speaks the language server protocol."),
        ("wasm", "docs/WASM.md", "WebAssembly", "Programs for the browser and for node: what works, JavaScript, size and speed."),
        ("linux", "docs/LINUX.md", "The Linux target", "Static executables with system calls only: what differs from Windows."),
        ("arm64", "docs/ARM64.md", "Linux on ARM64", "Servers and small boards: what works, how it was tested, what is missing."),
    ]),
    ("Inside the compiler", [
        ("how-it-works", "docs/HOW-IT-WORKS.md", "How it works", "The stages of the compiler and facts about the programs it writes."),
        ("architecture", "docs/ARCHITECTURE.md", "Repository map", "Which file to open for what, and the rules for new files."),
        ("files", "docs/FILES.md", "Files", "Every file of the compiler and the library, and what it is for."),
        ("backend", "docs/BACKEND.md", "Code generator", "Intermediate form, passes, register allocation, x86-64."),
        ("security", "docs/SECURITY-REVIEW.md", "Security review", "What was checked in the parts that meet hostile input, what was found, and what was not checked."),
        ("selfhost", "docs/SELFHOST.md", "Compiler in Lychee", "How the compiler builds itself, is compared, and is released."),
        ("port", "docs/PORT.md", "The port from Rust", "How the compiler came to be written in Lychee, and what that showed."),
        ("embedded", "docs/EMBEDDED.md", "Microcontrollers", "Programs for the ESP32-S3 and ESP32-C3, what they cost, and the plan."),
    ]),
    ("Research", [
        ("why", "docs/WHY.md", "Why another language", "What changes when the author of the code is a model."),
        ("ai-study", "docs/AI-STUDY.md", "How models write code", "What decided the design: how models read and write programs."),
        ("research", "docs/RESEARCH.md", "Literature reviews", "Code generation, memory management and models, with the decisions taken."),
        ("measurements", "docs/MEASUREMENTS.md", "Measurements", "Every measured number: speed, tokens, network, database, with method and limits."),
        ("trials", "docs/trials/README.md", "Model trials", "The same tasks written by a model in Lychee and in Python."),
        ("problems", "docs/problems/README.md", "Ten problems", "Math and logic problems in Lychee and Python, measured."),
    ]),
    ("Project", [
        ("changelog", "CHANGELOG.md", "Changelog", "What each version added."),
        ("roadmap", "TODO.md", "Roadmap", "Everything still missing, explained item by item."),
    ]),
]

EXAMPLES = {
    "hello": "Hello and recursion",
    "errors": "Errors and optionals",
    "shapes": "Enums and match",
    "closures": "Function literals, generics",
    "tests": "Test blocks (press Test)",
    "json": "Typed JSON",
    "threads": "Threads and channels",
    "files": "Files, in memory",
    "trap": "A runtime error",
    "mistakes": "Other languages' habits (Check)",
    "input": "Standard input",
}
EXAMPLE_STDIN = {"input": "the quick brown fox\njumps over the lazy dog\nthe dog sleeps\n"}

//! `lychee new <template> <dir>`: writes a working project from a template embedded in the
//! compiler. Every template passes `lychee check` and `lychee test` (CI runs both).

use std::path::Path;

const AGENTS: &str = include_str!("../templates/AGENTS.md");
/// Project configuration that Claude Code and other clients read; they ask before using it.
const MCP: &str = "{\n  \"mcpServers\": {\n    \"lychee\": { \"command\": \"lychee\", \"args\": [\"mcp\"] }\n  }\n}\n";
const GITIGNORE: &str = "*.exe\n*.db\n*.db-wal\nweb.key\n.uploads\n";

/// Name, one line about it, and the source of `main.lych`.
const TEMPLATES: &[(&str, &str, &str)] = &[
    ("site", "A website with a form: std/http, std/db and std/template.", include_str!("../templates/site/main.lych")),
    ("api", "A JSON API over std/http that keeps items in std/db.", include_str!("../templates/api/main.lych")),
    ("cli", "A command-line tool that reads arguments and files.", include_str!("../templates/cli/main.lych")),
    ("worker", "A pool of threads fed by channels.", include_str!("../templates/worker/main.lych")),
];

/// The files of a template, by name, or `None` for an unknown template.
pub fn files(template: &str) -> Option<Vec<(&'static str, String)>> {
    let (_, about, main) = TEMPLATES.iter().find(|t| t.0 == template)?;
    let about = format!("This project is {}{}", about[..1].to_lowercase(), &about[1..]);
    Some(vec![
        ("main.lych", main.to_string()),
        ("AGENTS.md", AGENTS.replace("{{about}}", &about)),
        ("CLAUDE.md", "@AGENTS.md\n".to_string()),
        (".mcp.json", MCP.to_string()),
        (".gitignore", GITIGNORE.to_string()),
    ])
}

fn list() -> String {
    TEMPLATES.iter().map(|t| format!("  {:<8} {}", t.0, t.1)).collect::<Vec<_>>().join("\n")
}

/// Runs the command with the words after `new`; returns the exit code.
pub fn run(args: &[String]) -> i32 {
    let (Some(template), Some(dir)) = (args.first(), args.get(1)) else {
        eprintln!("usage: lychee new <template> <dir>\ntemplates:\n{}", list());
        return 1;
    };
    let Some(files) = files(template) else {
        eprintln!("lychee: unknown template '{}'\ntemplates:\n{}", template, list());
        return 1;
    };
    let dir = Path::new(dir);
    if dir.read_dir().map_or(false, |mut d| d.next().is_some()) {
        eprintln!("lychee: {} is not empty; choose a new directory", dir.display());
        return 1;
    }
    if let Err(e) = std::fs::create_dir_all(dir) {
        eprintln!("lychee: cannot create {}: {}", dir.display(), e);
        return 1;
    }
    for (name, text) in &files {
        if let Err(e) = std::fs::write(dir.join(name), text) {
            eprintln!("lychee: cannot write {}: {}", dir.join(name).display(), e);
            return 1;
        }
    }
    let shown = dir.display().to_string().replace('\\', "/");
    println!("created {} from the {} template\n  cd {}\n  lychee test main.lych\n  lychee run main.lych", shown, template, shown);
    0
}

#[cfg(test)]
mod tests {
    #[test]
    fn every_template_has_its_files() {
        for (name, _, _) in super::TEMPLATES {
            let files = super::files(name).unwrap();
            let agents = &files.iter().find(|f| f.0 == "AGENTS.md").unwrap().1;
            assert!(agents.contains("lychee spec") && !agents.contains("{{"), "{}", agents);
            assert!(files.iter().any(|f| f.0 == "main.lych" && f.1.contains("test \"")));
        }
        assert!(super::files("nothing").is_none());
    }
}

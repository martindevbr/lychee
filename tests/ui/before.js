// What the page has before the program starts.
window.failures = [];
addEventListener("error", e => failures.push("error: " + e.message));
addEventListener("securitypolicyviolation", e => window.addressing || failures.push("policy: " + e.violatedDirective + " " + e.sourceFile + ":" + e.lineNumber));
window.test = {
  box: { size: 7 },
  later: x => new Promise(done => setTimeout(() => done({ x }), 20)),
  wrong: () => { throw new Error("no luck"); },
};

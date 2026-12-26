// Uses the page as a person would. What is wrong goes back to tests/tools/ui_browser.py.
const $ = id => document.getElementById(id);
const wait = ms => new Promise(done => setTimeout(done, ms));
const same = (what, got, want) => { if (got !== want) failures.push(`${what}: ${JSON.stringify(got)}, not ${JSON.stringify(want)}`); };
const type = (el, text) => { el.focus(); for (const c of text) { el.setRangeText(c, el.selectionStart, el.selectionEnd, "end"); el.dispatchEvent(new InputEvent("input", { bubbles: true })); } };
// The HTML without comments, and the attributes of each tag in one order.
const plain = el => el.innerHTML.replace(/<!--.*?-->/g, "").replace(/<(\w+)((?: \w+="[^"]*")+)/g, (_, tag, attrs) => "<" + tag + " " + attrs.match(/\w+="[^"]*"/g).sort().join(" "));
const policy = trustedTypes.createPolicy("test", { createHTML: s => s });
const parsed = html => plain(new DOMParser().parseFromString(policy.createHTML("<ul>" + html + "</ul>"), "text/html").querySelector("ul"));

async function drive() {
  for (let k = 0; k < 100 && !$("name"); k++) await wait(50);
  await wait(500);
  const log = () => $("log").textContent;
  for (let k = 0; k < 200 && !log().includes("stopped"); k++) await wait(50);
  for (const w of ['true {"x":"x"}', "false no luck", "1+2", "false 404", "stream [1, 2]", "stopped true", "size 7 a"]) if (!log().includes(w)) failures.push(`the log has no ${w}: ${log()}`);
  // fields: what is typed stays, with the cursor where it was
  const name = $("name");
  same("value at the start", name.value, "Ana");
  name.focus(); name.setSelectionRange(1, 1);
  type(name, "xy");
  same("typed", name.value, "Axyna"); same("cursor", name.selectionStart, 3); same("shown", document.querySelector("h1").textContent, "Axyna");
  name.setSelectionRange(1, 3);
  for (let k = 0; k < 20; k++) test.step();
  same("focus after changes of the list", document.activeElement, name); same("selection", name.selectionStart + "-" + name.selectionEnd, "1-3");
  type($("upper"), "abc"); same("the view decides the value", $("upper").value, "ABC");
  same("a select", $("kind").value, "b");
  $("kind").value = "c"; $("kind").dispatchEvent(new Event("input", { bubbles: true }));
  same("options that came after the value", $("late").value, "y");
  $("add").value = "x"; $("add").dispatchEvent(new Event("change", { bubbles: true }));
  same("a constant value of a select", $("add").value + "|" + $("add").length + "|" + $("late").value, "|3|y");
  $("agree").click();
  $("count").value = "41"; $("count").dispatchEvent(new Event("input", { bubbles: true }));
  same("bound fields", $("told").textContent, "Axyna|c|41|true"); same("box", $("agree").checked, true); same("style", $("told").style.width, "41px");
  same("from outside", test.set("<Bo>"), "was given <Bo>"); same("field from outside", name.value, "<Bo>"); same("escaped", document.querySelector("h1").innerHTML.replace(/<!--.*?-->/g, ""), "&lt;Bo&gt;");
  $("form").user.value = "eve & co"; $("form").requestSubmit(); same("a form", log().includes("eve & co 3 true"), true);
  // addresses and places
  same("a bad address", $("link").getAttribute("href"), "#blocked");
  $("link").click(); same("autofocus", document.activeElement, $("first")); same("the link went nowhere", location.hash, "");
  $("close").click(); same("closed", $("first"), null); await wait(20); same("a blur while the page changes", log().includes("bad"), false);
  $("way").click(); await wait(50); same("place", $("place").textContent, "/x/41");
  const enter = new KeyboardEvent("keydown", { key: "Enter", ctrlKey: true, cancelable: true }), plainEnter = new KeyboardEvent("keydown", { key: "Enter", cancelable: true });
  $("keys").dispatchEvent(enter); $("keys").dispatchEvent(plainEnter);
  same("keys", log().endsWith("Ctrl+Enter,Enter"), true); same("prevent", enter.defaultPrevented + " " + plainEnter.defaultPrevented, "false true");
  // numbers while they are typed, letter by letter
  const letters = (id, text, want) => { const el = $(id); el.focus(); el.select(); type(el, text); same(`${text} typed into ${id}`, el.value + " " + $("numbers").textContent.split("|")[id === "size" ? 1 : 0], want); };
  letters("int", "-7", "-7 -7"); letters("int", "12", "12 12"); letters("int", "-", "- 0"); $("int").blur(); same("a text that is no number stays, marked", $("int").value + $("int").ariaInvalid, "-true");
  letters("int", "5a", "5a 0"); $("int").value = ""; $("int").dispatchEvent(new InputEvent("input", { bubbles: true })); same("an empty field", $("int").value + $("numbers").textContent[0], "0"); $("int").blur(); same("left empty", $("int").value, "0");
  letters("size", "-.5", "-.5 -0.5"); letters("size", "1.", "1. 1.0"); letters("size", "1.25", "1.25 1.25"); letters("size", "2e", "2e 0.0"); letters("size", "2e3", "2e3 2000.0"); $("size").blur(); same("a number after its field is left", $("size").value, "2000.0");
  $("num").focus(); for (const v of ["", "-7"]) { $("num").value = v; $("num").dispatchEvent(new InputEvent("input", { bubbles: true })); } same("type=number", $("num").value + " " + $("numbers").textContent.split("|")[0], "-7 -7");
  // radio buttons, signs with a name, a select that had a value which is no option
  same("radio at the start", $("ra").checked + " " + $("rb").checked + " " + $("ra").value + $("rb").value, "false true ab");
  $("ra").click(); same("radio", $("ra").checked + " " + $("rb").checked + " " + $("numbers").textContent.split("|")[2], "true false a");
  same("signs", $("ent").getAttribute("href") + " " + $("ent").title, "/x?a=1&b=a é a");
  same("no such option", $("sel").selectedIndex, -1); test.sel(""); same("the empty option", $("sel").selectedIndex, 0); test.sel("a"); same("another option", $("sel").selectedIndex, 1); const had = $("opt").value; test.sel("gone"); same("a value that goes", had + "|" + $("opt").value, "x|"); test.sel("a");
  // addresses: the page and html_text agree in every place
  window.addressing = true;
  for (const v of ["data.json", "javascript:ran()", " java\tscript:ran()", "JAVASCRIPT:x", "data:text/html,x", "data:text/csvx,1", "data:text/csv;charset=utf-8,1", "data:application/octet-stream;base64,AA==", "data:image/png;base64,AA==", " data:image/svg+xml,<svg/>", "blob:null/x", "/a;javascript:x", "/a, javascript:x", "mailto:a@b", "x:y", "a?b:c", "é:b", ":", ""]) {
    const want = new DOMParser().parseFromString(policy.createHTML(test.link(v)), "text/html").body.querySelectorAll("*"), got = [...$("places").querySelectorAll("*")];
    same("places", got.length, want.length);
    got.forEach((n, k) => { for (const a of n.attributes) same(`${n.localName} ${a.name} with ${v}`, a.value, want[k].getAttribute(a.name)); });
    const safe = $("places").innerHTML;
    if (/^\s*(java|x:|data:text\/(html|csvx))/i.test(v)) same("all blocked with " + v, safe.split("#blocked").length, 17);
    if (/^data:(text\/csv;|app)/.test(v)) same("a file to give away", [...$("places").querySelectorAll("a[href]")].map(a => a.getAttribute("href")).join(" "), `#blocked ${v} ${v}`);
    if (/^ ?data:image/.test(v)) for (const n of ["iframe", "embed"]) same(n + " takes no data", $("places").querySelector(n).getAttribute("src"), "#blocked");
  }
  test.link("data.json"); await wait(100); window.addressing = false;
  // the list against the same view made anew
  for (let k = 0; k < 3000 && failures.length < 3; k++) {
    test.step();
    const got = plain($("list")), want = parsed(test.want());
    if (got !== want) failures.push(`after ${k + 1} steps:\n${got}\nnot\n${want}`);
  }
  same("a second place", $("other").textContent, String($("list").children.length - 2));
  // elements stay the same ones
  test.fill("1000");
  const rows = [...$("list").children];
  test.fill("1000");
  same("elements stay", rows.every((r, k) => r === $("list").children[k]), true);
  const time = async (n, f) => { const all = []; for (let k = 0; k < n; k++) { const t = performance.now(); f(k); all.push(performance.now() - t); } return all.sort((a, b) => a - b)[n >> 1].toFixed(2); };
  const times = { "same 1000 rows": await time(20, () => test.set("same")), "one text beside 1000 rows": await time(20, k => test.set("n" + k)), "1000 rows anew": await time(10, k => { test.fill("0"); test.fill("1000"); }) };
  // HTML that the browser rearranges, past the compiler: a value goes to its own place or nowhere. This ends the program.
  test.moved(""); same("a moved link", $("moved").querySelector("a").getAttribute("href") + " " + $("moved").querySelector("table").title, "/ok javascript:ran()");
  let said = ""; try { test.dropped(""); } catch (e) { said = String(e.message); }
  same("a dropped mark", said.includes("in another way") || $("moved").textContent === "", true);
  return { failures: failures.filter(f => !f.includes("in another way")), times };
}
drive().catch(e => { failures.push("the test stopped: " + e.stack); return { failures }; }).then(r => fetch("/done", { method: "POST", body: JSON.stringify(r) }));

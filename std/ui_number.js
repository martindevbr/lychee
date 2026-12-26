    // ---- std/ui: fields bound to a number ----
    // Only programs that have such a field get this part. The program puts a stamp behind the number (std/ui_wires.lych).
    // A text as the program writes that number, or null. `kind` is "+" for an int, "+." for a float and "++" for a Decimal,
    // whose text in the field n is read as people write it (std/ui_amount.js).
    function read(kind, t, n) {
      t = t.trim().replace(/^\+/, "");
      if (!t) return "0";
      if (kind === "++") return amount(t, n) || null;
      if (kind === "+.") return /^-?(\d+\.?\d*|\.\d+)(e[+-]?\d+)?$/i.test(t) && isFinite(t) ? String(+t) : null;
      return /^-?\d+$/.test(t) && BigInt.asIntN(64, t) === BigInt(t) ? String(BigInt(t)) : null;
    }
    // The number in a field with `bind`. One with another text is invalid: its form is not sent, and once it is left it is
    // marked.
    function check(n) {
      const v = n.validity.badInput ? null : read(n.lyNumber, n.value, n), bad = v === null;
      if (bad || n.lyBad) {
        n.lyBad = bad;
        n.setCustomValidity(bad ? n.title || "This is no number." : "");
        if (!bad) n.removeAttribute("aria-invalid"); else if (n !== document.activeElement) n.ariaInvalid = "true";
      }
      return v;
    }
    // Shows what the view says in a field. A text that says the same number stays as it was typed, and so does one that is
    // no number, which is 0 for the program.
    function showNumber(n) {
      const kind = n.lyNumber, t = n.value, v = n.lyValue ?? "", want = read(kind, v);
      if (n.nodeName === "SELECT") {
        // Options are numbers too: 7.50 is 7.5, and one without a value is 0.
        const is = o => o && read(kind, o.value) === want;
        if (!is(n.options[n.selectedIndex])) n.selectedIndex = [...n.options].findIndex(is);
        return;
      }
      const none = v === "0" && kind === "++" && n.placeholder;
      if ((check(n) ?? "0") === want && (t || n.lyBad || none || n === document.activeElement)) return;
      n.value = none ? "" : kind === "++" ? v.replace(".", point(n)) : v;
      check(n);
    }
    function numeric(n, kind) {
      n.lyNumber = kind;
      if (n.nodeName === "SELECT") return;
      if (kind === "++") n.inputMode ||= "decimal";
      n.addEventListener("invalid", () => { if (n.lyBad) n.ariaInvalid = "true"; });
      n.addEventListener("blur", () => { if (check(n) !== null && kind !== "++" && n.value !== n.lyValue) n.value = n.lyValue; show(n); });
    }
    // The value of a field or a radio button from the program, without its stamp.
    function numbered(n, name, v) {
      const kind = name.replace(/[a-z]+$/, ""), [text, stamp] = v.split("\x01");
      if (name.endsWith("checked")) page.late.push(() => { n.checked = read(kind, n.value) === read(kind, text); });
      else {
        if (!n.lyNumber) numeric(n, kind);
        // The program has written the number, perhaps the same one: a text that is none goes.
        if (n.lyBad && stamp !== n.lyStamp) n.value = "";
        n.lyStamp = stamp;
      }
      return text;
    }
    // ui_valid: whether all fields in an element hold numbers. Those that do not are marked, and the browser says why.
    function fit(place) {
      const at = document.querySelector(place), bad = at ? [at, ...at.querySelectorAll("*")].filter(n => n.lyNumber && check(n) === null) : [];
      for (const n of bad) n.checkValidity();
      bad[0]?.reportValidity();
      return !bad.length;
    }

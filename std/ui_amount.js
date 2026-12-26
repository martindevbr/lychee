    // ---- std/ui: fields bound to a Decimal ----
    // How numbers are written in the language of the page: its signs and, from Intl, where they stand.
    let writes = {};
    function writing() {
      const lang = document.documentElement.lang;
      if (writes.lang !== lang) {
        let f;
        try { f = new Intl.NumberFormat(lang || undefined); } catch { f = new Intl.NumberFormat("en"); }
        const sign = kind => f.formatToParts(1234567.5).find(p => p.type === kind)?.value;
        writes = { lang, f, mark: sign("decimal"), group: western(sign("group") ?? " ") };
      }
      return writes;
    }
    // Digits of any script as 0 to 9; one kind of space, minus and apostrophe; no marks of direction.
    const western = t => t.replace(/[^\0-~]/gu, c => {
      if (!/\p{Nd}/u.test(c)) return /[\u200e\u200f\u061c]/.test(c) ? "" : c === "\u2212" ? "-" : c === "\u2019" ? "'" : /\s/.test(c) ? " " : c;
      let k = 0;
      while (/\p{Nd}/u.test(String.fromCodePoint(c.codePointAt(0) - k - 1))) k++;
      return String(k % 10);
    });
    // The sign before the decimals in a field. The options of a <select>, and the browser for type=number, write a point.
    const point = n => n && n.nodeName !== "SELECT" && !/^(number|range)$/.test(n.type) ? writing().mark : ".";
    // A text as the Decimal is written, "1.234,50" as 1234.5, or "" for what is no number. Without a field it is a text of
    // the program. First as the language of the page writes numbers, then as others do: marks between the thousands stand
    // before each three digits, and a single one that can be both is one of thousands, for the page would write the other.
    function amount(t, n) {
      const plain = (sign, whole, part) => {
        whole = whole.replace(/^0+/, "") || "0"; part = part.replace(/0+$/, "");
        return (whole + part === "0" ? "" : sign) + whole + (part && "." + part);
      };
      let m = /^(-?)(\d*)\.?(\d*)$/.exec(t);
      if (n && point(n) !== ".") m = null;
      if (m || !n) return m && m[2] + m[3] ? plain(...m.slice(1)) : "";
      const { f, mark, group } = writing();
      t = western(t).replace(/^\+/, "");
      const at = t.lastIndexOf(mark), part = at < 0 ? "" : t.slice(at + 1), sign = t[0] === "-" ? "-" : "";
      const whole = (at < 0 ? t : t.slice(0, at)).slice(sign.length), bare = whole.split(group).join("");
      if (/^\d+$/.test(bare + part) && (whole === bare || western(f.format(BigInt(bare))) === whole)) return plain(sign, bare, part);
      m = /^(-?)(?:([1-9]\d{0,2}(?:([ .,])\d{3}(?:\3\d{3})*))|(\d*))(?:([.,])(\d*))?$/.exec(t);
      if (!m || !/\d/.test(t) || (m[3] && (m[3] === m[5] || (/^[.,]$/.test(m[3]) && !m[5] && t.split(m[3]).length === 2 && !/[.,]/.test(mark))))) return "";
      return plain(sign, (m[2] ?? m[4]).replace(/[ .,]/g, ""), m[6] ?? "");
    }

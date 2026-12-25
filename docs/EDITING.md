# Changing a program by name

`lychee context late_fee Rental` prints what a change of these definitions needs: their source, the types and signatures they use, who uses them, the tests that reach them. The best comes first; it stops at `--tokens 800` and says how much it left out. A name in several files is written `billing.late_fee`, a test `"its name"`.

`lychee edit --test` reads a request from standard input, makes all of its changes or none, checks every program that they can break, and runs the tests that reach them:

```
lychee edit --test <<'END'
fn late_fee(r Rental) int {
	return 0
}
@pay
-	old := 1
+	new := 2
 	a line that stays, where the others alone stand twice
@Rental
+	damage int
@file billing.lych
import "std/time"
fn is_new(r Rental) bool { return true }
@delete old_fee
@rename Rental.start begin
END
```

- A whole definition (fn, struct, enum, const, test) takes the place of the one of its name, or is new. The comment above it stays unless you send another.
- `@NAME` changes a part of a long definition; only `+` lines go to its end.
- `@file` says where new definitions and imports go, and which file is meant when several have the name; the file may be new. Lines with `-` and `+` right after it change what stands between definitions.
- `@rename` follows the checker, in every file; the program must be without errors then.

The answer is `ok`, or `nothing written` and why, or `written, with 2 errors` and each error with its fix and line: send only the correction. Send all changes of a task in one request.

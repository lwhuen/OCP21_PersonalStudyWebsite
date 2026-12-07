# OCP Java SE 21 Exam Coverage

Use this checklist to review first-pass coverage for exam **1Z0-830**. Each row links to the relevant notes and gives you a practice task to check your understanding. Use timed mocks to assess readiness.

This review uses [Boyarsky and Selikoff's 1Z0-830 Study Guide and errata](https://www.selikoff.net/ocp21/) and the chapter references in the weekly notes. The complete objectives could not be retrieved from the [Oracle exam page](https://education.oracle.com/ouexam-pexam_1z0-830/pexam_1Z0-830) during the review.

| Exam area | Concepts covered | Practice check |
|---|---|---|
| Numeric types, text, and date/time | [Notes 1](Week-01-notes.md): primitives, wrappers, casting, numeric promotion, Math. [Notes 2](Week-02-notes.md): String, StringBuilder, text blocks. [Notes 5](Week-05-notes.md): Date and Time API, time zones, daylight saving time. | Compare constant-expression narrowing with ordinary assignment. Compare `Period` and `Duration` across a DST transition. |
| Program flow | [Notes 1](Week-01-notes.md): operators, conditionals, switch, loops, break, continue. [Notes 4](Week-04-notes.md): record patterns and `when` guards. | Combine pattern dominance, exhaustiveness, and `case null` in a switch exercise. |
| Object-oriented programming | [Notes 2](Week-02-notes.md): overloading, varargs, pass-by-value. [Notes 3](Week-03-notes.md): scope, initialization, garbage collection, encapsulation, immutable objects. [Notes 4](Week-04-notes.md): inheritance, polymorphism, interfaces, enums, records, sealed and nested types. | Trace initialization order. Compare overriding, hiding, and how the reference type affects member lookup. |
| Exception handling | [Notes 5](Week-05-notes.md): checked and unchecked exceptions, multi-catch, finally, try-with-resources, suppressed exceptions. | Predict resource closing order and identify the primary exception. |
| Arrays, collections, and generics | [Notes 2](Week-02-notes.md): arrays. [Notes 6](Week-06-notes.md): List, Set, Map, Queue, Deque, sorting, sequenced collections, generics. | Compare empty-queue responses and explain what a bounded wildcard allows you to read or write. |
| Lambdas and streams | [Notes 7](Week-07-notes.md): functional interfaces, method references, Optional, primitive streams, filter/map/reduce, grouping, partitioning, parallel streams. | Compare a valid reduction with a pipeline that mutates shared state. |
| Packaging, deployment, and modules | [Notes 8](Week-08-notes.md): JPMS, services, migration, JARs, jlink. | Build a service provider and consumer from the command line. Compare the module path and classpath. |
| Concurrency | [Notes 8](Week-08-notes.md): platform and virtual threads, executors, Future, locks, atomics, concurrent collections. [Notes 7](Week-07-notes.md): parallel streams. | Compare orderly shutdown with an interruption request and identify a race condition. |
| I/O and NIO.2 | [Notes 8](Week-08-notes.md): byte and character streams, serialization, Path, Files, file attributes. | Test when `System.console()` is available, read file attributes, and close a directory walk. |
| Localization | [Notes 8](Week-08-notes.md): Locale, ResourceBundle, number/currency/date formats, MessageFormat. | Remove a locale-specific bundle and a key in separate trials. Explain bundle selection and parent fallback. |
| Common annotations | [Notes 8](Week-08-notes.md): `@Override`, `@FunctionalInterface`, `@Deprecated`, `@SuppressWarnings`, `@SafeVarargs`. | Use `javac -Xlint:unchecked` to compare generic varargs warnings and check where `@SafeVarargs` is allowed. |

Use the [Study Plan](OCP-Java-SE-21-study-plan.md) to schedule gap repair. Save the explanation in Concept Notes and a rule plus a common trap in Exam Notes. JDBC is outside this site's 1Z0-830 study scope.

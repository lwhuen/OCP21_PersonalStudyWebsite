# OCP Java SE 21 Study Plan

**Progress snapshot: 7 December 2026.** There are 12 study weeks from 7 December to 28 February. The target is to be ready by **1 March 2027**, with **Sunday, 7 March 2027** as the existing provisional exam date. Use 1–6 March for light review if the exam is on 7 March.

## Where you are now

| Status | Topics |
|---|---|
| Studied | Primitive types and literals, casting and type conversion, numeric promotion, variables, scope and initialization, local variable type inference (`var`), wrapper classes |
| In progress | Operators and precedence, including ternary; some exposure to `String` and `StringBuilder` |
| Still to cover | Math API, control flow, arrays, date and time, methods and constructors, object-oriented programming, exceptions, generics and collections, lambdas and streams, concurrency, I/O and NIO.2, modules and localization |
| Evidence so far | Recent unary numeric promotion and basic nested ternary exercises were correct. The first mixed foundation quiz is on 13 December. |

The **10–15%** estimate refers to first-pass syllabus coverage based on the study record. It is a rough estimate, separate from mock performance or official exam weighting. Check [Exam Coverage](OCP21-coverage.md) when deciding what belongs in the first pass. JDBC stays outside this site's 1Z0-830 study scope.

## Time budget

| Activity | Hours |
|---|---:|
| New concepts and deep dives | 135 |
| Chapter practice questions | 35 |
| Mixed review and gap repair | 30 |
| Timed mocks and error analysis | 40 |
| Total | **240** |

The budget assumes about 20 hours per week across 12 weeks. Use the 3-hour session in [Study Strategy](溫習策略.md) for first-pass learning. Shift sessions around holidays and keep the weekly checkpoints as review dates. If a session overruns, move non-blocking questions to Pending Questions and record when to revisit them.

## Week 1 · 7–13 Dec · Catch up on operators and control flow

Use [Notes 1](Week-01-notes.md). On each code exercise, predict whether it compiles, what it prints, or what exception it throws before running it.

- [ ] 7 Dec — Finish operators and precedence, ternary, and compound assignment.
- [ ] 8 Dec — Study the Math API and do mixed operator exercises.
- [ ] 9 Dec — Practise `if/else` and `switch` statements.
- [ ] 10 Dec — Practise `switch` expressions and introductory pattern matching.
- [ ] 11 Dec — Practise `for`, `while`, `do/while`, and enhanced `for`.
- [ ] 12 Dec — Practise nested loops, labels, `break`, and `continue`.
- [ ] 13 Dec — Take a mixed foundation and control-flow quiz. Record the score and the three rules that need the most practice.

## Week 2 · 14–20 Dec · String, arrays, and date and time

- [ ] Finish `String`, `StringBuilder`, text blocks, arrays, sorting and searching. [Notes 2](Week-02-notes.md)
- [ ] Compare `LocalDate`, `LocalDateTime`, `Period`, and `Duration`; practise date/time formatting and time-zone examples. [Notes 5](Week-05-notes.md)

## Week 3 · 21–27 Dec · Methods and constructors

- [ ] Practise method signatures, overload resolution, varargs, and pass-by-value. [Notes 2](Week-02-notes.md)
- [ ] Trace constructor chaining, field initialization, and static versus instance members. [Notes 3](Week-03-notes.md)

## Week 4 · 28 Dec–3 Jan · Class design and inheritance

- [ ] Work through encapsulation, immutability, object reachability, access modifiers, inheritance, overriding, and polymorphism. [Notes 3](Week-03-notes.md) · [Notes 4](Week-04-notes.md)
- [ ] Explain which method Java selects at compile time and which implementation runs.

## Week 5 · 4–10 Jan · Finish OOP and exceptions

- [ ] Finish interfaces, enums, records, sealed and nested types, and pattern matching. [Notes 4](Week-04-notes.md)
- [ ] Practise checked and unchecked exceptions, catch ordering, try-with-resources, and suppressed exceptions. [Notes 5](Week-05-notes.md)

## Week 6 · 11–17 Jan · Collections and generics

- [ ] Practise List, Set, Map, Queue, Deque, sequenced collections, sorting, and generic bounds and wildcards. [Notes 6](Week-06-notes.md)

## Week 7 · 18–24 Jan · Lambdas and streams

- [ ] Practise functional interfaces, method references, `Optional`, primitive streams, and stream pipelines. [Notes 7](Week-07-notes.md)
- [ ] Work through reduction, grouping, partitioning, and encounter order in parallel streams.

## Week 8 · 25–31 Jan · Concurrency, I/O, modules, and localization

- [ ] Cover threads, executors, locks and atomic operations, file I/O, NIO.2, and serialization. [Notes 8](Week-08-notes.md)
- [ ] Cover modules, packaging, localization, resource bundles, and common annotations. [Notes 8](Week-08-notes.md)
- [ ] Check first-pass coverage against [Exam Coverage](OCP21-coverage.md). List any small remaining gaps and assign them to 1–7 February. If several major topics are still untouched, reassess the early-March exam target.

## Week 9 · 1–7 Feb · Repair gaps and take a baseline mock

- [ ] Clear the remaining first-pass gaps and do short, mixed sets from the weaker topics.
- [ ] Take one closed-book timed mock after the first pass. Record the score and classify misses by topic and reason.

## Week 10 · 8–14 Feb · Complete the first mixed review

- [ ] Finish the first mixed review by 14 February. Reproduce misses with short Java programs and add one rule per miss to Exam Notes.
- [ ] Take another timed mock and compare topic-level misses with the baseline.

## Week 11 · 15–21 Feb · Mixed timed practice

- [ ] Take one or two fresh timed mocks. Use the intervening sessions to repair repeat errors and review guessed answers.
- [ ] Re-test missed rules with a different example before marking them repaired.

## Week 12 · 22–28 Feb · Check exam readiness

- [ ] Take fresh timed mocks and aim for around **80% (40/50)** by 28 February.
- [ ] Use **38/50 (at least 75%) on each of the last two timed mocks** as the existing minimum readiness check. If either score is below this, review weak topics and reassess the provisional date.

## Exam week · 1–7 March 2027

If sitting on 7 March, use 1–6 March for Exam Notes, previously missed snippets, and exam logistics. Confirm the date and booking, and stop heavy practice before exam day.

Use [Enthuware](https://enthuware.com/mock-exams/oracle-certified-professional/java-se-21-1z0-830) for fresh timed mocks. Practise with 50 questions in 120 minutes, closed book and without pauses. Flag questions that take too long, return on the second pass, and answer every question.

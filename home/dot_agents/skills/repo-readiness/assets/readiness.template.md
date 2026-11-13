# Readiness record
Audited: <date> at <commit>
Related tests: <command, with {files} for the changed paths> | not established: <reason>
Parallel tests: <command that runs the whole suite in parallel> | not established: <reason>
Suite baseline: <N> passed, <M> failed in <m:ss> | not established: <reason>
Slow tests: <flag that prints the slowest tests with their times> | not established: <reason>
Order check: <flag that runs tests in random order> | not established: <reason>
Stop checks: `.agents/writer-checks.sh`, executable, runs <checks> | not established: <reason, and the commands a script would run>
Worktree setup: <command>, measured <m:ss> | not established: <reason>
Isolation: task worktrees | shared tree: <the owner's reason>
Ports and data: <how each worktree gets its own> | none needed | not established: <reason>
Test output: <setting that keeps output to a summary> | not established: <reason>
Machine alone: <check: reason>, ... | none | not established: <reason>

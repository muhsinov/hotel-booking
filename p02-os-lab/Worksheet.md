# P02 individual worksheet — process evidence and runtime ADR

**Name:** Umarxon  **Date:** 2026-11-14  **Operating system:** Windows (main run); Linux in a Docker container for the POSIX comparison

**Pair partner:** TODO (worked alone on this run)  **First role:** Operator  **Role swap completed:** no — TODO with a partner

Raw terminal captures from this machine are kept next to this sheet:
[run1-terminal-A.txt](run1-terminal-A.txt), [run2-changed.txt](run2-changed.txt),
[run-posix-docker.txt](run-posix-docker.txt). In the first run "Enter" was supplied by a delayed `echo`
piped into the parent's stdin (the child inherits it), so the child really sat at `input()` for ~20 s
while I inspected it from a second shell.

## 1. Before running

1. **Kernel's job here:** it creates the child process and gives it a PID, schedules both processes on the
   CPU, blocks the child while it waits for terminal input, performs the file write, and tells the waiting
   parent when the child has exited.
2. **Parent / child:** `starter/parent.py` is the parent: it asks the OS to start the child with
   `subprocess.Popen`, prints the child PID and waits for its exit code. `starter/child.py` is the child:
   it prints its PID/PPID, does a short CPU loop, waits for Enter, writes a synthetic result file and exits
   with `EXIT_CODE`.
3. **Prediction:** `wait()` makes the parent stop (blocked) until the child exits; only then does it print the
   exit code (7).

### My execution-boundary diagram

```text
 USER MODE                                    | KERNEL MODE
 child.py (python.exe, PID 28360)             |
   bounded_cpu_work(): loop runs on the CPU,  |
   counter lives in the process's working RAM |
   OUTPUT_FILE.write_text(...)                |
     -> Python io -> WriteFile (OS interface) ==> NT kernel: I/O manager -> NTFS
                                              |   (data may sit in the OS file cache first)
     <- bytes written, returns to Python <======
 process exits: its RAM (counter, variables) is freed
                                              |
 output/child-result.txt stays on the disk and can be reopened after the process is gone
```

The CPU loop is pure user-mode work. The file survives process exit; process memory does not. A
successful `write_text` can still be buffered, so it is not proof of power-loss durability.

## 2. Evidence while the child waited for input

| Field | Your observation or “unavailable” |
| --- | --- |
| OS and Python versions, observation time | Windows 11 Pro 10.0.22621, Python 3.12.7; 2026-11-14 ~17:25 (UTC+5) |
| Observed / supplied / simulated | observed (my own run) |
| Command/tool used | PowerShell `Get-Process -Id 28360 ...` and `Get-CimInstance Win32_Process -Filter "ProcessId = 28360"`, plus `(Get-Process -Id 28360).Threads` |
| Child PID | 28360 |
| Parent PID or PPID | 28124 (ParentProcessId; also printed by the child as PPID=28124) |
| Process name | python (python.exe), CommandLine `python.exe -u "...\p02-os-lab\starter\child.py"` |
| CPU value shown (with unit if shown) | CPUSeconds = 0.375 (seconds of processor time) |
| Virtual memory value, if your tool exposes it | VirtualMemorySize64 = 4414865408 bytes |
| Working set/RSS (resident memory), if exposed | WorkingSetBytes = 17080320 bytes |
| Thread count, if exposed | 7 |
| Handles/open resources, if exposed | 154 handles |
| State/snapshot label, if exposed | all 7 threads `ThreadState = Wait` (WaitReason: Executive, UserRequest, EventPairLow) at the moment of the snapshot |
| Why the child could not continue | it was inside `input()`, waiting for a line on stdin; no line had arrived yet |

**Observed vs inferred:** I *observed* PID 28360 with parent 28124 and every thread in `Wait` at one
instant; I *infer* that the main thread was blocked on the console/pipe read from `input()` — Windows does
not show a "blocked on input" label, and one snapshot is not a full lifecycle.

Note: the CPU loop ran for 0.75 s of wall time, but `CPU` reported 0.375 s. I did not investigate this; it
shows that a wall-clock duration and processor time measured by the OS are different numbers.

## 3. Lifecycle for this run

```text
new --Popen--> runnable/running --(0.75 s CPU loop)--> waiting for terminal input --Enter--> runnable/running
    --return EXIT_CODE (7)--> exited --child.wait() returns 7--> reaped by parent
```

- Creation evidence (`Popen` or `fork`): parent printed `PARENT: child PID is 28360`; CIM shows ParentProcessId 28124.
- Event that made the child wait: `input("CHILD: press Enter ...")` with no line on stdin.
- Event that let the child continue: the delayed `echo` sent a newline into stdin (= pressing Enter).
- Exit result reported by parent: `PARENT: wait() returned; child exit code was 7.`
- What “reaped by parent” means here: the parent collected the child's exit status with `wait()`, so the OS
  can release the child's last bookkeeping (on POSIX this removes the zombie entry; on Windows it is the
  process handle being waited on and closed).

### Windows and POSIX comparison

Observed in a Linux container (`python:3.12-slim`, kernel 6.18.40.1-microsoft-standard-WSL2, Python
3.12.16), see [run-posix-docker.txt](run-posix-docker.txt):

```text
FORK-DEMO: parent PID=10 is about to fork.
FORK-DEMO: parent created PID=12; waiting for it.
CHILD: PID=12 PPID=10
...
FORK-DEMO: waited for PID=12; exit code=7
```

`fork()` creates a copy of the calling process (PID 12, same code and memory image as PID 10).
`execv()` then replaces that copy's program image with a fresh Python running `child.py` — the PID stays
12. `waitpid()` lets the parent block until PID 12 exits and read its status (7). Windows has no
`fork()`: `CreateProcess` (which `Popen` uses on Windows) creates a new process and loads the new program
in one call, so there is no "copy, then replace" step.

## 4. Saved synthetic output

- Path you viewed: `output\child-result.txt` (first Windows run, before the change):

```text
P02 synthetic lab output
child_pid=28360
parent_pid=28124
platform=Windows
cpu_iterations=9993342
requested_exit_code=7
```

- Two labels/values: `child_pid=28360`, `requested_exit_code=7`.
- Why it is safe: it contains only process numbers, a platform name and a loop counter — no personal data —
  and it is written only inside the lab folder.

## 5. Controlled change

- I changed: `EXIT_CODE` and `CPU_SECONDS` in `starter/child.py`
- New values: `EXIT_CODE = 0`, `CPU_SECONDS = 1.50`
- My prediction: the parent will report exit code 0, and the CPU phase will take about twice as long, so the
  loop count will be roughly double.
- Visible result ([run2-changed.txt](run2-changed.txt)): `CHILD: CPU phase for 1.5 seconds...`,
  `CPU phase complete (20381802 loop iterations)` (first run: 9993342), `CHILD: exiting with code 0.`,
  `PARENT: wait() returned; child exit code was 0.` — the "non-zero is intentional" line no longer appears.
- Did the output file agree? Yes: `child_pid=27708`, `cpu_iterations=20381802`, `requested_exit_code=0`.

## 6. Runtime ADR — provisional project runtime

**Title:** Runtime choice for the future project

- **Decision.** The worksheet offers C#/.NET or lecturer-agreed Java. From P03 the course lets each pair
  choose one of six languages; I chose **Python 3.12** for the hotel-booking project.
- **Context and evidence.** Mixed laptops (Windows, Linux, macOS) all run CPython; this lab ran unchanged on
  Windows 11 (Python 3.12.7) and in a Linux container (Python 3.12.16) using only the standard library.
  `sys.executable` avoids a hard-coded interpreter path.
- **Unknowns to check before committing:** the PostgreSQL driver and web framework versions used in later
  practices, and whether everyone in the pair can install the same Python minor version.
- **Consequence and trade-off:** quick to read and run on every laptop, no compile step; but CPU-bound code is
  slower than .NET/Java, and the GIL limits CPU parallelism inside one process.
- **Supporting mini decision:** the parent waits for the child so that it reports the real exit result and
  the file is complete before the parent says anything — and so the finished child is reaped instead of
  left behind.

## 7. Exit check

- [x] I identified a PID and the parent/child relationship. (28360 ← 28124)
- [x] I explained why `input()` causes the child to wait.
- [x] I used an observation or honestly marked a tool unavailable. (WSL `wsl -e` timed out with
      `Wsl/Service/WSAETIMEDOUT`, so the POSIX run used a Linux Docker container instead.)
- [x] I identified the intentional exit code and synthetic output file.
- [x] I completed the boundary diagram, lifecycle, Windows/POSIX comparison and ADR.
- [x] I explained ready versus blocked and why saved output survives exit.
- [ ] I saved this worksheet in the location the teacher specified. — TODO: submit the eight sections in
      "My lesson work" on the course site (not done automatically).

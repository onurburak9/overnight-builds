"""Find LiveKit tools that a caller can cancel by speaking, and state that gets lost the same way. Standard library only.

    python handoff_lint.py PATH [PATH ...] [--all]

It reads Python files, runs nothing, and flags four shapes in agent code (livekit-agents 1.x):

  HANDOFF  a tool returns the next agent, with no ctx.disallow_interruptions() before its first await.
           If the caller says "okay, thanks" while the model announces the transfer, the handoff is cancelled.
  SPEAKS   the same, but the tool says the announcement itself with session.say(). In my tests that held up, unless the model
           also said something before it called the tool.
  UPDATED  a tool returns the next agent after awaiting ctx.update(). By then it runs in the background, and LiveKit drops the agent
           it returns even if nobody speaks.
  TASK     a tool awaits something else (a look-up, session.say) and then an AgentTask (WarmTransferTask, GetEmailTask, TaskGroup...),
           with no disallow_interruptions() first. If the caller talks over the model in that gap, the task never starts.
  STATE    llm_node saves something on self when it sees a tool's output. An interrupted turn skips that reply.
  LAST     llm_node takes chat_ctx.items[-1] as the caller's words. It can be a system note.

A flag means "check this", not "this is broken". No flag isn't proof either: run handoff_check.py on the tools that matter. It can't follow an agent kept on self or in a dict without a return type, a renamed
import, or function_tool(method) in a tools list, a helper it can't tell from another of the
same name, or a task inside create_task(), a decorator of your own that protects the tool, and it can't tell a session that never allows interruptions. Exit code 1 if anything is flagged or
a file couldn't be read, 2 if there was nothing to read.
Give it the whole project: an agent class it can't see is recognised only if its name ends in "Agent" (a task: "Task"); others are listed as "can't tell".
--all also lists the tools that hand over and are already protected.
"""
from __future__ import annotations

import ast
import pathlib
import sys

NOTE = {
    "HANDOFF": "add ctx.disallow_interruptions() as the tool's first line, or call session.update_agent() in the tool",
    "SPEAKS": "the same line covers the case where the model speaks first",
    "UPDATED": "call session.update_agent() in the tool; disallow_interruptions() doesn't help here",
    "TASK": "add ctx.disallow_interruptions() as the tool's first line; the caller can still talk over the task itself",
    "STATE": "save it inside the tool instead",
    "LAST": "skip system messages first",
}
FRESH, SAFE, LATE, UPDATED = range(4)  # nothing awaited yet; protected; something awaited first; running in the background. Higher wins when paths meet
FUNCS = (ast.FunctionDef, ast.AsyncFunctionDef, ast.Lambda, ast.ClassDef)
DEFS = (ast.FunctionDef, ast.AsyncFunctionDef)
HARMLESS = {"BaseModel", "Enum", "StrEnum", "IntEnum", "TypedDict", "NamedTuple", "Protocol", "ABC", "Generic", "Exception", "str", "dict", "object"}
TASKS = {"AgentTask", "TaskGroup", "WarmTransferTask", "TwilioConnectorWarmTransferTask", "GetEmailTask", "GetAddressTask", "GetDtmfTask", "GetNameTask",
         "GetDOBTask", "GetPhoneNumberTask", "GetCreditCardTask"}


def name(node: ast.AST | None) -> str:
    """Last part of a dotted name: beta.workflows.TaskGroup -> TaskGroup, AgentTask[str] -> AgentTask."""
    if isinstance(node, ast.Subscript):
        node = node.value
    return node.attr if isinstance(node, ast.Attribute) else node.id if isinstance(node, ast.Name) else ""


def is_tool(fn: ast.AST) -> bool:
    return any(name(d.func if isinstance(d, ast.Call) else d) == "function_tool" for d in fn.decorator_list)


def is_stub(fn: ast.AST) -> bool:
    """def start(self): raise NotImplementedError"""
    body = [b for b in fn.body if not (isinstance(b, ast.Expr) and isinstance(b.value, ast.Constant))]
    return all(isinstance(b, ast.Pass) or isinstance(b, ast.Raise) and "NotImplemented" in ast.unparse(b) for b in body)


def inside(fn: ast.AST):
    """Nodes of a function in source order, without the functions nested in it."""
    todo = list(reversed(fn.body))
    while todo:
        n = todo.pop()
        yield n
        if not isinstance(n, FUNCS):
            todo.extend(reversed(list(ast.iter_child_nodes(n))))


class Facts:
    """What calling a helper does, worked out from its own body."""
    guards = makes = updates = False  # protects the turn on every path; returns an agent; awaits ctx.update()
    sure = True  # False when only some of the functions that could be meant run a task
    task = ""  # "fast": runs a task straight away; "slow": after a wait of its own; "made": returns one to be awaited

    def key(self) -> tuple:
        return self.guards, self.makes, self.updates, self.task


class Project:
    def __init__(self, files: dict[str, ast.Module]) -> None:
        self.files = files
        self.bases: dict[str, set[str]] = {}
        self.owner: dict[ast.AST, str] = {}  # function -> its class
        self.named: dict[str, list] = {}  # name -> functions
        self.calls: dict[ast.AST, set[str]] = {}
        self.facts: dict[ast.AST, Facts] = {}
        self.alias: set[str] = set()  # Transfer = tuple[Agent, str]
        for t in files.values():
            for n in ast.walk(t):
                if isinstance(n, ast.ClassDef):
                    self.bases.setdefault(n.name, set()).update(name(b) for b in n.bases)
                    self.owner |= {f: n.name for f in ast.walk(n) if isinstance(f, DEFS)}
                if isinstance(n, DEFS):
                    self.named.setdefault(n.name, []).append(n)
                    self.calls[n] = {name(c.func) for c in ast.walk(n) if isinstance(c, ast.Call)}
        # an agent class imported from somewhere we weren't given: go by its name, or "0 to look at" would be a false all-clear
        used = {name(c.func) for t in files.values() for c in ast.walk(t) if isinstance(c, ast.Call)}.union(*self.bases.values())
        self.agents = self.grow({"Agent"} | {u for u in used if u.endswith("Agent") and u[0].isupper() and u not in self.bases})
        self.tasks = self.grow(TASKS | {u for u in used if u.endswith("Task") and u[0].isupper() and u != "Task" and u not in self.bases})
        self.agents -= self.tasks
        self.alias = {name(n.targets[0]) for t in files.values() for n in t.body if isinstance(n, ast.Assign) and isinstance(n.value, (ast.Subscript, ast.BinOp)) and self.typed(n.value)}
        self.learn()

    def learn(self) -> None:
        """Facts about every helper. When one changes, look again at the helpers that call it."""
        changed = self.agents | self.tasks | {"disallow_interruptions", "update"}
        first = True
        for _ in range(20):
            again = [f for f, c in self.calls.items() if not is_tool(f) and (c & changed or first and (f.returns or "speech_handle" in ast.dump(f)))]
            changed, first = set(), False
            for f in again:
                p, new = Paths(self, f), Facts()
                new.guards = bool(p.exits) and set(p.exits) == {SAFE}
                new.updates = UPDATED in p.exits
                new.makes = self.typed(f.returns) or any(self.is_agent(v, p) for v, _ in p.returns)
                new.task = "slow" if any(s >= LATE for _, s in p.tasks) else "fast" if p.tasks else "made" if any(isinstance(v, ast.Call) and name(v.func) in self.tasks for v, _ in p.returns) else ""
                if new.key() != (self.facts.get(f) or Facts()).key():
                    self.facts[f] = new
                    changed.add(f.name)
            if not changed:
                return

    def helper(self, call: ast.AST | None, fn: ast.AST) -> Facts:
        """What a call does. self.x() is looked up in the class and in classes built on it. Where several functions could be meant, protection
        counts only if they all give it, and a risk counts if one of the class's own has it."""
        if not isinstance(call, ast.Call):
            return Facts()
        f, what = call.func, name(call.func)
        some, own = self.named.get(what, []), False
        if isinstance(f, ast.Name):
            some = [g for g in some if g not in self.owner]
        elif isinstance(f, ast.Attribute) and isinstance(f.value, ast.Name) and f.value.id == "self" and fn in self.owner:
            todo, seen, found = [self.owner[fn]], set(), []
            while todo and not found:
                found = [g for c in todo for g in some if self.owner.get(g) == c]
                seen |= set(todo)
                todo = [b for c in todo for b in self.bases.get(c, ()) if b not in seen]
            below = self.grow({self.owner[fn]})
            some, own = found + [g for g in some if self.owner.get(g) in below and g not in found], True
        some = [g for g in some if not is_stub(g)]
        each = [self.facts.get(g) or Facts() for g in some]
        out = Facts()
        if each:
            out.guards, out.makes = all(e.guards for e in each), all(e.makes for e in each)
            out.updates = (any if own else all)(e.updates for e in each)
            kinds = {e.task for e in each}
            out.sure = len(kinds) == 1
            out.task = min(kinds) if out.sure else max(kinds) if own or "" not in kinds else ""  # "" < "fast" < "made" < "slow"
        return out

    def grow(self, roots: set[str]) -> set[str]:
        """Every class that descends from these, by name, across all the files."""
        got = set(roots)
        while more := {c for c, b in self.bases.items() if b & got} - got:
            got |= more
        return got

    def typed(self, node: ast.AST | None) -> bool:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            try:
                node = ast.parse(node.value, mode="eval").body
            except SyntaxError:
                return False
        return node is not None and any(name(n) in self.agents or name(n) in self.alias for n in ast.walk(node))

    def is_class(self, node: ast.AST | None, p: Paths) -> bool:
        """An agent class itself, not an instance: Billing, Billing if x else Desk, partial(Billing)."""
        if isinstance(node, ast.IfExp):
            return self.is_class(node.body, p) or self.is_class(node.orelse, p)
        if isinstance(node, ast.Call) and name(node.func) == "partial":
            return bool(node.args) and self.is_class(node.args[0], p)
        return isinstance(node, (ast.Name, ast.Attribute)) and (name(node) in self.agents or isinstance(node, ast.Name) and node.id in p.classes)

    def is_agent(self, node: ast.AST | None, p: Paths) -> bool:
        if isinstance(node, (ast.Tuple, ast.List)):
            return any(self.is_agent(e, p) for e in node.elts)
        if isinstance(node, (ast.Await, ast.NamedExpr)):
            node = node.value
        if isinstance(node, ast.IfExp):
            return self.is_agent(node.body, p) or self.is_agent(node.orelse, p)
        if isinstance(node, ast.BoolOp):
            return any(self.is_agent(v, p) for v in node.values)
        if isinstance(node, ast.Name):
            return node.id in p.agents
        return isinstance(node, ast.Call) and (self.is_class(node.func, p) or self.helper(node, p.fn).makes)

    def unseen(self, cls: str, seen: frozenset = frozenset()) -> bool:
        """A class that isn't defined in these files, or that inherits from one that isn't."""
        if cls in seen or cls in self.agents or cls in self.tasks or cls in HARMLESS or not cls[:1].isupper():
            return False
        return cls not in self.bases or any(self.unseen(b, seen | {cls}) for b in self.bases[cls])

    def unknown(self):
        """Classes a tool returns that could be agents, as far as these files show."""
        for f, tree in self.files.items():
            for fn in ast.walk(tree):
                if isinstance(fn, DEFS) and is_tool(fn) and not self.tool(fn):
                    made = {name(t): n.value for n in inside(fn) if isinstance(n, ast.Assign) for t in n.targets}
                    for n in inside(fn):
                        v = n.value if isinstance(n, ast.Return) else None
                        for c in v.elts if isinstance(v, (ast.Tuple, ast.List)) else [v]:
                            c = made.get(c.id) if isinstance(c, ast.Name) else c
                            if isinstance(c, ast.Call) and self.unseen(w := name(c.func)):
                                yield f, n.lineno, fn.name, w

    def tool(self, fn: ast.AST) -> list[tuple[str, int, bool]]:
        """(kind, line, protected) for each way this tool hands over or runs a task."""
        p, out = Paths(self, fn), []
        typed = self.typed(fn.returns)
        gives = [s for v, s in p.returns if self.is_agent(v, p) or typed and not p.is_text(v)]
        if gives:
            says = any(isinstance(n, ast.Call) and name(n.func) == "say" for n in inside(fn))
            out.append(("UPDATED" if UPDATED in gives else "SPEAKS" if says else "HANDOFF", fn.lineno, set(gives) == {SAFE}))
        if late := [n for n, s in p.tasks if s >= LATE]:
            out.append(("TASK", late[0].lineno, False))
        elif safe := [n for n, s in p.tasks if s == SAFE]:
            out.append(("TASK", safe[0].lineno, True))
        return out

    def node(self, fn: ast.AST):
        """STATE and LAST in an llm_node override."""
        for n in inside(fn):
            if isinstance(n, ast.Subscript) and isinstance(n.slice, ast.UnaryOp) and isinstance(n.slice.op, ast.USub) and getattr(n.slice.operand, "value", 0) == 1:
                if name(n.value) == "items" or (isinstance(n.value, ast.Call) and name(n.value.func) == "messages"):
                    yield "LAST", n.lineno
        for body in (b for n in [fn, *inside(fn)] for b in (getattr(n, "body", None), getattr(n, "orelse", None)) if isinstance(b, list)):
            for at, n in enumerate(body):
                test = ast.unparse(n.test) if isinstance(n, ast.If) else ""
                if "function_call_output" not in test and "FunctionCallOutput" not in test:
                    continue
                skips = ("!=" in test or test.startswith("not ")) and isinstance(n.body[-1], (ast.Continue, ast.Return))
                for s in ast.walk(ast.Module(body[at + 1:] if skips else n.body, [])):
                    targets = s.targets if isinstance(s, ast.Assign) else [s.target] if isinstance(s, (ast.AugAssign, ast.AnnAssign)) else []
                    if any(isinstance(t.value if isinstance(t, ast.Subscript) else t, ast.Attribute) for t in targets):
                        yield "STATE", s.lineno
                        break

    def report(self):
        """(file, line, kind, function, protected)"""
        for f, tree in self.files.items():
            for fn in ast.walk(tree):
                if not isinstance(fn, (ast.FunctionDef, ast.AsyncFunctionDef)):
                    continue
                for kind, line, safe in self.tool(fn) if is_tool(fn) else ():
                    yield f, line, kind, fn.name, safe
                if fn.name == "llm_node":
                    for kind, line in self.node(fn):
                        yield f, line, kind, fn.name, False


class Paths:
    """Follows every branch of a function: how far each return, and each task it awaits, is protected."""

    def __init__(self, project: Project, fn: ast.AST) -> None:
        self.p, self.fn, self.returns, self.tasks, self.exits = project, fn, [], [], []
        self.tries: list[list] = []  # for each open try, the states an exception could start from
        self.loops: list[tuple[list, list]] = []  # for each open loop, the states at break and at continue
        self.agents: set[str] = set()  # variables that hold an agent, an agent class, a task, only text, this turn's speech handle
        self.classes: set[str] = set()
        self.made: set[str] = set()
        self.handles: set[str] = set()
        text: dict[str, bool] = {}
        args = [*fn.args.posonlyargs, *fn.args.args, *fn.args.kwonlyargs]
        self.ctx = {"ctx", "context", "run_ctx", "run_context"} | {a.arg for a in args if a.annotation is not None and "RunContext" in ast.unparse(a.annotation)}
        for n in inside(fn):
            pairs = []
            if isinstance(n, ast.Assign):
                pairs = [(t, n.value) for t in n.targets]
            elif isinstance(n, (ast.AnnAssign, ast.NamedExpr)):
                pairs = [(n.target, n.value)]
                if isinstance(n, ast.AnnAssign) and project.typed(n.annotation):
                    self.agents.add(name(n.target))
            for t, v in pairs:
                same = isinstance(t, ast.Tuple) and isinstance(v, ast.Tuple) and len(t.elts) == len(v.elts)
                for a, b in zip(t.elts, v.elts) if same else [(t, v)]:
                    if not isinstance(a, ast.Name):
                        continue
                    text[a.id] = text.get(a.id, True) and isinstance(b, (ast.Constant, ast.JoinedStr))
                    if project.is_agent(b, self):
                        self.agents.add(a.id)
                    if project.is_class(b, self):
                        self.classes.add(a.id)
                    if isinstance(b, ast.Call) and (name(b.func) in project.tasks or project.helper(b, fn).task == "made"):
                        self.made.add(a.id)
                    if isinstance(b, ast.Attribute) and b.attr == "speech_handle":
                        self.handles.add(a.id)
        self.text = {k for k, v in text.items() if v}
        if (end := self.block(fn.body, FRESH)) is not None:
            self.exits.append(end)

    def is_text(self, v: ast.AST | None) -> bool:
        return v is None or isinstance(v, (ast.Constant, ast.JoinedStr)) or isinstance(v, ast.Name) and v.id in self.text

    def block(self, body: list, s: int | None) -> int | None:
        """State after these statements, or None if every path has left."""
        for n in body:
            if s is None:
                break
            s = self.step(n, s)
        return s

    def meet(self, *states):
        """The worst of these. A path with no protection yet beats a protected one."""
        left = {x for x in states if x is not None}
        return None if not left else FRESH if left == {FRESH, SAFE} else max(left)

    def may_throw(self, s: int) -> int:
        for t in self.tries:
            t.append(s)
        return s

    def step(self, n: ast.AST, s: int) -> int | None:
        if isinstance(n, FUNCS):
            return s
        if not (isinstance(n, ast.Expr) and isinstance(n.value, ast.Call) and name(n.value.func) == "disallow_interruptions" or isinstance(n, (ast.Try, ast.Pass))):
            self.may_throw(s)
        if isinstance(n, ast.If):
            s = self.look(n.test, s)
            return self.meet(self.block(n.body, s), self.block(n.orelse, s))
        if isinstance(n, ast.Match):
            s = self.look(n.subject, s)
            last = n.cases[-1]
            covers = last.guard is None and isinstance(last.pattern, ast.MatchAs) and last.pattern.pattern is None
            return self.meet(None if covers else s, *(self.block(c.body, s) for c in n.cases))
        if isinstance(n, (ast.For, ast.AsyncFor, ast.While)):
            forever = isinstance(n, ast.While) and isinstance(n.test, ast.Constant) and bool(n.test.value)
            s = self.look(n.test if isinstance(n, ast.While) else n.iter, s)
            if isinstance(n, ast.AsyncFor):
                s = self.may_throw(self.waited(s))
            breaks: list = []
            for _ in range(2):  # the second round starts where the first one ended
                again: list = []
                self.loops.append((breaks, again))
                end = self.block(n.body, s)
                self.loops.pop()
                s = self.meet(s, end, *again)
            return self.meet(None if forever else self.block(n.orelse, s), *breaks)
        if isinstance(n, (ast.With, ast.AsyncWith)):
            for i in n.items:
                s = self.look(i.context_expr, s)
            s = self.may_throw(self.waited(s)) if isinstance(n, ast.AsyncWith) else s
            if not any(isinstance(i.context_expr, ast.Call) and name(i.context_expr.func) == "suppress" for i in n.items):
                return self.block(n.body, s)
            self.tries.append([s])
            end = self.block(n.body, s)
            return self.meet(end, *self.tries.pop())
        if isinstance(n, (ast.Try, getattr(ast, "TryStar", ast.Try))):
            self.tries.append([])
            end = self.block(n.body, s)
            thrown = self.meet(*self.tries.pop())
            thrown = s if thrown is None else thrown
            end = self.meet(self.block(n.orelse, end), *(self.block(h.body, thrown) for h in n.handlers))
            after = self.block(n.finalbody, thrown if end is None else end)
            return None if end is None else after
        s = self.look(n, s)
        for t in n.targets if isinstance(n, ast.Assign) else ():
            if isinstance(t, ast.Attribute) and t.attr == "allow_interruptions" and (name(t.value) == "speech_handle" or isinstance(t.value, ast.Name) and t.value.id in self.handles):
                off = isinstance(n.value, ast.Constant) and n.value.value is False
                s = (SAFE if s == FRESH else s) if off else max(s, LATE)
        if isinstance(n, ast.Return):
            self.returns.append((n.value, s))
            self.exits.append(s)
        if isinstance(n, (ast.Break, ast.Continue)) and self.loops:
            self.loops[-1][isinstance(n, ast.Continue)].append(s)
        return None if isinstance(n, (ast.Return, ast.Raise, ast.Break, ast.Continue)) else s

    @staticmethod
    def waited(s: int) -> int:
        return LATE if s == FRESH else s

    def task(self, node: ast.AST) -> str:
        """"fast", "slow" or "": whether awaiting this runs an AgentTask, also inside asyncio.wait_for(...)."""
        if isinstance(node, ast.NamedExpr):
            node = node.value
        if isinstance(node, ast.Name):
            return "fast" if node.id in self.made else ""
        if not isinstance(node, ast.Call):
            return ""
        if name(node.func) in self.p.tasks:
            return "fast"
        kind = self.p.helper(node, self.fn).task
        return "" if kind == "made" else kind or next((k for a in node.args if (k := self.task(a))), "")

    def look(self, n: ast.AST, s: int) -> int:
        """Guards and awaits in one statement or expression, innermost first."""
        if isinstance(n, FUNCS):
            return s
        if isinstance(n, ast.BoolOp):  # what stands after "and" or "or" may not run
            s = self.look(n.values[0], s)
            return self.meet(s, *(self.look(v, s) for v in n.values[1:]))
        if isinstance(n, ast.IfExp):
            s = self.look(n.test, s)
            return self.meet(self.look(n.body, s), self.look(n.orelse, s))
        for c in ast.iter_child_nodes(n):
            s = self.look(c, s)
        if isinstance(n, ast.comprehension) and n.is_async:
            return self.may_throw(self.waited(s))
        if isinstance(n, ast.Call) and s == FRESH and (name(n.func) == "disallow_interruptions" or self.p.helper(n, self.fn).guards):
            return SAFE
        if isinstance(n, ast.Await):
            what = n.value
            if kind := self.task(what):
                after = self.waited(s) if kind == "slow" else s
                if n not in [t for t, _ in self.tasks]:  # in a loop, the first round is the one that counts
                    self.tasks.append((n, after))
                return self.may_throw(after if self.p.helper(what, self.fn).sure else self.waited(s))
            if isinstance(what, ast.Call):
                own = isinstance(what.func, ast.Attribute) and what.func.attr == "update" and name(what.func.value) in self.ctx
                if own or self.p.helper(what, self.fn).updates:
                    return self.may_throw(UPDATED)
            return self.may_throw(self.waited(s))
        return s


def load(paths: list[str]) -> tuple[dict[str, ast.Module], int]:
    """The files, and how many couldn't be read."""
    out, bad = {}, 0
    for p in map(pathlib.Path, paths):
        if not p.exists():
            print(f"no such file or folder: {p}", file=sys.stderr)
            bad += 1
        for f in [p] if p.is_file() else sorted(p.rglob("*.py")):
            if f.is_dir():
                continue
            if {"site-packages", ".venv", "node_modules", ".git"} & set(f.parts):
                continue
            try:
                out[str(f)] = ast.parse(f.read_text(encoding="utf-8-sig"))
            except (SyntaxError, ValueError, OSError, RecursionError) as e:
                print(f"skipped {f}: {e}", file=sys.stderr)
                bad += 1
    return out, bad


def main(argv: list[str]) -> int:
    paths = [a for a in argv if not a.startswith("--")]
    if not paths:
        print(__doc__)
        return 2
    sys.setrecursionlimit(max(20000, sys.getrecursionlimit()))  # very long expressions
    files, unread = load(paths)
    if not files:
        print("Nothing checked: no Python files could be read.")
        return 2
    project = Project(files)
    rows = list(project.report())
    bad = [r for r in rows if not r[4]]
    for f, line, kind, fn, safe in rows if "--all" in argv else bad:
        print(f"{f}:{line}: {'ok      ' if safe else kind + ' ' * (8 - len(kind))}{fn}")
    if bad:
        print()
        for kind in dict.fromkeys(r[2] for r in bad):
            print(f"{kind}: {sum(r[2] == kind for r in bad)}. Fix: {NOTE[kind]}.")
    tools = sum(isinstance(n, (ast.FunctionDef, ast.AsyncFunctionDef)) and is_tool(n) for t in files.values() for n in ast.walk(t))
    print(f"{len(bad)} to look at, {len(rows) - len(bad)} already protected. Read {len(files)} files with {tools} tools" + (f"; {unread} could not be read." if unread else "."))
    for f, line, fn, what in project.unknown():
        print(f"can't tell: {f}:{line}: {fn} returns {what}(), and these files don't show what that is. If it's an agent, include the file it comes from.")
    return int(bool(bad or unread))


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

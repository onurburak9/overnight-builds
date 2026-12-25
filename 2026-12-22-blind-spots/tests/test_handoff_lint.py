import ast
from handoff_lint import Project, main

HEAD = "class Billing(Agent): ...\nclass GetEmail(AgentTask[str]): ...\n"


def found(body: str, protected=False):
    src = HEAD + "class Desk(Agent):\n" + "\n".join("    " + line for line in body.strip("\n").splitlines())
    return [(k, fn) for _, _, k, fn, safe in Project({"a.py": ast.parse(src)}).report() if safe == protected]


def test_plain_handoff_is_flagged_and_the_fix_clears_it():
    tool = "@function_tool\nasync def go(self, ctx):\n    {}\n    await crm()\n    return Billing(), 'ok'"
    assert found(tool.format("pass")) == [("HANDOFF", "go")]
    assert found(tool.format("ctx.disallow_interruptions()")) == []
    assert found(tool.format("ctx.disallow_interruptions()"), protected=True) == [("HANDOFF", "go")]


def test_fix_after_the_first_await_is_too_late():
    assert found("@function_tool\nasync def go(self, ctx):\n    await crm()\n    ctx.disallow_interruptions()\n    return Billing()") == [("HANDOFF", "go")]


def test_agent_behind_a_variable_a_helper_or_a_type():
    assert found("@function_tool()\nasync def go(self, ctx):\n    b = Billing()\n    return b") == [("HANDOFF", "go")]
    assert found("def make(self):\n    return Billing()\n@function_tool\nasync def go(self, ctx):\n    return self.make()") == [("HANDOFF", "go")]
    assert found("@function_tool\nasync def go(self, ctx) -> 'tuple[Agent, str]':\n    return self.agents['b'], 'ok'") == [("HANDOFF", "go")]


def test_helper_that_protects_counts():
    assert found("async def move(self, ctx) -> Agent:\n    ctx.disallow_interruptions()\n    return Billing()\n@function_tool\nasync def go(self, ctx):\n    return await self.move(ctx)") == []


def test_task_only_when_something_is_awaited_first():
    assert found("@function_tool\nasync def go(self, ctx):\n    return await GetEmail()") == []
    assert found("@function_tool\nasync def go(self, ctx):\n    await self.session.say('hold on', allow_interruptions=False)\n    return await GetEmail()") == [("TASK", "go")]
    # the shape of LiveKit's warm-transfer example: the task is behind a helper
    assert found("async def start(self):\n    return await WarmTransferTask('+1')\n@function_tool\nasync def go(self):\n    await self.session.say('hold on')\n    return await self.start()") == [("TASK", "go")]


def test_llm_node():
    node = "async def llm_node(self, chat_ctx, tools, s):\n    last = [i for i in chat_ctx.items][{}]\n    if chat_ctx.items[0].type == 'function_call_output':\n        {}\n"
    assert found(node.format(0, "self.slots = 1")) == [("STATE", "llm_node")]
    assert found(node.format(0, "slots = 1")) == []
    assert found("async def llm_node(self, chat_ctx, tools, s):\n    x = chat_ctx.items[-1]") == [("LAST", "llm_node")]


def test_ordinary_tools_are_left_alone():
    assert found("@function_tool\nasync def look(self, ctx):\n    x = await crm()\n    return x\ndef make(self):\n    return Billing()") == []


def test_guard_must_be_unconditional():
    assert found("@function_tool\nasync def go(self, ctx):\n    if vip:\n        ctx.disallow_interruptions()\n    return Billing()") == [("HANDOFF", "go")]
    assert found("@function_tool\nasync def go(self, ctx):\n    async with lock:\n        ctx.disallow_interruptions()\n        return Billing()") == [("HANDOFF", "go")]
    assert found("@function_tool\nasync def go(self, ctx):\n    try:\n        ctx.speech_handle.allow_interruptions = False\n        await crm()\n    finally:\n        pass\n    return Billing()") == []


def test_update_agent_in_the_tool_is_the_other_fix():
    assert found("@function_tool\nasync def go(self, ctx) -> Agent:\n    self.session.update_agent(Billing())\n    return 'ok'") == []


def test_tool_that_speaks_itself_is_a_softer_note():
    assert found("@function_tool\nasync def go(self, ctx):\n    await self.session.say('one moment')\n    return Billing()") == [("SPEAKS", "go")]


def test_agent_class_from_a_file_it_was_not_given():
    def run(src):
        p = Project({"a.py": ast.parse(src)})
        return [k for _, _, k, *_ in p.report()], [w for *_, w in p.unknown()]
    tool = "from x import BillingAgent, BaseAgent, Billing\nclass Desk(Agent):\n    @function_tool\n    async def go(self, ctx):\n        return {}\n"
    assert run(tool.format("BillingAgent()")) == (["HANDOFF"], [])
    assert run("class Sales(BaseAgent): ...\n" + tool.format("Sales(), 'ok'")) == (["HANDOFF"], [])
    assert run(tool.format("Billing(), 'ok'")) == ([], ["Billing"])  # not flagged, but not silent either
    assert run("class Billing(BaseModel): ...\n" + tool.format("Billing()")) == ([], [])
    assert run(tool.format("str(1)")) == ([], [])


T = "@function_tool\nasync def go(self, ctx):\n"
OFF = "    ctx.disallow_interruptions()\n"


def test_every_path_to_a_handoff_counts():  # run for real with handoff_check.py, the flagged shapes lost the handoff
    assert found(T + "    if new:\n        return Billing()\n" + OFF + "    return Billing()") == [("HANDOFF", "go")]
    assert found(T + "    try:\n        check()\n    " + OFF + "    except ValueError:\n        return Billing()\n    return Billing()") == [("HANDOFF", "go")]
    assert found(T + OFF + "    await crm()\n    ctx.speech_handle.allow_interruptions = True\n    return Billing()") == [("HANDOFF", "go")]
    assert found(T + "    self.allow_interruptions = False\n    return Billing()") == [("HANDOFF", "go")]
    assert found(T + "    allow_interruptions = False\n    await self.session.say('x', allow_interruptions=allow_interruptions)\n    return Billing()") == [("SPEAKS", "go")]
    assert found(T + "    return [Billing(), 'ok']") == [("HANDOFF", "go")]
    assert found(T + "    if new:\n        return 'who are you?'\n" + OFF + "    for x in y:\n        await crm()\n    return Billing()") == []


def test_ctx_update_drops_the_agent_even_with_the_line():
    assert found(T + OFF + "    await ctx.update('one moment')\n    return Billing()") == [("UPDATED", "go")]
    assert found(T + "    await self.db.update(1)\n    return Billing()") == [("HANDOFF", "go")]


def test_task_after_a_wait_hidden_in_a_helper_or_a_wrapper():
    helper = "async def start(self):\n    await crm()\n    return await GetEmail()\n"
    assert found(helper + T + "    await self.start()") == [("TASK", "go")]
    assert found(helper + T + OFF + "    await self.start()") == []
    assert found(T + "    await crm()\n    await asyncio.wait_for(GetEmail(), 60)") == [("TASK", "go")]
    assert found(T + "    await asyncio.wait_for(GetEmail(), 60)") == []


def test_state_saved_under_other_spellings():
    node = "async def llm_node(self, chat_ctx, tools, s):\n    for i in chat_ctx.items:\n"
    assert found(node + "        if isinstance(i, llm.FunctionCallOutput):\n            self.order = i.output") == [("STATE", "llm_node")]
    assert found(node + "        if i.type != 'function_call_output':\n            continue\n        self.order = i.output") == [("STATE", "llm_node")]


def test_an_agent_with_an_unseen_base_is_listed():
    src = "from b import Assistant\nclass Billing(Assistant): ...\nclass Desk(Agent):\n    @function_tool\n    async def go(self, ctx):\n        a = Billing()\n        return a\n"
    assert [w for *_, w in Project({"a.py": ast.parse(src)}).unknown()] == ["Billing"]


def test_it_never_says_all_clear_when_it_read_nothing(tmp_path, capsys):
    assert main([str(tmp_path / "typo")]) == 2 and "Nothing checked" in capsys.readouterr().out
    assert main([str(tmp_path)]) == 2
    (tmp_path / "bom.py").write_bytes(b"\xef\xbb\xbf" + (HEAD + "class D(Agent):\n    @function_tool\n    async def go(self): return Billing()\n").encode())
    assert main([str(tmp_path)]) == 1 and "Read 1 files with 1 tools" in capsys.readouterr().out
    (tmp_path / "bom.py").write_text("x = 1")
    assert main([str(tmp_path)]) == 0
    (tmp_path / "bad.py").write_text("x = = 1")
    assert main([str(tmp_path)]) == 1 and "1 could not be read" in capsys.readouterr().out


def lint(body, extra=""):
    src = HEAD + extra + "class Desk(Agent):\n" + "\n".join("    " + x for x in body.splitlines())
    return [(k, "ok" if safe else "flag") for *_, k, _, safe in Project({"a.py": ast.parse(src)}).report()]


def test_exceptions_and_loops_remember_what_was_awaited():
    guard = "ctx.disallow_interruptions()"
    assert lint(T + f"    try:\n        await crm()\n    except TimeoutError:\n        {guard}\n        return Billing()") == [("HANDOFF", "flag")]
    assert lint(T + f"    try:\n        return await crm()\n    except TimeoutError:\n        return await GetEmail()") == [("TASK", "flag")]
    assert lint(T + f"    while True:\n        try:\n            await crm()\n            break\n        except TimeoutError:\n            continue\n    {guard}\n    return Billing()") == [("HANDOFF", "flag")]
    assert lint(T + f"    while True:\n        {guard}\n        break\n    return Billing()") == [("HANDOFF", "ok")]
    assert lint(T + "    with contextlib.suppress(TimeoutError):\n        return str(await crm())\n    return Billing()") == [("HANDOFF", "flag")]
    assert lint(T + f"    match x:\n        case 1: {guard}\n        case _: {guard}\n    return Billing()") == [("HANDOFF", "ok")]
    assert lint(T + f"    ready and {guard}\n    return Billing()") == [("HANDOFF", "flag")]


def test_a_helper_of_the_same_name_elsewhere_does_not_protect():
    other = "class Vip:\n    def prepare(self, ctx): ctx.disallow_interruptions()\n"
    body = "def prepare(self, ctx): log()\n" + T + "    self.prepare(ctx)\n    return Billing()"
    assert lint(body, other) == [("HANDOFF", "flag")]
    assert lint("def one(self, ctx): ctx.disallow_interruptions()\ndef two(self, ctx): self.one(ctx)\n" + T + "    self.two(ctx)\n    return Billing()") == [("HANDOFF", "ok")]
    assert lint(T + "    await self.query.run()\n    return 'x'", "class Intake:\n    async def run(self): return await GetEmail()\nclass Q:\n    async def run(self): return await crm()\n") == []


def test_a_task_in_a_subclass_of_an_abstract_agent():  # the shape of LiveKit's warm-transfer example
    src = HEAD + "class Base(Agent):\n    async def start(self): raise NotImplementedError\n    @function_tool\n    async def go(self):\n        await self.session.say('hold on')\n        await self.start()\n" \
        "class Sip(Base):\n    async def start(self): return await WarmTransferTask('+1')\n"
    assert [(k, safe) for *_, k, _, safe in Project({"a.py": ast.parse(src)}).report()] == [("TASK", False)]


def test_other_ways_to_name_an_agent_a_task_or_the_context():
    for how in ("return self.b or Billing()", "if n := Billing(): return n", "n, m = Billing(), 'x'\n    return n, m", "c = Billing if x else Desk\n    return c()", "m = functools.partial(Billing)\n    return m()"):
        assert lint(T + "    " + how) == [("HANDOFF", "flag")], how
    assert lint("@function_tool\nasync def go(self, c: RunContext):\n    c.disallow_interruptions()\n    await c.update('x')\n    return Billing()") == [("UPDATED", "flag")]
    assert lint("@function_tool\nasync def go(self, ctx) -> Transfer:\n    r = await self.pick()\n    return r.agent, r.text", "Transfer = tuple[Agent, str]\n") == [("HANDOFF", "flag")]
    assert lint(T + "    if x:\n        " + "ctx.disallow_interruptions()\n        return Billing()\n    await crm()\n    return await GetEmail()") == [("HANDOFF", "ok"), ("TASK", "flag")]
    assert lint(T + "    h = ctx.speech_handle\n    h.allow_interruptions = False\n    return Billing()") == [("HANDOFF", "ok")]
    assert lint(T + "    h = ctx.session.say('x')\n    h.allow_interruptions = False\n    return Billing()") == [("SPEAKS", "flag")]


def test_odd_files_do_not_crash_it(tmp_path):
    (tmp_path / "gone.py").symlink_to(tmp_path / "nowhere")
    (tmp_path / "folder.py").mkdir()
    (tmp_path / "a.py").write_text("class A(B): ...\nclass B(A): ...\nclass D(Agent):\n    @function_tool\n    async def go(self): return A()\nx = " + "+".join("x" * 1200))
    assert main([str(tmp_path)]) == 1

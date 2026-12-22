#!/usr/bin/env python3
"""How many calls does one idle LiveKit agent lose when several arrive at once?

  pip install "livekit-agents~=1.9"
  LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=... python3 burst.py [defaults|warm|retry]

Use a local server or a test project: it makes real rooms (named burst-..., deleted afterwards) and agents without a name join them.
One agent with production defaults, a job that joins and waits, and a load that always reads 0.05, so nothing here is "busy". Dispatches
go out together. A call counts as taken when the agent is in its room 2 seconds later.
  defaults  as many warm processes as the machine has cores (printed)
  warm      12 warm processes, or as many as WARM says
  retry     defaults, plus: no job after a second? delete that dispatch and send it again, up to 5 times"""
import asyncio,logging,os,sys,uuid
from livekit import api
from livekit.agents import AgentServer,JobContext
MODE=(sys.argv[1:] or ['defaults'])[0]
if MODE not in('defaults','warm','retry') or len(sys.argv)>2: raise SystemExit(__doc__)
SIZES=[int(x) for x in os.environ.get('SIZES','1,2,3,5,8').split(',')];REPS=int(os.environ.get('REPS','3'));GAP=float(os.environ.get('GAP','0'))
async def entry(ctx:JobContext):
    await ctx.connect()
    while ctx.room.isconnected(): await asyncio.sleep(.05)
def idle(*_): return .05
async def main():
    name='burst-'+uuid.uuid4().hex[:6];more=dict(num_idle_processes=int(os.environ.get('WARM','12'))) if MODE=='warm' else {}
    s=AgentServer(load_fnc=idle,host='127.0.0.1',port=0,**more);s.rtc_session(entry,agent_name=name);run=asyncio.ensure_future(s.run(devmode=False));await asyncio.sleep(4)
    print(f'{MODE}: {more.get("num_idle_processes") or AgentServer._default_num_idle_processes.prod_default} warm processes')
    async with api.LiveKitAPI() as lk:
        async def taken(room): return bool((await lk.room.list_participants(api.ListParticipantsRequest(room=room))).participants)
        send=lambda room:lk.agent_dispatch.create_dispatch(api.CreateAgentDispatchRequest(agent_name=name,room=room))
        async def call(room,wait):
            await asyncio.sleep(wait);d=await send(room);tries=1
            if MODE!='retry': await asyncio.sleep(2);return await taken(room),1
            while True:
                await asyncio.sleep(1)
                if await taken(room): return True,tries
                if tries==5: return False,tries
                await lk.agent_dispatch.delete_dispatch(d.id,room);d=await send(room);tries+=1
        for i in range(6):                                                   # is it really there? One call at a time until one is taken
            r='burst-'+uuid.uuid4().hex[:8];await lk.room.create_room(api.CreateRoomRequest(name=r,empty_timeout=60));await send(r);await asyncio.sleep(3);ok=await taken(r);await lk.room.delete_room(api.DeleteRoomRequest(room=r))
            if ok: break
        else: raise SystemExit('The agent never took a single call, so there is nothing to measure.')
        while s.active_jobs: await asyncio.sleep(.2)
        await asyncio.sleep(2)
        for n in SIZES:
            got=[];most=0
            for _ in range(REPS):
                rooms=['burst-'+uuid.uuid4().hex[:8] for _ in range(n)]
                try:
                    await asyncio.gather(*(lk.room.create_room(api.CreateRoomRequest(name=r,empty_timeout=60)) for r in rooms))
                    r=await asyncio.gather(*(call(x,i*GAP) for i,x in enumerate(rooms)));got.append(sum(a for a,_ in r));most=max(most,*(b for _,b in r))
                finally: await asyncio.gather(*(lk.room.delete_room(api.DeleteRoomRequest(room=x)) for x in rooms),return_exceptions=True)
                while s.active_jobs: await asyncio.sleep(.2)
                await asyncio.sleep(2)                                       # empty again, and its warm processes back
            print(f'{MODE:<9} {n:>2} calls {"at once" if not GAP else f"{GAP} s apart"}: taken {", ".join(map(str,got))}'+(f'  (most tries for one call: {most})' if MODE=='retry' else ''),flush=True)
    await s.aclose();run.cancel()
if __name__=='__main__': logging.basicConfig(level=logging.ERROR);asyncio.run(main())

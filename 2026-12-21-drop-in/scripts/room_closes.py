#!/usr/bin/env python3
"""Does LiveKit close the room, agent and all, soon after your caller leaves? Run this against your own server and see.

  pip install livekit livekit-api
  LIVEKIT_URL=... LIVEKIT_API_KEY=... LIVEKIT_API_SECRET=... python3 room_closes.py

Use a test project, or stop your workers first: any agent registered without an agent_name is sent into every new room, these too.
It makes five short-lived rooms named room-closes-..., puts a pretend agent and a pretend caller in each, has the caller leave,
and times how long the agent is left in the room. No phone, no audio, no model. About a minute. It deletes its own rooms.
Every room is watched for WAIT seconds (default 45); "still open" means it outlived that."""
import asyncio,os,time,uuid
from livekit import api,rtc
WAIT=float(os.environ.get('WAIT','45'))
CASES=[('room made by joining, all defaults',None,None,'agent'),
       ('empty_timeout=600 only',dict(empty_timeout=600),None,'agent'),
       ('departure_timeout=600 when creating the room',dict(departure_timeout=600),None,'agent'),
       ('departure_timeout=600 in the caller\'s token',None,dict(departure_timeout=600),'agent'),
       ('defaults, but the one waiting is an ordinary participant',None,None,'standard')]
def token(room,who,kind='standard',config=None):
    t=api.AccessToken().with_identity(who).with_kind(kind).with_grants(api.VideoGrants(room_join=True,room=room,agent=kind=='agent'))
    return (t.with_room_config(api.RoomConfiguration(**config)) if config else t).to_jwt()
async def case(lk,name,create,config,kind):
    room='room-closes-'+uuid.uuid4().hex[:8];url=os.environ['LIVEKIT_URL'];caller,agent=rtc.Room(),rtc.Room();gone=asyncio.get_running_loop().create_future()
    agent.on('disconnected',lambda why:gone.done() or gone.set_result((time.monotonic(),rtc.DisconnectReason.Name(why))))
    try:
        if create: await lk.room.create_room(api.CreateRoomRequest(name=room,**create))
        await caller.connect(url,token(room,'caller',config=config));await agent.connect(url,token(room,'waiting',kind));await asyncio.sleep(1)
        await caller.disconnect();left=time.monotonic()
        try: at,why=await asyncio.wait_for(gone,WAIT);return name,(f'closed after {at-left:.0f} s' if why in('ROOM_CLOSED','ROOM_DELETED') else f'could not tell: lost the connection after {at-left:.0f} s')+f' ({why})'
        except asyncio.TimeoutError: return name,f'still open after {WAIT:.0f} s'
    except Exception as e: return name,f'could not run: {type(e).__name__}: {e}'
    finally:
        await agent.disconnect()
        try: await lk.room.delete_room(api.DeleteRoomRequest(room=room))
        except Exception as e:
            if getattr(e,'code','')!='not_found': print(f'could not delete {room}: {type(e).__name__}: {e}')      # not_found: it had already closed
async def main():
    async with api.LiveKitAPI() as lk:
        jobs=[asyncio.ensure_future(case(lk,*c)) for c in CASES]
        try: done=await asyncio.gather(*jobs)
        finally: await asyncio.gather(*jobs,return_exceptions=True)          # on Ctrl+C, still delete the rooms
    for name,r in done: print(f'{name:<58} {r}')
    return any(r.startswith('could not') for _,r in done)
if __name__=='__main__':
    if missing:=[k for k in('LIVEKIT_URL','LIVEKIT_API_KEY','LIVEKIT_API_SECRET') if not os.environ.get(k)]: raise SystemExit('Set '+', '.join(missing))
    try: raise SystemExit(asyncio.run(main()))
    except KeyboardInterrupt: raise SystemExit('Stopped.')

"""Asks a VacuumTube started with --remote-debugging-port=9333 which decoder it
uses, and counts shown and dropped frames.   check.py [seconds]"""
import asyncio, json, sys, time, aiohttp
JS = '''(()=>{const v=document.querySelector("video"); if(!v) return "no video";
const q=v.getVideoPlaybackQuality(), g=document.createElement("canvas").getContext("webgl");
const e=g&&g.getExtension("WEBGL_debug_renderer_info");
return JSON.stringify({t:v.currentTime,w:v.videoWidth,h:v.videoHeight,paused:v.paused,total:q.totalVideoFrames,dropped:q.droppedVideoFrames,gpu:e&&g.getParameter(e.UNMASKED_RENDERER_WEBGL)})})()'''
async def main(secs):
    async with aiohttp.ClientSession() as s:
        tabs = await (await s.get('http://127.0.0.1:9333/json')).json(content_type=None)
        ws = await s.ws_connect(next(t for t in tabs if t['type'] == 'page')['webSocketDebuggerUrl'], max_msg_size=0)
        props, n = {}, 0
        async def ask(method, **params):
            nonlocal n; n += 1; me = n
            await ws.send_json({'id': me, 'method': method, 'params': params})
            while True:
                m = json.loads((await ws.receive()).data)
                if m.get('method') == 'Media.playerPropertiesChanged':
                    for p in m['params']['properties']: props[p['name']] = p['value']
                if m.get('id') == me: return m.get('result')
        async def look(): return json.loads((await ask('Runtime.evaluate', expression=JS))['result']['value'])
        await ask('Media.enable'); a = await look(); t = time.time()
        await asyncio.sleep(secs); b = await look(); d = time.time() - t
        print({k: v for k, v in props.items() if 'Decoder' in k or k in ('kResolution', 'kFramerate')}, props.get('kVideoTracks', '')[:260])
        print(b); print(f"{d:.0f} s: video moved {b['t']-a['t']:.1f} s, {(b['total']-a['total'])/d:.1f} frames/s, dropped {b['dropped']-a['dropped']}")
asyncio.run(main(float(sys.argv[1]) if len(sys.argv) > 1 else 15))

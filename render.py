# Render Misteri Jembatan Bambu -> MP4 (1080x1920, 30 fps) lengkap dengan suara narasi.
# Pemakaian: python render.py            (semua part)
#            python render.py 1 4         (hanya part 1 dan 4)
import asyncio, os, shutil, subprocess, sys, tempfile

W, H, FPS = 1080, 1920, 30
VOICE = {  # who: (suara, rate, pitch)
    'N': ('id-ID-GadisNeural', '+0%', '+0Hz'),
    'J': ('id-ID-ArdiNeural', '+0%', '+0Hz'),
    'M': ('id-ID-ArdiNeural', '-12%', '-40Hz'),
}
SFX = {0: [22.65, 25.65], 2: [13.45, 15.65], 3: [23.95]}  # bunyi plung (detik)
ONLY = [int(a) - 1 for a in sys.argv[1:]] or [0, 1, 2, 3]


def dur(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path])
    return float(out.decode().strip())


async def tts(text, who, path):
    v, r, p = VOICE[who]
    try:
        import edge_tts
        await edge_tts.Communicate(text, v, rate=r, pitch=p).save(path)
        if os.path.getsize(path) > 1000:
            return True
    except Exception as e:
        print('edge-tts gagal:', e)
    try:
        from gtts import gTTS
        gTTS(text, lang='id').save(path)
        return True
    except Exception as e:
        print('gTTS gagal:', e)
        return False


def mix(video, final, T, items, sfx):
    """items: [(file_mp3, mulai_detik, jendela_detik)], sfx: [detik]"""
    if not items and not sfx:
        shutil.copy(video, final)
        return
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-i', video]
    fl, labels, j = [], [], 0
    for path, s, win in items:
        j += 1
        cmd += ['-i', path]
        tempo = min(1.6, max(1.0, dur(path) / win))
        fl.append(f'[{j}:a]aresample=44100,atempo={tempo:.3f},adelay={int(s * 1000)}:all=1[a{j}]')
        labels.append(f'[a{j}]')
    for s in sfx:
        j += 1
        cmd += ['-f', 'lavfi', '-t', '0.35', '-i', 'sine=frequency=480:sample_rate=44100']
        fl.append(f'[{j}:a]afade=t=out:st=0:d=0.35,volume=0.5,adelay={int(s * 1000)}:all=1[a{j}]')
        labels.append(f'[a{j}]')
    fl.append(f"{''.join(labels)}amix=inputs={j}:normalize=0:duration=longest,atrim=0:{T}[aout]")
    cmd += ['-filter_complex', ';'.join(fl), '-map', '0:v', '-map', '[aout]',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '160k', '-shortest', final]
    subprocess.check_call(cmd)


async def main():
    from playwright.async_api import async_playwright
    os.makedirs('out', exist_ok=True)
    url = 'file://' + os.path.abspath('misteri.html')
    tmp = tempfile.mkdtemp()
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        pg = await b.new_page(viewport={'width': 540, 'height': 960}, device_scale_factor=2)
        await pg.goto(url)
        await pg.wait_for_timeout(800)
        await pg.evaluate("()=>{ex=true;document.body.classList.add('rec');document.getElementById('ov').style.display='none'}")
        for p in ONLY:
            T = await pg.evaluate(f'PT[{p}].T')
            L = await pg.evaluate(f'PT[{p}].L')
            print(f'== Part {p + 1}: {T} detik', flush=True)
            items = []
            for k, (s, e, who, text) in enumerate(L):
                f = f'{tmp}/p{p}_{k}.mp3'
                if await tts(text, who, f):
                    items.append((f, s, (e - s) + 0.4))
            video = f'{tmp}/video{p}.mp4'
            ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', str(FPS),
                                   '-c:v', 'mjpeg', '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                                   '-pix_fmt', 'yuv420p', video], stdin=subprocess.PIPE)
            n = round(T * FPS)
            for i in range(n):
                await pg.evaluate("([p,t])=>{pi=p;curW='';upd(t)}", [p, i / FPS])
                ff.stdin.write(await pg.screenshot(type='jpeg', quality=92))
                if i % 150 == 0:
                    print(f'  frame {i}/{n}', flush=True)
            ff.stdin.close()
            ff.wait()
            mix(video, f'out/misteri-jembatan-part{p + 1}.mp4', T, items, SFX.get(p, []))
            print(f'  selesai: out/misteri-jembatan-part{p + 1}.mp4', flush=True)
        await b.close()
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    asyncio.run(main())

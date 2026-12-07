# Render "Maling Sakti dan Pohon Pisang Ajaib" -> MP4 1080x1920 dengan suara neural Microsoft (edge-tts).
# Durasi tiap adegan mengikuti panjang suara asli, jadi suara dan gambar selalu sinkron. Tanpa subtitle.
import asyncio, os, shutil, subprocess, tempfile

W, H, FPS, GAP = 1080, 1920, 30, 0.45
VOICE = {  # pembicara: (suara, rate, pitch)
    'N': ('id-ID-GadisNeural', '+0%', '+0Hz'),     # narator
    'J': ('id-ID-ArdiNeural', '+6%', '+18Hz'),     # Jabrik
    'G': ('id-ID-ArdiNeural', '-14%', '-45Hz'),    # Guru
    'A': ('id-ID-GadisNeural', '+8%', '+30Hz'),    # Warga 1
    'B': ('id-ID-ArdiNeural', '+8%', '-8Hz'),      # Warga 2
    'C': ('id-ID-ArdiNeural', '+4%', '+35Hz'),     # Warga 3
    'P': ('id-ID-ArdiNeural', '-6%', '-22Hz'),     # Petani
}
SFX = {  # kode: (ekspresi aevalsrc / sine, durasi)
    'w': ('aevalsrc=sin(2*PI*(300*t+1500*t*t))*exp(-2.5*t):s=44100', 0.9),
    'o': ('aevalsrc=sin(2*PI*(700*t-600*t*t))*exp(-3*t):s=44100', 0.6),
    't': ('aevalsrc=sin(2*PI*1320*t)*exp(-4*t):s=44100', 0.6),
    'h': ('aevalsrc=sin(2*PI*(400-70*t)*t)*exp(-3*t):s=44100', 0.9),   # burung hantu
    'n': ('aevalsrc=sin(2*PI*80*t)*abs(sin(2*PI*0.9*t)):s=44100', 2.2),  # dengkur
    'c': ('aevalsrc=(sin(2*PI*900*t)+sin(2*PI*1370*t)+sin(2*PI*2210*t))*exp(-6*t)/2:s=44100', 0.8),  # klontang
}


def dur(path):
    out = subprocess.check_output(['ffprobe', '-v', 'error', '-show_entries', 'format=duration', '-of', 'csv=p=0', path])
    return float(out.decode().strip())


async def tts(text, who, path, sem):
    import edge_tts
    v, r, p = VOICE[who]
    vol = '+0%'
    letters = [c for c in text if c.isalpha()]
    if len(letters) > 3 and all(c.isupper() for c in letters):  # teriak
        text, r, vol = text.lower().capitalize(), '+14%', '+35%'
    async with sem:
        for k in range(4):
            try:
                await edge_tts.Communicate(text, v, rate=r, pitch=p, volume=vol).save(path)
                if os.path.getsize(path) > 1000:
                    return
            except Exception as e:
                print('edge-tts ulang:', e, flush=True)
                await asyncio.sleep(2)
    raise RuntimeError('edge-tts gagal untuk: ' + text)


def mix(video, final, TT, items, sfx):
    cmd = ['ffmpeg', '-y', '-loglevel', 'error', '-i', video]
    fl, labels, j = [], [], 0
    for path, s in items:
        j += 1
        cmd += ['-i', path]
        fl.append(f'[{j}:a]aresample=44100,adelay={int(s * 1000)}:all=1[a{j}]')
        labels.append(f'[a{j}]')
    for s, code in sfx:
        j += 1
        expr, d = SFX[code]
        cmd += ['-f', 'lavfi', '-t', str(d), '-i', expr]
        fl.append(f'[{j}:a]volume=0.35,adelay={int(s * 1000)}:all=1[a{j}]')
        labels.append(f'[a{j}]')
    fl.append(f"{''.join(labels)}amix=inputs={j}:normalize=0:duration=longest,atrim=0:{TT:.2f}[aout]")
    cmd += ['-filter_complex', ';'.join(fl), '-map', '0:v', '-map', '[aout]',
            '-c:v', 'copy', '-c:a', 'aac', '-b:a', '192k', '-shortest', final]
    subprocess.check_call(cmd)


async def main():
    from playwright.async_api import async_playwright
    os.makedirs('out', exist_ok=True)
    tmp = tempfile.mkdtemp()
    async with async_playwright() as pw:
        b = await pw.chromium.launch()
        pg = await b.new_page(viewport={'width': 540, 'height': 960}, device_scale_factor=2)
        await pg.goto('file://' + os.path.abspath('maling.html'))
        await pg.wait_for_timeout(800)
        await pg.evaluate("()=>{ex=true;document.body.classList.add('rec');document.getElementById('ov').style.display='none'}")
        beats = await pg.evaluate('B.map(b=>[b[0],b[1]])')
        sem = asyncio.Semaphore(3)
        files = [f'{tmp}/l{i}.mp3' for i in range(len(beats))]
        print(f'Membuat suara untuk {len(beats)} adegan...', flush=True)
        await asyncio.gather(*[tts(t, w, f, sem) for (w, t), f in zip(beats, files)])
        durs = [dur(f) + GAP for f in files]
        await pg.evaluate('d=>setDur(d)', durs)
        Ts, TT, SXL = await pg.evaluate('[Ts,TT,SXL]')
        print(f'Total durasi: {TT:.1f} detik', flush=True)
        video = f'{tmp}/video.mp4'
        ff = subprocess.Popen(['ffmpeg', '-y', '-loglevel', 'error', '-f', 'image2pipe', '-framerate', str(FPS),
                               '-c:v', 'mjpeg', '-i', '-', '-c:v', 'libx264', '-preset', 'medium', '-crf', '18',
                               '-pix_fmt', 'yuv420p', video], stdin=subprocess.PIPE)
        n = round(TT * FPS)
        for i in range(n):
            await pg.evaluate('t=>upd(t)', i / FPS)
            ff.stdin.write(await pg.screenshot(type='jpeg', quality=92))
            if i % 300 == 0:
                print(f'  frame {i}/{n}', flush=True)
        ff.stdin.close()
        ff.wait()
        await b.close()
    mix(video, 'out/maling-sakti.mp4', TT, [(f, Ts[i] + 0.12) for i, f in enumerate(files)], SXL)
    print('Selesai: out/maling-sakti.mp4', flush=True)
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == '__main__':
    asyncio.run(main())

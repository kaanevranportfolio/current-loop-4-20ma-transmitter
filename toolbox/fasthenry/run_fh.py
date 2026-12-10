"""FastHenry2 (Windows, FastFieldSolvers bundle 5.2.0) basliksiz calistirici.

Yol: COM Automation nesnesi "FastHenry2.Document" (pencere varsayilan gizli;
kaynak: FastHenry2.chm, "FastHenry2 Automation Overview" ve "ShowWindow Method").
Windows portu v3.0'dan beri komut satiri argumani almaz, yalniz Automation
(FastHenry2\\History.txt, Porting Version 3.0).

Kullanim (proje kokunden):
  uv run --no-project --with pywin32 python toolbox/fasthenry/run_fh.py GIRDI.inp [-o CIKTI.csv] [--timeout 600]
  (bu makinede uv indirme icin --system-certs gerekir)

Yapilan: girdi klasorunde FastHenry'yi calistirir, -S <ad> ile Zc<ad>.mat yazdirir,
Zc*.mat'i okur, her frekans ve port cifti icin f, R, L, Re(Z), Im(Z) satirini CSV'ye yazar
(varsayilan GIRDI.csv). L = Im(Z)/(2 pi f). Ayrica Automation'in dondurdugu R ve L
(tam hassasiyet) Zc.mat ile karsilastirilir; uyusmazlik > 1e-4 goreli ise uyari.
Cikis kodu: 0 basarili, 2 calistirilamadi, 3 zaman asimi, 4 cikti okunamadi.
"""

SKILL_VERSION = "3.0.0"
import argparse, csv, math, os, re, sys, time


def parse_zc(path):
    """Zc.mat -> [(f, [[complex]]), ...], satir port adlari."""
    txt = open(path, encoding='latin-1').read()
    rows = [r for _, r in sorted((int(n), r) for n, r in re.findall(r'Row\s+(\d+):\s*(.+)', txt))]  # dosya Row 2'yi once yazabiliyor
    blocks = []
    for m in re.finditer(r'Impedance matrix for frequency\s*=\s*([0-9eE+.\-]+)\s+(\d+)\s*x\s*(\d+)\s*\n', txt):
        f, nr, nc = float(m.group(1)), int(m.group(2)), int(m.group(3))
        body = txt[m.end():].splitlines()[:nr]
        Z = []
        for line in body:
            nums = re.findall(r'([+-]?[0-9.]+(?:[eE][+-]?\d+)?)\s*([+-]\s*[0-9.]+(?:[eE][+-]?\d+)?)j', line)
            Z.append([complex(float(a), float(b.replace(' ', ''))) for a, b in nums])
            if len(Z[-1]) != nc:
                raise ValueError(f'Zc.mat satiri cozulemedi: {line!r}')
        blocks.append((f, Z))
    return blocks, [r.strip() for r in rows]


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument('inp')
    ap.add_argument('-o', '--out')
    ap.add_argument('--timeout', type=float, default=600)
    ap.add_argument('--opts', default='', help="FastHenry komut satiri secenekleri, or. '-a off' (Kullanim Kilavuzu 2.3)")
    a = ap.parse_args()
    inp = os.path.abspath(a.inp)
    if not os.path.isfile(inp):
        print(f'girdi yok: {inp}'); return 2
    wd = os.path.dirname(inp)
    tag = os.path.splitext(os.path.basename(inp))[0]
    zc = os.path.join(wd, f'Zc{tag}.mat')
    out = os.path.abspath(a.out) if a.out else os.path.join(wd, tag + '.csv')
    if os.path.exists(zc):
        os.remove(zc)

    import pythoncom, win32com.client, ctypes
    # kosu boyunca bosta uykuyu engelle (ES_CONTINUOUS | ES_SYSTEM_REQUIRED); surec bitince kendiliginden kalkar.
    # T-016: modern bekleme (Idle Timeout) FastHenry'yi 21 dk durdurdu.
    ctypes.windll.kernel32.SetThreadExecutionState(0x80000000 | 0x00000001)
    pythoncom.CoInitialize()
    fh = win32com.client.Dispatch('FastHenry2.Document')
    ole = fh._oleobj_

    def call(name, *args):
        # Nesne tip bilgisi vermiyor (GetTypeInfo hata); gec baglamada sifir argumanli
        # metotlar ozellik okumasi sanilir (Quit kendiliginden calisir). DISPATCH_METHOD ile cagir.
        dispid = ole.GetIDsOfNames(name)
        return ole.Invoke(dispid, 0, pythoncom.DISPATCH_METHOD, True, *args)

    # konsol gunlugu: SetLogCallback (FastHenry2.chm "SetLogCallback Method") -> <girdi>.log
    import win32com.server.util
    logf = open(os.path.join(wd, tag + '.log'), 'w', encoding='utf-8', errors='replace')
    class LogCB:
        _public_methods_ = ['log']
        def log(self, s, color):
            if logf.closed: return
            logf.write(str(s)); logf.flush()
            if int(color) & 0xFFFF == 0 and int(color) & 0xFF:  # kirmizi = hata
                errs.append(str(s))
    errs = []
    call('SetLogCallback', win32com.server.util.wrap(LogCB()), 'log')
    try:
        os.chdir(wd)
        t0 = time.time()
        if not call('Run', f'"{inp}" -S {tag} {a.opts}'.strip()):
            print('FastHenry Run() False dondu (calisan simulasyon olabilir)'); return 2
        # CPU/bellek olcumu (psutil varsa): FastHenry2.exe sureci, 1 s aralik; %CPU tek cekirdege gore (100 = 1 cekirdek)
        try:
            import psutil
            procs = [p for p in psutil.process_iter(['name', 'create_time']) if (p.info['name'] or '').lower() == 'fasthenry2.exe']
            proc = max(procs, key=lambda p: p.info['create_time']) if procs else None
            if proc: proc.cpu_percent(None)
        except Exception:
            proc = None
        cpu, rss, tlast = [], 0, time.time()
        while fh.IsRunning:
            if time.time() - t0 > a.timeout:
                call('Stop'); print('zaman asimi'); return 3
            pythoncom.PumpWaitingMessages()
            time.sleep(0.1)
            if proc and time.time() - tlast >= 1.0:
                tlast = time.time()
                try:
                    cpu.append(proc.cpu_percent(None)); rss = max(rss, proc.memory_info().rss)
                except Exception: proc = None
        for _ in range(20):  # gec gelen gunluk satirlari
            pythoncom.PumpWaitingMessages(); time.sleep(0.05)
        dt = time.time() - t0
        freqs = list(call('GetFrequencies'))
        Rcom, Lcom = call('GetResistance'), call('GetInductance')
    finally:
        try: call('SetLogCallback', None, '')
        except Exception: pass
        call('Quit')
        logf.close()
        del fh, ole
        pythoncom.CoUninitialize()

    # Zc.mat konumu: -S ile Zc<tag>.mat; bulunamazsa duz Zc.mat
    if not os.path.exists(zc) and os.path.exists(os.path.join(wd, 'Zc.mat')):
        zc = os.path.join(wd, 'Zc.mat')
    try:
        blocks, ports = parse_zc(zc)
    except Exception as e:
        print(f'Zc.mat okunamadi ({zc}): {e}')
        print('gunluk sonu (' + tag + '.log):'); print(''.join(open(os.path.join(wd, tag + '.log'), encoding='utf-8').readlines()[-15:]))
        return 4
    if not blocks:
        print(f'Zc.mat bos: {zc}'); return 4

    with open(out, 'w', newline='') as fo:
        w = csv.writer(fo)
        w.writerow(['f_Hz', 'i', 'j', 'R_ohm', 'L_H', 'ReZ_ohm', 'ImZ_ohm', 'R_com_ohm', 'L_com_H'])
        worst = 0.0
        for k, (f, Z) in enumerate(blocks):
            for i, row in enumerate(Z):
                for j, z in enumerate(row):
                    L = z.imag / (2 * math.pi * f)
                    rc = Rcom[k][i][j] if k < len(Rcom) else float('nan')
                    lc = Lcom[k][i][j] if k < len(Lcom) else float('nan')
                    if lc == lc and lc != 0:
                        worst = max(worst, abs(L - lc) / abs(lc))
                    w.writerow([f'{f:.6g}', i + 1, j + 1, f'{z.real:.6g}', f'{L:.6g}',
                                f'{z.real:.6g}', f'{z.imag:.6g}', f'{rc:.9g}', f'{lc:.9g}'])
    print(f'{os.path.basename(inp)}: {len(blocks)} frekans, port {ports}, {dt:.1f} s -> {out}')
    lg = open(os.path.join(wd, tag + '.log'), encoding='utf-8', errors='replace').read()
    mem = re.findall(r'Total Memory allocated: (\d+) kilobytes', lg)
    tot = re.findall(r'Total:\s+([\d.]+)', lg)
    pre = re.findall(r'Form precond\s+([\d.]+)', lg); gm = re.findall(r'GMRES time\s+([\d.]+)', lg)
    print(f'  FastHenry gunlugu: bellek {mem[-1] if mem else "?"} kB, sure toplam {tot[-1] if tot else "?"} s '
          f'(precond {pre[-1] if pre else "?"} s, GMRES {gm[-1] if gm else "?"} s)')
    if cpu:
        print(f'  surec olcumu: CPU ort {sum(cpu)/len(cpu):.0f} %, tepe {max(cpu):.0f} % (100 = 1 cekirdek, {len(cpu)} ornek), tepe RSS {rss/2**20:.0f} MB')
    for f, Z in blocks:
        z = Z[0][0]
        print(f'  f={f:.4g} Hz  R11={z.real:.6g} ohm  L11={z.imag/(2*math.pi*f)*1e9:.5f} nH')
    if worst > 1e-4:
        print(f'UYARI: Zc.mat ile Automation L farki {worst:.2e} (goreli)')
    return 0


if __name__ == '__main__':
    sys.exit(main())

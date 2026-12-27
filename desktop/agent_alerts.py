"""Local monitoring. No message bodies, task descriptions or keys in Windows popups."""
import io
import math
import os
import queue
import struct
import subprocess
import threading
import time
import wave
from pathlib import Path

TITLES = {
    "critic_ok":"Критик принял результат",
    "critic_fix":"У критика есть замечания",
    "critic_error":"Проверка требует внимания",
    "quiet":"Агент давно не выходил на связь",
    "long":"Долгая операция в редакторе",
    "lost":"Мост неожиданно остановился",
    "back":"Агент снова на связи",
    "done":"Агент отметил задачу выполненной",
    "blocked":"Агент сообщил о препятствии",
    "reply":"Агент ответил в диалоге",
    "image":"Агент прислал превью",
    "progress":"Агент сообщил о прогрессе",
    "test":"Проверка уведомлений Studio",
}


TONES={
    "echo":[(0,810),(.17,540),(.43,540)],
    "glass":[(0,740),(.07,990)],
    "rise":[(0,620),(.13,930),(.28,1240)],
    "drop":[(0,485),(.12,365),(.29,243)],
    "pulse":[(0,430),(.11,430),(.32,430),(.43,430)],
    "dew":[(0,1030),(.09,1390)],
}
DEFAULTS=dict(critic_ok="rise",critic_fix="glass",critic_error="pulse",quiet="echo",long="pulse",lost="drop",back="dew",done="rise",blocked="pulse",reply="glass",image="dew",progress="glass",test="echo")

def sound(kind, volume=100):
    tone = DEFAULTS.get(kind, kind)
    spec = TONES[tone]
    rate = 22050
    raw = bytearray()
    if isinstance(spec, dict):
        duration = max(0.1, min(4.2, float(spec.get("duration", 0.93))))
        pulses = spec.get("pulses", [])
        for i in range(int(rate * duration)):
            t = i / rate
            v = 0.0
            for idx, p in enumerate(pulses):
                x = t - p["t"]
                dur = max(0.02, float(p.get("dur", 0.12)))
                if x < 0 or x > dur * 1.4:
                    continue
                hz = float(p["hz"])
                end_hz = float(p.get("end_hz", hz))
                wave_kind = p.get("wave", "sine")
                gain = float(p.get("gain", 0.8))
                phase = math.tau * (hz * x + 0.5 * (end_hz - hz) * x * x / dur)
                att = min(1.0, x * 250.0)
                dec = math.exp(-4.5 * x / dur)
                if x > dur:
                    tail = max(0.0, 1.0 - (x - dur) / (0.4 * dur))
                    env = att * dec * tail
                else:
                    env = att * dec
                if wave_kind == "triangle":
                    s = (2.0 / math.pi) * math.asin(math.sin(phase))
                elif wave_kind == "square":
                    s = 0.65 if math.sin(phase) >= 0 else -0.65
                elif wave_kind == "saw":
                    s = 0.65 * (2.0 * ((phase / math.tau) % 1.0) - 1.0)
                elif wave_kind == "bell":
                    s = math.sin(phase + 1.4 * math.sin(2.76 * phase) * math.exp(-6.0 * x))
                elif wave_kind == "noise":
                    h = ((idx + 1) * 73856093) ^ (i * 19349663)
                    h = ((h ^ (h >> 13)) * 1274126177) & 0xFFFFFFFF
                    rnd = (h / 2147483647.5) - 1.0
                    s = 0.72 * rnd * (0.55 + 0.45 * math.sin(phase))
                else:
                    s = math.sin(phase)
                v += env * gain * s
            raw.extend(struct.pack("<h", max(-32767, min(32767, int(v * 9300 * volume / 100)))))
    else:
        notes = spec
        for i in range(int(rate * .93)):
            t = i / rate
            v = 0
            for start, freq in notes:
                x = t - start
                if x < 0:
                    continue
                phase = math.tau * freq * (x + .0007 * (1 - math.exp(-45 * x)))
                v += min(1, x * 220) * math.exp(-(23 if tone == "pulse" else 16 if tone == "dew" else 10) * x) * (math.sin(phase) + .22 * math.sin(2.07 * phase))
            raw.extend(struct.pack("<h", max(-32767, min(32767, int(v * 9300 * volume / 100)))))
    buf = io.BytesIO()
    with wave.open(buf, "wb") as w:
        w.setparams((1, 2, rate, 0, "NONE", ""))
        w.writeframes(raw)
    return buf.getvalue()


# A non-activating popup works without a registered Windows toast identity in Portable.
POPUP = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationFramework
$box=New-Object Windows.Window
$box.WindowStyle='None'
$box.ResizeMode='NoResize'
$box.Width=380
$box.Height=118
$box.ShowInTaskbar=$false
$box.ShowActivated=$false
$box.Topmost=$true
$box.Background='#112029'
$area=[Windows.SystemParameters]::WorkArea
$box.Left=$area.Right-396
$box.Top=$area.Bottom-134
$p=New-Object Windows.Controls.StackPanel
$p.Margin='18,12,16,10'
foreach ($line in @('BRIDGE STUDIO                           ×  Закрыть',$env:STUDIO_ALERT,$env:STUDIO_HINT)){
    $t=New-Object Windows.Controls.TextBlock
    $t.Text=$line
    $t.Foreground='#99E8D8'
    $t.FontSize=12
    $t.TextWrapping='Wrap'
    $t.Margin='0,0,0,5'
    if ($line -eq $env:STUDIO_ALERT){$t.Foreground='White';$t.FontSize=16;$t.FontWeight='SemiBold'}
    [void]$p.Children.Add($t)
}
$box.Content=$p
$box.Add_MouseLeftButtonUp({$box.Close()})
$timer=New-Object Windows.Threading.DispatcherTimer
$timer.Interval=[TimeSpan]::FromSeconds(7)
$timer.Add_Tick({$timer.Stop();$box.Close()})
$timer.Start()
$box.Show()
[Windows.Threading.Dispatcher]::Run()
""".replace("$box.Show()", "$box.Add_Closed({[Windows.Threading.Dispatcher]::CurrentDispatcher.InvokeShutdown()});$box.Show()")


def popup(title,hint):
    exe=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    subprocess.run([str(exe),"-NoProfile","-NonInteractive","-STA","-Command",POPUP],
        creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,STUDIO_ALERT=title,STUDIO_HINT=hint),
        stdin=subprocess.DEVNULL,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL,timeout=22,check=True)


class Monitor:
    def __init__(self):
        self.lock=threading.RLock()
        self.options=dict(enabled=False,minutes=8,audio=True,updates=False)
        self.events=[]
        self.number=0
        self.error=""
        self.outbox=queue.Queue(maxsize=12)
        self.started=False
        self.reset()

    def reset(self):
        with self.lock:
            self.runs={}
            self.muted=0
            self.last_ping=0
            self.last_chat=0

    def configure(self,q):
        with self.lock:
            minutes=q.get("minutes",8)
            self.options=dict(enabled=q.get("enabled") is True,minutes=minutes if minutes in (3,5,8,15,30) else 8,
                              audio=q.get("audio",True) is True,updates=q.get("updates") is True)
            self.options["volume"]=min(100,max(0,int(q.get("volume",80))))
            selected=q.get("tones",{})
            self.options["tones"]={k:v for k,v in selected.items() if k in DEFAULTS and (v in (*TONES,"off") or (isinstance(v,str) and v.startswith("ai_")))}
            if not self.started:
                for fn in (self.watch,self.deliver):
                    threading.Thread(target=fn,daemon=True).start()
                self.started=True

    def add(self,kind,task="",hint="",now=None):
        with self.lock:
            now=time.monotonic() if now is None else now
            if kind in ("progress","image") and not self.options["updates"]:
                return
            self.number+=1
            event=dict(id=self.number,kind=kind,title=TITLES[kind],task=task,
                       hint=hint or "Откройте Studio для подробностей.",at=int(time.time()))
            self.events=[event]+self.events[:19]
            if kind=="test":
                self.error=""
            elif not self.options["enabled"] or now<self.muted:
                return
            if kind in ("progress","image"):
                if self.last_chat and now-self.last_chat<12:
                    return
                self.last_chat=now
            try:
                self.outbox.put_nowait((event,now))
            except queue.Full:
                self.error="Много событий. Последние доступны в Studio."

    def signal(self,op,task="",run="",now=None):
        now=time.monotonic() if now is None else now
        with self.lock:
            if op in ("begin","resume"):
                self.runs[task]=dict(run=run,last=now,busy=0,warning="")
                return
            if op=="lost":
                if self.runs:
                    self.add("lost",hint="Проверьте подключение и последнюю отметку.")
                self.runs.clear()
                return
            r=self.runs.get(task)
            if run:
                for key,entry in self.runs.items():
                    if entry["run"]==run:
                        task,r=key,entry
                        break
                else:
                    return
            elif not task and len(self.runs)==1:
                task,r=next(iter(self.runs.items()))
            if r is None:
                return
            if op in ("finish","block"):
                del self.runs[task]
                self.add("done" if op=="finish" else "blocked",task,now=now)
                return
            if op in ("request_finish","request_block"):
                self.add("done" if op=="request_finish" else "blocked",task,hint="Диалог открыт. Подтвердите завершение или оставьте его открытым.",now=now)
            if op=="start":
                r["busy"]+=1
            if op=="end":
                r["busy"]=max(0,r["busy"]-1)
            if op in ("reply","image","progress"):
                self.add(op,task,now=now)
            elif r["warning"] and op!="end":
                self.add("back",task,now=now)
            r.update(last=now,warning="")

    def tick(self,now):
        with self.lock:
            if self.last_ping and now-self.last_ping>45:
                for r in self.runs.values():
                    r["last"]=now
            self.last_ping=now
            for task,r in self.runs.items():
                minutes=max(0,int((now-r["last"])/60))
                limit=self.options["minutes"]
                if r["warning"] or minutes<(max(30,limit*2) if r["busy"] else limit):
                    continue
                kind="long" if r["busy"] else "quiet"
                r["warning"]=kind
                hint=(f"Операция идёт {minutes} мин. Проверьте редактор." if r["busy"] else
                      f"Нет запросов {minutes} мин. Агент может писать код или чат прервался.")
                self.add(kind,task,hint,now)

    def watch(self):
        while True:
            time.sleep(3)
            self.tick(time.monotonic())

    def status(self):
        with self.lock:
            now=time.monotonic()
            return dict(events=self.events,error=self.error,muted=max(0,int(self.muted-now)),
                runs=[dict(task=k,seconds=int(now-r["last"]),busy=bool(r["busy"]),warning=r["warning"])
                      for k,r in self.runs.items()])

    def deliver(self):
        while True:
            event,ts=self.outbox.get()
            now=time.monotonic()
            preview=event["kind"]=="preview"
            if event["kind"] in ("quiet","long") and not any(r["task"]==event["task"] and r["warning"] for r in self.status()["runs"]):
                continue
            if not preview and event["kind"]!="test" and (not self.options["enabled"] or now<self.muted or now-ts>40):
                continue
            key="quiet" if event["kind"]=="test" else event["kind"]
            tone=event["tone"] if preview else self.options.get("tones",{}).get(key,DEFAULTS[key])
            if tone!="off" and tone not in TONES:tone=DEFAULTS.get(key,"glass")
            if tone!="off" and (preview or self.options["audio"]):
                try:
                    import winsound
                    winsound.PlaySound(sound(tone,self.options.get("volume",80)),winsound.SND_MEMORY)
                except Exception:
                    self.error="Не удалось воспроизвести сигнал. Проверьте вывод звука Windows."
            try:
                if preview:continue
                popup(event["title"],event["hint"])
            except Exception:
                self.error="Windows не показала окно. Проверьте доступ к PowerShell. Лента событий доступна в Studio."


def observe_host(bridge, work):
    """Emit only successful session events and authenticated non-Studio requests."""
    import json
    def send(op,task="",run=""):
        print("STUDIO_SIGNAL "+json.dumps([op,task,run]),flush=True)

    work.sessions.STUDIO_APPROVAL=True
    dispatch=work.Journal.dispatch
    def monitored(journal,q,execute=None):
        result=dispatch(journal,q,execute)
        op=q.get("op")
        if op=="finish" and not result.get("data",{}).get("close_request"):op="mark"
        if op in ("finish","block"):op="request_"+op
        if op in ("begin","resume","mark","request_finish","request_block","post","inbox"):
            send(q["kind"] if op=="post" else op,q.get("id",""),q.get("run",""))
        return result
    work.Journal.dispatch=monitored

    original=bridge.BridgeHandler
    class Observed(original):
        def observe(self,fn,*args):
            if self.headers.get("X-Studio-Probe")==os.environ["STUDIO_PROBE"]:
                return fn(*args)
            run=self.headers.get("X-Bridge-Run","")
            send("start","",run)
            try:
                return fn(*args)
            finally:
                send("end","",run)

        def _rpc(self,q):
            return self.observe(super()._rpc,q)

        def _proxy(self):
            return self.observe(super()._proxy)

        def do_POST(self):
            if self.path=="/files" and self._authorized():
                return self.observe(super().do_POST)
            return super().do_POST()
    bridge.BridgeHandler=Observed

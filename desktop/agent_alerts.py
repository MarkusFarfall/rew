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
    "done":"Агент прислал итоговый отчёт",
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
SAMPLES = ("relay","orbit","beam","ember","mint","prism","mist","scan")
TONES.update({key:Path(__file__).with_name("sounds")/(key+".wav") for key in SAMPLES})
DEFAULTS=dict(critic_ok="mint",critic_fix="scan",critic_error="prism",quiet="orbit",long="scan",lost="prism",back="mint",done="beam",blocked="prism",reply="relay",image="mist",progress="ember",test="orbit")
QUIET_EVENTS={"image","progress"}
IMPORTANT={"quiet","lost","blocked","critic_error","critic_fix","done","long"}

def sound(kind, volume=100):
    tone = DEFAULTS.get(kind, kind)
    spec = TONES[tone]
    rate = 22050
    raw = bytearray()
    if isinstance(spec, Path):
        import array
        with wave.open(str(spec), "rb") as src:
            rate=src.getframerate()
            values=array.array("h",src.readframes(src.getnframes()))
        raw=values.tobytes() if volume==100 else array.array("h",(int(v*volume/100) for v in values)).tobytes()
    elif isinstance(spec, dict):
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


# Work in both Portable and Setup, without registering a Windows toast identity.
POPUP = r"""
$ErrorActionPreference='Stop'
Add-Type -AssemblyName PresentationFramework
$layout=@'
<Window xmlns="http://schemas.microsoft.com/winfx/2006/xaml/presentation"
 WindowStyle="None" AllowsTransparency="True" Background="Transparent"
 ResizeMode="NoResize" Topmost="True" ShowActivated="False" ShowInTaskbar="False"
 Width="382" SizeToContent="Height" FontFamily="Segoe UI" UseLayoutRounding="True">
 <Border Background="#171E27" CornerRadius="17" BorderThickness="1" BorderBrush="#394350" Padding="16,13,16,0">
  <StackPanel>
   <Grid>
    <StackPanel Orientation="Horizontal" VerticalAlignment="Center">
     <Ellipse Name="Dot" Width="8" Height="8" Margin="0,0,8,0"/>
     <TextBlock Foreground="#DCE6F3" FontWeight="SemiBold" Text="Bridge Studio"/>
     <TextBlock Name="Group" Margin="12,0,0,0" FontWeight="SemiBold"/>
    </StackPanel>
    <Border Name="Dismiss" Background="#26313E" CornerRadius="8" Width="25" Height="25" HorizontalAlignment="Right" Cursor="Hand">
     <TextBlock Text="×" FontSize="17" Foreground="#DCE6F3" HorizontalAlignment="Center" VerticalAlignment="Center"/>
    </Border>
   </Grid>
   <StackPanel Name="Action" Background="Transparent" Cursor="Hand">
    <TextBlock Name="Headline" FontSize="17" FontWeight="SemiBold" Foreground="#FBFDFF" Margin="0,9,0,5" TextWrapping="Wrap"/>
    <TextBlock Name="Hint" FontSize="13" LineHeight="19" Foreground="#BBC9D9" TextWrapping="Wrap"/>
    <TextBlock Name="Link" Margin="0,12,0,14" FontSize="13" FontWeight="SemiBold"/>
   </StackPanel>
   <Border Name="Line" Height="3" CornerRadius="2" HorizontalAlignment="Left"/>
  </StackPanel>
 </Border>
</Window>
'@
$box=[Windows.Markup.XamlReader]::Parse($layout)
$color=[Windows.Media.BrushConverter]::new().ConvertFromString($env:STUDIO_COLOR)
$box.FindName("Dot").Fill=$color
$box.FindName("Group").Text=$env:STUDIO_GROUP
$box.FindName("Group").Foreground=$color
$box.FindName("Headline").Text=$env:STUDIO_ALERT
$box.FindName("Hint").Text=$env:STUDIO_HINT
$box.FindName("Link").Text=$env:STUDIO_ACTION+'   →'
$box.FindName("Link").Foreground=$color
$line=$box.FindName("Line")
$line.Background=$color
$area=[Windows.SystemParameters]::WorkArea
$box.Left=$area.Right-$box.Width-16
$box.Add_SourceInitialized({$box.Top=$area.Bottom-230})
$box.Add_SizeChanged({$box.Top=$area.Bottom-$box.ActualHeight-16})
$box.FindName("Dismiss").Add_MouseLeftButtonUp({$box.Close()})
$box.FindName("Action").Add_MouseLeftButtonUp({[Console]::WriteLine('open');$box.Close()})
$timer=[Windows.Threading.DispatcherTimer]::new()
$timer.Interval=[TimeSpan]::FromMilliseconds(60)
$script:left=[int]$env:STUDIO_SECONDS * 1000
$duration=$script:left
$timer.Add_Tick({
 if (!$box.IsMouseOver){$script:left-=60}
 $line.Width=[Math]::Max(0,348*$script:left/$duration)
 if ($script:left -le 0) {$box.Close()}
})
$box.Add_Closed({$timer.Stop();[Windows.Threading.Dispatcher]::CurrentDispatcher.InvokeShutdown()})
$box.Show()
$timer.Start()
[Windows.Threading.Dispatcher]::Run()
"""


def popup(event,seconds):
    kind=event["kind"]
    critic=kind.startswith("critic_")
    color=("#FF938D" if kind in ("lost","critic_error","blocked") else
           "#FFC377" if kind in ("quiet","long","critic_fix") else
           "#95BBFF" if kind in ("reply","image","progress") else "#71E3C2")
    group="Критик" if critic else "Диалог" if kind in ("reply","progress","image") else "Подключение" if kind in ("lost","back","quiet","long") else "Уведомления" if kind=="test" else "Задача"
    action="Открыть критика" if critic else "Перейти к задаче" if event["task"] else "Открыть Studio"
    exe=Path(os.environ["SystemRoot"])/"System32/WindowsPowerShell/v1.0/powershell.exe"
    p=subprocess.run([str(exe),"-NoProfile","-NonInteractive","-STA","-Command",POPUP],
        creationflags=subprocess.CREATE_NO_WINDOW,env=dict(os.environ,STUDIO_ALERT=event["title"],STUDIO_HINT=event["hint"],
        STUDIO_COLOR=color,STUDIO_GROUP=group,STUDIO_ACTION=action,STUDIO_SECONDS=str(seconds)),
        stdin=subprocess.DEVNULL,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,timeout=120,check=True)
    return p.stdout.strip()==b"open"


def reveal():
    import ctypes
    hwnd=ctypes.c_void_p(int(os.environ["STUDIO_WINDOW"]))
    api=ctypes.windll.user32
    if not api.IsWindow(hwnd):
        raise RuntimeError("Studio closed")
    api.ShowWindowAsync(hwnd,9 if api.IsIconic(hwnd) else 5)
    api.SetForegroundWindow(hwnd)


class Monitor:
    def __init__(self):
        self.lock=threading.RLock()
        self.options=dict(enabled=False,minutes=8,audio=True,updates=False)
        self.events=[]
        self.number=0
        self.error=""
        self.outbox=queue.Queue(maxsize=12)
        self.windows=queue.PriorityQueue(maxsize=12)
        self.last_sound=""
        self.window_error=""
        self.target=None
        self.muted=0
        self.started=False
        self.reset()

    def reset(self):
        with self.lock:
            self.runs={}
            self.last_ping=0
            self.last_chat={}

    def configure(self,q):
        with self.lock:
            minutes=q.get("minutes",8)
            self.options=dict(enabled=q.get("enabled") is True,minutes=minutes if minutes in (3,5,8,15,30) else 8,
                              audio=q.get("audio",True) is True,updates=q.get("updates") is True)
            self.options["volume"]=min(100,max(0,int(q.get("volume",80))))
            self.options.update(popups=q.get("popups",True) is True,
                                seconds=q.get("seconds") if q.get("seconds") in (4,7,12) else 7,
                                disabled=[k for k in q.get("disabled",[]) if k in DEFAULTS and k!="test"])
            selected=q.get("tones",{})
            self.options["tones"]={k:v for k,v in selected.items() if k in DEFAULTS and (v in (*TONES,"off") or (isinstance(v,str) and v.startswith("ai_")))}
            if not self.started:
                for fn in (self.watch,self.deliver,self.show_windows):
                    threading.Thread(target=fn,daemon=True).start()
                self.started=True

    def add(self,kind,task="",hint="",now=None):
        with self.lock:
            now=time.monotonic() if now is None else now
            if kind not in TITLES or (kind in QUIET_EVENTS and not self.options["updates"]):
                return
            self.number+=1
            event=dict(id=self.number,kind=kind,title=TITLES[kind],task=task,
                       hint=hint or "Откройте Studio для подробностей.",at=int(time.time()))
            self.events=[event]+self.events[:19]
            if kind=="test":
                self.error=""
                self.window_error=""
            elif not self.options["enabled"] or now<self.muted or kind in self.options.get("disabled",()):
                return
            if kind in ("progress","image"):
                if now-self.last_chat.get(task,-100)<12:
                    return
                self.last_chat[task]=now
            try:
                if self.options.get("popups",True) or kind=="test":
                    self.windows.put_nowait((0 if kind in IMPORTANT or kind=="test" else 1,self.number,event,now))
            except queue.Full:
                self.window_error="Очередь окон заполнена. Откройте журнал уведомлений."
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
                r.update(last=now,warning="",reported=True)
                return
            if op=="writing":
                r["writing_at"]=now
                op="progress"
            elif op in ("mark","progress","image","start"):
                r.pop("writing_at",None)
                r["activity"]=""
            if op in ("mark","progress","image"):
                r["reported"]=False
            if op=="start":
                r["reported"]=False
                r["busy"]+=1
            if op=="end":
                r["busy"]=max(0,r["busy"]-1)
            if op in ("reply","image","progress"):
                self.add(op,task,now=now)
            elif r["warning"] and op!="end":
                self.add("back",task,now=now)
            r.update(last=now,warning="")

    def activity(self):
        from contextlib import closing
        import sqlite3,render_jobs
        path=getattr(self,"database",None)
        if not path or not path.exists():
            return {}
        with self.lock:
            tasks=list(self.runs)
        if not tasks:return {}
        result={}
        with closing(sqlite3.connect(path,timeout=.2)) as db:
            tables={r[0] for r in db.execute("SELECT name FROM sqlite_master WHERE type='table'")}
            for task in tasks:
                if "critiques" in tables and db.execute("SELECT 1 FROM critiques WHERE task=? AND state IN ('pending','running') AND created>?",(task,time.time()-600)).fetchone():
                    result[task]="review"
                if "file_observations" in tables and db.execute("SELECT 1 FROM file_observations WHERE task=? AND modified BETWEEN ? AND ?",(task,time.time_ns()-60_000_000_000,time.time_ns())).fetchone():
                    result.setdefault(task,"files")
                if "task_renders" in tables:
                    labels=[r[0] for r in db.execute("SELECT label FROM task_renders WHERE task=? ORDER BY created DESC LIMIT 12",(task,))]
                    if labels and any(j["state"] in ("queued","running") for j in render_jobs.recent(path.parent/"exchange",labels)):
                        result[task]="render"
        return result

    def tick(self,now):
        try: active=self.activity()
        except (OSError,RuntimeError): active={}
        except Exception:
            # A database migration must not take down the notification thread.
            active={}
        with self.lock:
            if self.last_ping and now-self.last_ping>45:
                for r in self.runs.values():
                    r["last"]=now
            self.last_ping=now
            for task,r in self.runs.items():
                r["activity"]=active.get(task,"")
                if r["activity"]:
                    if r["activity"]=="files":r["reported"]=False
                    r.update(last=now,warning="")
                    continue
                if now-r.get("writing_at",-1e9)<max(180,self.options["minutes"]*60):
                    r["activity"]="writing"
                minutes=max(0,int((now-r["last"])/60))
                limit=self.options["minutes"]
                if r.get("reported") or r["warning"] or minutes<(max(30,limit*2) if r["busy"] else limit):
                    continue
                kind="long" if r["busy"] else "quiet"
                r["warning"]=kind
                r["warned_at"]=now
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
            return dict(events=self.events,error=self.error or self.window_error,sound=self.last_sound,target=self.target,muted=max(0,int(self.muted-now)),
                runs=[dict(task=k,activity="approval" if r.get("reported") else r.get("activity",""),seconds=int(now-r["last"]),busy=bool(r["busy"]),warning=r["warning"],warningAge=int(now-r.get("warned_at",now)))
                      for k,r in self.runs.items()])

    def eligible(self,event,ts):
        kind=event["kind"]
        if kind in ("test","preview"):
            return True
        now=time.monotonic()
        with self.lock:
            if kind in ("quiet","long") and self.runs.get(event["task"],{}).get("warning")!=kind:
                return False
            if kind in QUIET_EVENTS and not self.options["updates"]:
                return False
            return (self.options["enabled"] and now>=self.muted and now-ts<=40
                    and kind not in self.options.get("disabled",()))

    def play(self,event):
        import winsound
        kind=event["kind"]
        opts=self.options
        volume=opts.get("volume",80)
        if not volume:
            self.last_sound="Громкость Studio на нуле"
            return
        if kind=="preview":
            tone=event["tone"]
        elif kind=="test":
            tone=DEFAULTS["test"]
        else:
            if not opts["audio"]:return
            tone=opts.get("tones",{}).get(kind,DEFAULTS[kind])
        if tone=="off":return
        if tone not in TONES:tone=DEFAULTS.get(kind,"glass")
        self.last_sound="Воспроизведение…"
        winsound.PlaySound(sound(tone,volume),winsound.SND_MEMORY | winsound.SND_NODEFAULT)
        self.last_sound="Сигнал передан Windows"
        self.error=""

    def deliver(self):
        while True:
            event,ts=self.outbox.get()
            if self.eligible(event,ts):
                try:
                    self.play(event)
                except Exception:
                    self.last_sound=""
                    self.error="Не удалось проиграть звук. Проверьте устройство вывода и громкость engine.exe в микшере Windows."

    def show_windows(self):
        while True:
            _,_,event,ts=self.windows.get()
            if not self.eligible(event,ts) or (event["kind"]!="test" and not self.options.get("popups",True)):
                continue
            try:
                if popup(event,self.options.get("seconds",7)):
                    with self.lock:
                        self.target=dict(id=event["id"],task=event["task"],kind=event["kind"])
                    reveal()
                self.window_error=""
            except Exception:
                self.window_error="Не удалось показать окно. Проверьте доступ к PowerShell. События есть в журнале Studio."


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
            event=q["kind"] if op=="post" else op
            if event=="progress" and str(q.get("text","")).lower().startswith("[code]"):
                event="writing"
            send(event,q.get("id",""),q.get("run",""))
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

"""Local desktop companion. No robot control or audio forwarding."""
import datetime as dt, http.client, json, os, queue, re, shutil, subprocess, threading, time
from pathlib import Path
import tkinter as tk
from tkinter import ttk, scrolledtext, messagebox
import sounddevice as sd
import vosk, pythoncom, win32com.client

ROOT=Path(__file__).resolve().parents[2]
WORK=ROOT/'work'
PREF=WORK/'companion.json'
ASR=WORK/'voice'/'vosk-model-small-en-us-0.15'
Q='qwen3:4b-instruct'
G='gemma4:e4b'
DEFAULT='You are Jibo, a warm desktop companion. Answer directly in one short sentence. Use plain spoken English.'
vosk.SetLogLevel(-1)
def api(path,body=None,port=11434,timeout=3):
    c=http.client.HTTPConnection('127.0.0.1',port,timeout=timeout)
    try:
        c.request('POST' if body else 'GET',path,json.dumps(body) if body else None,{'Content-Type':'application/json'})
        r=c.getresponse()
        obj=json.loads(r.read())
        if r.status!=200: raise RuntimeError(obj.get('error','Service unavailable'))
        return obj
    finally: c.close()

def ensure():
    try: return api('/api/version')
    except OSError:
        exe=shutil.which('ollama') or os.path.expandvars(r'%LOCALAPPDATA%\Programs\Ollama\ollama.exe')
        subprocess.Popen([exe,'serve'],env=dict(os.environ,OLLAMA_HOST='127.0.0.1:11434',OLLAMA_NO_CLOUD='1'),
                         creationflags=subprocess.CREATE_NO_WINDOW,stdout=subprocess.DEVNULL,stderr=subprocess.DEVNULL)
        for _ in range(48):
            time.sleep(.25)
            try: return api('/api/version')
            except OSError: pass
        raise RuntimeError('Start Ollama, then click Refresh.')

def answer(text,history,model,persona,notes):
    now=dt.datetime.now()
    if re.fullmatch(r"(what time is it|what.s the time|tell me the time)[?.! ]*",text,re.I):
        return 'It is '+now.strftime('%I:%M %p').lstrip('0')+'.'
    prompt=(persona+' Your user is Domenick. Local date and time '+now.strftime('%A %B %d %Y %I:%M %p')+
            '. Answer in one or two short spoken sentences, no markup or emojis. You have no live internet, sensors, or robot controls. '
            'Do not claim to have taken actions or saved memories. User notes: '+notes[:1200])
    msgs=[dict(role='system',content=prompt)]+history[-8:]+[dict(role='user',content=text)]
    raw=api('/api/chat',dict(model=model,messages=msgs,stream=False,think=False,keep_alive='15m',
        options=dict(num_ctx=4096,num_predict=100,temperature=.35)),timeout=150)['message']['content']
    return re.sub(r'[*#`\U0001F000-\U0001FAFF\u2600-\u27bf\ufe0f]+','',raw).strip() or 'Could you repeat that?'

def speaker(name):
    v=win32com.client.Dispatch('SAPI.SpVoice')
    for voice in v.GetVoices():
        if name in voice.GetDescription(): v.Voice=voice; break
    return v

def listen(device,halt,muted,send,hint):
    model=vosk.Model(str(ASR))
    rate=int(sd.query_devices(device)['default_samplerate'])
    rec=vosk.KaldiRecognizer(model,rate)
    armed=0
    wake=re.compile(r'^(?:hey |hi |okay |ok )?(?:robot|jibo|gee bo|g bo|jeebo|gibbo|j bow|g bow)\b *')
    with sd.RawInputStream(device=device,samplerate=rate,channels=1,dtype='int16',blocksize=rate//10) as mic:
        hint('Listening   /   Say “Hey robot” and your question')
        while not halt.is_set():
            data,_=mic.read(rate//10)
            if muted.is_set():
                rec.Reset()
                armed=0
                continue
            if armed and time.monotonic()>armed:
                armed=0
                hint('Listening   /   Say “Hey robot” and your question')
            if not rec.AcceptWaveform(bytes(data)): continue
            line=json.loads(rec.Result()).get('text','')
            if not line: continue
            match=wake.match(line)
            if match: line=line[match.end():].strip()
            elif not armed: continue
            if not line:
                armed=time.monotonic()+9
                hint('Ready   /   Ask your question now')
            else:
                armed=0
                if not halt.is_set(): send(line)

BG='#0d1924'; PANEL='#162838'; TEXT='#f2f6fa'; DIM='#b5cbd9'; MINT='#76e8c4'
class Desk:
    def __init__(self,r):
        self.r=r
        r.title('Jibo Reborn   /   Local companion')
        r.geometry('960x660');r.minsize(850,575);r.configure(bg=BG)
        self.events=queue.Queue()
        self.halt=threading.Event();self.halt.set()
        self.muted=threading.Event(); self.history=[]
        self.cancel=threading.Event()
        try: pref=json.loads(PREF.read_text('utf8'))
        except (ValueError,OSError): pref={}
        self.model=tk.StringVar(value=pref.get('model',Q))
        self.voice=tk.StringVar(value=pref.get('voice','David'))
        self.speak=tk.BooleanVar(value=pref.get('speak',True))
        self.status=tk.StringVar(value='Microphone off')
        self.health=tk.StringVar(value='Checking local services…')
        self.timer=tk.StringVar(value='PC audio only   /   Robot unpaired')
        def label(f,t,sz=10,color=DIM,**kw):
            return tk.Label(f,text=t,bg=f['bg'],fg=color,font=('Segoe UI',sz),anchor='w',**kw)
        def btn(f,t,cmd,main=False):
            return tk.Button(f,text=t,command=cmd,relief='flat',bd=0,cursor='hand2',padx=12,pady=7,
                font=('Segoe UI',10,'bold'),bg=MINT if main else '#284253',fg=BG if main else TEXT)
        top=tk.Frame(r,bg=BG);top.pack(fill='x',padx=22,pady=(16,10))
        label(top,'Jibo Reborn',20,TEXT).pack(side='left')
        btn(top,'Refresh',self.refresh).pack(side='right')
        btn(top,'Robot dashboard',lambda:subprocess.Popen(
            [WORK/'voice/Scripts/pythonw.exe','-B','-X','utf8',Path(__file__).with_name('station.py')]
        )).pack(side='right',padx=6)
        label(top,'',10,MINT,textvariable=self.health).pack(side='right',padx=15)
        side=tk.Frame(r,bg=PANEL,padx=16,pady=10);side.pack(side='right',fill='y',padx=(0,20),pady=(0,18))
        def combo(title,choices,v):
            label(side,title).pack(fill='x',pady=(7,3))
            ttk.Combobox(side,textvariable=v,values=choices,width=30,state='readonly',font=('Segoe UI',10)).pack(fill='x')
        combo('Desktop model',[Q,G],self.model)
        self.inputs={d['name']:i for i,d in enumerate(sd.query_devices()) if d['max_input_channels'] and d['hostapi']==0}
        self.device=tk.StringVar(value=pref.get('device',''))
        if self.device.get() not in self.inputs: self.device.set(next(iter(self.inputs),''))
        combo('PC microphone',list(self.inputs),self.device)
        self.device.trace_add('write',lambda *_: self.stopmic())
        combo('Windows voice',['David','Zira'],self.voice)
        tk.Checkbutton(side,text='Read replies aloud',variable=self.speak,bg=PANEL,fg=TEXT,selectcolor=BG,
                       activebackground=PANEL,activeforeground=TEXT,font=('Segoe UI',10)).pack(anchor='w',pady=5)
        def box(title,key,default):
            label(side,title).pack(fill='x',pady=(6,3))
            a=tk.Text(side,width=27,height=4,bg=BG,fg=TEXT,insertbackground=MINT,wrap='word',relief='flat',padx=7,pady=6,font=('Segoe UI',10))
            a.pack(fill='both',expand=True);a.insert('1.0',pref.get(key,default));return a
        self.person=box('Personality','persona',DEFAULT)
        self.notes=box('Memory   /   saved on this PC','notes','')
        btn(side,'Save settings and memory',self.save).pack(fill='x',pady=(9,0))
        left=tk.Frame(r,bg=BG);left.pack(fill='both',expand=True,padx=20,pady=(0,18))
        label(left,'',10,DIM,textvariable=self.timer).pack(fill='x',pady=(0,8))
        self.log=scrolledtext.ScrolledText(left,bg=PANEL,fg=TEXT,font=('Segoe UI',12),state='disabled',width=40,height=8,
                                            wrap='word',borderwidth=0,padx=16,pady=12)
        self.log.pack(fill='both',expand=True)
        self.log.tag_config('who',foreground=MINT,font=('Segoe UI',10,'bold'))
        self.write('WELCOME','Hi Domenick! Type a question, or enable the PC microphone and say “Hey robot, what time is it?”')
        label(left,'',10,MINT,textvariable=self.status).pack(fill='x',pady=8)
        row=tk.Frame(left,bg=BG);row.pack(fill='x')
        btn(row,'Send',self.ask,True).pack(side='right',padx=(8,0))
        self.entry=tk.Entry(row,bg=PANEL,fg=TEXT,insertbackground=MINT,font=('Segoe UI',12),relief='flat')
        self.entry.pack(fill='x',ipady=8);self.entry.bind('<Return>',lambda e:self.ask());self.entry.focus_set()
        bar=tk.Frame(left,bg=BG);bar.pack(fill='x',pady=(12,0))
        self.mic=btn(bar,'Enable mic',self.toggle,True);self.mic.pack(side='left')
        btn(bar,'Stop voice',self.cancel.set).pack(side='left',padx=8)
        btn(bar,'Clear chat',self.clear).pack(side='right')
        r.protocol('WM_DELETE_WINDOW',self.close)
        self.tick();self.refresh()
    def post(self,fn,*args): self.events.put((fn,args))
    def tick(self):
        while not self.events.empty():
            f,args=self.events.get(); f(*args)
        self.r.after(60,self.tick)
    def run(self,fn): threading.Thread(target=fn,daemon=True).start()
    def write(self,who,line):
        self.log.configure(state='normal'); self.log.insert('end',who+'\n','who');self.log.insert('end',line+'\n\n')
        self.log.configure(state='disabled');self.log.see('end')
    def clear(self):
        if self.muted.is_set(): return
        self.history.clear();self.log.configure(state='normal');self.log.delete('1.0','end');self.log.configure(state='disabled')
    def prefs(self):
        return dict(model=self.model.get(),voice=self.voice.get(),device=self.device.get(),speak=self.speak.get(),
                    notes=self.notes.get('1.0','end-1c')[:1200],persona=self.person.get('1.0','end-1c')[:900])
    def save(self):
        PREF.write_text(json.dumps(self.prefs()),encoding='utf8')
        self.write('SAVED','Desktop preferences and notes saved locally. Chat stays in this window.')
    def refresh(self):
        def check():
            try: ensure(); o='Ollama ready'
            except Exception: o='Ollama offline'
            try: j='OpenJibo ready' if api('/health',port=8099).get('ok') else 'OpenJibo unavailable'
            except Exception: j='OpenJibo offline'
            self.post(self.health.set,o+'     /     '+j)
        self.run(check)
    def stopmic(self):
        self.halt.set();self.status.set('Microphone off');self.mic.config(text='Enable mic')
    def toggle(self):
        if not self.halt.is_set(): return self.stopmic()
        self.halt=halt=threading.Event();device=self.inputs.get(self.device.get())
        self.status.set('Starting microphone…');self.mic.config(text='Mute mic')
        def listen_loop():
            try: listen(device,halt,self.muted,lambda s:self.post(lambda:None if halt.is_set() else self.ask(s)),
                        lambda s:self.post(lambda:None if halt.is_set() else self.status.set(s)))
            except Exception as e:
                self.post(self.stopmic);self.post(self.write,'MICROPHONE',str(e)+' Try another input.')
        self.run(listen_loop)
    def ask(self,line=None):
        if self.muted.is_set(): return
        text=(line or self.entry.get()).strip()[:600]
        if not text: return
        if not line:self.entry.delete(0,'end')
        self.write('YOU',text);self.muted.set();self.cancel.clear()
        self.status.set('Thinking locally…');p=self.prefs()
        def reply():
            pythoncom.CoInitialize()
            try:
                start=time.monotonic()
                a=answer(text,self.history,p['model'],p['persona'],p['notes'])
                self.history.extend([dict(role='user',content=text),dict(role='assistant',content=a)])
                self.history=self.history[-8:]
                self.post(self.write,'JIBO   /   PC    %.2f s'%(time.monotonic()-start),a)
                if p['speak'] and not self.cancel.is_set():
                    self.post(self.status.set,'Speaking on PC…')
                    v=speaker(p['voice']);v.Speak(a,17)
                    while not v.WaitUntilDone(80):
                        if self.cancel.is_set():v.Speak('',3);break
                    time.sleep(.35)
            except Exception as e:self.post(self.write,'LOCAL SERVICE',str(e)+' Check the model or click Refresh.')
            finally:
                pythoncom.CoUninitialize();self.post(self.done)
        self.run(reply)
    def done(self):
        self.muted.clear();self.status.set('Microphone off' if self.halt.is_set() else 'Listening   /   Say “Hey robot” and your question')
    def close(self):
        self.halt.set();self.cancel.set();self.r.after(150,self.r.destroy)

if __name__=='__main__':
    window=tk.Tk(); Desk(window);window.mainloop()

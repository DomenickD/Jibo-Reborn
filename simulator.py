"""Local conversation simulator. All movement is drawn on the canvas."""
import io, math, os, queue, threading, time, wave, winsound
import tkinter as tk
from tkinter import ttk, scrolledtext
import conversation as c
import lessons
from conversation import desk

BG='#0b1724'; CARD='#142638'; INK='#f0f7ff'; SOFT='#abc1d5'; MINT='#70edc0'; BLUE='#62ccff'
sin=math.sin

def pose(phase,motion,t):
    """Screen-space offsets for the independent upper body, gaze and eyelids."""
    x=0; y=2*sin(t*2.2); gaze=0; lids=1; tilt=0
    if phase=='Listening': y-=6; lids=1.12
    if phase in ('Thinking','Transcribing','Rendering'): gaze=12*sin(t*3); y-=3; tilt=.10
    if phase=='Speaking':
        ease=min(1,t*4)
        y+=2*sin(t*9)
        if motion=='Nod':y+=ease*10*sin(t*5.2);lids=1-.14*max(0,sin(t*5.2))
        if motion=='Shake':x=ease*22*sin(t*8);gaze=.6*x
        if motion=='Dance':x=ease*32*sin(t*5);y+=9*sin(10*t);tilt=.23*sin(t*5)
        if motion=='Greet':tilt=.18*sin(t*4)*math.exp(-t/2);y-=8*sin(min(t*4,math.pi))
        if motion=='Tilt':tilt=.16*ease
        if motion in ('Left','Right'):
            x=ease*(-22 if motion=='Left' else 22);gaze=x*.95
        if motion=='Still':y=0
    if t%4.1>3.9:lids=max(.07,abs(t%4.1-4)*10)
    return x,y,gaze,lids,tilt

def render(cv,phase,motion,t):
    cv.delete('all')
    w,h=cv.winfo_width(),cv.winfo_height()
    scale=min(w/342,h/350)
    x,y,gaze,lids,tilt=pose(phase,motion,t)
    color=BLUE if phase=='Listening' else MINT if phase in ('Ready','Speaking') else '#ffbf78'
    def ellipse(cx,cy,rx,ry,fill,edge='',width=1):
        cv.create_oval(w/2+(cx-rx)*scale,h/2+(cy-ry)*scale,w/2+(cx+rx)*scale,h/2+(cy+ry)*scale,
                       fill=fill,outline=edge,width=width)
    for r,col in [(163,'#193046'),(137,'#1a354a'),(112,'#1b394f')]:ellipse(0,0,r,r,col)
    ellipse(0,132,103,15,'#0b1927')
    ellipse(0,118,73,17,'#829fb5')
    ellipse(0,111,73,18,'#d8e6ee')
    ellipse(0,99,66,22,'#233c50')
    ellipse(0,96,65,21,color)
    ellipse(x*.24,73,66,39,'#aec6d8')
    ellipse(x*.24-6,67,59,38,'#e9f4fc')
    ellipse(x*.5,50,48,20,'#2e485d')
    ellipse(x*.55,41,42,19,'#6e8ba4')
    cy=-34+y
    ellipse(x,cy+6,107,94,'#8daabd')
    ellipse(x,cy,106,94,'#edf6fb')
    ellipse(x+gaze*.34,cy,94,81,'#4a6477')
    ellipse(x+gaze*.40,cy,91,78,'#091520')
    ellipse(x+gaze*.40,cy-6,84,69,'#0b1d2c')
    for dx in (-27,27):
        ex=x+gaze+dx;ey=cy-4+tilt*dx
        ellipse(ex,ey,14,21*lids,'#16485c')
        ellipse(ex,ey,11,18*lids,color)
        if lids>.5:ellipse(ex-3,ey-7,3,4,'#f1ffff')
    for i in range(-4,5):
        v=3+8*abs(sin(t*13+i)) if phase=='Speaking' else 2
        ellipse(x+gaze+i*5,cy+35-abs(i)*.75,1.55,v,color)

def play(wav,cancel):
    # In-memory asynchronous playback would outlive the byte buffer on Windows.
    # Use a file only while playing, and remove it even on interruption.
    with c.tempfile.TemporaryDirectory(dir=desk.WORK) as tmp:
        path=c.Path(tmp)/'turn.wav';path.write_bytes(wav)
        with wave.open(io.BytesIO(wav)) as f: duration=f.getnframes()/f.getframerate()
        if cancel.is_set():return
        winsound.PlaySound(str(path),winsound.SND_FILENAME|winsound.SND_ASYNC|winsound.SND_NODEFAULT)
        try:cancel.wait(duration+.12)
        finally:winsound.PlaySound(None,0)

class Simulator:
    def __init__(self,r):
        self.r=r;r.title('Jibo Reborn   /   Conversation simulator')
        r.configure(bg=BG);r.geometry('1030x710');r.minsize(900,620)
        self.engine=c.Conversation();self.q=queue.Queue()
        self.halt=threading.Event();self.halt.set()
        self.busy=threading.Event();self.cancel=threading.Event()
        self.phase='Ready';self.motion='Still';self.when=time.monotonic()
        self.closed=False;self.demo=False
        self.model=tk.StringVar(value=desk.Q);self.asr=tk.StringVar(value='Vosk  /  fast')
        self.voice=tk.StringVar(value=self.engine.settings.get('voice','David'))
        self.audio=tk.BooleanVar(value=True)
        devices={d['name']:i for i,d in enumerate(desk.sd.query_devices()) if d['max_input_channels'] and d['hostapi']==0}
        self.devices=devices;pref=self.engine.settings.get('device')
        self.device=tk.StringVar(value=pref if pref in devices else next(iter(devices),'No input found'))
        def label(p,t,size=10,fg=SOFT,bold=False):
            return tk.Label(p,text=t,bg=p['bg'],fg=fg,anchor='w',font=('Segoe UI',size,'bold' if bold else 'normal'))
        def button(p,t,fn,primary=False):
            return tk.Button(p,text=t,command=fn,bg=MINT if primary else '#294457',fg=BG if primary else INK,
                         activebackground='#a1e9dd',activeforeground=BG,relief='flat',bd=0,padx=13,pady=8,
                         font=('Segoe UI',10,'bold'),cursor='hand2')
        top=tk.Frame(r,bg=BG);top.pack(fill='x',padx=22,pady=(14,10))
        label(top,'Jibo Reborn',19,INK,True).pack(side='left')
        label(top,'   /   Conversation simulator',12).pack(side='left')
        label(top,'PC ONLY    •    ROBOT UNPAIRED',10,'#ffcb8d',True).pack(side='right')
        button(top,'Teach a reply',lambda:lessons.editor(r)).pack(side='right',padx=12)
        foot=tk.Frame(r,bg=BG);foot.pack(side='bottom',fill='x',padx=22,pady=(11,16))
        self.settings=[]
        for title,var,opts,width in [('Speech recognition',self.asr,['Vosk  /  fast','Sherpa local','OpenJibo Whisper'],19),
                                    ('PC microphone',self.device,list(devices),29),
                                    ('Language model',self.model,[desk.Q,desk.G],19),
                                    ('Windows voice',self.voice,['David','Zira'],11)]:
            f=tk.Frame(foot,bg=BG);f.pack(side='left',padx=(0,10),fill='x',expand=True)
            label(f,title,9).pack(fill='x',pady=(0,4))
            box=ttk.Combobox(f,textvariable=var,values=opts,state='readonly',width=width,font=('Segoe UI',10))
            box.pack(fill='x');self.settings.append(box)
        tk.Checkbutton(foot,text='Play audio',variable=self.audio,bg=BG,fg=INK,selectcolor=BG,
                activebackground=BG,activeforeground=INK,font=('Segoe UI',10)).pack(side='right',pady=(19,0))
        self.device.trace_add('write',lambda *_:self.mute())
        body=tk.Frame(r,bg=BG);body.pack(fill='both',expand=True,padx=22)
        stage=tk.Frame(body,bg=CARD,padx=14,pady=14);stage.pack(side='left',fill='y',padx=(0,14))
        self.indicator=label(stage,'Ready',15,MINT,True);self.indicator.pack(fill='x')
        self.canvas=tk.Canvas(stage,width=316,height=310,bg=CARD,highlightthickness=0)
        self.canvas.pack(expand=True,fill='both')
        self.cue=label(stage,'Motion   /   Still',11,INK);self.cue.pack(fill='x',pady=(2,6))
        self.hint=label(stage,'',10);self.hint.config(justify='left',wraplength=300,height=3);self.hint.pack(fill='x')
        actions=tk.Frame(stage,bg=CARD);actions.pack(fill='x',pady=(7,0))
        self.mic=button(actions,'Enable mic',self.toggle,True);self.mic.pack(side='left',expand=True,fill='x')
        self.stop=button(actions,'Stop',self.interrupt);self.stop.pack(side='left',padx=(8,0),expand=True,fill='x')
        right=tk.Frame(body,bg=BG);right.pack(fill='both',expand=True)
        tools=tk.Frame(right,bg=BG);tools.pack(fill='x',pady=(0,10))
        self.trydemo=button(tools,'Run voice demo',lambda:self.start(None));self.trydemo.pack(side='left')
        self.clearbtn=button(tools,'New chat',self.clear);self.clearbtn.pack(side='right')
        sendbar=tk.Frame(right,bg=BG);sendbar.pack(side='bottom',fill='x',pady=(10,0))
        self.send=button(sendbar,'Send',self.submit,True);self.send.pack(side='right',padx=(8,0))
        self.entry=tk.Entry(sendbar,bg='#21394d',fg=INK,insertbackground=INK,relief='flat',font=('Segoe UI',12))
        self.entry.pack(fill='x',expand=True,ipady=9);self.entry.bind('<Return>',lambda e:self.submit());self.entry.focus_set()
        self.log=scrolledtext.ScrolledText(right,bg=CARD,fg=INK,wrap='word',font=('Segoe UI',12),padx=15,pady=10,
                         relief='flat',width=35,height=10,state='disabled')
        self.log.pack(fill='both',expand=True)
        for key,color in [('You',BLUE),('Jibo',MINT),('Info',SOFT),('Demo',BLUE),('Check','#ffcb8d')]:
            self.log.tag_config(key,foreground=color,font=('Segoe UI',10,'bold'))
        self.write('Info','Type a question or enable the PC microphone. While it’s on, speak normally and pause between turns. No wake word is required.')
        self.write('Info','Run voice demo uses generated speech to test a greeting, a follow-up and a dance. Try “look left” or “shake your head” to test movement.')
        self.mute();r.protocol('WM_DELETE_WINDOW',self.close);self.tick()

    def write(self,who,text,detail=''):
        self.log.config(state='normal');self.log.insert('end',who.upper()+('    /    '+detail if detail else '')+'\n',who)
        self.log.insert('end',text+'\n\n');self.log.config(state='disabled');self.log.see('end')
    def state(self,phase,motion='Still'):
        self.phase=phase;self.motion=motion;self.when=time.monotonic()
        self.indicator.config(text=phase,fg=BLUE if phase=='Listening' else MINT)
        self.cue.config(text='Motion   /   '+motion)
    def tick(self):
        while not self.q.empty():
            fn,args=self.q.get();fn(*args)
        if self.closed and not self.busy.is_set():self.r.destroy();return
        render(self.canvas,self.phase,self.motion,time.monotonic()-self.when)
        self.r.after(40,self.tick)
    def post(self,fn,*args):self.q.put((fn,args))
    def mute(self):
        self.halt.set();self.mic.config(text='Enable mic')
        self.hint.config(text='Microphone off. Only the on-screen robot moves.')
        if not self.busy.is_set():self.state('Ready')
    def toggle(self):
        if not self.halt.is_set():return self.mute()
        if self.busy.is_set():return
        device=self.devices.get(self.device.get())
        if device is None:return self.write('Check','Choose a microphone first.')
        self.halt=halt=threading.Event()
        self.mic.config(text='Mute mic');self.hint.config(text='Mic on. Pause after each question. Listening pauses while the simulator replies.')
        self.state('Listening')
        def receive(audio):
            if not halt.is_set() and not self.busy.is_set():self.post(self.from_mic,halt,audio)
        def run():
            try:c.mic_loop(device,halt,self.busy,receive,lambda:self.post(self.onset,halt))
            except Exception:
                if not halt.is_set():
                    self.post(self.mute);self.post(self.write,'Check','Cannot open this microphone. Try a different PC input.')
        threading.Thread(target=run,daemon=True).start()
    def onset(self,halt):
        if not halt.is_set() and not self.busy.is_set():self.state('Hearing you')
    def from_mic(self,halt,audio):
        if not halt.is_set() and not self.busy.is_set():self.start(audio)
    def interrupt(self):
        self.cancel.set();self.mute()
        if self.busy.is_set():self.state('Stopping…')
    def close(self):
        self.closed=True;self.interrupt()
        if self.busy.is_set():self.r.withdraw()
    def clear(self):
        if self.busy.is_set():return
        self.engine.history.clear()
        self.log.config(state='normal');self.log.delete('1.0','end');self.log.config(state='disabled')
        self.write('Info','New conversation. Saved notes in the PC companion are unchanged.')
    def submit(self):
        text=self.entry.get().strip()
        if not text or self.busy.is_set():return
        self.entry.delete(0,'end');self.start(text)
    def start(self,value):
        if self.busy.is_set():return
        demo=value is None
        if demo:self.mute()
        self.cancel.clear();self.busy.set()
        model=self.model.get();voice=self.voice.get();audible=self.audio.get()
        fast='sherpa' if self.asr.get()=='Sherpa local' else self.asr.get().startswith('Vosk')
        for b in [self.send,self.trydemo,self.clearbtn,*self.settings]:b.config(state='disabled')
        self.state('Preparing')
        def batch():
            desk.pythoncom.CoInitialize()
            try:
                engine=c.Conversation() if demo else self.engine
                if demo:engine.settings={}
                for item in c.DEMO if demo else [value]:
                    if self.cancel.is_set():break
                    previous=engine.history.copy()
                    if demo:
                        self.post(self.state,'Listening')
                        item=c.synth(item,'Zira' if voice=='David' else 'David')
                        if audible:play(item,self.cancel)
                    if self.cancel.is_set():break
                    def progress(phase,line):
                        if self.cancel.is_set():return
                        self.post(self.state,phase)
                        if phase=='Thinking':self.post(self.write,'Demo' if demo else 'You',line)
                    t=engine.turn(item,model,voice,progress,fast)
                    if self.cancel.is_set():
                        engine.history=previous;break
                    timing=f'{t.source} {t.listen_s:.2f}s   /   {model} {t.model_s:.2f}s   /   {t.gesture}'
                    self.post(self.write,'Jibo',t.answer,timing)
                    self.post(self.state,'Speaking',t.gesture)
                    if audible:play(t.audio,self.cancel)
                    else:self.cancel.wait(1.7)
                    self.cancel.wait(.35)
                if demo and not self.cancel.is_set():self.post(self.write,'Info','Demo complete. Your own conversation is unchanged.')
            except Exception as e:
                if not self.cancel.is_set():
                    self.post(self.write,'Check',str(e)[:160]+'  Check Ollama, the model and Windows audio.')
            finally:
                desk.pythoncom.CoUninitialize();self.post(self.done)
        threading.Thread(target=batch,daemon=True).start()
    def done(self):
        for b in [self.send,self.trydemo,self.clearbtn]:b.config(state='normal')
        for b in self.settings:b.config(state='readonly')
        self.busy.clear();self.state('Ready' if self.halt.is_set() else 'Listening')

if __name__=='__main__':
    root=tk.Tk();Simulator(root);root.mainloop()

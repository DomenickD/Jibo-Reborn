"""Optional optical output using Andrew Rapo's public QR Commander text format.
No firmware changes, robot connection, device commands or network listener.
"""
import sys,re,threading,queue,unicodedata
import tkinter as tk
from tkinter import ttk
import conversation as conv
import lessons
from conversation import desk
sys.path.insert(0,str(desk.WORK/'qrdeps'))
import segno

BG='#0b1724';CARD='#162b3d';INK='#f1f8fc';MUTED='#b2cadb';GREEN='#76e8c4';GOLD='#ffca82'
TEST=['Hello Domenick. This is the first test.','The second message reached me too.']

def plain(s):
    s=unicodedata.normalize('NFKD',s.replace('’',"'").replace('—',', ')).encode('ascii','ignore').decode()
    s=re.sub(r'<[^>]*>|ESML\[#\]',' ',s,flags=re.I)
    s=' '.join(re.sub(r"[^A-Za-z0-9 .,!?'-]",' ',s).split())
    if len(s)>132:
        part=s[:132]
        cut=max(part.rfind(x) for x in '.!?')
        s=part[:cut+1] if cut>35 else part.rsplit(' ',1)[0]+'.'
    return s if re.search('[a-zA-Z0-9]',s) else 'Could you ask that again?'

def encode(text,side):
    q=segno.make_qr('ESML[#]'+plain(text),error='m',boost_error=False)
    return q.png_data_uri(scale=max(2,side//q.symbol_size(border=6)[0]),border=6).split(',')[1]

class Screen:
    def __init__(self,r):
        self.r=r;r.title('Jibo Reborn   /   QR Commander voice display')
        r.geometry('1010x690');r.minsize(850,650);r.configure(bg=BG)
        self.events=queue.Queue();self.generation=0;self.paused=threading.Event()
        self.halt=threading.Event();self.halt.set()
        self.engine=conv.Conversation();self.engine.settings={}
        self.extra=tk.IntVar(value=2);self.last='';self.picture=None
        self.testing=False;self.working=False;self.showing=False
        self.devices={d['name']:i for i,d in enumerate(desk.sd.query_devices()) if d['max_input_channels'] and d['hostapi']==0}
        self.device=tk.StringVar(value=next(iter(self.devices),'No input'))
        def label(p,t,size=10,color=MUTED,b=False):
            a=tk.Label(p,text=t,font=('Segoe UI',size,'bold' if b else 'normal'),fg=color,bg=p['bg'],anchor='w',justify='left',wraplength=305)
            a.pack(fill='x',pady=3);return a
        def btn(p,t,fn,primary=False):
            a=tk.Button(p,text=t,command=fn,cursor='hand2',relief='flat',bd=0,padx=8,pady=7,
                bg=GREEN if primary else '#29485e',fg=BG if primary else INK,font=('Segoe UI',10,'bold'))
            a.pack(fill='x',pady=3);return a
        panel=tk.Frame(r,bg=BG,width=340);panel.pack(side='right',fill='y',padx=16,pady=12)
        panel.pack_propagate(False)
        label(panel,'Voice display',18,INK,True)
        label(panel,'OPTICAL   /   NO WI-FI PAIRING',9,GOLD,True)
        label(panel,'Enable QR Commander on Jibo. Face him toward the white panel. Test whether he reads both lines without a tap.')
        self.testbutton=btn(panel,'1    Test two messages',self.test,True)
        self.confirm=btn(panel,'2    I heard both • enable replies',self.confirmed)
        self.confirm.config(state='disabled')
        self.inputs=ttk.Combobox(panel,values=list(self.devices),state='readonly',textvariable=self.device)
        self.inputs.pack(fill='x',pady=6)
        self.mic=btn(panel,'Enable PC mic',self.toggle)
        self.entry=tk.Entry(panel,font=('Segoe UI',11),relief='flat',bd=5)
        self.entry.pack(fill='x',pady=4);self.entry.bind('<Return>',lambda e:self.ask())
        self.askbtn=btn(panel,'Ask using typed text',self.ask)
        self.repeat=btn(panel,'Show last reply again',self.again)
        for b in (self.mic,self.askbtn,self.repeat):b.config(state='disabled')
        row=tk.Frame(panel,bg=BG);row.pack(fill='x',pady=4)
        tk.Spinbox(row,from_=0,to=15,width=3,state='readonly',textvariable=self.extra).pack(side='right')
        label(row,'Extra pause after reply (seconds)',9)
        btn(panel,'Stop and clear   /   Esc',self.stop)
        label(panel,'Mic listens continuously when enabled. Anyone who sees a code can read its text.',9)
        self.status=label(panel,'Mic off. No robot connection.',10,GREEN,True)
        left=tk.Frame(r,bg=CARD);left.pack(fill='both',expand=True,padx=(16,0),pady=16)
        self.text=tk.Label(left,text='Test the display before enabling replies.',fg=INK,bg=CARD,justify='center',font=('Segoe UI',11),height=3,wraplength=465)
        self.text.pack(side='bottom',fill='x',pady=6)
        self.canvas=tk.Canvas(left,bg='white',highlightthickness=0,width=400,height=400);self.canvas.pack(fill='both',expand=True)
        self.canvas.bind('<Configure>',lambda _:self.draw())
        r.bind('<Escape>',lambda _:self.stop());r.protocol('WM_DELETE_WINDOW',self.close)
        self.ready=False;self.tick()

    def tick(self):
        while not self.events.empty():
            gen,fn,args=self.events.get()
            if self.generation==gen:fn(*args)
        self.r.after(55,self.tick)
    def later(self,delay,fn):
        gen=self.generation
        self.r.after(delay,lambda:fn() if gen==self.generation else None)
    def draw(self):
        self.canvas.delete('all')
        if not self.showing:return
        w,h=self.canvas.winfo_width(),self.canvas.winfo_height()
        self.picture=tk.PhotoImage(data=encode(self.last,min(w,h)))
        self.canvas.create_image(w//2,h//2,image=self.picture)
    def blank(self):
        self.showing=False;self.picture=None;self.canvas.delete('all')
    def flash(self,msg,seconds,fn):
        self.last=plain(msg);self.text.config(text=self.last);self.showing=True
        self.draw()
        def clear():
            self.blank();self.later(1200,fn)
        self.later(int(1000*seconds),clear)
    def test(self):
        self.stop();self.ready=False;self.testing=True
        for b in (self.testbutton,self.confirm,self.mic,self.askbtn):b.config(state='disabled')
        def next_line():
            self.status.config(text='Test 2 of 2  /  Listen for a second reply.')
            self.flash(TEST[1],7,self.finish_test)
        self.status.config(text='Test 1 of 2  /  No microphone capture.')
        self.flash(TEST[0],7,next_line)
    def finish_test(self):
        self.testing=False;self.last='';self.testbutton.config(state='normal');self.confirm.config(state='normal')
        self.status.config(text='Did you hear both messages? Confirm only if Jibo spoke twice without a tap.')
    def confirmed(self):
        self.ready=True;self.confirm.config(state='disabled')
        self.askbtn.config(state='normal');self.mic.config(state='normal' if self.devices else 'disabled')
        self.status.config(text='Type a question or enable the PC microphone. No wake word needed.')
    def idle(self):
        self.paused.clear();self.working=False
        if not self.ready:return
        self.status.config(text='Mic off. Ready for typed input.' if self.halt.is_set() else 'PC microphone on. Ask a question.')
        self.askbtn.config(state='normal');self.repeat.config(state='normal' if self.last else 'disabled')
    def stop(self):
        self.generation+=1;self.halt.set();self.paused.clear();self.working=False
        self.blank();self.engine=conv.Conversation();self.engine.settings={}
        self.last='';self.entry.delete(0,'end');self.text.config(text='Display cleared.')
        self.inputs.config(state='readonly');self.mic.config(text='Enable PC mic')
        self.testbutton.config(state='normal');self.repeat.config(state='disabled')
        self.testing=False
        if self.ready:self.idle()
        self.status.config(text='Mic off. Conversation cleared.')
    def close(self):self.stop();self.r.destroy()
    def toggle(self):
        if not self.halt.is_set():self.stop();return
        if not self.ready or self.working:return
        device=self.devices.get(self.device.get())
        if device is None:return
        self.halt=halt=threading.Event();gen=self.generation
        self.inputs.config(state='disabled');self.mic.config(text='Mute mic and clear');self.idle()
        def listen():
            try:conv.mic_loop(device,halt,self.paused,lambda data:self.events.put((gen,self.ask,(data,))),lambda:None)
            except Exception:self.events.put((gen,self.error,('Cannot open the selected microphone.',)))
        threading.Thread(target=listen,daemon=True).start()
    def error(self,text):
        self.stop();self.status.config(text=text)
    def lock(self):
        self.working=True;self.paused.set()
        self.askbtn.config(state='disabled');self.repeat.config(state='disabled')
    def again(self):
        if self.ready and self.last and not self.working:
            self.lock();self.show_answer(self.last)
    def show_answer(self,answer):
        msg=plain(answer);window=max(4.5,min(8,3+len(msg)/25))
        hold=int(1000*(len(msg.split())/2.3+self.extra.get()))
        self.status.config(text='Showing reply. Mic paused. Delivery is not confirmed automatically.')
        self.flash(msg,window,lambda:self.later(max(150,hold-1200),self.idle))
    def ask(self,data=None):
        if not self.ready or self.working:return
        value=data or self.entry.get().strip()[:400]
        if not value:return
        if data is None:self.entry.delete(0,'end')
        self.lock();self.status.config(text='Processing locally…')
        gen=self.generation;engine=self.engine
        def work():
            try:
                text=engine.recognize(value,True)[0] if isinstance(value,bytes) else value
                if self.generation!=gen:return
                self.events.put((gen,self.status.config,({'text':'Heard  /  '+text[:95]},)))
                answer=lessons.lookup(text,optical=True)
                if answer is None:
                    desk.ensure()
                    answer=plain(desk.answer(text,engine.history,desk.Q,
                        'You are Jibo. Give one brief warm reply, under 14 words. No markup. Do not claim to control hardware.',''))
                engine.history.extend([dict(role='user',content=text),dict(role='assistant',content=answer)])
                engine.history=engine.history[-8:]
                self.events.put((gen,self.show_answer,(answer,)))
            except ValueError:self.events.put((gen,self.idle,()))
            except Exception:self.events.put((gen,self.error,('Check Ollama and Qwen. Mic stopped.',)))
        threading.Thread(target=work,daemon=True).start()

if __name__=='__main__':
    root=tk.Tk();Screen(root);root.mainloop()

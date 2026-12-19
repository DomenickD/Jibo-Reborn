"""Jibo Reborn desktop enrollment lab. Simulation and file checks only."""
import os,queue,threading
import tkinter as tk
from tkinter import ttk,filedialog,scrolledtext
from pathlib import Path
import lab_model as model
import lab_checks as checks

BG='#0b1724';CARD='#15293a';INK='#eff7ff';MID='#b9d0df';MINT='#76e8c4';GOLD='#ffcb8d';BLUE='#84ccff'
def label(parent,text,size=10,fg=MID,bold=False,**kw):
    return tk.Label(parent,text=text,bg=parent['bg'],fg=fg,font=('Segoe UI',size,'bold' if bold else 'normal'),
                    anchor='w',justify='left',**kw)
def button(parent,text,fn,main=False):
    return tk.Button(parent,text=text,command=fn,relief='flat',bd=0,cursor='hand2',padx=13,pady=7,
            font=('Segoe UI',10,'bold'),bg=MINT if main else '#29475b',fg=BG if main else INK)
def panel(parent):
    f=tk.Frame(parent,bg=CARD,padx=16,pady=12)
    f.pack(fill='both',expand=True);return f

class Lab:
    def __init__(self,r):
        self.r=r;r.title('Jibo Reborn   /   Enrollment lab')
        r.geometry('1060x735');r.minsize(930,705);r.configure(bg=BG)
        self.events=queue.Queue();self.active=False;self.meta=checks.cached()
        head=tk.Frame(r,bg=BG);head.pack(fill='x',padx=24,pady=(16,10))
        label(head,'Enrollment lab',20,INK,True).pack(side='left')
        label(head,'   /   Jibo Reborn',12).pack(side='left')
        label(head,'SIMULATION ONLY',10,MINT,True).pack(side='right')
        warn=tk.Frame(r,bg='#2b333b',padx=14,pady=9);warn.pack(fill='x',padx=24)
        label(warn,'Physical Jibo   /   Activated 2.0.0   /   Unpaired',11,GOLD,True).pack(fill='x')
        label(warn,'No validated no-wipe path. The lab never contacts your robot, installs firmware or changes its data.',10,INK).pack(fill='x')
        bar=tk.Frame(r,bg=BG);bar.pack(fill='x',padx=24,pady=(14,8))
        self.nav=[];self.views=[]
        footer=tk.Frame(r,bg=BG);footer.pack(side='bottom',fill='x',padx=24,pady=13)
        self.report=button(footer,'Open test report',lambda:os.startfile(checks.REPORT))
        self.report.pack(side='right')
        self.status=label(footer,'',10,MINT,True,wraplength=680);self.status.pack(side='left')
        self.body=tk.Frame(r,bg=BG);self.body.pack(fill='both',expand=True,padx=24)
        for i,title in enumerate(['Scenarios','Firmware & releases','Package integrity']):
            b=button(bar,title,lambda j=i:self.tab(j));b.pack(side='left',padx=(0,8));self.nav.append(b)
            self.views.append(tk.Frame(self.body,bg=BG))
        self.again=button(bar,'Run all tests',self.rerun,True);self.again.pack(side='right')
        self.scenarios();self.firmware();self.packages();self.tab(0);self.rerun();self.tick()
    def tab(self,i):
        for j,v in enumerate(self.views):
            v.pack_forget();self.nav[j].config(bg='#326277' if i==j else '#233e51')
        self.views[i].pack(fill='both',expand=True)
    def scenarios(self):
        p=self.views[0]
        left=tk.Frame(p,bg=BG,width=395);left.pack(side='left',fill='y',padx=(0,12));left.pack_propagate(False)
        style=ttk.Style();style.theme_use('clam')
        style.configure('Lab.Treeview',background=CARD,fieldbackground=CARD,foreground=INK,rowheight=32,
                        font=('Segoe UI',10),borderwidth=0)
        style.map('Lab.Treeview',background=[('selected','#285977')],foreground=[('selected','white')])
        style.configure('Lab.Treeview.Heading',background='#233e51',foreground=INK,font=('Segoe UI',10,'bold'),relief='flat')
        self.list=ttk.Treeview(left,columns=('case','result'),show='headings',selectmode='browse',style='Lab.Treeview')
        self.list.heading('case',text='Scenario',anchor='w');self.list.heading('result',text='Outcome',anchor='w')
        self.list.column('case',width=277,minwidth=190);self.list.column('result',width=96,minwidth=70)
        sc=ttk.Scrollbar(left,command=self.list.yview);sc.pack(side='right',fill='y')
        self.list.configure(yscrollcommand=sc.set);self.list.pack(fill='both',expand=True)
        self.list.bind('<<TreeviewSelect>>',lambda e:self.select())
        detail=panel(p)
        self.heading=label(detail,'',15,INK,True);self.heading.pack(fill='x')
        self.badge=label(detail,'',10,MINT,True);self.badge.pack(fill='x',pady=(6,12))
        self.view=scrolledtext.ScrolledText(detail,bg=CARD,fg=INK,relief='flat',bd=0,font=('Segoe UI',11),wrap='word',
                                            state='disabled',height=6,width=28,padx=1,pady=5)
        self.view.pack(fill='both',expand=True)
        self.view.tag_config('key',font=('Segoe UI',10,'bold'),foreground=BLUE)
        self.view.tag_config('flag',font=('Segoe UI',10,'bold'),foreground=GOLD)
        self.view.tag_config('dim',font=('Consolas',10),foreground=MID)
        button(detail,'Replay selected scenario',self.replay).pack(anchor='w',pady=(8,0))
    def replay(self):
        if self.list.selection():
            key=self.list.selection()[0];self.data[key]=model.run(key);self.select()
    def select(self):
        if not self.list.selection():return
        x=self.data[self.list.selection()[0]]
        self.heading.config(text=x['label'])
        self.badge.config(text=('EXPECTED   /   ' if x['passed'] else 'UNEXPECTED   /   ')+x['outcome'].upper(),
                          fg=MINT if x['passed'] else GOLD)
        v=self.view;v.config(state='normal');v.delete('1.0','end')
        def line(t,tag=''):v.insert('end',t+'\n',tag)
        line('SIMULATED END STATE','key')
        line(f"{x['mode']}    /    {x['registrations']} registrations    /    mock revision {x['revision']}")
        line('Fictional owner records matched.' if x['owner_preserved'] else 'Owner data changed!')
        line('');line('TRANSITIONS','key')
        for i,t in enumerate(x['steps'],1):line(f'{i}.  {t}','flag' if t.startswith('Assumption') else '')
        line('');line('OWNER DATA   /   SHA-256 PREFIX','key')
        line('Before    '+x['owner_before'][:24],'dim');line('After     '+x['owner_after'][:24],'dim')
        line('');line('See the report for full hashes. A matching result only tests the fictional data.','flag')
        v.config(state='disabled')
    def firmware(self):
        f=panel(self.views[1])
        label(f,'Starting release',15,INK,True).pack(fill='x')
        bar=tk.Frame(f,bg=CARD);bar.pack(fill='x',pady=8)
        self.version=tk.StringVar(value=model.PROFILE)
        tk.Entry(bar,textvariable=self.version,font=('Consolas',12),width=17).pack(side='left',ipady=5,padx=(0,9))
        button(bar,'Check profile',self.profile).pack(side='left')
        self.fw=label(f,'',10,GOLD,wraplength=760);self.fw.pack(fill='x')
        self.version.trace_add('write',lambda *_:self.profile());self.profile()
        label(f,'OpenJibo release monitor',14,INK,True).pack(fill='x',pady=(14,4))
        self.remote=label(f,'',10,MID,wraplength=770);self.remote.pack(fill='x')
        self.fetch=button(f,'Check GitHub and rerun tests',lambda:self.background(checks.refresh,self.received))
        self.fetch.pack(anchor='w',pady=9)
        label(f,'Only the public source revision and release metadata are requested. The tests compare the server package name, size and digest with the reviewed baseline. Changes require review. No download or install.',10,MID,wraplength=770).pack(fill='x')
    def profile(self):
        state,reason=model.compatibility(self.version.get().strip())
        self.fw.config(text=state+'   /   '+reason+' This lookup does not change the simulation profile.')
    def received(self,meta):
        self.meta=meta;self.rerun()
    def packages(self):
        f=panel(self.views[2])
        label(f,'Installed PC preview archive',15,INK,True).pack(fill='x')
        self.archive=label(f,'',10,MINT,True);self.archive.pack(fill='x',pady=5)
        label(f,model.TAG+'\nSHA-256   '+model.SHA,10,MID).pack(fill='x')
        label(f,'Compare a local file',14,INK,True).pack(fill='x',pady=(21,4))
        label(f,'Choose a file and paste a checksum from a trusted publisher. Files are read locally, never unpacked or executed. A matching digest does not establish device compatibility or a valid firmware signature.',wraplength=760).pack(fill='x')
        row=tk.Frame(f,bg=CARD);row.pack(fill='x',pady=10)
        button(row,'Choose file',self.choose).pack(side='left')
        self.filename=label(row,'  No file selected');self.filename.pack(side='left')
        label(f,'Expected SHA-256',10,INK,True).pack(fill='x')
        self.hash=tk.StringVar()
        self.hash.trace_add('write',lambda *_:self.comparison.config(text=''))
        tk.Entry(f,textvariable=self.hash,font=('Consolas',11)).pack(fill='x',ipady=5,pady=6)
        self.verify=button(f,'Compare bytes',self.compare);self.verify.pack(anchor='w')
        self.comparison=label(f,'',10,MID,wraplength=750);self.comparison.pack(fill='x',pady=6)
        self.path=None
    def choose(self):
        path=filedialog.askopenfilename(title='Choose a file for read-only SHA-256 verification')
        if path:
            self.path=Path(path);self.filename.config(text='  '+self.path.name[:60]);self.hash.set('')
    def compare(self):
        if not self.path:
            self.comparison.config(text='Choose a file first.');return
        path=self.path;expected=self.hash.get()
        def result(pair):
            if path!=self.path or expected!=self.hash.get():return
            ok,actual=pair
            self.comparison.config(text=('Match' if ok else 'Mismatch')+'   /   '+actual,fg=MINT if ok else GOLD)
            self.status.config(text='File comparison finished.')
        self.comparison.config(text='')
        self.background(lambda:model.check_file(path,expected),result)
    def background(self,fn,done):
        if self.active:return
        self.active=True;self.status.config(text='Checking…')
        for b in (self.fetch,self.again,self.verify):b.config(state='disabled')
        def work():
            try:self.events.put((done,fn(),None))
            except Exception as ex:self.events.put((None,None,str(ex)[:130]))
        threading.Thread(target=work,daemon=True).start()
    def tick(self):
        if not self.events.empty():
            fn,data,error=self.events.get();self.active=False
            for b in (self.fetch,self.again,self.verify):b.config(state='normal')
            if fn:
                self.status.config(text='Check finished.');fn(data)
            else:self.status.config(text='Check failed. '+error,fg=GOLD)
        self.r.after(100,self.tick)
    def rerun(self):
        current=self.list.selection()
        try:rows,archive=checks.review(self.meta)
        except OSError:
            self.status.config(text='Report unavailable. Check write access and close any locked report.',fg=GOLD);return
        self.archive.config(text=archive,fg=MINT if archive.startswith('Verified') else GOLD)
        self.data={r['case']:r for r in rows}
        self.list.delete(*self.list.get_children())
        for x in rows:self.list.insert('','end',iid=x['case'],values=(x['label'],x['outcome']))
        key=current[0] if current else 'stock'
        self.list.selection_set(key);self.list.see(key);self.select()
        m=self.meta
        self.remote.config(text=(f"{m['status']}   /   {m['checked']}\nSource {m['head'][:12]}   /   {m['tag']}\n"+' '.join(m['notes'])) if m else 'Offline baseline only. No public metadata cached.')
        passed=sum(x['passed'] for x in rows)
        self.status.config(text=f'{passed} of {len(rows)} expected outcomes   /   Physical enrollment remains unverified.',
                           fg=MINT if passed==len(rows) else GOLD)

if __name__=='__main__':
    root=tk.Tk();Lab(root);root.mainloop()

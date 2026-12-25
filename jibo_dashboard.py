import os, sys, io, time, threading, subprocess, webbrowser, statistics, traceback
import tkinter as tk
from tkinter import ttk,messagebox
from pathlib import Path
from PIL import Image, ImageDraw, ImageOps, ImageTk
import win32event,win32api,ctypes
import jibo_bridge as b
import jibo_hands as h_mod
import jibo_tools as jtools

HERE=Path(__file__).resolve().parent
BEACON='http://'+b.ROBOT+':8123/'
RELAY=f'http://{b.PC}:{b.PORT}'
BG='#0b141b'; PANEL='#14232f'; LINE='#28404f'; WHITE='#edf5f8'; DIM='#a6bac8'
MINT='#5de5b5'; BLUE='#87cfff'; GOLD='#ffc36d'; RED='#ff9898'
stats={'robot':'Checking','ollama':'Starting','docker':'Checking','relay':'Starting','models':'Loading','vision':'Loading','gpu':'','test':'','warm':'','docker_op':'','robot_op':'','reboot_until':0,'since':0}
def worker(fn,*args): threading.Thread(target=fn,args=args,daemon=True).start()
def ping_models():
    try:
        stats['warm']='Loading models…'
        b.warm()
        stats['warm']=''
    except Exception as e: stats['warm']='Warmup failed · '+type(e).__name__
def start_docker():
    try:
        res=b.boot_docker(on_status=lambda m:stats.__setitem__('docker_op',m))
        stats['docker']=res
        stats['docker_op']=''
    except Exception as e:
        stats['docker_op']='Docker failed · '+str(e)[:60]
def start_all():
    worker(ping_models)
    worker(start_docker)
def hands():
    try:
        import jibo_hands as h
        with h.lock: h.init()
        stats['vision']='Ready'
    except Exception as e: stats['vision']=type(e).__name__
def serve():
    while True:
        try:
            with b.Server((b.PC,b.PORT),b.Relay) as srv:
                stats['relay']='Ready'
                srv.serve_forever()
        except OSError as e:
            stats['relay']='Bind error '+str(e.winerror)
            time.sleep(6)
def check():
    while True:
        try:
            with b.http() as s:
                r=s.get(BEACON,timeout=2,allow_redirects=False)
                online='BEacon' in r.text
                stats['robot']='Online' if online else 'Check IP'
                if online and stats['reboot_until'] and time.time()>stats['reboot_until']-75:
                    stats['robot_op']=''
                    stats['reboot_until']=0
        except Exception:
            if time.time()<stats['reboot_until']:
                stats['robot']='Rebooting…'
            else:
                stats['robot']='Unreachable'
                if stats['robot_op'].startswith('Rebooting Jibo'):
                    stats['robot_op']=''
        try:
            stats['ollama']='v'+b.get(b.BASE+'/api/version')['version']
            loaded=b.get(b.BASE+'/api/ps')['models']
            names=[x['name'] for x in loaded]
            stats['models']='  /  '.join(k+(' warm' if m in names else ' cold') for k,m in [('Chat',b.TEXT),('Vision',b.VISION)])
            stats['gpu']='%.1f GB VRAM'%(sum(x.get('size_vram',0) for x in loaded)/1e9)
        except Exception: stats.update(ollama='Offline',models='Unavailable',gpu='')
        try: stats['docker']='Healthy' if b.get('http://127.0.0.1:24667/health')['ok'] else 'Check'
        except Exception: stats['docker']='Offline'
        time.sleep(5)
def test():
    stats['test']='Testing PC relay…'
    try:
        with b.http() as s:
            start=time.monotonic()
            r=s.post(RELAY+'/api/chat',json={'model':b.MODEL,'messages':[{'role':'user','content':'What is two plus three? Reply with one digit.'}],'stream':False},timeout=35)
            r.raise_for_status()
            value=r.json()['message']['content'].strip()
            stats['test']=('PC test passed' if '5' in value else 'Check reply')+' · %.2fs'%(time.monotonic()-start)
    except Exception as e: stats['test']='Test failed · '+type(e).__name__
def label(parent,text='',size=10,color=WHITE,bold=False,**options):
    return tk.Label(parent,text=text,font=('Segoe UI',size,'bold' if bold else 'normal'),bg=parent.cget('bg'),fg=color,anchor='w',**options)
def button(parent,title,fn,accent=False):
    w=tk.Button(parent,text=title,command=fn,font=('Segoe UI',10,'bold'),bg=MINT if accent else LINE,fg=BG if accent else WHITE,activebackground=BLUE,activeforeground=BG,padx=12,pady=7,relief='flat',bd=0,cursor='hand2')
    w.pack(side='left',padx=(0,7))
    return w
def clock(t): return time.strftime('%I:%M:%S %p',time.localtime(t)).lstrip('0')
def age(s):
    return str(int(s))+'s' if s<60 else str(int(s//60))+'m '+str(int(s%60))+'s'
def meta(row):
    a=[clock(row['stamp']),row['route'],row['model'],row['status'],str(row['elapsed'])+'s']
    if row.get('first') is not None:a.append('first output %.2fs'%row['first'])
    if row.get('photo'): a.append('image '+row.get('dimensions','received'))
    if row.get('retry'):a.append('retry')
    if row.get('same_frame'):a.append('identical photo')
    if row.get('followup'):a.append('same user turn')
    if row.get('tokens'):a.append(str(row['tokens'])+' tokens')
    return '   ·   '.join(a)
class Dashboard:
    def __init__(self,root):
        self.root=root
        self.rows=[]; self.version=-1; self.preview_version=-1; self._preview_tk=None; self.setup_win=None; self.tool_check=0; self.tool_tags=(); self.wait=0; self.cleanup=0
        root.title('Jibo Reborn  |  Conversation dashboard')
        root.configure(bg=BG)
        if (HERE/'Jibo.ico').exists():root.iconbitmap(str(HERE/'Jibo.ico'))
        root.geometry('%dx%d'%(min(1190,root.winfo_screenwidth()-50),min(825,root.winfo_screenheight()-95)))
        root.minsize(890,600)
        root.protocol('WM_DELETE_WINDOW',root.withdraw)
        box=tk.Frame(root,bg=BG,padx=22,pady=14);box.pack(fill='both',expand=True)
        head=tk.Frame(box,bg=BG);head.pack(fill='x',pady=(0,13))
        icon=tk.Canvas(head,width=54,height=54,bg=BG,highlightthickness=0);icon.pack(side='left',padx=(0,13))
        icon.create_oval(4,4,50,50,outline=MINT,width=3);icon.create_oval(18,14,38,34,fill=WHITE,outline='')
        title=tk.Frame(head,bg=BG);title.pack(side='left')
        label(title,'Jibo Reborn',19,WHITE,True).pack(anchor='w')
        label(title,'Conversation dashboard   /   '+b.ROBOT,10,DIM).pack(anchor='w')
        ctl=tk.Frame(head,bg=BG);ctl.pack(side='right',pady=7)
        button(ctl,'Setup & Memory',self.open_setup)
        button(ctl,'BEacon',lambda:webbrowser.open(BEACON))
        button(ctl,'Reboot Jibo',self.reboot_jibo)
        button(ctl,'Start all',start_all)
        button(ctl,'Test PC',lambda:worker(test),True)
        tiles=tk.Frame(box,bg=BG);tiles.pack(fill='x')
        self.tiles={}
        for i,(key,name,sub) in enumerate([('robot','JIBO','BEacon over Wi-Fi'),('relay','RELAY',f'{b.PC}:{b.PORT}'),('ollama','OLLAMA','Local models'),('docker','DOCKER','BEefy health only')]):
            tiles.columnconfigure(i,weight=1,uniform='tile')
            cell=tk.Frame(tiles,bg=PANEL,padx=14,pady=10);cell.grid(row=0,column=i,sticky='ew',padx=(0,8 if i<3 else 0))
            label(cell,name,9,DIM,True).pack(anchor='w')
            v=label(cell,'',14,MINT,True);v.pack(anchor='w')
            s=label(cell,sub,9,DIM);s.pack(anchor='w')
            self.tiles[key]=(v,s)
        self.info=label(box,'',10,BLUE);self.info.pack(fill='x',pady=(9,6))
        alert=tk.Frame(box,bg=PANEL,padx=12,pady=9);alert.pack(fill='x')
        right=tk.Frame(alert,bg=PANEL);right.pack(side='right')
        button(right,'Watch next turn',self.watch,True)
        self.status=label(alert,'',11,MINT,True);self.status.pack(fill='x')
        self.detail=label(alert,'',9,DIM);self.detail.pack(fill='x')
        tools=tk.Frame(box,bg=BG);tools.pack(fill='x',pady=10)
        label(tools,'Recent requests',13,WHITE,True).pack(side='left')
        self.metrics=label(tools,'',9,DIM);self.metrics.pack(side='left',padx=12)
        controls=tk.Frame(tools,bg=BG);controls.pack(side='right')
        self.filter=tk.BooleanVar(value=False)
        tk.Checkbutton(controls,text='Issues only',variable=self.filter,command=self.render,bg=BG,fg=WHITE,selectcolor=LINE,activebackground=BG,activeforeground=MINT,font=('Segoe UI',10)).pack(side='left',padx=7)
        self.music=tk.BooleanVar(value=b.guard.music_enabled)
        tk.Checkbutton(controls,text='Surprise music',variable=self.music,command=lambda:setattr(b.guard,'music_enabled',self.music.get()),bg=BG,fg=WHITE,selectcolor=LINE,activebackground=BG,activeforeground=MINT,font=('Segoe UI',10)).pack(side='left',padx=6)
        self.pcread=tk.BooleanVar(value=bool(jtools.load_settings().get('pc_read_enabled')))
        tk.Checkbutton(controls,text='Read PC',variable=self.pcread,command=lambda:jtools.save_settings({'pc_read_enabled':self.pcread.get()}),bg=BG,fg=WHITE,selectcolor=LINE,activebackground=BG,activeforeground=MINT,font=('Segoe UI',10)).pack(side='left',padx=6)
        self.toggle=button(controls,'Pause logging',self.pause)
        main_area=tk.Frame(box,bg=BG);main_area.pack(fill='both',expand=True)
        content=tk.Frame(main_area,bg=PANEL);content.pack(side='left',fill='both',expand=True)
        scroll=ttk.Scrollbar(content);scroll.pack(side='right',fill='y')
        self.feed=tk.Text(content,bg=PANEL,fg=WHITE,bd=0,relief='flat',padx=16,pady=9,wrap='word',selectbackground='#226798',font=('Segoe UI',11),yscrollcommand=scroll.set,height=7,width=30)
        scroll.configure(command=self.feed.yview)
        self.feed.pack(fill='both',expand=True)
        for tag,col,size in [('meta',DIM,9),('user',BLUE,10),('bot',MINT,10),('warn',GOLD,10)]:
            self.feed.tag_configure(tag,foreground=col,font=('Segoe UI',size,'bold'),spacing1=5,spacing3=3)
        self.feed.tag_configure('gap',spacing3=8)
        preview_pane=tk.Frame(main_area,bg=PANEL,width=370,padx=12,pady=10)
        preview_pane.pack(side='right',fill='y',padx=(10,0))
        preview_pane.pack_propagate(False)
        phead=tk.Frame(preview_pane,bg=PANEL);phead.pack(fill='x')
        label(phead,'Latest camera view',11,WHITE,True).pack(side='left')
        clr=tk.Button(phead,text='Clear',command=b.clear_preview,font=('Segoe UI',9,'bold'),bg=LINE,fg=WHITE,activebackground=BLUE,activeforeground=BG,padx=8,pady=2,relief='flat',bd=0,cursor='hand2')
        clr.pack(side='right')
        self.markers = tk.BooleanVar(value=True)
        tk.Checkbutton(phead, text='Markers', variable=self.markers,
                       command=self.refresh_markers, bg=PANEL, fg=WHITE, selectcolor=LINE,
                       activebackground=PANEL, activeforeground=MINT).pack(side='right')
        self.preview_badge=label(preview_pane,'Waiting for a photo',9,DIM,True);self.preview_badge.pack(fill='x',pady=(6,0))
        preview_box=tk.Frame(preview_pane,bg=BG,width=346,height=240);preview_box.pack(fill='x',pady=(8,8));preview_box.pack_propagate(False)
        self.preview_img=tk.Label(preview_box,bg=BG,fg=DIM,text='No photo yet.\nAsk Jibo to look at something.',font=('Segoe UI',10),justify='center')
        self.preview_img.pack(fill='both',expand=True)
        self.preview_reply=label(preview_pane,'',10,WHITE,False,wraplength=342,justify='left');self.preview_reply.pack(fill='x',pady=(2,4))
        self.preview_note=label(preview_pane,'In-memory only · never saved to disk',9,DIM,False,wraplength=342,justify='left');self.preview_note.pack(side='bottom',fill='x')
        foot=tk.Frame(box,bg=BG);foot.pack(fill='x',pady=(10,0))
        actions=tk.Frame(foot,bg=BG);actions.pack(side='right')
        button(actions,'Hide',root.withdraw)
        button(actions,'Quit relay',self.quit)
        label(foot,'Encrypted text · 7 days. Closing hides this window. Reopen from the desktop.',9,DIM).pack(side='left')
        self.tick()
    def quit(self):
        if messagebox.askyesno('Stop Jibo relay?', 'Jibo chat will be unavailable until you reopen this app. Ollama will stay running.'):
            self.root.destroy()
    def pause(self):
        with b.LOCK:
            b.STATUS['logging']=not b.STATUS['logging']
            self.toggle.config(text='Pause logging' if b.STATUS['logging'] else 'Resume logging')
    def watch(self): self.wait=time.time()
    def render(self):
        f=self.feed; pos=f.yview()[0]
        f.configure(state='normal');f.delete('1.0','end')
        times=[r['elapsed'] for r in self.rows]
        self.metrics.config(text=('%s calls   ·   %.2fs median   ·   %.2fs slowest'%(len(times),statistics.median(times),max(times))) if times else 'No calls yet')
        for r in self.rows:
            warn=r.get('flags') or r['status']!='200' or r['elapsed']>=8 or (r['note'] and not r['note'].startswith(('Estimated','LOOK sent','Live weather','Google Calendar','Saved memory','Clipboard','Captured PC screen'))) or ('BYE' in r['answer'].splitlines() and r['route']!='Goodbye')
            if self.filter.get() and not warn:continue
            f.insert('end',meta(r)+'\n','warn' if warn else 'meta')
            f.insert('end','JIBO HEARD    ','user');f.insert('end',(r['heard'] or '(no user text)')+'\n')
            f.insert('end','REPLY              ','bot');f.insert('end',(r['answer'] or '(no text)')+'\n')
            if r.get('handoff'):f.insert('end',r['handoff']+' - skill handoff ends chat\n','meta')
            for reason in r.get('flags',[]):f.insert('end',reason+'\n','warn')
            if r.get('flags') and r.get('original'):f.insert('end','Original model output (not sent as written): '+r['original']+'\n','meta')
            if r.get('calls'):f.insert('end','Tools requested · '+', '.join(r['calls'])+'\n','meta')
            if 'BYE' in r['answer'].splitlines() and r['route']!='Goodbye':f.insert('end','BYE returned · Jibo may end this conversation\n','warn')
            if r.get('fallback'):f.insert('end','Fallback sent · '+r['fallback']+'\n','warn')
            if r['note']:f.insert('end',r['note']+'\n','warn' if warn else 'meta')
            f.insert('end','\n','gap')
        if not f.get('1.0','end').strip():
            f.insert('end','No matching issues.' if self.filter.get() else 'Ready for the first conversation\n','bot')
            if not self.filter.get(): f.insert('end','Say “Hey Jibo, let’s chat.” Then ask a question. Requests routed through this app will appear here.\n\nThe transcript shows the user text sent to the AI. It cannot confirm what Jibo heard before recognition or what he spoke aloud.','meta')
        f.configure(state='disabled')
        if pos>.025:f.yview_moveto(pos)
    def refresh_markers(self):
        self.preview_version = -1

    def render_preview(self,preview):
        raw=preview.get('image_bytes')
        if not raw:
            self._preview_tk=None
            self.preview_img.config(image='',text='No photo yet.\nAsk Jibo to look at something.')
            self.preview_badge.config(text='Waiting for a photo',fg=DIM)
            self.preview_reply.config(text='')
            self.preview_note.config(text='In-memory only · never saved to disk')
            return
        try:
            with Image.open(io.BytesIO(raw)) as src:
                im=ImageOps.exif_transpose(src).convert('RGB')
            im.thumbnail((346,240),Image.Resampling.LANCZOS)
            draw=ImageDraw.Draw(im)
            pw,ph=im.size
            tip_map={4:0,8:1,12:2,16:3,20:4}
            hands = preview.get('hands', []) if self.markers.get() else []
            for hand in hands:
                st=hand.get('status','ok')
                col=MINT if st=='ok' else GOLD
                bx=hand.get('box')
                if bx and len(bx)==4:
                    x0,y0,x1,y1=bx[0]*pw,bx[1]*ph,bx[2]*pw,bx[3]*ph
                    draw.rectangle((x0,y0,x1,y1),outline=col,width=2)
                    tag=(f"{hand['fingers']} fingers" if hand.get('fingers') is not None else st.replace('_',' '))
                    ty=max(0,y0-14)
                    draw.rectangle((x0,ty,min(pw,x0+len(tag)*6+6),ty+13),fill=BG)
                    draw.text((x0+3,ty+1),tag,fill=col)
                pts=hand.get('points') or []
                if len(pts)==21:
                    px=[(p[0]*pw,p[1]*ph) for p in pts]
                    for a,c in h_mod.HAND_CONNECTIONS:
                        draw.line((px[a],px[c]),fill=col,width=2)
                    ext=hand.get('extended') or [False]*5
                    for i,(x,y) in enumerate(px):
                        if i in tip_map:
                            r=4
                            fill=MINT if ext[tip_map[i]] else RED
                        else:
                            r=2.5
                            fill=WHITE
                        draw.ellipse((x-r,y-r,x+r,y+r),fill=fill,outline=BG)
            self._preview_tk=ImageTk.PhotoImage(im)
            self.preview_img.config(image=self._preview_tk,text='')
        except Exception as e:
            self._preview_tk=None
            self.preview_img.config(image='',text='Preview error: '+type(e).__name__)
        sz=preview.get('size')
        res=f'{sz[0]}×{sz[1]}' if sz else ''
        stamp=clock(preview['stamp']) if preview.get('stamp') else ''
        route=preview.get('route') or 'Photo'
        reason=preview.get('reason') or ''
        variant=preview.get('variant') or ''
        cnt=preview.get('count')
        if route=='Finger count':
            if cnt is not None:
                badge=f"{cnt} finger{'s' if cnt!=1 else ''}"+(f" · {variant}" if variant else '')
                bcol=MINT
            elif reason:
                badge=f"Unclear ({reason.replace('_',' ')})"
                bcol=GOLD
            else:
                badge='Analyzing hand…'
                bcol=BLUE
        elif route=='PC screen':
            badge='PC screen'
            bcol=BLUE
        else:
            badge='Vision photo'
            bcol=BLUE
        parts=[p for p in (preview.get('source'),stamp,res,badge) if p]
        self.preview_badge.config(wraplength=340, justify='left')
        self.preview_badge.config(text='  ·  '.join(parts),fg=bcol)
        ans=preview.get('answer') or ''
        self.preview_reply.config(text=('Reply: '+ans) if ans else 'Waiting for reply…')
        details=[]
        if preview.get('same_frame'):
            details.append('Identical to previous photo')
        if variant and variant!='none': details.append(variant)
        if preview.get('heard'): details.append('asked: "'+preview['heard'][:60]+'"')
        details.append('in-memory only · never saved to disk')
        self.preview_note.config(text=' · '.join(details))
    def tick(self):
        self.root.after(500,self.tick)
        if win32event.WaitForSingleObject(wake,0)==0:
            self.root.deiconify();self.root.lift();self.root.focus_force()
            if stats['ollama']=='Offline':worker(ping_models)
        if win32event.WaitForSingleObject(boot_all_ev,0)==0:
            start_all()
        now=time.time()
        with b.LOCK:
            status=b.STATUS.copy(); active=[a.copy() for a in b.ACTIVE.values()]
            pver=b.PREVIEW['version']
            preview=b.PREVIEW.copy() if pver!=self.preview_version else None
        if preview is not None:
            self.preview_version=pver
            self.render_preview(preview)
        if self.version!=status['version'] or now>self.cleanup:
            self.rows=b.recent();self.version=status['version'];self.cleanup=now+300;self.render()
        for k,(value,sub) in self.tiles.items():
            v=stats[k];value.config(text=v,fg=MINT if v in ('Online','Ready','Healthy') or v.startswith('v') else GOLD)
            if k=='ollama':sub.config(text=stats['gpu'] or 'Local inference')
        if now>self.tool_check:
            cfg=jtools.load_settings()
            w_tag='Weather '+(cfg.get('resolved_place') or cfg.get('location') or 'set city in Setup')
            c_tag='Calendar '+('linked' if cfg.get('ical_url') else 'unlinked')
            m_tag=f"Memories {len(jtools.list_memories(limit=100))}"
            self.tool_tags=(w_tag,c_tag,m_tag)
            self.tool_check=now+5
        self.info.config(text='     •     '.join(filter(None,[stats['models'],'Hands '+stats['vision'],*self.tool_tags,stats['warm'],stats['docker_op'],stats['robot_op'],stats['test'],status['error']])))
        last=status['last'] or (self.rows[0]['stamp'] if self.rows else 0)
        msg='Last request '+age(now-last)+' ago' if last else 'Waiting for Jibo'
        note='Request activity only. The microphone and spoken playback cannot be confirmed here.'
        color=BLUE
        if active:
            elapsed=now-active[0]['stamp']
            msg=active[0]['route']+' in progress  ·  '+age(elapsed)
            if elapsed>=8: color=GOLD;note='Slow response. Jibo may give up before the model finishes.'
        elif self.wait:
            if status['last']>=self.wait:
                msg='Request completed · '+status['last_event'];self.wait=0
            elif now-self.wait<25:
                msg='Waiting for a request · '+age(now-self.wait);note='Say “Hey Jibo, let’s chat” and ask a question.'
            else:
                msg='No request reached the relay in 25 seconds';color=GOLD
                note='Check Agent Mode, Wi-Fi and the Hub. This alone cannot tell whether the microphone stopped.'
        elif status['logging'] and self.rows and self.rows[0]['answer'].strip()=='LOOK' and now-last<90:
            msg='Waiting for the camera · '+age(now-last)
            note='A fresh photo was requested. Hold your hand still until the shutter sounds.'
            if now-last>=12:
                msg='Camera request · no photo received yet';color=GOLD
                note='The AI has no new image to count. Check for a shutter sound and start a new chat if needed.'
        elif self.rows and self.rows[0]['status']!='200':
            msg+='   /   '+self.rows[0]['status'];color=GOLD
        if not status['logging']:msg='Logging paused   /   '+msg
        self.status.config(text=msg,fg=color);self.detail.config(text=note)

    def reboot_jibo(self):
        if not messagebox.askyesno(
            'Reboot Jibo?',
            f'Send a reboot command to Jibo ({b.ROBOT}) over SSH?\n\n'
            'This works even when his screen or BEacon (:8123) is blank. He takes about 60–90 seconds to restart.'
        ):
            return
        stats['robot']='Rebooting…'
        stats['robot_op']='Sending SSH reboot…'
        stats['reboot_until']=time.time()+105
        def job():
            try:
                jtools.reboot_jibo(b.ROBOT)
                stats['robot']='Rebooting…'
                stats['robot_op']='Rebooting Jibo (~60–90s)…'
            except Exception as e:
                stats['reboot_until']=0
                stats['robot_op']='Reboot failed · '+str(e)[:65]
        worker(job)

    def open_setup(self):
        if self.setup_win and self.setup_win.winfo_exists():
            self.setup_win.deiconify();self.setup_win.lift();self.setup_win.focus_force()
            return
        w=tk.Toplevel(self.root);w.title('Jibo Reborn  |  Setup & Personal Memory')
        w.configure(bg=BG);w.geometry('680x590');w.minsize(580,520)
        if (HERE/'Jibo.ico').exists():w.iconbitmap(str(HERE/'Jibo.ico'))
        self.setup_win=w
        cfg=jtools.load_settings()
        if not cfg.get('location'):
            beacon_loc=jtools.pull_beacon_location(b.ROBOT)
            if beacon_loc: cfg['location']=beacon_loc
        pad=tk.Frame(w,bg=BG,padx=20,pady=14);pad.pack(fill='both',expand=True)
        label(pad,'Weather, Google Calendar & Owner Profile',13,WHITE,True).pack(anchor='w')
        label(pad,'Stored encrypted on this PC only (never saved in Git) and optionally synced to Jibo BEacon.',9,DIM).pack(anchor='w',pady=(0,8))
        form=tk.Frame(pad,bg=PANEL,padx=14,pady=12);form.pack(fill='x')
        form.columnconfigure(1,weight=1)
        label(form,'Your name:',10,WHITE,True).grid(row=0,column=0,sticky='w',pady=4,padx=(0,10))
        name_var=tk.StringVar(value=cfg.get('owner_name') or 'Domenick')
        tk.Entry(form,textvariable=name_var,bg=BG,fg=WHITE,insertbackground=WHITE,relief='flat',font=('Segoe UI',10)).grid(row=0,column=1,sticky='ew',pady=4,ipady=4)
        label(form,'Home City, ST or ZIP:',10,WHITE,True).grid(row=1,column=0,sticky='w',pady=4,padx=(0,10))
        loc_var=tk.StringVar(value=cfg.get('location') or '')
        tk.Entry(form,textvariable=loc_var,bg=BG,fg=WHITE,insertbackground=WHITE,relief='flat',font=('Segoe UI',10)).grid(row=1,column=1,sticky='ew',pady=4,ipady=4)
        label(form,'Google Calendar iCal:',10,WHITE,True).grid(row=2,column=0,sticky='w',pady=4,padx=(0,10))
        cal_row=tk.Frame(form,bg=PANEL);cal_row.grid(row=2,column=1,sticky='ew',pady=4)
        cal_var=tk.StringVar(value=cfg.get('ical_url') or '')
        cal_entry=tk.Entry(cal_row,textvariable=cal_var,show='•',bg=BG,fg=WHITE,insertbackground=WHITE,relief='flat',font=('Segoe UI',10))
        cal_entry.pack(side='left',fill='x',expand=True,ipady=4)
        show_var=tk.BooleanVar(value=False)
        tk.Checkbutton(cal_row,text='Show',variable=show_var,command=lambda:cal_entry.config(show='' if show_var.get() else '•'),bg=PANEL,fg=DIM,selectcolor=LINE,activebackground=PANEL,activeforeground=MINT,font=('Segoe UI',9)).pack(side='left',padx=(8,0))
        label(form,'Tip: Google Calendar → Settings → pick calendar → Integrate calendar → copy "Secret address in iCal format".',8,DIM,False,wraplength=600,justify='left').grid(row=3,column=0,columnspan=2,sticky='w',pady=(2,4))
        label(form,'Jibo SSH password:',10,WHITE,True).grid(row=4,column=0,sticky='w',pady=4,padx=(0,10))
        ssh_row=tk.Frame(form,bg=PANEL);ssh_row.grid(row=4,column=1,sticky='ew',pady=4)
        ssh_var=tk.StringVar(value=cfg.get('ssh_password') or '')
        tk.Entry(ssh_row,textvariable=ssh_var,show='•',bg=BG,fg=WHITE,insertbackground=WHITE,relief='flat',font=('Segoe UI',10),width=22).pack(side='left',ipady=4)
        label(ssh_row,'  (leave blank for standard "jibo" password)',8,DIM).pack(side='left',padx=6)
        btn_row=tk.Frame(form,bg=PANEL);btn_row.grid(row=5,column=0,columnspan=2,sticky='w',pady=(4,2))
        sync_status=label(form,'',9,MINT,False,wraplength=600,justify='left')
        sync_status.grid(row=6,column=0,columnspan=2,sticky='w',pady=(4,0))
        def do_save(sync_jibo=True):
            owner=name_var.get().strip() or 'Domenick'
            loc=loc_var.get().strip()
            cal=cal_var.get().strip()
            ssh_pwd=ssh_var.get().strip()
            sync_status.config(text='Saving & testing…',fg=BLUE)
            def job():
                notes=[]
                updates={'owner_name':owner,'location':loc,'ical_url':cal,'ssh_password':ssh_pwd}
                if loc:
                    try:
                        lat,lon,place=jtools.geocode_location(loc)
                        updates.update(lat=lat,lon=lon,resolved_place=place)
                        notes.append('Location: '+place)
                    except Exception as e:
                        notes.append('Geocode error: '+str(e)[:45])
                jtools.save_settings(updates)
                if loc:
                    w_sum,w_note,_=jtools.fetch_weather_context(b.ROBOT)
                    notes.append(w_sum or w_note)
                if cal:
                    _,c_note,_=jtools.fetch_calendar_context()
                    notes.append(c_note)
                if sync_jibo and (loc or cal):
                    try:
                        notes.append(jtools.sync_to_beacon(b.ROBOT,loc,cal))
                    except Exception as e:
                        notes.append('BEacon sync: '+str(e)[:50])
                msg='  ·  '.join(notes) if notes else 'Saved.'
                self.tool_check=0
                w.after(0,lambda:sync_status.config(text=msg,fg=MINT if 'error' not in msg.lower() and 'failed' not in msg.lower() else GOLD))
            worker(job)
        button(btn_row,'Save & Sync to Jibo',lambda:do_save(True),True)
        button(btn_row,'Save on PC only',lambda:do_save(False))

        label(pad,'Persistent Personal Memories',13,WHITE,True).pack(anchor='w',pady=(14,2))
        label(pad,'Say "Hey Jibo, remember that…" in Agent Mode or add facts below.',9,DIM).pack(anchor='w',pady=(0,6))
        mem_panel=tk.Frame(pad,bg=PANEL,padx=14,pady=10);mem_panel.pack(fill='both',expand=True)
        add_row=tk.Frame(mem_panel,bg=PANEL);add_row.pack(fill='x',pady=(0,8))
        mem_var=tk.StringVar()
        mem_entry=tk.Entry(add_row,textvariable=mem_var,bg=BG,fg=WHITE,insertbackground=WHITE,relief='flat',font=('Segoe UI',10))
        mem_entry.pack(side='left',fill='x',expand=True,ipady=4,padx=(0,8))
        list_frame=tk.Frame(mem_panel,bg=BG);list_frame.pack(fill='both',expand=True)
        mscroll=ttk.Scrollbar(list_frame);mscroll.pack(side='right',fill='y')
        mlist=tk.Listbox(list_frame,bg=BG,fg=WHITE,selectbackground='#226798',bd=0,highlightthickness=0,font=('Segoe UI',10),yscrollcommand=mscroll.set)
        mscroll.config(command=mlist.yview);mlist.pack(fill='both',expand=True,padx=6,pady=6)
        mem_ids=[]
        def refresh_mems():
            self.tool_check=0
            mem_ids.clear();mlist.delete(0,'end')
            for item in jtools.list_memories(limit=100):
                mem_ids.append(item['id'])
                d=time.strftime('%b %d',time.localtime(item['stamp']))
                mlist.insert('end',f"[{d} · {item['source']}]  {item['fact']}")
        def add_mem(*_):
            txt=mem_var.get().strip()
            if txt:
                jtools.add_memory(txt,source='dashboard')
                mem_var.set('');refresh_mems()
        def del_mem():
            sel=mlist.curselection()
            if sel and sel[0]<len(mem_ids):
                jtools.delete_memory(mem_ids[sel[0]]);refresh_mems()
        mem_entry.bind('<Return>',add_mem)
        button(add_row,'Add memory',add_mem,True)
        button(add_row,'Delete selected',del_mem)
        refresh_mems()

if __name__=='__main__':
    want_boot_all='--boot-all' in sys.argv
    wake=win32event.CreateEvent(None,False,False,'Local\\JiboRebornWakeV1')
    boot_all_ev=win32event.CreateEvent(None,False,False,'Local\\JiboRebornBootAllV1')
    mutex=win32event.CreateMutex(None,False,'Local\\JiboRebornDashboardV1')
    if win32api.GetLastError()==183:
        win32event.SetEvent(wake)
        if want_boot_all: win32event.SetEvent(boot_all_ev)
        sys.exit()
    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(1)
        root=tk.Tk()
        app=Dashboard(root)
        boot_fns=(serve,ping_models,check,hands,start_docker) if want_boot_all else (serve,ping_models,check,hands)
        for fn in boot_fns:worker(fn)
        root.mainloop()
    except Exception as e:
        ctypes.windll.user32.MessageBoxW(0,'Dashboard startup failed: '+type(e).__name__+' '+str(e)[:200],'Jibo Reborn',16)
        raise

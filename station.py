"""Read-only check of one known robot. Simulation is restricted to a separate local preview."""
import datetime, hashlib, http.client, json, os, subprocess, sys, threading, queue, zipfile
from pathlib import Path
import tkinter as tk

HOME=Path(__file__).resolve().parent
WORK=HOME.parents[1]/'work'
SRC=WORK/'upstream/OpenJibo'
NODE=SRC/'src/Jibo.Cloud/node'
RECORD=HOME.parent/'Jibo-device-record.zip'
RECEIPT='729626ef349fcccf10d8de884cad6ef171f6b83a2d4c5913dbc06025eb28e1f2'
REPORT=HOME/'Latest check.txt'
IP='192.168.1.128'
MAC='f0-c7-7f-91-f9-55'
MODEL='qwen3:4b-instruct'
LAB='http://127.0.0.1:8109'
def command(args,timeout=15):
    p=subprocess.run(list(map(str,args)),capture_output=True,encoding='utf8',errors='replace',
                     timeout=timeout,creationflags=subprocess.CREATE_NO_WINDOW,cwd=WORK)
    if p.returncode: raise RuntimeError('Local command failed')
    return p.stdout.strip()

def local(port,path,body=None):
    conn=http.client.HTTPConnection('127.0.0.1',port,timeout=80 if body else 4)
    try:
        conn.request('POST' if body else 'GET',path,json.dumps(body) if body else None,{'Content-Type':'application/json'})
        res=conn.getresponse()
        if res.status!=200: raise RuntimeError('Service did not return success')
        return json.loads(res.read(1024*1024))
    finally:conn.close()

def verify(path=RECORD):
    if path.stat().st_size>2_000_000 or hashlib.sha256(path.read_bytes()).hexdigest()!=RECEIPT:
        raise ValueError('Record changed')
    with zipfile.ZipFile(path) as z:
        if set(z.namelist())!={'SHA256SUMS.txt','About.png','Read me.txt'}: raise ValueError('Wrong contents')
        verified=set()
        for line in z.read('SHA256SUMS.txt').decode().splitlines():
            digest,name=line.split('  ',1)
            if hashlib.sha256(z.read(name)).hexdigest()!=digest.lower():raise ValueError('Checksum mismatch')
            verified.add(name)
        if verified!={'About.png','Read me.txt'}: raise ValueError('Missing receipt')
    return 'Verified','About photo and notes match the original checksums. No restorable firmware.'

def device():
    # Windows Ping.Status is language independent. Never try other addresses.
    script=f"""$ErrorActionPreference='Stop'
$ping=[Net.NetworkInformation.Ping]::new().Send('{IP}',1600)
$entry=Get-NetNeighbor -IPAddress '{IP}' -AddressFamily IPv4 -ErrorAction SilentlyContinue
if($ping.Status -eq 'Success' -and $entry.LinkLayerAddress -contains '{MAC}'){{$ping.RoundtripTime}}
elseif($ping.Status -eq 'Success'){{'unknown'}}else{{'silent'}}"""
    result=command(['powershell.exe','-NoProfile','-NonInteractive','-Command',script])
    if result.isdigit():return 'Reachable',f'{IP}  /  {result} ms  /  Saved MAC matches. No pairing confirmed.'
    if result=='unknown':return 'Unverified','Address responded but identity could not be confirmed. Check Wi-Fi details.'
    return 'No reply','Check power and compare the IP in Settings > Wi-Fi. No other address was tried.'

def service():
    if local(8099,'/health').get('ok') is not True:raise RuntimeError()
    binding=command(['docker','port','openjibo-local-api-1','8080/tcp'])
    if binding!='127.0.0.1:8099':return 'Review','Unexpected Docker port mapping. No settings changed.'
    return 'Healthy','127.0.0.1:8099   /   Accessible from this PC only.'

def backend():
    installed={entry['name'] for entry in local(11434,'/api/tags')['models']}
    if MODEL not in installed:return 'Missing','Qwen3 4B Instruct is missing from Ollama.'
    spec=command(['docker','exec','openjibo-local-api-1','printenv','OPENJIBO_SEARCH_BACKEND'])
    if spec!=f'Ollama!http://host.docker.internal:11434!{MODEL}':return 'Review','OpenJibo has a different search backend.'
    return 'Configured','Qwen3 4B Instruct installed and selected in OpenJibo.'

def life(action,lab=False):
    name,port=('openjibo-rehearsal',8109) if lab else ('openjibo-local',8099)
    result=command([WORK/'voice/Scripts/python.exe','-I','-B',SRC/'scripts/cloud/launch-published-starter.py',
        '--directory',WORK/name,'--project',name,'--port',port,'--'+action],180)
    return json.loads(result)

def simulate(update):
    update('Lab','Starting','Checking the separate Docker project on port 8109.')
    state=life('status',True)
    if state['project']!='openjibo-rehearsal' or state['port']!=8109:raise ValueError('Unexpected lab')
    try:
        if state['stopped']: life('resume',True)
        if command(['docker','port','openjibo-rehearsal-api-1','8080/tcp'])!='127.0.0.1:8109':raise ValueError('Unexpected binding')
        if not local(8109,'/health').get('ok'):raise ValueError('Lab unavailable')
        update('Lab','Running','Isolated preview on localhost. No robot ID, audio or settings copied.')
        update('Connections','Testing','Opening three synthetic channels using the upstream test client.')
        raw=command(['node',NODE/'invoke-jetstream-compatibility-probe.mjs','--entrypoint-url',LAB,
            '--mode','authenticated','--robots','1','--device-prefix','reborn-simulation','--skip-turn'],45)
        test=json.loads(raw[raw.index('{'):])
        peer=test['authenticated'][0]
        if not all(peer.get(k) is True for k in ('listenConnected','notificationConnected','proactiveConnected')):
            raise ValueError('Incomplete simulation')
        update('Connections','Passed','Synthetic robot connected to listening, notification and proactive channels.')
        update('Speech','Testing','Sending two generated recordings of “What is the cloud version?”')
        result=json.loads(command(['node',NODE/'invoke-real-audio-probe.mjs','--base-url',LAB,'--audio',WORK/'version.ogg',
             '--robot-id','speech-acceptance-reborn','--turns','2','--timeout-ms','60000'],70))
        turns=result['turns']
        if len(turns)!=2 or not all(t['phraseMatched'] and t['cloudInstruction'] and 'EOS' in t['replyTypes'] for t in turns):
            raise ValueError('Incomplete speech test')
        timing=' and '.join(f"{t['durationMs']/1000:.2f} s" for t in turns)
        update('Speech','Passed',f'Two transcriptions and two speech instructions in {timing}.')
        update('Local AI','Testing','Testing Ollama separately from the OpenJibo speech command.')
        reply=local(11434,'/api/generate',dict(model=MODEL,prompt='Capital of Canada? One word.',think=False,
                             stream=False,options=dict(num_predict=16,temperature=0)))['response']
        if 'ottawa' not in reply.lower():raise ValueError('Model answer not confirmed')
        update('Local AI','Passed','Qwen answered Ottawa. This was a separate direct model check.')
    finally:
        if state['stopped']:
            try:
                if not life('stop',True)['stopped']:raise RuntimeError()
                update('Lab','Stopped','Rehearsal finished. Test data stays in its own Docker volume.')
            except Exception:
                update('Lab','Review','Could not confirm shutdown of openjibo-rehearsal in Docker Desktop.')
                raise

CHECKS=[('Jibo Wi-Fi',device,'Could not verify the IP and MAC. Check the Wi-Fi screen.'),
        ('OpenJibo',service,'Start Docker Desktop and resume OpenJibo, then check again.'),
        ('AI backend',backend,'Check Ollama and the OpenJibo container. No settings changed.'),
        ('Device record',verify,'Archive missing or changed. Original checksum was not replaced.')]
TESTS=['Lab','Connections','Speech','Local AI']
GOOD={'Reachable','Healthy','Configured','Verified','Passed'}
def stamp():return datetime.datetime.now().astimezone().strftime('%Y-%m-%d %H:%M:%S %Z')
def inspect(update):
    for label,fn,error in CHECKS:
        try:result=fn()
        except Exception:result=('Unverified',error)
        update(label,*result)

def save_report(rows,started):
    lines=['JIBO REBORN    /    Local check',started,'',
           'Physical robot   •   Stock 2.0.0 as shown in the previous About photo.',
           'No physical enrollment verified. No robot settings changed.',
           'A verified device record is not a firmware or user-data backup.','']
    for k,(state,detail) in rows.items():
        if k=='Lab':lines.extend(['','Separate simulation   /   OpenJibo preview on localhost 8109'])
        lines.extend([k+'   —   '+state,detail,''])
    lines+=['The test uses synthetic identities only. It does not perform Wi-Fi provisioning,',
            'an update, physical pairing, microphone capture, motion or speaker playback.',
            'OpenJibo device status   https://openjibo.com/downloads.html']
    REPORT.write_text('\n'.join(lines),encoding='utf8')

BG='#0b1722'; CARD='#142736'; FG='#f3f7fa'; MID='#b1c8d5'; GREEN='#76e8c4'; AMBER='#ffc888'
class Station:
    def __init__(self,r):
        self.r=r;self.q=queue.Queue();self.busy=False;self.rows={};self.widgets={};self.buttons=[]
        r.title('Jibo Reborn   /   Robot and server')
        r.configure(bg=BG);r.geometry('1000x735');r.minsize(860,600)
        def text(f,s,size=10,fg=FG,bold=False):
            return tk.Label(f,text=s,font=('Segoe UI',size,'bold' if bold else 'normal'),fg=fg,bg=f['bg'],anchor='w')
        def btn(f,s,fn,main=False,lock=True):
            b=tk.Button(f,text=s,command=fn,relief='flat',bd=0,padx=13,pady=7,cursor='hand2',
                        bg=GREEN if main else '#284456',fg=BG if main else FG,font=('Segoe UI',10,'bold'))
            b.pack(side='left',padx=(0,8))
            if lock:self.buttons.append(b)
        header=tk.Frame(r,bg=BG);header.pack(fill='x',padx=24,pady=(15,8))
        text(header,'Jibo Reborn',21,FG,True).pack(side='left')
        text(header,'    /    Stock 2.0.0',11,MID).pack(side='left')
        text(header,'PHYSICAL ROBOT UNPAIRED',10,AMBER,True).pack(side='right')
        btn(header,'Conversation simulator',lambda:subprocess.Popen(
            [WORK/'voice/Scripts/pythonw.exe','-B','-X','utf8',HOME/'simulator.py'],cwd=HOME),True,False)
        btn(header,'Enrollment lab',lambda:subprocess.Popen(
            [Path(sys.base_prefix)/'pythonw.exe','-B','-X','utf8',HOME/'enrollment.py'],cwd=HOME),False,False)
        note=tk.Frame(r,bg='#233343',padx=14,pady=9);note.pack(fill='x',padx=24)
        text(note,'Keep Jibo in normal mode',11,AMBER,True).pack(fill='x')
        msg=text(note,'The experimental wireless setup is for first-time setup. No verified route preserves this activated robot. A successful rehearsal does not change that.',10,FG)
        msg.configure(wraplength=780,justify='left');msg.pack(fill='x')
        bottom=tk.Frame(r,bg=BG);bottom.pack(side='bottom',fill='x',padx=24,pady=(5,14))
        self.info=text(bottom,'',10,MID);self.info.pack(fill='x',pady=(0,7))
        btn(bottom,'Refresh',lambda:self.go('refresh'))
        btn(bottom,'Run rehearsal',lambda:self.go('test'),True)
        btn(bottom,'PC companion',self.companion,lock=False)
        btn(bottom,'Voice display',lambda:subprocess.Popen(
            [WORK/'voice/Scripts/pythonw.exe','-B','-X','utf8',HOME/'speech_screen.py'],cwd=HOME),False,False)
        btn(bottom,'Latest report',self.report,lock=False)
        btn(bottom,'Server controls',self.controls)
        canvas=tk.Canvas(r,bg=BG,highlightthickness=0)
        scroll=tk.Scrollbar(r,command=canvas.yview);scroll.pack(side='right',fill='y')
        canvas.configure(yscrollcommand=scroll.set);canvas.pack(fill='both',expand=True,padx=(24,7))
        board=tk.Frame(canvas,bg=BG);inner=canvas.create_window(0,0,anchor='nw',window=board)
        canvas.bind('<Configure>',lambda e:canvas.itemconfigure(inner,width=e.width))
        board.bind('<Configure>',lambda e:canvas.configure(scrollregion=canvas.bbox('all')))
        r.bind('<MouseWheel>',lambda e:canvas.yview_scroll(-int(e.delta/120),'units'))
        for title,keys in [('01    Device and server',[c[0] for c in CHECKS]),('02    Simulated robot only',TESTS)]:
            section=text(board,title,11,MID,True)
            section.pack(fill='x',pady=(12,6))
            if keys==TESTS:self.section=section
            for k in keys:
                row=tk.Frame(board,bg=CARD,padx=12,pady=7);row.pack(fill='x',pady=(0,2))
                name=text(row,k,10,FG,True);name.config(width=16);name.pack(side='left')
                state=text(row,'',10,MID,True);state.config(width=13);state.pack(side='left')
                detail=text(row,'',10,MID);detail.config(justify='left',wraplength=600);detail.pack(side='left',fill='x',expand=True)
                detail.bind('<Configure>',lambda e:e.widget.configure(wraplength=max(180,e.width-6)))
                self.widgets[k]=(state,detail)
                self.setrow(k,'Idle','Run rehearsal to test this stage.' if k in TESTS else 'Waiting for check.')
        try:
            last=REPORT.read_text(encoding='utf8').splitlines()
            saved={}
            for key in TESTS:
                i=next(i for i,line in enumerate(last) if line.startswith(key+'   —   '))
                saved[key]=(last[i].split('   —   ')[1],last[i+1])
            for key,values in saved.items():self.setrow(key,*values)
            self.section.config(text='02    Last simulation    /    '+last[1])
        except (OSError,ValueError,StopIteration,IndexError):pass
        r.protocol('WM_DELETE_WINDOW',self.close)
        self.tick();self.go('refresh')
    def close(self):
        if self.busy:self.info.config(text='Please let the current check finish before closing.')
        else:self.r.destroy()
    def setrow(self,k,s,d):
        self.rows[k]=(s,d)
        a,b=self.widgets[k]
        a.config(text=s,fg=GREEN if s in GOOD else MID if s in ('Idle','Stopped','Checking') else AMBER)
        b.config(text=d)
    def companion(self):
        subprocess.Popen([WORK/'voice/Scripts/pythonw.exe','-B','-X','utf8',HOME/'desk.py'],cwd=HOME)
    def report(self):
        if REPORT.exists():os.startfile(REPORT)
        else:self.info.config(text='Run a rehearsal to create a report.')
    def controls(self):
        top=tk.Toplevel(self.r);top.title('Local server controls');top.configure(bg=BG)
        tk.Label(top,text='OpenJibo  /  127.0.0.1:8099',font=('Segoe UI',12,'bold'),bg=BG,fg=FG).pack(padx=25,pady=12)
        tk.Label(top,text='Only the main preview and its database change state.\nDocker Desktop must be running. Jibo is untouched.',bg=BG,fg=MID).pack(padx=24,pady=8)
        for action in ['resume','stop']:
            tk.Button(top,text=action.title()+' OpenJibo',command=lambda a=action:(top.destroy(),self.go(a)),bg=CARD,fg=FG,pady=6,relief='flat').pack(fill='x',padx=20,pady=6)
        top.transient(self.r);top.grab_set()
    def go(self,mode):
        if self.busy:return
        self.busy=True
        for b in self.buttons:b.config(state='disabled')
        for k,_,_ in CHECKS:self.setrow(k,'Checking','Reading current state…')
        if mode=='test':
            self.section.config(text='02    Simulation in progress    /    No changes to the robot')
            for k in TESTS:self.setrow(k,'Idle','Waiting for the previous stage.')
        self.info.config(text='Working locally…  /  '+mode)
        def job():
            started=stamp()
            def update(*args):self.q.put(args)
            msg='Updated'
            try:
                if mode in ('stop','resume'):life(mode)
                inspect(update)
                if mode=='test':
                    simulate(update)
                    msg='Rehearsal passed   /   No physical pairing'
            except Exception:
                msg='Check incomplete. Verify Docker Desktop and Ollama, then retry.'
            finally:self.q.put((None,mode,(msg,started)))
        threading.Thread(target=job,daemon=True).start()
    def tick(self):
        while not self.q.empty():
            k,s,d=self.q.get()
            if k:self.setrow(k,s,d);continue
            msg,started=d
            for key,(state,_) in list(self.rows.items()):
                if state in ('Checking','Testing','Starting','Running'):self.setrow(key,'Unverified','Check did not complete.')
                elif s=='test' and state=='Idle':self.setrow(key,'Skipped','Previous stage unavailable.')
            if s=='test':
                self.section.config(text='02    Last simulation    /    '+started)
                try:save_report(self.rows,started)
                except OSError:msg='Could not save the report. Close the open file and retry.'
            self.info.config(text=msg+'   /   '+started)
            self.busy=False
            for b in self.buttons:b.config(state='normal')
        self.r.after(80,self.tick)

if __name__=='__main__':
    root=tk.Tk(); Station(root);root.mainloop()

"""PC-only conversation engine. No physical device commands or enrollment."""
import array, collections, dataclasses, io, json, math, os, re, subprocess, tempfile, time, wave
from pathlib import Path
import desk
import lessons
import atexit, struct, threading

_speech_lock=threading.Lock()
_speech=None

@atexit.register
def close_speech():
    global _speech
    child,_speech=_speech,None
    if child is not None:
        if child.poll() is None:child.terminate()
        child.wait(timeout=4)
        child.stdin.close()
        child.stdout.close()

def sherpa_text(rate,data):
    global _speech
    with _speech_lock:
        work=desk.WORK
        if _speech is None or _speech.poll() is not None:
            close_speech()
            _speech=subprocess.Popen([work/'dotnet-local/dotnet.exe',
                work/'speech-check/bin/Release/net10.0/check.dll',
                work/'speech-data/sherpa-onnx-streaming-zipformer-en-2023-06-26'],
                stdin=subprocess.PIPE,stdout=subprocess.PIPE,stderr=subprocess.DEVNULL,
                creationflags=subprocess.CREATE_NO_WINDOW)
        child=_speech
        timer=threading.Timer(35,child.kill)
        timer.daemon=True
        timer.start()
        try:
            child.stdin.write(struct.pack('<II',rate,len(data))+data)
            child.stdin.flush()
            line=child.stdout.readline()
            if not line:raise RuntimeError('Sherpa stopped. Try Vosk or restart the simulator.')
            return line.decode('utf8').strip().lower()
        finally:timer.cancel()

HOME = Path(__file__).resolve().parent
CURL = 'curlimages/curl@sha256:d9b4541e214bcd85196d6e92e2753ac6d0ea699f0af5741f8c6cccbfcf00ef4b'
DEMO = ('Hello, my favorite color is green.',
        'What color did I just mention?',
        'Can you do a little dance?')

def wav_bytes(pcm, rate):
    buf = io.BytesIO()
    with wave.open(buf,'wb') as w:
        w.setparams((1,2,rate,0,'NONE','not compressed'))
        w.writeframes(pcm)
    return buf.getvalue()

def synth(text, voice='David'):
    # Render to a private temporary file to let Windows SAPI finish and close the WAV.
    with tempfile.TemporaryDirectory(dir=desk.WORK) as temp:
        path=Path(temp)/'voice.wav'
        v=desk.speaker(voice)
        out=desk.win32com.client.Dispatch('SAPI.SpFileStream')
        out.Format.Type=18
        out.Open(str(path),3,False)
        try:
            v.AudioOutputStream=out
            v.Speak(text,16)
        finally:
            out.Close()
            del v,out
        return path.read_bytes()

def whisper(wav):
    # Feed audio on stdin, no file mounts, no LAN listener or cloud service.
    env={k:v for k,v in os.environ.items() if k not in ('DOCKER_HOST','DOCKER_CONTEXT','DOCKER_TLS_VERIFY')}
    args=['docker','--context','desktop-linux','run','--pull=never','--rm','-i',
          '--network','container:openjibo-local-api-1',CURL,'-fsS','--max-time','27',
          '-F','file=@-;filename=speech.wav;type=audio/wav','-F','response_format=json',
          '-F','language=en','-F','beam_size=1','-F','best_of=1','-F','temperature_inc=0',
          'http://127.0.0.1:8090/inference']
    out=subprocess.run(args,input=wav,capture_output=True,timeout=36,check=True,
                       creationflags=subprocess.CREATE_NO_WINDOW,env=env)
    return json.loads(out.stdout)['text'].strip()

def mic_loop(device,halt,busy,emit,onset):
    """Segment continuous speech into individual questions. Ignore speaker playback."""
    rate=int(desk.sd.query_devices(device)['default_samplerate'])
    n=rate//20
    lead=collections.deque(maxlen=6)
    parts=[];quiet=hot=0;floor=80
    with desk.sd.RawInputStream(device=device,samplerate=rate,channels=1,dtype='int16',blocksize=n) as mic:
        while not halt.is_set():
            buf,_=mic.read(n)
            if halt.is_set():break
            if busy.is_set():
                parts=[];lead.clear();hot=quiet=0
                continue
            data=bytes(buf)
            level=math.sqrt(sum(x*x for x in array.array('h',data))/n)
            voiced=level>max(135,min(1700,3*floor))
            if not parts:
                lead.append(data)
                hot=hot+1 if voiced else 0
                if not voiced:floor=.95*floor+.05*level
                if hot>=2:
                    parts=list(lead);lead.clear();onset()
            else:
                parts.append(data)
                quiet=0 if voiced else quiet+1
                if quiet>=15 or len(parts)>=360:
                    if len(parts)>=21 and not halt.is_set():
                        emit(wav_bytes(b''.join(parts),rate))
                    parts=[];quiet=hot=0

def movement(text,reply=''):
    word=text.lower()
    if re.search(r"\b(stop|don't|do not|stay still)\b",word):return 'Still'
    for pat,move in [(r'\b(dance|dancing|boogie)\b','Dance'),(r'\b(shake|disagree)\b','Shake'),
                     (r'\bnod\b','Nod'),(r'\b(?:look|turn|face) (?:to (?:the )?)?(left|right)\b','Look'),
                     (r'\b(hi|hello|hey|good morning)\b','Greet')]:
        match=re.search(pat,word)
        if match:return match[1].title() if move=='Look' else move
    return 'Tilt' if '?' in reply else 'Nod'

@dataclasses.dataclass
class Turn:
    heard:str
    answer:str
    gesture:str
    source:str
    listen_s:float
    model_s:float
    audio:bytes

class Conversation:
    def __init__(self):
        self.history=[]
        self.asr=None
        try: self.settings=json.loads(desk.PREF.read_text('utf8'))
        except (OSError,ValueError): self.settings={}

    def recognize(self,wav,fast=False):
        text=''
        if fast=='sherpa':
            with wave.open(io.BytesIO(wav)) as w:
                rate=w.getframerate()
                if not 16000<=rate<=192000 or (w.getnchannels(),w.getsampwidth()) != (1,2):
                    raise ValueError('Sherpa requires mono PCM at 16 kHz or higher. Select Vosk for this input.')
                data=w.readframes(w.getnframes())
            text=sherpa_text(rate,data)
            if not text:raise ValueError('No clear speech. Try again.')
            return text[:600],'Sherpa local'
        if not fast:
            try: text=whisper(wav); source='OpenJibo Whisper'
            except (OSError,ValueError,KeyError,subprocess.SubprocessError):pass
        if not text:
            if self.asr is None:self.asr=desk.vosk.Model(str(desk.ASR))
            with wave.open(io.BytesIO(wav)) as w:
                rec=desk.vosk.KaldiRecognizer(self.asr,w.getframerate())
                rec.AcceptWaveform(w.readframes(w.getnframes()))
                text=json.loads(rec.FinalResult())['text'].strip()
            source='Vosk' if fast else 'Vosk fallback'
        if not text or re.fullmatch(r'\[.*?\]|\(.*?\)|[. ]+',text):
            raise ValueError('No clear speech. Try a quieter room or a different microphone.')
        return ' '.join(text.split())[:600],source

    def turn(self,value,model,voice,notify=lambda *a:None,fast=False):
        start=time.perf_counter()
        if isinstance(value,bytes):
            notify('Transcribing','')
            text,source=self.recognize(value,fast)
        else: text,source=value.strip()[:600],'Typed'
        if not text:raise ValueError('Enter a question.')
        t=time.perf_counter()
        notify('Thinking',text)
        pose=movement(text)
        persona=self.settings.get('persona',desk.DEFAULT)[:900]+(
            ' You are in a PC simulator with an animated avatar. The on-screen gesture for this turn is '+pose+
            '. You can describe that gesture, but never claim the physical robot moved. '
            'Answer the last question directly and remember earlier turns. Use at most 25 words.')
        answer=lessons.lookup(text)
        if answer is None:
            desk.ensure()
            answer=desk.answer(text,self.history,model,persona,self.settings.get('notes',''))
        else:
            source+=' / taught reply'
        end=time.perf_counter()
        notify('Rendering',answer)
        sound=synth(answer,voice)
        self.history.extend([dict(role='user',content=text),dict(role='assistant',content=answer)])
        self.history=self.history[-8:]
        return Turn(text,answer,movement(text,answer),source,t-start,end-t,sound)

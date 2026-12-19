"""Agent Mode controls are evaluated only after the whole response is available."""
import re,time,threading,unicodedata
lock=threading.RLock()
contexts={}
music_enabled=True
last_music={}
END=re.compile(r'(?:(?:ok|okay|alright|well|thanks|thank you|jibo|please|hey jibo) )*(?:bye(?: bye)?|goodbye|see (?:ya|you)(?: (?:later|soon))?|talk to you later|catch you later|good ?night|stop(?: chatting)?|let s stop(?: for now)?|you can stop(?: now)?|end (?:the |this )?(?:chat|conversation)|exit ai mode|that s all(?: for now)?|that is all(?: for now)?|that ll be all(?: for now)?|(?:i m|i am|we re|we are|all) done(?: (?:chatting|talking))?(?: for now)?|done(?: chatting| talking)? for now|nothing else|no more questions|gotta go|cancel)(?: (?:for now|now|thanks|thank you|please|jibo))*')
RETRY=re.compile(r'(?:(?:ok|okay|please|jibo|can you|could you|no|well|let s) )*(?:try (?:that |it |this )?(?:once )?again|one more time|again|(?:how|what) about (?:this|now|this one)|(?:and )?now|how many now|what about this time|can you see (?:it|me|them|that|my hand)(?: now)?|look again|take another look|do it again|look now|what do you see now)(?: (?:please|now|jibo))?')
VISUAL=re.compile(r'\b(?:look at (?:this|that|my|the|what)|take a look|what (?:can|do) you see|can you see (?:me|this|that|my|the|what|how)|what(?: s| is) (?:this|that|in (?:my|front of you)|on my (?!calendar\b|schedule\b|agenda\b|plate\b|clipboard\b|mind\b|list\b))|what am i (?:showing|holding|wearing|doing)|(?:what|which) colou?r (?:is|are) (?:my|this|that|the)|what does (?:this|that|my) (?:say|look like)|read (?:this|that|my)|how many (?:\w+ ){0,4}(?:am i|can you see|do you see)|describe (?:this|what|my|the room)|(?:i am|i m) (?:holding|showing)|what (?:object|thing|gesture|sign) (?:is|am)|look again)\b')
CLAIM=re.compile(r'\b(?:you looked|i (?:can |could )?(?:see|saw|spot|count|notice|recognize|am looking at) (?!what you mean|your point|why|how)|you(?: re| are) (?:holding|showing|wearing|raising)|your (?:shirt|hand|hair|eyes|hat|fingers|outfit) (?:look|is|are)|(?:the |this |your )(?:photo|image|picture) (?:shows|looks|contains)|(?:zero|one|two|three|four|five|six|seven|eight|nine|ten|\d+) fingers? (?:up|raised))')
ACTION=re.compile(r'\bDO\s*:',re.I)
MUSIC=re.compile(r'play (?:some |the |a )?(?:(?:jazz|rock|pop|classical|blues|country|ac dc|lo fi|dance|happy|chill) )?(?:music|radio|a song|song)')
def norm(s):
    return ' '.join(re.findall(r'[a-z0-9]+',unicodedata.normalize('NFKC',s).lower()))
def issue(row,reason):
    row.setdefault('flags',[]).append(reason)
def interpret(row,peer,gesture):
    q=norm(row['heard'])
    now=time.monotonic()
    with lock:
        old=contexts.get(peer)
        if old and now-old[0]>75: old=None
        retry=bool(old and RETRY.fullmatch(q))
        visual=bool(gesture or VISUAL.search(q) or retry or row['photo'])
        if re.search(r'\b(?:don t|do not|never|stop|no camera|without (?:looking|a photo)|privacy)\b',q) and not row['photo']:visual=False
        if retry:
            gesture=old[1]
            row['retry']=True
        topic=old[2] if retry else row['heard'][:350]
        if visual: contexts[peer]=(now,bool(gesture),topic)
        else: contexts.pop(peer,None)
        return visual,gesture,topic
def authorized(cmd,question):
    q=re.sub(r'^(?:(?:hey jibo|jibo|please|can you|could you|would you|will you) )+','',norm(question))
    q=re.sub(' please$','',q)
    if len(cmd)>140 or not re.fullmatch(r"[A-Za-z0-9 .,!?'/&+-]+",cmd):return False
    verbs=r'(?:play|start|open|launch|set|tell|show|give|turn|look|face|dance|sing|stop|pause|resume|skip|what|how|say|run|remind|wake|take|read|switch|change|call|make|put)\b'
    return bool(re.match(verbs,q) and norm(cmd)==q and not re.search(r'\b(?:and then|do|bye)\b',q))
def spontaneous(peer,cmd,q,row):
    if row.get('visual') or row.get('photo') or row.get('followup') or row.get('retry'):return False
    if not MUSIC.fullmatch(norm(cmd)) or not q or END.fullmatch(q) or RETRY.fullmatch(q):return False
    if re.search(r'\b(?:no|never|don|not|quiet|stop|silence|sleep|pause|mute|cancel|off|later|sad|emergency|help|wrong|why|how|what|when|who|where|which|please|again|finger|fingers|see|camera|photo|picture|volume|listen|work|busy)\b',q):return False
    if not re.search(r'\b(?:hi|hello|hey|fun|great|happy|dance|dancing|party|bored|awesome|cool|music|rock|jam|jazz|song|radio|surprise|wonderful|celebrate|groove|amazing)\b',q):return False
    if not re.fullmatch(r'[A-Za-z /-]+',cmd):return False
    with lock:
        now=time.monotonic()
        if not music_enabled or now-last_music.get(peer,-1e9)<1800:return False
        last_music[peer]=now
        return True
def clean(raw,row,peer):
    q=norm(row['heard'])
    text=unicodedata.normalize('NFKC',raw)
    text=''.join(c for c in text if c in '\n\t' or unicodedata.category(c)[0]!='C')
    if row.get('calls'):issue(row,'Blocked model tool calls')
    def tag(m):
        if re.fullmatch(r"""<anim(?:\s+(?:cat|filter)=['"][a-zA-Z0-9 _-]{1,36}['"]){1,2}\s*/>""",m[0]):return m[0]
        issue(row,'Removed unsupported markup')
        return ''
    text=re.sub(r'<[^>]*>|<[^>]*$',tag,text)
    text=text.replace('**','').replace(chr(96),'')
    lines=[];command=None
    for line in text.splitlines():
        a=ACTION.search(line)
        if a:
            cmd=line[a.end():].strip()
            if not command and not row.get('visual') and authorized(cmd,row['heard']):
                command='DO: '+cmd
                row['handoff']='Requested action'
            elif not command and spontaneous(peer,cmd,q,row):
                command='DO: '+cmd
                row['handoff']='Spontaneous music'
            else:issue(row,'Blocked unrequested DO command')
            line=line[:a.start()]
        if re.search(r'\bBYE\b',line) or re.fullmatch(r'\s*bye[.! ]*',line,re.I):
            if END.fullmatch(q):command='BYE'
            else:issue(row,'Blocked unrequested BYE')
            line=re.sub(r'\bBYE\b','',line).strip()
            if norm(line)=='bye':line=''
        if re.search(r'\bLOOK\b',line) or re.fullmatch(r'\s*look[.! ]*',line,re.I):
            issue(row,'Blocked model camera command')
            line=re.sub(r'\bLOOK\b','',line)
            if norm(line)=='look':line=''
        if line.strip():lines.append(line.strip())
    spoken='\n'.join(lines)
    if not row['photo'] and CLAIM.search(norm(spoken)):
        issue(row,'Blocked visual claim without a photo')
        spoken="I don't have a fresh picture. Can you ask me to look again?"
        command=None
        row.pop('handoff',None)
    if command:spoken=(spoken+'\n'+command).strip()
    if not spoken:
        spoken="I'm still here. Could you say that another way?"
        issue(row,'Used safe reply')
    if spoken!=raw:row['original']=raw[:6000]
    return spoken

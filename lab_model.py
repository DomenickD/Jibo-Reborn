"""An offline state model. Never accepts a device address, OS image or executable."""
from copy import deepcopy
from dataclasses import asdict,dataclass,field
from hashlib import sha256
import io,json,re,zipfile
from pathlib import Path
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey

HERE=Path(__file__).resolve().parent
WORK=HERE.parents[1]/'work'
SHA='376fc6636319a7819125edb44ba4e0bc3813d483ad127f2ae9e44743d0feb857'
HEAD='39d1dbaf2bb557f81bcbd631fa752577f4ff7915'
TAG='runtime-preview-41768412801'
ARCHIVE=WORK/'starter-portable-preview.zip'
PROFILE='2.0.0'
def encode(data):
    return json.dumps(data,sort_keys=True,separators=(',',':')).encode()
def digest(data):
    return sha256(encode(data)).hexdigest()
def check_file(path,expected):
    if not re.fullmatch('[a-fA-F0-9]{64}',expected.strip()):raise ValueError('Paste a complete 64-character SHA-256.')
    with Path(path).open('rb') as f:
        h=sha256()
        for part in iter(lambda:f.read(1024*1024),b''):h.update(part)
    return h.hexdigest()==expected.strip().lower(),h.hexdigest()
def verify_server(path=ARCHIVE):
    if path.stat().st_size!=52943:raise ValueError('Unexpected size')
    raw=path.read_bytes()
    if sha256(raw).hexdigest()!=SHA:raise ValueError('Archive changed')
    with zipfile.ZipFile(io.BytesIO(raw)) as z:
        entries=json.loads(z.read('MANIFEST.json'))['sha256']
        names=[x.filename for x in z.infolist() if not x.is_dir()]
        if len(names)!=len(entries)+1 or set(names)!=set(entries)|{'MANIFEST.json'}:
            raise ValueError('Manifest differs')
        for name,expected in entries.items():
            if sha256(z.read(name)).hexdigest()!=expected:raise ValueError('File changed')
        return len(entries)

def compatibility(version):
    if version!=PROFILE:return 'Unknown build', 'No matching profile. Simulation is restricted to Release 2.0.0.'
    return 'Unverified', ('Activated 2.0.0. No validated first enrollment preserving owner data. '
        'The About release does not establish an internal build match. Neither a full backup nor a tested device restore is available.')

@dataclass
class Device:
    release:str=PROFILE
    activated:bool=True
    owner:dict=field(default_factory=lambda:dict(profiles=['Example owner'],photos=['sample A','sample B'],
                preferences={'volume':6,'language':'English'},wifi='Fictional home'))
    mode:str='Stock'
    destination:str='Original service'
    generation:int=0
    registrations:list=field(default_factory=list)

def snapshot(device):
    return asdict(device)

CASES={
    'stock':('Current evidence','Blocked'),
    'success':('Assume compatible conversion','Enrolled'),
    'again':('Repeat enrollment','Enrolled'),
    'lost':('Connection lost during enrollment','Restored'),
    'unavailable':('Server unavailable','Restored'),
    'wipe':('Conversion requests a wipe','Blocked'),
    'mismatch':('Different starting release','Blocked'),
    'change':('Change to profile detected','Restored'),
    'early':('Update before enrollment','Blocked'),
    'upgrade':('Signed mock update','Updated'),
    'tamper':('Modified mock package','Rejected'),
    'wrong':('Incompatible mock package','Rejected'),
    'unsigned':('Untrusted mock signature','Rejected'),
    'retry':('Repeat the same mock update','Rejected'),
    'power':('Interrupted mock update','Restored'),
    'reboot':('Restart fails after mock update','Restored'),
    'undo':('Roll back to original snapshot','Restored'),
    'badcopy':('Damaged recovery copy','Halted'),
}

class Refusal(Exception):pass
class Failure(Exception):pass
class InvalidPackage(Exception):pass

def register(device):
    if device.mode not in ('Converted','Enrolled'):raise Refusal('Conversion is required first.')
    if 'demo-device' not in device.registrations:device.registrations.append('demo-device')
    device.mode='Enrolled'
    device.destination='OpenJibo simulation'

def mock_update(d,case):
    # Never sign imported data. The in-memory message only represents a display theme.
    if d.mode!='Enrolled':raise Refusal('An update cannot perform initial enrollment.')
    key=Ed25519PrivateKey.generate()
    body={'kind':'reborn.example.theme','theme':'Lagoon','release':'fictional' if case=='wrong' else PROFILE,'revision':1}
    signed=encode(body)
    signature=key.sign(signed)
    if case=='tamper':body['theme']='Changed'
    verifier=Ed25519PrivateKey.generate().public_key() if case=='unsigned' else key.public_key()
    try:verifier.verify(signature,encode(body))
    except InvalidSignature:raise InvalidPackage('The mock signature did not verify.')
    if body['release']!=d.release:raise InvalidPackage('The mock target release did not match.')
    if body['revision']<=d.generation:raise InvalidPackage('This revision was already applied.')
    d.generation=body['revision']
    if case=='power':raise Failure('Update interrupted before simulated restart.')
    if case=='reboot':raise Failure('Simulated restart failed its health check.')

def run(case,version=PROFILE):
    label,expected=CASES[case]
    d=Device(release='other' if case=='mismatch' else version)
    start=snapshot(d);baseline=digest(start)
    save=deepcopy(start);receipt=baseline
    steps=['Start with a fictional activated device, one profile and two photo placeholders.']
    result='Not run'
    def restore():
        nonlocal d
        if digest(save)!=receipt:
            steps.append('Damaged snapshot refused. No restore claimed.')
            return 'Halted'
        d=Device(**deepcopy(save))
        steps.append('Restored the last verified in-memory snapshot.')
        return 'Restored'
    try:
        if d.release!=PROFILE:raise Refusal('No matching stock profile.')
        if case=='stock':raise Refusal(compatibility(d.release)[1])
        if case=='wipe':raise Refusal('The no-wipe requirement rules out this transition.')
        if case=='early':mock_update(d,case)
        steps.append('Assumption for this test only: a compatible no-wipe conversion exists.')
        d.mode='Converted'
        steps.append('Changed only the fictional device mode.')
        if case=='unavailable':raise Failure('Mock server unavailable.')
        register(d)
        if case=='lost':raise Failure('No simulated acknowledgement received.')
        if case=='again':register(d)
        if case=='change':
            d.owner['preferences']['volume']=0
        if digest(d.owner)!=digest(start['owner']):raise Failure('Profile mismatch detected during enrollment.')
        result='Enrolled'
        steps.append('Mock server acknowledged one simulated registration.')
        if case=='undo':result=restore()
        if case=='badcopy':
            save['activated']=False
            result=restore()
        if case in ('upgrade','tamper','wrong','unsigned','retry','power','reboot'):
            if case=='retry':mock_update(d,'upgrade')
            save=snapshot(d);receipt=digest(save)
            steps.append('Captured the enrolled state before the mock update.')
            mock_update(d,case)
            result='Updated'
            steps.append('Verified the ephemeral signature and committed mock revision 1.')
    except Refusal as e:
        steps.append(str(e));result='Blocked'
    except InvalidPackage as e:
        steps.append(str(e));result='Rejected'
    except Failure as e:
        steps.append(str(e));result=restore()
    end=snapshot(d)
    intact=digest(start['owner'])==digest(end['owner']) and d.activated
    expected_mode='Stock' if case in ('stock','mismatch','wipe','lost','unavailable','change','early','undo') else 'Enrolled'
    target=deepcopy(start)
    if expected_mode=='Enrolled':
        target.update(mode='Enrolled',registrations=['demo-device'],destination='OpenJibo simulation',
                      generation=int(case in ('upgrade','retry')))
    passed=result==expected and intact and target==end
    return dict(case=case,label=label,outcome=result,expected=expected,passed=passed,
                owner_preserved=intact,owner_before=digest(start['owner']),owner_after=digest(end['owner']),
                before=baseline,after=digest(end),checkpoint=receipt,mode=d.mode,
                revision=d.generation,registrations=len(d.registrations),steps=steps)

def suite():
    return [run(key) for key in CASES]

#!/usr/bin/env python3
"""Compare staged floppy force flags and condition-296 dialogue selection.

Original assets and a separately built engine adapter must be supplied. This
compares constructed states, not a played battle or a dialogue commit.
"""
import argparse
import hashlib
import json
from pathlib import Path
import struct
import subprocess
import sys

parser = argparse.ArgumentParser(description=__doc__)
for name in ('floppy-code', 'native-ram', 'driver', 'resources', 'out'):
    parser.add_argument('--' + name, type=Path, required=True)
parser.add_argument('--unicorn-dir', type=Path)
args = parser.parse_args()
if args.unicorn_dir:
    sys.path.insert(0, str(args.unicorn_dir.resolve(strict=True)))
import unicorn
from unicorn import x86_const as x

out = args.out.resolve()
out.mkdir(exist_ok=False)
code_path = args.floppy_code.resolve(strict=True)
snapshot_path = args.native_ram.resolve(strict=True)
driver_path = args.driver.resolve(strict=True)
resources = args.resources.resolve(strict=True)
sha = lambda p: hashlib.sha256(p.read_bytes()).hexdigest()
pins = {code_path:'bd5bdadace138a735cea8a2735d710d6f4cd17c516390af13f76a771e113cbba',
        snapshot_path:'7018f573db716e09e3e1ed73af911d5c68f96fb3114fb938b1b6b73ea00e1d96',
        driver_path:'36df309a52c646b3e14b45c0ad7f4911f219d71e0d584bd43e89048d905e1f9d',
        resources/'CONDIT.data':'787d671866fcf9d1b8711698b4323ac66142ff69bf31ece7c66fde1c3ca0c190',
        resources/'DIALOGUE.data':'eb5c8d9bafa6a2e32da9599a62a0eadfcf72ebd2ccbc0f02e624d1d4e9f47250',
        resources/'COMMAND1.data':'b68fb92d33d13de66a9c21bf5622b47a8c760eb9a51cb904901396db9489c018',
        resources/'PHRASE11.data':'cf8bb14efc01cc7d31fbd5a18b319b91e847cba2aa0fc4c77af0706ebba80f3b',
        resources/'PHRASE12.data':'961c9d5df9666b867eb2c4df8a8b3627fea7d1ad72f7911f0bbb36762a6b08d7'}
for path, digest in pins.items():
    if sha(path) != digest:
        raise SystemExit('unexpected input hash: '+str(path))
code, base = code_path.read_bytes(), snapshot_path.read_bytes()
table = (resources / 'CONDIT.data').read_bytes()
if table[5194:5201] != bytes.fromhex('02 5e 10 81 00 04 ff'):
    raise SystemExit('unexpected condition-296 bytes')
res = [str(resources/(s+'.data')) for s in ('CONDIT','DIALOGUE','COMMAND1','PHRASE11','PHRASE12')]
dialogue = Path(res[1]).read_bytes()
rows=[]
for speech in (0,0x400):
 for stale in (0,0x400):
  ds=bytearray(base); loc,troop=0x100+2*28,0x8aa
  ds[troop:troop+27]=bytes(27)
  ds[troop],ds[troop+3],ds[troop+21],ds[troop+23],ds[troop+26]=1,4,50,50,100
  struct.pack_into('<H',ds,troop+4,loc); struct.pack_into('<H',ds,troop+0x12,speech)
  ds[loc+9]=1;struct.pack_into('<H',ds,0x5c,0);struct.pack_into('<H',ds,0x5e,stale)
  u=unicorn.Uc(unicorn.UC_ARCH_X86,unicorn.UC_MODE_16);u.mem_map(0x10000,0x30000)
  u.mem_write(0x10000,code);u.mem_write(0x30000,bytes(ds))
  for reg,val in ((x.UC_X86_REG_CS,0x1000),(x.UC_X86_REG_DS,0x3000),(x.UC_X86_REG_ES,0x3000),
                  (x.UC_X86_REG_SS,0x3000),(x.UC_X86_REG_SP,0xf000),(x.UC_X86_REG_DI,loc)):
   u.reg_write(reg,val)
  u.emu_start(0x1366a,0x13684,count=200000)
  if u.reg_read(x.UC_X86_REG_IP)!=0x3684: raise RuntimeError('force routine did not return')
  force=bytes(u.mem_read(0x30000,0x10000));flag=struct.unpack_from('<H',force,0x5e)[0]
  if bool(flag&0x400)!=bool(speech):raise RuntimeError('unexpected force output')
  for who,off in ((5,1998),(7,2494)):
   record=0xcfe9+off
   if force[record:record+4] != dialogue[off:off+4]:raise RuntimeError('dialogue resource differs')
   # Stop on the first branch following the target condition, before text or action.
   seen=[]
   def hook(cpu,addr,size,user):
    if addr in (0x1a7e3,0x1a7e8):seen.append(addr);cpu.emu_stop()
   h=u.hook_add(unicorn.UC_HOOK_CODE,hook)
   u.mem_write(0x30000,force);u.reg_write(x.UC_X86_REG_SI,record);u.reg_write(x.UC_X86_REG_SP,0xf000)
   u.emu_start(0x1a7bb,0,count=10000);u.hook_del(h)
   if len(seen)!=1:raise RuntimeError('native selector did not reach a branch')
   native=seen[0]==0x1a7e8
   case=out/f'{speech:04x}-{stale:04x}-{who}';case.mkdir()
   snap=case/'force.ds.bin';snap.write_bytes(force)
   def engine_select(input_path, name, input_state):
    q=struct.pack('<HBBBBH',off,who,1,int(bool(input_state[record]&0x80)),input_state[0x4319],1)+input_state[:257]
    data=subprocess.check_output([str(driver_path),*res,str(input_path),str(case/(name+'-post.bin')),str(case/(name+'-pre.bin'))],input=q,timeout=30)
    fields=data.decode().rstrip('\n').split('\t')
    if len(fields)!=21:raise RuntimeError('unexpected driver result')
    return fields
   f=engine_select(snap,'fresh',force)
   selected=int(f[3])==off
   if native!=selected or native!=bool(speech):raise RuntimeError(f'selector mismatch: {speech} {stale} {who} {f[:6]}')
   expected_sentence,expected_action=((358,0) if who==5 else (14,6))
   if selected and (int(f[4]),int(f[5])) != (expected_sentence,expected_action):raise RuntimeError('unexpected engine selected line')
   stale_state=bytearray(force);struct.pack_into('<H',stale_state,0x5e,stale)
   stale_snap=case/'stale.ds.bin';stale_snap.write_bytes(stale_state)
   old=engine_select(stale_snap,'stale',stale_state)
   stale_selected=int(old[3])==off
   if stale_selected!=bool(stale) or (stale_selected!=native)!=(bool(stale)!=bool(speech)):
    raise RuntimeError('negative control did not expose the crossed flag case')
   rows.append({'troopSpeech':speech,'staleFlag':stale,'speaker':who,'nativeBranch':'true' if native else 'false',
                'engineSelectedTarget':selected,'engineSentence':int(f[4]) if selected else None,
                'engineAction':int(f[5]) if selected else None,'staleControlSelectedTarget':stale_selected,
                'forceStateSha256':sha(snap)})
result={'scope':'constructed floppy state; original force routine and selector instructions vs engine dialogue adapter, not natural play or full outcomes',
        'inputs':{p.name:sha(p) for p in pins},'resources':{p.name:sha(p) for p in map(Path,res)},
        'driverRevision':'c4c1bf59719613c67e1a02df3e9596f730df30e5','rows':rows,
        'limits':'Original text, action callback and resulting persistent state not executed or compared; adapter reused common archive and headers.'}
(out/'result.json').write_text(json.dumps(result,indent=2)+'\n')
print('PASS',len(rows),'constructed floppy force-to-selector cases; crossed stale controls disagree as expected')
print('Original dialogue action, text and persistent outcome were not compared.')

#!/usr/bin/env python3
import importlib.util
from pathlib import Path
from collections import namedtuple
from types import SimpleNamespace as NS
ROOT=Path(__file__).resolve().parents[2]
p=ROOT/'klippy/extras/lc_auto_z_offset.py'
spec=importlib.util.spec_from_file_location('auto_z_test',p)
m=importlib.util.module_from_spec(spec);spec.loader.exec_module(m)
Result=namedtuple('Result','bed_x bed_y bed_z test_x test_y test_z')

class Command:
    def __init__(self, values): self.values=values
    def get_int(self,k,d=0,**kw): return int(self.values.get(k,d))
    def get_float(self,k,d=0,**kw): return float(self.values.get(k,d))
    def error(self,s): return RuntimeError(s)
    def respond_info(self,s): pass

class Toolhead:
    def __init__(self):self.pos=[150.,15.,20.,0.,42.];self.moves=[]
    def get_position(self):return self.pos[:]
    def get_status(self,t):return {'homed_axes':'xyz','axis_minimum':[-10,0,-5], 'axis_maximum':[308,308,300]}
    def manual_move(self,xy,speed):
        for i,v in enumerate(xy):
            if v is not None:self.pos[i]=v
        self.moves.append(self.pos[:])

class Sensor:
    def __init__(self, tool,z,offsets,fail=False):self.tool=tool;self.z=z;self.offsets=offsets;self.fail=fail;self.closed=0
    def get_offsets(self):return self.offsets
    def start_probe_session(self,g):return self
    def run_probe(self,g):
        if self.fail:raise RuntimeError('sensor failure')
        self.tool.pos[2]=self.z
    def pull_probed_results(self):
        x,y,z=self.tool.pos[:3];ox,oy,oz=self.offsets
        return [Result(x+ox,y+oy,z-oz,x,y,z)]
    def end_probe_session(self):self.closed+=1


def fixture(value=3.60,fail=None):
    a=m.AutoZOffsetCalibration.__new__(m.AutoZOffsetCalibration)
    a.center=[150,150];a.z_hop=10;a.z_hop_speed=15;a.speed=10;a.adjust=.1
    a.minimum=-5;a.maximum=5;a.contact_name='load_cell_contact lc';a.primary_section='probe';a.last_result=None
    tool=Toolhead();main=Sensor(tool,value+3.5,(-33,0,3.58),fail=='main');contact=Sensor(tool,3.5,(0,0,0),fail=='nozzle')
    runtime=NS(z=.03);saved=[];offsets=[];vars={'probe_attached':0,'probe_attached_lock':0}
    def offset(c):runtime.z=float(c['Z']);offsets.append(runtime.z)
    def script(s):
        if s=='ATTACH_PROBE':vars['probe_attached']=1
        elif s=='DOCK_PROBE':vars['probe_attached']=0
        elif 'VARIABLE=probe_attached_lock' in s:vars['probe_attached_lock']=int(s.split('VALUE=')[1])
    a.gcode=NS(create_gcode_command=lambda n,l,v:v,run_script_from_command=script)
    objs={'toolhead':tool,'probe':main,'load_cell_contact lc':contact,
          'gcode_move':NS(cmd_SET_GCODE_OFFSET=offset),
          'configfile':NS(set=lambda *v:saved.append(v)),
          'gcode_macro _KLICKY_VARIABLES':NS(get_status=lambda t:vars)}
    a.printer=NS(lookup_object=lambda name:objs[name],get_reactor=lambda:NS(monotonic=lambda:0),is_shutdown=lambda:False)
    return a,tool,main,contact,runtime,saved,offsets,vars

for options,expected,saves in [({},0,0),({'SET':1},-.02,0)]:
    a,t,p,n,r,s,o,v=fixture()
    command=Command(dict(options,OFFSETADJUST=0,KLICKY=1))
    a.cmd_AUTO_Z_OFFSET(command)
    assert abs(r.z-expected)<1e-8 and len(s)==saves
    assert p.closed==n.closed==1 and not v['probe_attached'] and not v['probe_attached_lock']
    assert abs(a.last_result['offset']-3.6)<1e-8 and all(x[4]==42 for x in t.moves)
    if saves:assert s[0]==('probe','z_offset','3.600')
    a.cmd_AUTO_Z_OFFSET(command)
    assert abs(r.z-expected)<1e-8
for fail in ['main','nozzle']:
    a,t,p,n,r,s,o,v=fixture(fail=fail)
    try:a.cmd_AUTO_Z_OFFSET(Command({'SET':1,'KLICKY':1}))
    except RuntimeError as e:assert str(e)=='sensor failure'
    else:raise AssertionError('missing failure')
    assert not s and r.z==0 and a.last_result is None and p.closed==1
    assert n.closed==(fail=='nozzle') and v['probe_attached_lock']==0
for value in [7.,float('nan')]:
    a,t,p,n,r,s,o,v=fixture(value=value)
    try:a.cmd_AUTO_Z_OFFSET(Command({'SET':1}))
    except RuntimeError:pass
    else:raise AssertionError('invalid result accepted')
    assert not s and r.z==0
for nomove in [0,1]:
    a,t,p,n,r,s,o,v=fixture();a.cmd_AUTO_Z_OFFSET(Command({'NOMOVE':nomove,'OFFSETADJUST':0}))
    assert a.last_result['offset']==3.6
    if nomove:assert t.pos[:2]==[150.,15.]
print('Auto Z SET/SAVE, reset, idempotency, failures, limits, same point and extra axes: passed')

for options in [{'SAVE':1},{'SAVE':1,'SET':1}]:
    a,t,p,n,r,s,o,v=fixture()
    try:a.cmd_AUTO_Z_OFFSET(Command(options))
    except RuntimeError as error:assert 'SAVE=1 is disabled' in str(error)
    else:raise AssertionError('SAVE=1 accepted')
    assert r.z==.03 and not t.moves and not s and not o
print('Manual persistence: SAVE=1 rejected before motion or offset reset')

#!/usr/bin/env -S uv run --script
# /// script
# requires-python = ">=3.11"
# dependencies = ["fonttools>=4.60", "brotli>=1.1"]
# ///
"""uv run make.py [--preview]"""
from functools import cache
from math import sin
from pathlib import Path
import argparse
import re
import subprocess
from xml.etree import ElementTree as ET
from xml.sax.saxutils import escape

from fontTools.pens.svgPathPen import SVGPathPen
from fontTools.ttLib import TTFont
from fontTools.varLib.instancer import instantiateVariableFont

ROOT = Path(__file__).resolve().parent
SNOW, INK, GOLD, BRICK = '#FDFAF7', '#1D1C1B', '#F9D863', '#80382E'
MIST, ASH = '#CCC6C0', '#5D5753'
PERIOD = 12
XLINK = '{http://www.w3.org/1999/xlink}href'

def n(v):
    return f'{v:.4f}'.rstrip('0').rstrip('.') or '0'

def group(content, tr='', attrs=''):
    t = f' transform="{tr}"' if tr else ''
    return f'<g{t}{attrs}>{content}</g>'

def at(x, y, content, scale=1, angle=0):
    return group(content, f'translate({n(x)} {n(y)}) rotate({n(angle)}) scale({n(scale)})')

def rect(x, y, w, h, c, r=0, stroke='none', width=1):
    return (f'<rect x="{n(x)}" y="{n(y)}" width="{n(w)}" height="{n(h)}" rx="{n(r)}" '
            f'fill="{c}" stroke="{stroke}" stroke-width="{width}"/>')

def disk(x, y, r, c):
    return f'<circle cx="{n(x)}" cy="{n(y)}" r="{n(r)}" fill="{c}"/>'

def path(d, c, stroke='none', width=2, attrs=''):
    return f'<path d="{d}" fill="{c}" stroke="{stroke}" stroke-width="{width}"{attrs}/>'

def line(d, c, width=2, attrs=''):
    return path(d, 'none', c, width, attrs)

def tick(x, y, c, scale=1):
    return at(x, y, line('M-9 0l6 6L10 -7', c, 3), scale)

def spark(x, y, c, scale=1):
    return at(x,y,path('M0 -12Q1 -1 12 0Q1 1 0 12Q-1 1 -12 0Q-1 -1 0 -12M9 -15Q9 -10 14 -10Q9 -10 9 -5Q9 -10 4 -10Q9 -10 9 -15',c),scale)

def grad(name, colors, axis='x2="1" y2="1"'):
    stops = ''.join(f'<stop offset="{i/(len(colors)-1):.3f}" stop-color="{c}"/>' for i,c in enumerate(colors))
    return f'<linearGradient id="{name}" {axis}>{stops}</linearGradient>'

def shadow(x,y,w,h,r,depth=14):
    return ''.join(group(rect(x-j*.61,y+j*.23,w+j*1.22,h+j*.91,'#0F0C0A',r+j*.6),
                         attrs=f' opacity="{n(.022*(1-j/(depth+1)))}"') for j in range(depth))

@cache
def font(weight):
    return instantiateVariableFont(TTFont(ROOT/'geist.woff2'), {'wght':weight})

def kern(f, a, b):
    for record in f['GPOS'].table.FeatureList.FeatureRecord:
        if record.FeatureTag != 'kern':
            continue
        for idx in record.Feature.LookupListIndex:
            for table in f['GPOS'].table.LookupList.Lookup[idx].SubTable:
                if a not in table.Coverage.glyphs:
                    continue
                if table.Format == 1:
                    pairs = table.PairSet[table.Coverage.glyphs.index(a)].PairValueRecord
                    value = next((p.Value1 for p in pairs if p.SecondGlyph == b), None)
                else:
                    i,j = table.ClassDef1.classDefs.get(a,0),table.ClassDef2.classDefs.get(b,0)
                    value = table.Class1Record[i].Class2Record[j].Value1
                if value:
                    return value.XAdvance
    return 0

@cache
def layout(text, size, weight, tracking):
    assert size >= 18 and not set('–—').intersection(text)
    f = font(weight)
    names = [f.getBestCmap()[ord(ch)] for ch in text]
    cursor, placed = 0, []
    for i, name in enumerate(names):
        if name != 'space':
            placed.append((name,cursor))
        cursor += f['hmtx'][name][0]
        if i+1 < len(names):
            cursor += tracking + kern(f,name,names[i+1])
    scale = size / f['head'].unitsPerEm
    return tuple(placed), cursor*scale, scale

def move(x=0,y=0,scale=1,angle=0,alpha=1):
    return x,y,scale,scale,angle,alpha

def css_pose(v, svg=False):
    x,y,sx,sy,a,o=v
    px,deg,sep = ('','',' ') if svg else ('px','deg',',')
    t=f'translate({n(x)}{px}{sep}{n(y)}{px}) rotate({n(a)}{deg}) scale({n(sx)}{sep}{n(sy)})'
    return f' transform="{t}" opacity="{n(o)}"' if svg else f'transform:{t};opacity:{n(o)}'

def interpolate(frames,t,ease):
    for (a,u),(b,v) in zip(frames,frames[1:]):
        if a<=t<=b:
            if ease=='step-end':
                return u if t<b else v
            z=(t-a)/(b-a)
            if ease=='ease-in-out':
                lo,hi=0,1
                for _ in range(20):
                    q=(lo+hi)/2
                    if 3*q*(1-q)*(.42+.16*q)+q**3<z:
                        lo=q
                    else:
                        hi=q
                z=q*q*(3-2*q)
            return tuple(x+(y-x)*z for x,y in zip(u,v))
    raise ValueError(t)

class Scene:
    def __init__(self,dark,preview=False):
        self.dark = dark
        self.fg,self.mute,self.accent,self.paper,self.tint,self.edge = (
            (SNOW,MIST,GOLD,INK,'#302E2C','#464340') if dark else
            (INK,ASH,BRICK,SNOW,'#EEE8E3','#D8D2CD'))
        self.preview = preview
        self.period = PERIOD
        self.defs = {'brick':grad('brick',['#9C4A3B',BRICK,BRICK,'#652A24'])}
        self.rules = {}
        self.tracks = {}

    def glyph(self,weight,name):
        key=f'g{weight}-{name}'
        if key not in self.defs:
            glyphs=font(weight).getGlyphSet()
            pen=SVGPathPen(glyphs,ntos=n)
            glyphs[name].draw(pen)
            self.defs[key]=f'<path id="{key}" d="{pen.getCommands()}"/>'
        return key

    def text(self,words,x,y,size,weight=550,c=None,track=-29,align='left',limit=None):
        placed,w,s = layout(words,size,weight,track)
        if limit and w>limit:
            raise ValueError(f'{words} needs {w:.2f}, has {limit}')
        left=x-w*{'left':0,'mid':.5,'end':1}[align]
        body=''.join(f'<use x="{n(pos)}" xlink:href="#{self.glyph(weight,name)}"/>' for name,pos in placed)
        return group(body,f'translate({n(left)} {n(y)}) scale({n(s)} {n(-s)})',
                     f' fill="{c or self.fg}" aria-label="{escape(words)}"')

    def anim(self,body,frames,period=PERIOD,phase=0,still=None,linear=False,step=False):
        assert frames[0][0]==0 and frames[-1][0]==period and frames[0][1]==frames[-1][1]
        cycles=round(self.period/period)
        assert abs(cycles*period-self.period)<1e-8
        assert all(a[0]<b[0] for a,b in zip(frames,frames[1:]))
        if cycles>1:
            frames=[(i*period+t,v) for i in range(cycles) for t,v in frames[:-1]]+[(self.period,frames[0][1])]
            period=self.period
        ease='step-end' if step else 'linear' if linear else 'ease-in-out'
        key=tuple(frames),period,ease
        if key not in self.rules:
            name=f'a{len(self.rules)}'
            steps=''.join(f'{n(t*100/period)}%{{{css_pose(v)}}}' for t,v in frames)
            self.rules[key]=(name,f'@keyframes {name}{{{steps}}}.{name}{{animation:{name} {period}s {ease} infinite}}')
            self.tracks[name]=key
        name=self.rules[key][0]
        fallback=css_pose(still or frames[0][1],True)
        return group(body,attrs=f' class="{name}" style="animation-delay:{n(-(phase%period))}s"{fallback}')

    def save(self,name,height,title,desc,body):
        css='\n'.join(rule for _,rule in self.rules.values())
        svg=f'''<svg xmlns="http://www.w3.org/2000/svg" xmlns:xlink="http://www.w3.org/1999/xlink" viewBox="0 0 1200 {height}" width="1200" height="{height}" role="img" aria-labelledby="title details" stroke-linecap="round" stroke-linejoin="round">
<title id="title">{escape(title)}</title>
<desc id="details">{escape(desc)}</desc>
<defs>{''.join(self.defs.values())}</defs>
<style>@media (prefers-reduced-motion: no-preference){{
{css}
}}</style>
{body}
</svg>'''
        check(svg)
        stem=name+('-dark' if self.dark else '-light')
        (ROOT/(stem+'.svg')).write_text(svg)
        print(stem,len(svg.encode()),flush=True)
        if self.preview:
            render(stem,svg,self.tracks,self.dark,self.period)

def check(svg):
    root=ET.fromstring(svg)
    assert len(svg.encode())<300000
    ids=[e.get('id') for e in root.iter() if 'id' in e.attrib]
    assert len(ids)==len(set(ids))
    for e in root.iter():
        assert e.tag.split('}')[-1] in 'svg title desc defs style linearGradient stop g rect circle path use'.split()
        if XLINK in e.attrib:
            assert e.get(XLINK).startswith('#') and e.get(XLINK)[1:] in ids
    assert all(ref in ids for ref in re.findall(r'url\(#([\w-]+)\)',svg))

def render(stem,svg,tracks,dark,duration):
    """Freeze negative CSS delays into SVG presentation attributes for librsvg."""
    out=ROOT/'.preview'
    out.mkdir(exist_ok=True)
    times=(1.3,2.5,3.24,3.9,4.6,5.5,6.6,8.9,10.8,11.9)
    if duration==HERO_PERIOD:
        times=(.18,.4,.6,1.35,1.65,2.1,2.45,3.12,3.8,4.3,CALLS,4.8,PLAY,6.4,TASKS,7.7,
               8.5,APPROVE,9.6,10.3,10.65,11.6,13.5,13.99)
    for t in (None,0,*times,duration):
        def freeze(m):
            name,delay=m.groups()
            frames,period,ease=tracks[name]
            return '<g'+css_pose(interpolate(frames,(-float(delay))%period,ease),True)+'>'
        frame=svg
        if t is not None:
            frame=re.sub(r'animation-delay:([-\d.]+)s',lambda m:f'animation-delay:{n(float(m[1])-t)}s',svg)
            frame=re.sub(r'<g class="(a\d+)" style="animation-delay:([-\d.]+)s"[^>]*>',freeze,frame)
            assert 'animation-delay:' not in frame
            frame=re.sub('<style>.*?</style>','',frame,flags=re.S)
        png=subprocess.run(['rsvg-convert','-w','850','-b','#0d1117' if dark else '#ffffff'],
                           input=frame.encode(),stdout=subprocess.PIPE,check=True).stdout
        if t==duration:
            assert png==(out/f'{stem}-0.png').read_bytes(), f'{stem} loop seam'
        else:
            (out/f'{stem}-{t if t is not None else "still"}.png').write_bytes(png)

def wave(s,x,y,count,pitch,height,c):
    bars=''
    for i in range(count):
        h=height*(.35+.65*abs(sin(i*1.29+.5)))
        vals=[.24+.76*abs(sin(i*.57+j*1.72)) for j in range(4)]
        frames=[(j*.375,(0,0,1,v,0,1)) for j,v in enumerate(vals+[vals[0]])]
        bar=rect(-pitch*.29,-h/2,pitch*.58,h,c,pitch*.29)
        bars+=at(x+i*pitch,y,s.anim(bar,frames,1.5,i*.065,(0,0,1,vals[1],0,1)))
    return bars

def icon(name,c):
    shapes={
      'phone':'M-13 -10Q-14 -14 -10 -14H-6L-2 -6L-6 -2Q-4 3 2 6L6 2L14 6V10Q14 14 10 13C-1 12 -12 2 -13 -10Z',
      'chat':'M-6 10L-13 14L-11 6Q-14 3 -14 -1C-14 -17 14 -17 14 -1Q14 11 0 11Z M-6 -1h.3M0 -1h.3M6 -1h.3',
      'order':'M0 -15L13 -8V7L0 15L-13 7V-8ZM-13 -8L0 -1L13 -8M0 -1V15M-7 -11L6 -5V1',
      'link':'M-2 -6L2 -10A6 6 0 0 1 10 -2L6 2M2 6L-2 10A6 6 0 0 1 -10 2L-6 -2M-5 5L5 -5',
      'mail':'M-13 -8H13V10H-13ZM-13 -8L0 2L13 -8',
      'calendar':'M-12 -9H12V13H-12ZM-12 -3H12M-6 -13V-6M6 -13V-6M-5 5L-1 8L6 2',
    }
    return line(shapes[name],c,2.3)

HIDDEN=move(alpha=0)
NORMAL=move()

def window(s,body,start,stop,period=6,static=True,dx=0,dy=15,duration=.33):
    length=stop-start
    f=[(0,move(dx,dy,alpha=0)),(duration,NORMAL),(length-duration,NORMAL),
       (length,move(-dx*.4,-dy,alpha=0)),(period,move(dx,dy,alpha=0))]
    return s.anim(body,f,period,-start,NORMAL if static else HIDDEN)

HERO_PERIOD = 14
CALLS, PLAY, TASKS, APPROVE, STATUS = 4.6, 5.28, 7.26, 8.98, 10.46
MISSED, ANSWERED, REPLIED, REFUND = .18, 1.52, 2.24, 3.02
PAGES = {'Status':(STATUS,CALLS),'Calls':(CALLS,TASKS),'Tasks':(TASKS,STATUS)}
NAV = ('Status','Locations','Calls','Leads','Tasks','Automations','Playbooks','Reports')
SYMBOLS = {
    'store':'M-10 -3v13h20V-3M-12 -3l3 -7h18l3 7a4 4 0 0 1 -8 0a4 4 0 0 1 -8 0a4 4 0 0 1 -8 0ZM-3 10V4h6v6',
    'Status':'M-10 -10h7v7h-7ZM3 -10h7v7H3ZM-10 3h7v7h-7ZM3 3h7v7H3Z',
    'Locations':'M0 11Q-9 2 -9 -2a9 9 0 0 1 18 0Q9 2 0 11ZM-3 -2a3 3 0 1 0 6 0a3 3 0 1 0 -6 0',
    'Calls':'M-10 -7Q-10 -10 -8 -10h4l2 6 -3 2Q-3 3 2 5l2 -3 6 2v4Q10 11 6 10Q-8 8 -10 -7Z',
    'Leads':'M-8 -5a5 5 0 1 0 10 0a5 5 0 1 0 -10 0ZM-12 10q0 -6 6 -6h6q5 0 5 6M9 -5v8M5 -1h8',
    'Tasks':'M10 0a10 10 0 1 1 -20 0a10 10 0 1 1 20 0M-4 0l3 3 6 -6',
    'Automations':'M2 -11L-9 2h8l-1 9L9 -2H1Z',
    'Playbooks':'M0 -7Q-4 -10 -11 -9V8Q-4 7 0 10Q4 7 11 8V-9Q4 -10 0 -7V10',
    'Reports':'M-9 9V1M-3 9V-6M3 9V-1M9 9V-10',
    'search':'M6 -2a8 8 0 1 1 -16 0a8 8 0 1 1 16 0M4 4l7 7',
    'bell':'M-10 6Q-7 3 -7 -3a7 7 0 1 1 14 0Q7 3 10 6ZM-2 10q2 2 4 0',
    'next':'M-3 -6l6 6 -6 6',
    'down':'M-6 -3l6 6 6 -6',
    'arrow':'M-9 0H9M2 -7l7 7 -7 7',
    'clock':'M10 0a10 10 0 1 1 -20 0a10 10 0 1 1 20 0M0 -5v5l4 2',
}

def symbol(key,x,y,color,scale=1):
    return at(x,y,line(SYMBOLS[key],color,1.9),scale)

def show(s,body,start,end,still=False,dy=0,rise=.2,fall=.15):
    length=(end-start)%HERO_PERIOD
    frames=[(0,move(y=dy,alpha=0)),(rise,NORMAL),(length-fall,NORMAL),
            (length,move(y=-dy/2,alpha=0)),(HERO_PERIOD,move(y=dy,alpha=0))]
    return s.anim(body,frames,HERO_PERIOD,-start,NORMAL if still else HIDDEN)

def page(s,label,body):
    if label=='Status':
        title=s.text('Business status',268,240,39,700,track=-40)
    else:
        title=s.text(label,300,240,39,700,track=-40)
        body=at(-17,40,body)
    start=PAGES[label][0]+.06
    enter=[(0,move(y=6,alpha=.75)),(.2,NORMAL),(10,NORMAL),(HERO_PERIOD,move(y=6,alpha=.75))]
    content=s.anim(title+body,enter,HERO_PERIOD,-start,NORMAL)
    still=NORMAL if label=='Status' else HIDDEN
    switches=[(t+.06,NORMAL if label==name else HIDDEN) for name,(t,_) in PAGES.items()]
    frames=[(0,still),*sorted(switches),(HERO_PERIOD,still)]
    return s.anim(content,frames,HERO_PERIOD,still=still,step=True)

def masthead(s):
    tx=s.text
    body=path('M891 8H1160Q1192 8 1192 40V810Q1192 842 1160 842H553Z','url(#brick)')
    body+=tx('Control Terminal',32,87,86,750,track=-45)
    body+=rect(687,74,13,13,s.accent)
    body+=tx('Run every location from one screen.',37,140,37,550,s.mute,-39)
    mark=''.join(path(e.attrib['d'],SNOW) for e in ET.parse(ROOT/'logo.svg').getroot())
    return body+at(902,53,mark,.63)+tx('AgxntSix',982,101,39,700,SNOW,-39)

def navigation(s):
    tx=s.text
    body=symbol('store',65,227,s.fg)+tx('All locations',87,234,20,650)
    body+=symbol('down',214,228,s.mute,.8)
    body+=line('M52 274H220',s.edge,1)
    for i,name in enumerate(NAV):
        y=318+54*i
        if name in PAGES:
            start,end=PAGES[name]
            shade='#403A2A' if s.dark else '#F1DFD9'
            body+=show(s,rect(45,y-22,182,44,s.tint,10),start-.24,start+.09,rise=.1,fall=.08)
            body+=show(s,rect(45,y-22,182,44,shade,10),start,end+.1,i==0,rise=.13,fall=.11)
            body+=show(s,rect(45,y-11,4,22,s.accent,2),start,end+.1,i==0,rise=.13,fall=.11)
        body+=symbol(name,66,y,s.fg)+tx(name,89,y+7,20,550)
        if name=='Tasks':
            body+=show(s,disk(207,y,5,s.accent),REFUND,APPROVE+.15,True)
    body+=line('M52 747H220',s.edge,1)
    return body+tx('Sample data',55,788,18,550,s.mute)

def console(s):
    body=shadow(32,178,1136,636,23,19)
    body+=rect(32,178,1136,636,s.paper,23)
    body+=path('M55 178H240V814H55Q32 814 32 791V201Q32 178 55 178Z',
               '#242322' if s.dark else '#F4F0EC')
    body+=line('M240 179V813M240 274H1167',s.edge,1.25)
    body+=rect(32,178,1136,636,'none',23,'#56514D' if s.dark else '#D8CFC7',1.5)
    body+=navigation(s)
    for i,h in enumerate((10,19,29,17,23,12)):
        bar=rect(-1.8,-h/2,3.6,h,s.accent,1.8)
        pulse=[(0,NORMAL),(.35,(0,0,1,.34,0,1)),(.7,NORMAL),(1.05,(0,0,1,.6,0,1)),(1.4,NORMAL)]
        body+=at(782+i*6,228,s.anim(bar,pulse,1.4,i*.12))
    body+=s.text('AI agents online',824,235,21,550,s.mute)
    body+=line('M1016 214v26',s.edge,1.4)
    return body+symbol('search',1058,227,s.mute)+symbol('bell',1114,227,s.mute)

def channel(s,key,x,y):
    return rect(x-26,y-26,52,52,s.tint,15)+at(x,y,icon(key,s.fg),.9)

def alternate(s,base,changed,start,end):
    still_changed=start<=REFUND<end
    def layer(content,first,second,still):
        frames=[(0,first),(start,second),(end,first),(HERO_PERIOD,first)]
        return s.anim(content,frames,HERO_PERIOD,still=still,step=True)
    return (layer(base,NORMAL,HIDDEN,HIDDEN if still_changed else NORMAL)
            +layer(changed,HIDDEN,NORMAL,NORMAL if still_changed else HIDDEN))

def panel(s,x,y,w,h):
    return rect(x,y,w,h,'#242321' if s.dark else '#FFFFFF',16,s.edge,1.2)

def summaries(s):
    body=''
    for i,(label,key) in enumerate([('Sales','Reports'),('Calls','Calls'),('Leads','Leads'),('Needs you','Tasks')]):
        x=268+i*222
        surface=panel(s,x,298,206,132)
        start=MISSED+.08*i
        frames=[(0,NORMAL),(start,move(alpha=.55)),(start+.42,NORMAL),(HERO_PERIOD,NORMAL)]
        body+=s.anim(surface,frames,HERO_PERIOD,still=NORMAL)
        def metric(value,note,attention=False):
            c=s.accent if attention else s.fg
            return (s.text(value,x+18,380,36,700,c,-38,limit=170)
                    +s.text(note,x+18,408,18.5,550,s.mute,limit=170))
        mark=symbol(key,x+176,324,s.mute,.93)
        if label=='Sales':
            data=metric('On track','Ahead of last week')
        elif label=='Calls':
            data=alternate(s,metric('38 of 38','All answered'),metric('37 of 38','Midtown missed call'),
                           MISSED,ANSWERED)
        elif label=='Leads':
            data=alternate(s,metric('12 new','All replied to'),metric('12 new','1 reply pending'),
                           MISSED,REPLIED)
        else:
            alert=rect(x,298,206,132,'#352F21' if s.dark else '#FBF0EB',16,s.accent,1.3)
            mark=alternate(s,mark,symbol('clock',x+176,324,s.accent,.93),REFUND,APPROVE)
            data=alternate(s,metric('0','Nothing waiting'),alert+metric('1','Refund approval',True),
                           REFUND,APPROVE)
        if label in ('Calls','Leads'):
            finish=ANSWERED if label=='Calls' else REPLIED
            rim=rect(x,298,206,132,'none',16,s.accent,1.5)
            body+=show(s,rim,finish-.28,finish+.48,rise=.26,fall=.46)
        data+=s.text(label,x+18,331,20,550)+mark
        frames=[(0,NORMAL),(start,move(y=3,alpha=.84)),(start+.42,NORMAL),(HERO_PERIOD,NORMAL)]
        body+=s.anim(data,frames,HERO_PERIOD,still=NORMAL)
    return body

def work_bar(s,y,done,finish):
    def count(value):
        return s.text(f'{value} of 10 done',575,y+6,19,550,s.mute,limit=112)
    body=alternate(s,count(done+1),count(done),MISSED,finish) if finish else count(done)
    for j in range(10):
        x=410+j*15
        body+=rect(x,y-8,11,16,s.edge,2.5)
        start=.22+j*.065
        if j<done:
            dim=(0,0,.78,1,0,.48)
            frames=[(0,NORMAL),(MISSED,dim),(start,dim),(start+.24,NORMAL),(HERO_PERIOD,NORMAL)]
            still=NORMAL
        elif j==done and finish:
            dim=(0,0,.5,1,0,.48)
            half=(0,0,.5,1,0,1)
            frames=[(0,NORMAL),(MISSED,dim),(start,dim),(start+.24,half),
                    (finish-.34,half),(finish,NORMAL),(HERO_PERIOD,NORMAL)]
            still=half if finish>REFUND else NORMAL
        else:
            continue
        fill=s.anim(rect(0,-8,11,16,s.accent,2.5),frames,HERO_PERIOD,still=still)
        body+=at(x,y,fill)
    return body

def badge(s,y,label):
    alert=label=='Needs you'
    color=s.accent if alert else s.fg
    bg=('#473D23' if s.dark else '#F6E3DD') if alert else s.tint
    width=layout(label,18,550,-24)[1]+26
    return (rect(822-width,y-17,width,34,bg,17)
            +s.text(label,822-width/2,y+6,18,550,color,-24,'mid'))

def locations(s):
    body=panel(s,268,448,576,340)+s.text('Locations',290,490,26,650)
    body+=s.text("Today's work",822,489,18,550,s.mute,align='end')
    rows=[('Midtown',8,ANSWERED),('Riverside',6,REPLIED),('Uptown',8,APPROVE),('Lakeside',10,None)]
    for i,(name,done,finish) in enumerate(rows):
        y=549+68*i
        body+=line(f'M290 {y-34}H822',s.edge,1)
        body+=s.text(name,290,y+7,22,650,limit=106)+work_bar(s,y,done,finish)
        good=badge(s,y,'On track')
        if name=='Midtown':
            body+=alternate(s,good,badge(s,y,'In progress'),MISSED,ANSWERED)
        elif name=='Riverside':
            body+=badge(s,y,'In progress')
        elif name=='Uptown':
            body+=alternate(s,good,badge(s,y,'Needs you'),REFUND,APPROVE)
        else:
            body+=good
    return body

def coming_up(s):
    body=panel(s,860,448,280,340)+s.text('Coming up',882,490,26,650)
    body+=symbol('clock',1106,481,s.mute)+line('M882 515H1118',s.edge,1)
    body+=line('M893 551V723',s.edge,1.5)
    for i,(event,date) in enumerate([('Payroll review','Fri'),('New hire starts','Mon'),('Lease renewal','Jan 15')]):
        y=551+i*86
        body+=disk(893,y,6,s.edge)+disk(893,y,3.5,s.mute)
        body+=s.text(date,916,y+6,18,550,s.mute)
        body+=s.text(event,916,y+34,22,650,limit=200)
    return body

def dashboard(s):
    return page(s,'Status',summaries(s)+locations(s)+coming_up(s))

def pressed(s,button,x,y,t):
    frames=[(0,NORMAL),(t-.12,NORMAL),(t,move(scale=.94)),(t+.12,NORMAL),(HERO_PERIOD,NORMAL)]
    return at(x,y,s.anim(button,frames,HERO_PERIOD))

def calls(s):
    tx=s.text
    body=channel(s,'phone',346,348)+tx('Midtown',393,345,29,650)
    body+=tx('AI called back',394,375,22,550,s.mute)
    body+=at(941,349,icon('calendar',s.accent),.9)+tx('Visit booked',967,357,24,650)
    body+=rect(319,418,804,103,s.tint,16)
    play=path('M-6 -11L11 0L-6 11Z',s.paper,s.paper,1.8)
    pause=rect(-7,-9,5,18,s.paper,1)+rect(3,-9,5,18,s.paper,1)
    control=disk(0,0,27,s.accent)+show(s,play,3,PLAY+.04,fall=.06)
    control+=show(s,pause,PLAY+.04,7.6,rise=.06)
    body+=pressed(s,control,370,470,PLAY)
    for i in range(84):
        h=7+50*abs(sin(i*.47)*sin(.12*i+.32)*sin(1.37*i+.54))
        bar=rect(431+i*8,470-h/2,4.5,h,s.mute,2.25)
        body+=group(bar,attrs=' opacity=".38"')
        color=rect(431+i*8,470-h/2,4.5,h,s.accent,2.25)
        body+=show(s,color,PLAY+.04+i*.021,7.6,rise=.06)
    body+=tx('Transcript',320,589,22,550,s.mute)
    body+=spark(332,635,s.accent)+tx('AI agent',358,644,24,650)
    body+=tx('“You’re booked for tomorrow at 10.”',482,644,28,550,limit=640)
    return page(s,'Calls',body)

def tasks(s):
    tx=s.text
    body=channel(s,'order',346,348)+tx('Uptown',393,345,29,650)
    body+=tx('Late order',394,375,22,550,s.mute)
    body+=tx('Refund the delivery fee?',318,464,41,700,track=-39)
    body+=tx('The order arrived after the promised time.',320,515,25,550,s.mute)
    body+=spark(332,554,s.accent)+tx('AI notified the customer.',357,562,23,550,s.mute)
    body+=line('M319 599H1123',s.edge,1.2)
    request=symbol('clock',333,651,s.accent)+tx('Needs your approval',361,659,23,550)
    request+=tx('Decline',840,659,22,550,s.mute,align='mid')
    button=rect(-95,-31,190,62,s.accent,13)+tick(-59,0,s.paper,.95)
    button+=tx('Approve',15,8,24,650,s.paper,align='mid')
    request+=pressed(s,button,1028,651,APPROVE)
    body+=show(s,request,6,APPROVE+.22,fall=.1)
    confirm=disk(339,651,19,s.accent)+tick(339,651,s.paper)
    confirm+=tx('Approved. Delivery fee refunded.',376,660,26,650)
    body+=show(s,confirm,APPROVE+.22,12,dy=6)
    return page(s,'Tasks',body)

def pointer(s):
    arrow='M0 0L9 33L15 22L23 36L30 32L22 19L35 18Z'
    ink,fill=(INK,SNOW) if s.dark else (SNOW,INK)
    cursor=at(0,2,path(arrow,INK,INK,3,attrs=' opacity=".27"'))+path(arrow,fill,ink,2.4)
    frames=[(0,move(552,475))]
    def travel(t,x,y,bend=0,arc=0):
        t0,(x0,y0,*_)=frames[-1]
        for j in range(1,13):
            u=j/12
            p=u*u*(3-2*u)
            q=4*p*(1-p)
            frames.append((t0+u*(t-t0),move(x0+p*(x-x0)+q*arc,y0+p*(y-y0)+q*bend)))
    def click(t,x,y,bend=-9,arc=0):
        travel(t-.15,x,y,bend,arc)
        frames.extend([(t-.09,move(x,y)),(t,move(x,y,.81)),(t+.12,move(x,y))])
    travel(1.42,607,471,4)
    travel(2.84,625,475,-4)
    travel(3.86,589,472,2)
    click(CALLS,163,429,-16)
    click(PLAY,364,521,7)
    travel(6.1,511,580,20)
    click(TASKS,178,535,5)
    travel(7.86,675,618,67)
    travel(8.34,993,621,-7)
    click(APPROVE,1086,698,-14,30)
    travel(9.63,919,613,-27,42)
    travel(10,257,608,12)
    click(STATUS,169,321,9,17)
    travel(11.22,240,468,17,-28)
    travel(12.14,471,473,-40)
    travel(HERO_PERIOD,552,475,3)
    return s.anim(at(0,0,cursor,.93),frames,HERO_PERIOD,still=HIDDEN,linear=True)

def hero(s):
    s.period=HERO_PERIOD
    body=masthead(s)+console(s)+dashboard(s)+calls(s)+tasks(s)+pointer(s)
    s.save('hero',850,'Control Terminal. Run every location from one screen.',
           'Business status across four locations. AI agents return a missed call in Midtown and book a visit, reply to a Riverside lead and check a late Uptown order. The owner approves a delivery fee refund. Everything is handled.',body)

def number(s,words,x,y,size,c,delay):
    placed,_,scale=layout(words,size,750,-44)
    content=''
    for i,(name,pos) in enumerate(placed):
        key=s.glyph(750,name)
        glyph=group(f'<use xlink:href="#{key}"/>',f'scale({n(scale)} -{n(scale)})',f' fill="{c}"')
        amp=size*.12
        bounce=[(0,NORMAL),(.26,(0,amp*.24,1,.945,0,1)),(.75,(0,-amp,1,1.04,0,1)),
                (1.17,(0,amp*.12,1,.975,0,1)),(1.5,NORMAL),
                (6,NORMAL),(6.65,move(y=-amp*.8)),(7.43,NORMAL),(12,NORMAL)]
        content+=at(pos*scale,0,s.anim(glyph,bounce,12,-(delay+.16*i)))
    return group(content,f'translate({x} {y})',f' aria-label="{words}"')

def activity(s):
    body=''
    for i in range(29):
        cells=''
        for j in range(5):
            k=(i*31+j*43+i*j*7+i**2*3+j**3)%17
            color=['#92493E','#A05547','#B26753','#D1936B','#F9D863'][min(4,k//4)]
            square=rect(-7,-7,14,14,color,3)
            bright=rect(-7,-7,14,14,GOLD,3)
            flash=[(0,HIDDEN),(.38,move(0,-2,1.08)),(.94,HIDDEN),(6,HIDDEN),(6.6,move(scale=1.12)),(7.3,HIDDEN),(12,HIDDEN)]
            cells+=at(0,19*j,square+s.anim(bright,flash,12,-.172*i-.1*j,HIDDEN))
        pulse=[(0,NORMAL),(.54,move(y=-10)),(1.15,NORMAL),(6,NORMAL)]
        body+=at(51+17.8*i,305,s.anim(cells,pulse,6,-i*.172))
    return body

def proof(s):
    body=path('M8 40Q8 8 40 8H757L574 412H40Q8 412 8 380Z','url(#brick)')
    body+=number(s,'$100M+',36,184,155,SNOW,0)
    body+=s.text('generated with clients',46,252,46,550,SNOW,-43,limit=581)
    body+=activity(s)
    body+=number(s,'894B+',769,141,123,s.fg,1.62)
    body+=s.text('AI tokens used',777,195,38,550,s.mute,-39)
    body+=number(s,'238K+',667,322,89,s.fg,3.12)
    body+=s.text('commits',673,373,35,550,s.mute,-38)
    body+=number(s,'100+',959,322,89,s.fg,4.55)
    body+=s.text('projects',966,373,35,550,s.mute,-38)
    s.save('proof',420,'$100M+ generated with clients','894B+ AI tokens used, 238K+ commits, 100+ projects',body)

def voice(s):
    body=shadow(-153,-69,306,138,31)
    body+=rect(-153,-69,306,138,INK,31,'#534D48')
    body+=disk(-122,-27,6,GOLD)+s.text('Live call',-105,-19,24,650,SNOW)
    body+=wave(s,-123,23,26,7,55,GOLD)
    body+=disk(98,4,31,'#A24134')+at(98,3,icon('phone',SNOW),1,135)
    return at(0,0,body,angle=-3)

def arrow(s,x,y,distance,c,delay):
    arrow=line(f'M0 0H{distance}m-7 -7l7 7 -7 7',c,2.5)
    travel=[(0,move(-3,alpha=.45)),(.65,move(3)),(1.5,move(-3,alpha=.45))]
    return at(x,y,s.anim(arrow,travel,1.5,-delay,NORMAL))

def team(s):
    body=''
    for i,(name,symbol) in enumerate([('Intake','phone'),('Booking','calendar'),('Follow-up','mail')]):
        x=110*(i-1)
        if i:
            body+=arrow(s,x-63,-11,17,s.mute,i*.48)
        badge=disk(0,0,35,s.tint)+icon(symbol,s.fg)
        active=disk(0,0,35,BRICK)+icon(symbol,SNOW)
        active+=disk(25,23,14,INK)+tick(25,23,GOLD,.72)
        badge+=window(s,active,1.3*i,5.78,6,True,dy=0,duration=.25)
        bounce=[(0,NORMAL),(.55,move(y=-11)),(1.15,NORMAL),(6,NORMAL)]
        body+=at(x,-11,s.anim(badge,bounce,6,-1.3*i))
        body+=s.text(name,x,64,21,550,s.fg,align='mid',limit=107)
    return body

def auto(s):
    body=shadow(-144,-73,288,146,22,11)
    body+=rect(-144,-73,288,146,s.paper,22,s.edge,1.5)
    for i,(name,symbol) in enumerate([('New booking','calendar'),('Send email','mail')]):
        y=i*68-34
        body+=at(-113,y,icon(symbol,s.accent),.9)
        body+=s.text(name,-87,y+7,22,550,limit=146)
        switch=rect(-27,-16,54,32,s.edge,16)
        switch+=window(s,rect(-27,-16,54,32,BRICK,16),.4+i,4.8+i,6,True,dy=0,duration=.31)
        knob=[(0,NORMAL),(.4,NORMAL),(.71,move(22)),(4.49,move(22)),(4.8,NORMAL),(6,NORMAL)]
        switch+=s.anim(disk(-11,0,12,SNOW),knob,6,-i,move(22))
        body+=at(98,y,switch)
    return body+line('M-124 0h248',s.edge,1.4)

def growth(s):
    body=s.text('Bookings',-142,-43,24,650,SNOW)
    for i,h in enumerate([21,33,26,48,41,65,71,76,102,119]):
        x=-130+29*i
        bar=rect(-10,-h,20,h,'#B86957',5)
        frames=[(0,(0,0,1,.55,0,1)),(1.36,NORMAL),(4.1,NORMAL),(6,(0,0,1,.55,0,1))]
        body+=at(x,72,s.anim(bar,frames,6,-.19*i,NORMAL))
    pts=[(-139,28),(-84,6),(-54,12),(4,-26),(39,-18),(92,-63),(133,-77)]
    d='M'+'L'.join(f'{x} {y}' for x,y in pts)
    body+=line(d,GOLD,5)
    dot=disk(0,0,10,INK)+disk(0,0,6,GOLD)
    travel=[(0,move(*pts[0],alpha=0)),(.18,move(*pts[0]))]
    travel+=[(.18+i*.58,move(*p)) for i,p in enumerate(pts[1:],1)]
    travel+=[(3.98,move(*pts[-1],alpha=0)),(4,travel[0][1])]
    return body+s.anim(dot,travel,4,still=move(*pts[-1]),linear=True)

def cup(c):
    return line('M-11 -6H7V2Q7 9 0 9H-4Q-11 9 -11 2ZM7 -5H10Q16 -5 14 0Q13 4 7 4M-12 13H10M-6 -11V-15M1 -11V-15',c,2.4)

def wallet(s):
    back=rect(-139,-78,278,147,'#B09D8A',18)
    back+=at(0,9,rect(-142,-74,284,144,INK,18),angle=-3)
    card=shadow(-147,-61,294,138,21,9)+rect(-147,-61,294,138,'url(#brick)',21,'#9C594C')
    card+=at(-112,-26,cup(SNOW),.91)+s.text('Coffee Club',-88,-18,25,700,SNOW)
    card+=''.join(rect(66+i*4,-36,w,24,SNOW) for i,w in enumerate((2,1,3,1,2,3,2,1,1,3,2,1,2,3)))
    for i in range(5):
        x=-103+i*51.5
        card+=disk(x,30,22,'#B87362')+disk(x,30,20,'#692C24')
        stamp=disk(0,0,20,GOLD)+at(0,0,cup(INK),.77)
        if i>=2:
            start=.65+(i-2)*1.32
            f=[(0,HIDDEN),(start,move(y=-13,scale=1.3,angle=-25,alpha=0)),
               (start+.32,move(scale=.85)),(start+.52,NORMAL),(5.46,NORMAL),(6,HIDDEN)]
            stamp=s.anim(stamp,f,6,still=NORMAL)
        card+=at(x,30,stamp)
    f=[(0,move(angle=3)),(3,move(y=-5,angle=-1)),(6,move(angle=3))]
    return at(0,-21,at(0,0,back,angle=-5)+s.anim(card,f,6))

def evidence(s):
    body=shadow(-152,-78,304,156,16,12)
    body+=rect(-152,-78,304,156,s.paper,16,s.edge,1.5)
    for i,name in enumerate(['Claim','Source']):
        y=-34+68*i
        body+=s.text(name,-137,y+8,21,550,s.mute)
        strip=rect(0,-18,150,36,s.tint,6)
        highlight=[(0,move(scale=.001,alpha=0)),(.06,(0,0,.01,1,0,1)),(.92,NORMAL),(4.96,NORMAL),(5.39,HIDDEN),(6,move(scale=.001,alpha=0))]
        body+=at(-66,y,s.anim(strip,highlight,6,-.6*i,NORMAL))
        body+=s.text(('Delivered','Signed receipt')[i],9,y+7,20,650,align='mid',limit=136)
    body+=line('M-136 0H76',s.edge,1.4)
    body+=line('M90 -34H115V34H90',s.mute,2)
    mark=disk(0,0,23,BRICK)+tick(0,0,SNOW,1.15)
    f=[(0,HIDDEN),(1.62,move(scale=.35,alpha=0)),(1.99,move(scale=1.17)),(2.25,NORMAL),
       (5.06,NORMAL),(5.38,HIDDEN),(6,HIDDEN)]
    return body+at(115,0,s.anim(mark,f,6,still=NORMAL))

def builds(s):
    body=path('M8 40Q8 8 40 8H483L384 552H40Q8 552 8 520Z','url(#brick)')
    for x,y,label,art in [
        (213,124,'Voice AI',voice),(624,124,'AI agent teams',team),(1004,124,'Automations',auto),
        (196,396,'Growth systems',growth),(595,396,'Web and mobile apps',wallet),
        (1004,396,'Evidence reports',evidence)]:
        body+=at(x,y-5,art(s))
        body+=s.text(label,x,y+119,36,700,SNOW if x<300 else s.fg,-39,'mid',363)
    for x,y,d in [(381,114,0),(786,114,.5),(355,394,.7),(773,394,1)]:
        body+=arrow(s,x,y,31,'#D69881' if x<400 else s.mute,d)
    s.save('builds',560,'What I build',
           'Voice AI, AI agent teams, automations, growth systems, web and mobile apps, and evidence reports.',body)

if __name__=='__main__':
    parser=argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--preview',action='store_true')
    args=parser.parse_args()
    for scene in (hero,proof,builds):
        for dark in (True,False):
            scene(Scene(dark,args.preview))

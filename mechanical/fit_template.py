"""Render the A4 (1:1) fit-check sheet. Coordinates below are all in mm."""
import os
from pathlib import Path

from reportlab.lib.colors import HexColor
from reportlab.lib.pagesizes import A4, landscape
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.pdfgen.canvas import Canvas
from pypdf import PdfReader

root = Path(__file__).resolve().parents[1]
out = root / 'build' / 'water-case-v1' / 'fit-check.pdf'
out.parent.mkdir(parents=True, exist_ok=True)
font_dir = Path(os.environ.get('FIT_FONT_DIR', Path(os.environ.get('WINDIR', 'C:/Windows')) / 'Fonts'))
for key, font in [('regular','msyh.ttc'), ('bold','msyhbd.ttc'),
                  ('mono','consolab.ttf'), ('black','arialbd.ttf')]:
    source = font_dir / font
    if not source.is_file():
        raise FileNotFoundError(f'{source}: set FIT_FONT_DIR to a folder with the four fonts.')
    pdfmetrics.registerFont(TTFont(key, str(source), subfontIndex=0))
c = Canvas(str(out), pagesize=landscape(A4), pageCompression=1, invariant=1)
c.setTitle('自动换水控制箱  |  双板试装纸样 1:1')
c.setSubject('GK21-SPTM rev0.3 与 12 V 三探针水控板  /  A4 横向  /  毫米')
c.setAuthor('water-auto-exchange')
c.scale(mm, mm)
c.setLineCap(1)
c.setLineJoin(1)
NAVY='#162F41'
GREY='#486375'
MID='#78929C'
LIGHT='#BDCDD2'
MINT='#007568'
ORANGE='#A74519'
WHITE='#FFFFFF'

def stroke(col,width=0.2,dash=()):
    c.setStrokeColor(HexColor(col)); c.setLineWidth(width); c.setDash(list(dash))

def line(x,y,x2,y2,col=NAVY,width=0.2,dash=()):
    stroke(col,width,dash); c.line(x,y,x2,y2)

def box(x,y,w,h,r=0,edge=NAVY,width=0.2,fill=None,dash=()):
    stroke(edge or NAVY,width,dash)
    if fill: c.setFillColor(HexColor(fill))
    c.roundRect(x,y,w,h,r,fill=bool(fill),stroke=bool(edge))

def circle(x,y,r,col=NAVY,width=0.2,fill=WHITE):
    stroke(col,width)
    if fill: c.setFillColor(HexColor(fill))
    c.circle(x,y,r,fill=bool(fill),stroke=1)

def txt(x,y,text,size=9,col=NAVY,font='regular',anchor='l',angle=0,maxw=None):
    c.saveState(); c.translate(x,y); c.rotate(angle); c.setFillColor(HexColor(col))
    c.setFont(font,size/mm)
    wid = pdfmetrics.stringWidth(text,font,size/mm)
    if maxw is not None:
        assert wid < maxw,(wid,maxw,text)
    c.drawString({'l':0,'c':-wid/2,'r':-wid}[anchor],0,text)
    c.restoreState()

def mid(x,y,s,*args,**kwargs): txt(x,y,s,*args,anchor='c',**kwargs)
def cross(x,y,r=2.5,col=MID):
    line(x-r,y,x+r,y,col,0.13); line(x,y-r,x,y+r,col,0.13)

def arrow(x,y,col,sz=1.5):
    line(x-sz,y+sz,x,y,col,0.35); line(x+sz,y+sz,x,y,col,0.35)

def horiz(x0,x1,y,txtval,col=GREY,fontsize=8):
    line(x0,y,x1,y,col,0.16)
    for x in (x0,x1):
        line(x-.9,y-.9,x+.9,y+.9,col,0.22)
    wid = pdfmetrics.stringWidth(txtval,'mono',fontsize/mm)
    box((x0+x1-wid)/2-1,y-1.8,wid+2,3.6,edge=None,fill=WHITE)
    mid((x0+x1)/2,y-.95,txtval,fontsize,col,'mono')

# Body axes are front-view coordinates with the exit rail at bottom.
c.saveState(); c.translate(14,21)
box(0,0,200,168,10,NAVY,.45,'#F0F4F5')
box(3.2,3.2,193.6,161.6,6.8,GREY,.21,WHITE)
for x in (9,191):
    for y in (9,159):
        circle(x,y,5.5,NAVY,.29,'#F0F4F5')
        cross(x,y,2.4)
for x in (26,174):
    for y in (-8,176):
        box(x-4.3,y-2.3,8.6,4.6,2.3,NAVY,.28,WHITE)
        cross(x,y,3.1)
        line(x-5.7,y,x+5.7,y,MID,.13)

line(-5,0,-5,168,GREY,.17)
for y in (0,168):
    line(-6.3,y,8.5,y,GREY,.14); line(-5.9,y-.9,-4.1,y+.9,GREY,.22)
box(-6.8,79,3.6,10,edge=None,fill=WHITE)
mid(-4,84,'168',8.5,GREY,'mono',angle=90)
horiz(0,200,-2.65,'200',GREY,8.5)
for x in (0,200):
    line(x,-4,x,8,GREY,.13)
mid(100,-10.1,'开盖正视图    /    安装时出线口朝下',9.3,NAVY,'bold')

# Full-length scale bar. Every tenth millimetre has a heavier tick.
mid(100,179.25,'打印后核对两端刻线间距为 100 mm',8.6,NAVY,'bold')
line(50,173.9,150,173.9,NAVY,.27)
for d in range(101):
    h = 3.1 if d%10==0 else (2.05 if d%5==0 else 1.05)
    line(50+d,173.9,50+d,173.9+h,NAVY,.28 if d%10==0 else .12)
mid(46.9,173.55,'0',8.5,NAVY,'mono')
mid(155.2,173.55,'100',8.5,NAVY,'mono')

# The only holes shown here are in the removable trays, not in the PCBs.
for lt,rt,holes,col,tint,title,subt in (
    (7,111,(20,98),MINT,'#F1F9F6','通信板','GK21-SPTM  rev0.3'),
    (123,193,(134,182),ORANGE,'#FFF6EF','三探针水控板','12 V   /   A B C')):
    cx=(lt+rt)/2
    box(lt,29,rt-lt,122,4,NAVY,.30,'#F7F9FA')
    slots = [(31,53), (65,87)] if lt==7 else [(143,155), (161,173)]
    for y in (34,146):
        for x in holes:
            circle(x,y,1.75,NAVY,.23)
            cross(x,y,2.65)
        for a,b in slots:
            box(a,y-1.8,b-a,3.6,1.8,NAVY,.23,WHITE)
    x0=lt+4; x1=rt-4
    box(x0,40,x1-x0,100,0,col,.28,tint,(2.2,1.35))
    for x in range(x0+10,x1-1,10):
        for y in range(50,140,10):
            if 69<y<111 and abs(x-cx)<25: continue
            cross(x,y,.55,LIGHT)
    for x,s in [(x0,1),(x1,-1)]:
        for y,t in [(40,1),(140,-1)]:
            line(x,y,x+s*4.4,y,col,.53)
            line(x,y,x,y+t*4.4,col,.53)
    mid(cx,99,title,15,col,'bold')
    mid(cx,92.2,subt,9.6,NAVY,'mono')
    line(cx-4,87.6,cx+4,87.6,col,.45)
    mid(cx,80.6,f'{x1-x0} × 100 mm',13.4,col,'black')
    mid(cx,74.9,'建议放板范围',8.9,GREY)
    mid(cx,157.75,f'托板  {rt-lt} × 122',8.7,GREY,'bold')
mid(118.3,88.8,'板间走线',9.6,GREY,'bold',angle=90)
horiz(111,123,56,'12',GREY,8)

# Section through the bottom wall and the removable gland plates.
box(23,-.4,154,4.2,edge=None,fill=WHITE)
box(18,2.6,164,4,edge=GREY,width=.16,fill='#DFE9ED')
for x in (23,177):
    line(x,0,x,2.6,NAVY,.24)
for i,(abbr,desc,x,diameter) in enumerate([
        ('ANT','天线',30,5),('USB','调试',58,7),('DC','电源',86,8.4),
        ('FILL','补水',114,7.4),('DRAIN','排水',142,7.4),('ABC','探针束',170,9.4)]):
    col = GREY if i<2 else NAVY
    mid(x,22,abbr,10.7,col,'mono')
    mid(x,17,desc+(' · 选配' if i<2 else ''),8.8,col,'regular')
    mid(x,12.5,f'Ø{diameter:g}',8.8,col,'black')
    if i>=2:
        box(x-diameter/2,2.48,diameter,4.24,edge=None,fill=WHITE)
    for side in (-1,1):
        sx=x+side*diameter/2
        line(sx,2.6,sx,6.6,col,.15,(.6,.6) if i<2 else ())
    line(x,10.6,x,1,col,.34,(1.15,1) if i<2 else ())
    arrow(x,.95,col,1.35)
c.restoreState()

# Sidebar
xl=226; xr=287
line(220,10,220,200,LIGHT,.22)
txt(xl,195.2,'自动换水控制箱',11,MINT,'bold')
txt(xl,184.6,'双板试装纸样',21,NAVY,'bold')
txt(xl,176.9,'A4 横向    /    1:1    /    单位 mm',9.4,GREY,'bold')
line(xl,171.8,xr,171.8,NAVY,.52)

def group(y,num,head,body):
    txt(xl,y,num,11.8,MINT,'mono')
    txt(xl+7.4,y,head,11.1,NAVY,'bold')
    for i,t in enumerate(body):
        txt(xl,y-6.65-5.45*i,t,9.3,NAVY,'regular',maxw=61.2)
group(162,'01','先校验比例',[
    '选「实际大小」或 100% 打印，',
    '关闭「适合页面」。用尺量顶部',
    '校验线，长度应为 100 mm。'])
group(132.8,'02','放上两块实板',[
    '把实板放进虚线框，带上插头，',
    '核对线束能否绕开螺柱和板边。',
    '中间留 12 mm 给板间连线。'])
group(103.6,'03','按实板转印孔位',[
    '图中小圆孔用于固定托板。请将',
    '各块电路板的实际孔位转印到',
    '对应托板上，再单独加工。'])
group(74.4,'04','从底边引线',[
    '四个实线箭头标出常用线口。',
    '虚线箭头为天线和 USB 选配位。',
    'Ø 表示线口直径，单位为毫米。'])
line(xl,49.9,xr,49.9,LIGHT,.31)
txt(xl,42.7,'核对标记',10.2,NAVY,'bold')
for y,label,kind in [
    (35.8,'托板固定孔   Ø3.5','hole'),
    (29.05,'盖板螺柱   Ø11','post'),
    (22.3,'挂耳槽   8.6 × 4.6','slot'),
    (15.55,'板区内十字间距   10','grid')]:
    x=xl+4.5
    if kind=='hole':
        circle(x,y,1.75,NAVY,.23); cross(x,y,2.65)
    elif kind=='post':
        circle(x,y,2.25,NAVY,.23,'#F0F4F5'); cross(x,y,1.45)
    elif kind=='slot':
        box(x-4.3,y-2.3,8.6,4.6,2.3,NAVY,.24,WHITE); cross(x,y,2.4)
    else:
        cross(x-2,y,.65,GREY); cross(x+2,y,.65,GREY)
    txt(xl+12,y-1.18,label,9.1,GREY,'regular')
c.showPage(); c.save()
r=PdfReader(out)
assert len(r.pages)==1
p=r.pages[0]
assert abs(float(p.mediabox.width)/mm-297)<.001 and abs(float(p.mediabox.height)/mm-210)<.001
for s in ('三探针水控板','96 × 100 mm','62 × 100 mm','双板试装纸样','100 mm','Ø3.5'):
    assert s in p.extract_text(),s
print(out, out.stat().st_size)

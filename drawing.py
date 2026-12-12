"""Dimensioned schematic of the nominal SL1 anchor, units mm."""
import os

# Use the distributed DejaVu fonts even on hosts without a system font inventory.
os.environ['MPL_IGNORE_SYSTEM_FONTS'] = '1'
import matplotlib
matplotlib.use('Agg')
import matplotlib.pyplot as plt
from matplotlib.patches import Rectangle,Circle

ink='#172c39'
teal='#006993'
accent='#be4b13'
fig,ax=plt.subplots(figsize=(12,6.4))
ax.set_aspect('equal')
ax.axis('off')
ax.set_xlim(-73,289)
ax.set_ylim(-94,98)
fig.subplots_adjust(left=.01,right=.99,top=.99,bottom=.01)
def box(x,y,w,h,color='#dae4e8'):
    ax.add_patch(Rectangle((x,y),w,h,facecolor=color,edgecolor=ink,lw=1.1))
def label(x,y,s,size=10,c=ink,weight='normal',**kwargs):
    ax.text(x,y,s,ha='center',va='center',color=c,fontsize=size,weight=weight,**kwargs)
def dim(p1,p2,s,x,y,angle=0):
    ax.annotate('',xy=p2,xytext=p1,arrowprops=dict(arrowstyle='<->',color=teal,lw=1.2,shrinkA=0,shrinkB=0))
    label(x,y,s,10,teal,'bold',rotation=angle,bbox=dict(facecolor='white',edgecolor='none',pad=1))
def call(p1,p2,s):
    ax.annotate(s,xy=p1,xytext=p2,ha='center',fontsize=10,color=ink,arrowprops=dict(arrowstyle='-',color=ink))
label(108,88,'Second Lab    /    SL1     •     Anchor assembly',18,ink,'bold')
label(40,71,'AXIAL SECTION     ·     mm',11,teal,'bold')
label(216,71,'PLATE FACE     ·     mm',11,teal,'bold')
box(0,40,120,10)
box(0,-50,120,10)
box(-20,7,20,53,'#f7d6c0')
box(-20,-60,20,53,'#f7d6c0')
box(99.47,-40,15,80)
box(99.47,-3,21,6,teal)
for x in (104,110):
    for y in (-39,39):
        ax.add_patch(Circle((x,y),1.2,color=ink))
for y in (-45,45):
    box(0,y-1.5,2,3,ink)
ax.plot([-67,134],[0,0],lw=.75,ls='-.',color='#82949c')
label(49,13,'500 mL',14,ink,'bold')
label(49,5,'free air volume',9)
for x in (0,99.47):
    ax.plot([x,x],[-50,-68],lw=.7,color=teal)
dim((0,-64),(99.47,-64),'99.47',49.7,-64)
dim((12,-40),(12,40),'Ø80',12,0,90)
dim((-20,-66),(0,-66),'20',-10,-72)
dim((-32,-7),(-32,7),'Ø14',-43,0)
box(-31,33,6,4,teal)
call((-25,35),(-48,50),'Reference')
call((103,0),(132,22),'Flush probe')
call((108,-30),(124,-58),'Piston')
label(-47,-25,'Source on axis',9)
label(-47,-31,'600 from face',9)
box(156,-60,120,120,'#f7d6c0')
for rad,col,style in [(40,ink,'--'),(50,ink,':'),(7,ink,'-')]:
    ax.add_patch(Circle((216,0),rad,edgecolor=col,facecolor='white' if rad==7 else 'none',ls=style))
ax.plot([156,276],[0,0],lw=.6,ls='-.',color=ink)
ax.plot([216,216],[-60,60],lw=.6,ls='-.',color=ink)
dim((156,-67),(276,-67),'120 square',216,-67)
call((222,4),(240,19),'Ø14')
call((183,-23),(201,-20),'Cavity ID')
label(108,-85,'Bore and plate vary by ticket.  Reference tip sits 35 mm off axis and 5 mm forward.  See PROTOCOL.md for tolerances.',10)
fig.savefig('paper/assembly.png',dpi=130)

"""Composite: Milky Way band from the all-sky render behind the transparent craft, old against new at 16:9 and 3:2."""
import sys
from PIL import Image, ImageEnhance, ImageFilter
import numpy as np
sky=Image.open('_local/heroes/research_allsky.webp').convert('RGB')
def bg(W,H):
    cw=1150; ch=int(cw*1080/1920); top=600-int(0.36*ch)
    im=sky.crop((1200-cw//2,top,1200+cw//2,top+ch)).resize((1920,1080),Image.BICUBIC)
    im=im.filter(ImageFilter.GaussianBlur(1.6)); a=np.asarray(im,float)/255
    y=(np.arange(1080)/1080-0.36)/0.34; v=0.1+0.62*np.exp(-y*y)
    x=(np.arange(1920)/1920-0.5)/0.62; h=0.45+0.55*np.exp(-x*x)
    a=a*(v*0+1)[:,None,None]*v[:,None,None]*h[None,:,None]
    return Image.fromarray((np.clip(a,0,1)*255).astype('uint8'))
tag=sys.argv[1]; angs=sys.argv[2:]
old=Image.open('assets/img/heroes/gaia.poster.webp').convert('RGB').resize((1620,1080),Image.LANCZOS)
rows=[]
for a in angs:
    fg=Image.open(f'_local/renders/plates/gl/{tag}_{a}.png').convert('RGBA'); c=bg(1920,1080).convert('RGBA'); c.alpha_composite(fg); c=c.convert('RGB')
    c.save(f'_local/renders/plates/gl/{tag}_{a}_comp.png')
    card=c.crop((150,0,1770,1080))
    rows.append((c,card))
S=Image.new('RGB',(1620+1920+40,1080+540+20),(40,40,40))
S.paste(old,(0,0)); S.paste(rows[0][0],(1640,0))
x=0
for c,card in rows: S.paste(card.resize((810,540)),(x,1100)); x+=830
S.paste(old.resize((810,540)),(x,1100))
S.save(f'_local/renders/plates/gl/{tag}_sheet.png')

I='/path/to/reference/images/'  # set to the folder of reference images used for the composite
R=[Image.open(I+'80.webp').convert('RGB'),Image.open(I+'81.png').convert('RGB')]
S2=Image.new('RGB',(S.width,S.height+700),(40,40,40)); S2.paste(S,(0,0)); x=0
for r in R:
    r=r.resize((int(r.width*680/r.height),680)); S2.paste(r,(x,S.height+10)); x+=r.width+20
S2.save(f'_local/renders/plates/gl/{tag}_sheet.png')

"""Bildprojektion und Mausgesten. Geometrie im Speicherkern."""
from PIL import ImageTk, Image
from kern import bearbeitung as b


class Bildansicht:
    def fit(self):
        if self.s:
            self.z = min((self.cv.winfo_width()-36)/self.im.width,(self.cv.winfo_height()-36)/self.im.height)
            self.z = max(.01,self.z)
            self.x,self.y = [(n-round(m*self.z))//2 for n,m in zip((self.cv.winfo_width(),self.cv.winfo_height()),self.im.size)]
            self.draw()

    def zoom(self,k,x=None,y=None):
        if not self.s:
            return
        if x is None:
            x,y = self.cv.winfo_width()/2,self.cv.winfo_height()/2
        z = min(16,max(.01,self.z*k))
        self.x,self.y = round(x+(self.x-x)*z/self.z),round(y+(self.y-y)*z/self.z)
        self.z = z
        self.draw()

    def draw(self):
        c = self.cv
        w,h = self.size = tuple(max(1,round(n*self.z)) for n in self.im.size)
        l,t = max(0,-self.x),max(0,-self.y)
        r,d = min(w,c.winfo_width()-self.x),min(h,c.winfo_height()-self.y)
        c.delete('all')
        if r>l and d>t:
            sx,sy = self.im.width/w,self.im.height/h
            area = (l*sx,t*sy,min(r*sx,self.im.width),min(d*sy,self.im.height))
            part = self.im.resize((r-l,d-t),Image.Resampling.NEAREST if self.z>=1 else Image.Resampling.BILINEAR,area,reducing_gap=2)
            self.photo = ImageTk.PhotoImage(part)
            c.create_image(self.x+l,self.y+t,image=self.photo,anchor='nw')
        self.pc.set(f'{self.z:.1%}')
        self.overlay()

    def overlay(self,box=None):
        c,s = self.cv,self.s
        c.delete('box')
        self.handles = {}
        if box is None and s.plan.box and self.mode!='Original':
            box = b.transformiere(s.plan,s.groesse)[1]
        self.status(box)
        if self.mode!='Rahmen' or box is None:
            return
        l,t,r,d = [round(v*self.size[j%2]/self.im.size[j%2])+(self.x,self.y)[j%2] for j,v in enumerate(box)]
        for col,width in [('black',3),('#ffcc59',1)]:
            c.create_rectangle(l,t,r,d,outline=col,width=width,tags='box')
        for i,x in enumerate((l,(l+r)//2,r)):
            for j,y in enumerate((t,(t+d)//2,d)):
                if (i,j)!=(1,1):
                    self.handles[i,j]=(x,y)
                    c.create_rectangle(x-5,y-5,x+5,y+5,fill='#ffdc83',outline='#14241e',tags='box')

    def press(self,e):
        if not self.s or self.busy:
            return
        self.cv.focus_set()
        hit = next((k for k,(x,y) in self.handles.items() if abs(e.x-x)<=6 and abs(e.y-y)<=6),None)
        pan = e.num==3 or self.mode!='Rahmen'
        if not pan and not hit and self.handles:
            l,t = self.handles[0,0]
            r,d = self.handles[2,2]
            if l<e.x<r and t<e.y<d:
                hit = 'move'
        self.drag = e.x,e.y,self.x,self.y,hit,pan,self.s
        self.pending = None

    def motion(self,e):
        if not self.drag:
            return
        x,y,a,f,hit,pan,s = self.drag
        if pan:
            self.x,self.y = a+e.x-x,f+e.y-y
            self.draw()
            return
        try:
            if hit=='move':
                l,t,r,d = b.transformiere(s.plan,s.groesse)[1]
                dx = max(-l,min(self.im.width-r,round((e.x-x)*self.im.width/self.size[0])))
                dy = max(-t,min(self.im.height-d,round((e.y-y)*self.im.height/self.size[1])))
                self.pending = (l+dx,t+dy,r+dx,d+dy)
            elif hit:
                box = list(b.transformiere(s.plan,s.groesse)[1])
                for j,v in enumerate(hit):
                    if v!=1:
                        n = self.im.size[j]
                        q = round(((e.x-self.x,e.y-self.y)[j])*n/self.size[j])
                        box[j+v] = min(n,max(0,q))
                self.pending = b.validiere(tuple(box),self.im.size)
            else:
                plan = b.auswahl(s,(x,y,e.x,e.y),(self.x,self.y),self.size).plan
                self.pending = b.transformiere(plan,s.groesse)[1]
        except b.Fehler:
            self.pending = None
        self.overlay(self.pending)

    def release(self,e):
        if self.drag:
            if self.pending and self.drag[-1]==self.s:
                self.edit(b.zuschnitt,self.pending)
            self.drag = None

from AppKit import *
import Quartz as Q
import time
app=NSApplication.sharedApplication()
app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
screen=NSScreen.mainScreen()
class Panel(NSView):
    n=0
    def tick_(self,timer):
        pt=NSEvent.mouseLocation()
        n=int(pt.x<56 and 8<pt.x and 80<pt.y<144)
        if n!=self.n:
            self.n=n
            self.setNeedsDisplay_(True)
            print(time.time(),n,flush=True)
    def scrollWheel_(self,event):
        self.n+=1
        self.setNeedsDisplay_(True)
        print(time.time(),self.n,flush=True)
    def drawRect_(self,r):
        (NSColor.whiteColor() if self.n%2==0 else NSColor.blackColor()).set()
        NSRectFill(self.bounds())
        for i in range(0):
            NSString.stringWithString_(f'KVM latency test     Page {self.n}      Line {i}').drawAtPoint_withAttributes_((200,40*i+10),{NSFontAttributeName:NSFont.systemFontOfSize_(24),NSForegroundColorAttributeName:NSColor.blueColor()})
w=NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(((screen.frame().origin.x+816,screen.frame().origin.y+526),(96,64)),0,2,False)
w.setLevel_(NSFloatingWindowLevel)
w.setCollectionBehavior_(NSWindowCollectionBehaviorCanJoinAllSpaces | NSWindowCollectionBehaviorFullScreenAuxiliary)
w.setLevel_(NSStatusWindowLevel)
v=Panel.alloc().initWithFrame_(((0,0),(96,64)))
w.setContentView_(v)
w.setAcceptsMouseMovedEvents_(True)
w.orderFrontRegardless()
print('ready',flush=True)
def monitor(e):
    print("wheel",e.scrollingDeltaY(),flush=True)
    return e
mon=NSEvent.addLocalMonitorForEventsMatchingMask_handler_(NSEventMaskScrollWheel,monitor)
app.run()

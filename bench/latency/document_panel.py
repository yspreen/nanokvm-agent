from objc import super
from AppKit import *
import time
app=NSApplication.sharedApplication()
app.setActivationPolicy_(NSApplicationActivationPolicyAccessory)
class Paper(NSView):
    def isFlipped(self): return True
    def drawRect_(self,r):
        NSColor.whiteColor().set()
        NSRectFill(r)
        for i in range(60):
            s=f'{i+1:03}  '+['Lemon','Piano','Tiger','Garden','Forest','Paper','Window'][i%7]+f'  {(i*7919)%10000:04}'
            NSString.stringWithString_(s).drawAtPoint_withAttributes_((10,24*i+1),{NSFontAttributeName:NSFont.monospacedSystemFontOfSize_weight_(16,0),NSForegroundColorAttributeName:NSColor.blackColor()})
class Pane(NSScrollView):
    def scrollWheel_(self,e):
        super().scrollWheel_(e)
        print(time.time(),e.scrollingDeltaY(),self.contentView().bounds().origin.y,flush=True)
w=NSWindow.alloc().initWithContentRect_styleMask_backing_defer_(((744,438),(240,240)),0,2,False)
w.setLevel_(NSStatusWindowLevel)
v=Pane.alloc().initWithFrame_(((0,0),(240,240)))
v.setDocumentView_(Paper.alloc().initWithFrame_(((0,0),(240,1440))))
v.setVerticalScrollElasticity_(NSScrollElasticityNone)
w.setContentView_(v)
w.orderFrontRegardless()
v.documentView().scrollPoint_((0,480))
import Quartz as Q
Q.CGWarpMouseCursorPosition((961,558))
print("ready",w.windowNumber(),flush=True)
NSTimer.scheduledTimerWithTimeInterval_repeats_block_(420,False,lambda t:app.stop_(None))
app.run()

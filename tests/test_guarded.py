import unittest
from unittest.mock import Mock
from PIL import Image
from kvm.ground.guarded import locate


class Guard(unittest.TestCase):
    def check_case(self, point="640,360", box="690,390,750,420", crop="300,180,420,240", change=False):
        img = Image.new("RGB",(1920,1080))
        ctx = Mock()
        ctx.ask.side_effect=lambda prompt,images: {1280:point,1440:box,720:crop}[images[0].width]
        fresh = img.copy()
        if change:
            fresh.putpixel((960,540),(1,0,0))
        ctx.kvm.screenshot.return_value = fresh
        return locate(img,"Save",ctx)["x"]

    def test_center(self):
        self.assertEqual(self.check_case(),960)

    def test_wrappers(self):
        self.assertEqual(self.check_case(box="(690, 390, 750, 420)",point="[640,360]"),960)
        self.assertIsNone(self.check_case(point="(640,360]"))

    def test_rejections(self):
        for key,values in dict(point=["NONE","640,360 or 10,10","1280,720","-1,0","660,360"],
                               box=["719,404,722,409","750,420,690,390","NONE"],
                               crop=["0,0,20,20","NONE","360,210,361,211"],change=[True]).items():
            for value in values:
                with self.subTest(key=key,value=value):
                    self.assertIsNone(self.check_case(**{key:value}))

    def test_provider_failure(self):
        ctx=Mock()
        ctx.ask.side_effect=TimeoutError
        with self.assertRaises(TimeoutError):
            locate(Image.new('RGB',(1920,1080)),'Save',ctx)
        ctx.kvm.click.assert_not_called()

class Dispatch(unittest.TestCase):
    def test_mcp(self):
        from unittest.mock import patch
        from kvm import mcp_server as server
        import os
        with patch.dict(os.environ, KVM_STRATEGY="guarded"), patch.object(server,"kvm") as device, patch("kvm.llm.ask") as ask:
            k=device.return_value
            img=Image.new('RGB',(1920,1080))
            k.screenshot.return_value=img
            ask.side_effect=lambda prompt,images,**kw: ({1280:'640,360',1440:'690,390,750,420',720:'300,180,420,240'}[images[0].width],0.1)
            server.click_element('Save',double=True)
            server.click_element('Save',button='right')
            k.click.assert_not_called()
            k.screenshot.side_effect=[img,Image.new('RGB',img.size,'white')]
            server.click_element('Save')
            k.click.assert_not_called()
            k.screenshot.side_effect=None
            server.click_element('Save')
            k.click.assert_called_once_with(960,540,button='left',clicks=1)

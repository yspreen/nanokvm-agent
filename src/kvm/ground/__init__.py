"""Element-grounding strategies. Each module defines:

    def locate(img, instruction, ctx) -> dict
        img: PIL screenshot (1920x1080 from the KVM), instruction: what to click (natural language),
        ctx: Ctx (ctx.kvm for closed-loop strategies that move the pointer / re-screenshot; ctx.ask(...) for model calls).
        returns {"x": int, "y": int} (screen pixels) or {"x": None} if not found, plus any debug fields.
"""
import importlib, time
from kvm import llm


class Ctx:
    def __init__(self, kvm=None, model="sonnet"):
        self.kvm, self.model, self.calls, self.llm_s = kvm, model, 0, 0.0

    def ask(self, prompt, images=(), model=None, **kw):
        text, dt = llm.ask(prompt, images, model=model or self.model, **kw)
        self.calls += 1
        self.llm_s += dt
        return text


def get(name):
    return importlib.import_module(f"kvm.ground.{name}").locate

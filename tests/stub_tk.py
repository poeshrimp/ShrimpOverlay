"""Minimal tkinter stand-in so UI code paths can be smoke-tested headless (no Tk here)."""
import sys, types


class W:
    _ints = {"winfo_width": 600, "winfo_height": 500, "winfo_x": 10, "winfo_y": 10, "winfo_rootx": 10,
             "winfo_rooty": 10, "winfo_reqwidth": 100, "winfo_screenwidth": 1920, "winfo_screenheight": 1080}

    def __init__(self, *a, **k):
        self.opts = dict(k)
        self.master = a[0] if a and isinstance(a[0], W) else None

    def cget(self, k):
        return self.opts.get(k, "#101826")

    def configure(self, *a, **k):
        self.opts.update(k)
    config = configure

    def __getitem__(self, k):
        return self.opts.get(k)

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "tk":
            return self
        if name in W._ints:
            return lambda *a, **k: W._ints[name]
        if name in ("winfo_viewable", "winfo_ismapped", "winfo_exists"):
            return lambda *a, **k: True
        if name == "winfo_children":
            return lambda *a, **k: []
        if name == "yview":
            return lambda *a, **k: (0.0, 1.0)
        if name == "bbox":
            return lambda *a, **k: (0, 0, 10, 10)
        if name == "winfo_containing":
            return lambda *a, **k: None
        return lambda *a, **k: 1


class Var:
    def __init__(self, master=None, value=None, **k):
        self.v = value

    def get(self):
        return self.v if self.v is not None else ""

    def set(self, v):
        self.v = v

    def trace_add(self, *a, **k):
        pass


def install():
    tk = types.ModuleType("tkinter")
    for n in ("Tk", "Toplevel", "Frame", "Canvas", "Label", "Button", "Entry", "Checkbutton", "Text", "PhotoImage", "Menu"):
        setattr(tk, n, type(n, (W,), {}))
    tk.StringVar = tk.BooleanVar = tk.IntVar = Var
    tk.TclError = type("TclError", (Exception,), {})
    ttk = types.ModuleType("tkinter.ttk")
    ttk.Combobox = type("Combobox", (W,), {})
    ttk.Style = type("Style", (W,), {})
    tk.ttk = ttk
    sys.modules["tkinter"] = tk
    sys.modules["tkinter.ttk"] = ttk
    return tk

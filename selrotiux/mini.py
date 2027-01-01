"""Validated interactive mini-apps. The model supplies data, never code or URLs."""
from functools import partial
from html import escape
import json
import math

from .ai_library import plain
from .launcher import icon

PAGES = {"ai-apps","ai-mini"}
DESIGN = """Design a mini-app for offline use on Android. Return ONLY a JSON object without Markdown.
Use exactly {"title":"Short title","blocks":[...]} with one to five blocks, appropriate for the request.
Each block has one of these exact forms. Change the labels, values and contents to fit the request.
{"type":"counter","label":"Glasses","goal":8,"step":1}
{"type":"checklist","label":"Morning","items":["Stretch","Eat"]}
{"type":"convert","label":"Kilometers to miles","factor":0.621371,"offset":0}
{"type":"chart","label":"Hours per day","items":["Mon","Tue"],"values":[0,0]}
{"type":"cards","label":"Quiz","items":["Front 1","Front 2"],"answers":["Back 1","Back 2"]}
Counters start at zero. Goal and step are positive integers up to 1000000. Conversion is input times factor plus offset.
Arrays have 1 to 8 entries. Chart numbers are nonnegative. Strings are single-line plain text, under 60 characters.
No HTML, code, links, commands or extra fields. Never invent personal readings. If unsupported, return {}."""
EXAMPLE = {"title":"Study break","blocks":[
    {"type":"counter","label":"Focus sessions","goal":4,"step":1},
    {"type":"checklist","label":"Between sessions","items":["Stretch","Refill water","Rest your eyes"]},
    {"type":"chart","label":"Minutes by topic","items":["Reading","Practice","Review"],"values":[0,0,0]}]}
FIELDS = {"counter":{"goal","step"},"convert":{"factor","offset"},"chart":{"items","values"},
          "checklist":{"items"},"cards":{"items","answers"}}
ERROR = "Couldn’t build this design. Try a counter, checklist, chart, unit converter or flash cards."


def number(x):
    return type(x) in (float,int) and -1e9<=x<=1e9 and math.isfinite(x)


def validate(spec,secret=""):
    def label(text):
        if (not isinstance(text,str) or any(c in text for c in ("<",">","://","javascript:")) or
                plain(text,secret,72)!=text):
            raise ValueError(ERROR)
    if not isinstance(spec,dict) or set(spec)!={"title","blocks"}:
        raise ValueError(ERROR)
    label(spec["title"])
    if not isinstance(spec["blocks"],list) or not 1<=len(spec["blocks"])<=5:
        raise ValueError(ERROR)
    for item in spec["blocks"]:
        if not isinstance(item,dict) or not isinstance(item.get("type"),str):
            raise ValueError(ERROR)
        kind = item["type"]
        if kind not in FIELDS or set(item)!=FIELDS[kind]|{"label","type"}:
            raise ValueError(ERROR)
        label(item["label"])
        if kind=="counter":
            if not all(type(item[k]) is int and 1<=item[k]<=1000000 for k in ("goal","step")):
                raise ValueError(ERROR)
        elif kind=="convert":
            if not all(number(item[k]) for k in ("factor","offset")):
                raise ValueError(ERROR)
        else:
            entries = item["items"]
            if not isinstance(entries,list) or not 1<=len(entries)<=8:
                raise ValueError(ERROR)
            for text in entries:
                label(text)
            if kind in ("cards","chart"):
                values = item["answers" if kind=="cards" else "values"]
                if not isinstance(values,list) or len(values)!=len(entries):
                    raise ValueError(ERROR)
                for value in values:
                    if kind=="cards":
                        label(value)
                    elif not number(value) or value<0:
                        raise ValueError(ERROR)
    return spec


def parse(text,secret=""):
    if text.startswith(("\x60\x60\x60json\n","\x60\x60\x60\n")) and text.endswith("\x60\x60\x60"):
        text = text.split("\n",1)[1][:-3]
    try:
        return validate(json.loads(text),secret)
    except (ValueError,TypeError,RecursionError,OverflowError):
        raise ValueError(ERROR) from None


def initial(spec):
    values = []
    for block in spec["blocks"]:
        kind = block["type"]
        if kind=="chart":
            values.append(block["values"][:])
        elif kind=="checklist":
            values.append([False]*len(block["items"]))
        elif kind=="cards":
            values.append([0,False])
        else:
            values.append(0)
    return values


def check_values(spec,values):
    """Reject damaged or incompatible saved state before rendering any controls."""
    error = "Couldn’t read these saved values. Remove this mini-app or open a different one."
    if not isinstance(values,list) or len(values)!=len(spec["blocks"]):
        raise ValueError(error)
    for block,v in zip(spec["blocks"],values):
        kind = block["type"]
        if kind=="counter":
            ok = type(v) is int and 0<=v<=10**9
        elif kind=="convert":
            ok = number(v)
        elif kind=="cards":
            ok = (isinstance(v,list) and len(v)==2 and type(v[0]) is int and
                  0<=v[0]<len(block["items"]) and type(v[1]) is bool)
        else:
            ok = (isinstance(v,list) and len(v)==len(block["items"]) and
                  all(type(x) is bool if kind=="checklist" else number(x) and x>=0 for x in v))
        if not ok:
            raise ValueError(error)
    return values


def ring(count,total):
    ratio = min(100,100*count/total)
    return ('<svg class="mini-ring" viewBox="0 0 48 48" aria-hidden="true"><circle cx="24" cy="24" r="19" opacity=".15"/>'
            f'<circle cx="24" cy="24" r="19" pathLength="100" stroke-dasharray="{ratio:.2f} 100" transform="rotate(-90 24 24)"/></svg>')


class Apps:
    def __init__(self,assistant):
        self.a = assistant
        self.p = assistant.p
        self.store = assistant.library.store
        self.b = self.p.button

    def preview(self,spec):
        self.spec = validate(spec,self.a.key)
        self.values = initial(spec)
        self.key = None
        self.p.show("ai-mini")

    def generated(self,reply):
        self.preview(parse(reply,self.a.key))

    def open(self,key):
        _,data = self.store.get("app",key)
        try:
            spec = validate(data["spec"])
            values = check_values(spec,data["values"])
        except (KeyError,ValueError,TypeError):
            if self.p.session.page!="ai-record":
                self.a.library.record("app",key)
            raise ValueError("Can’t read this mini-app. Choose Back or remove the saved copy.") from None
        self.spec,self.values = spec,values
        self.key = key
        self.p.show("ai-mini")

    def save(self):
        self.key = self.store.save("app",self.spec["title"],{"spec":self.spec,"values":self.values},self.key)

    def change(self,i,delta=0):
        block,value = self.spec["blocks"][i],self.values[i]
        kind = block["type"]
        if kind=="counter":
            self.values[i] = max(0,min(10**9,value+delta*block["step"]))
        elif kind=="checklist":
            value[delta] = not value[delta]
        elif kind=="cards":
            self.values[i] = [(value[0]+delta)%len(block["items"]),False if delta else not value[1]]
        else:
            title = block["label"] if kind=="convert" else block["items"][delta]
            result = self.p.window.prompt(title,[("value","Enter a number")])
            if result is None:
                return
            try:
                n = float(result["value"])
                if not number(n) or (kind=="chart" and n<0):
                    raise ValueError()
            except ValueError:
                raise ValueError("Use a finite number up to one billion. Chart values must be positive or zero.") from None
            if kind=="convert":
                self.values[i] = n
            else:
                value[delta] = n
        self.p.launcher.focus = f"mini-{i}-{delta}"
        if self.key:
            self.save()

    def reset(self):
        self.values = initial(self.spec)
        if self.key:
            self.save()

    def block(self,i,block):
        value,kind = self.values[i],block["type"]
        def btn(text,delta=0,css=""):
            return self.b(f"mini-{i}-{delta}",text,partial(self.change,i,delta),css)
        html = f'<section id="row-mini-{i}" class="mini-block m-{kind}"><h2>'+escape(block["label"])+'</h2>'
        if kind=="counter":
            html += '<div class="mini-count">'+ring(value,block["goal"])+'<strong>'+str(value)+'</strong> / '+str(block["goal"])+'</div>'
            html += '<div class="mini-buttons">'+btn("− "+str(block["step"]),-1)+btn("+ "+str(block["step"]),1)+'</div>'
        elif kind=="checklist":
            html += f"<small>{sum(value)} of {len(value)} done</small>"
            for j,label in enumerate(block["items"]):
                html += btn(("✓ " if value[j] else "○ ")+escape(label),j,"done" if value[j] else "")
        elif kind=="convert":
            factor,offset = block["factor"],block["offset"]
            html += f'<strong>{value*factor+offset:,.8g}</strong><small>{value:g} × {factor:g} + ({offset:g})</small>'
            html += btn("Enter value")
        elif kind=="cards":
            index,flip = value
            html += f'<small>{index+1} / {len(block["items"])} · '+("Answer" if flip else "Question")+"</small>"
            html += '<p>'+escape(block["answers" if flip else "items"][index])+'</p>'
            html += '<div class="mini-buttons">'+btn("Flip")+btn("Next",1)+'</div>'
        else:
            scale = max(value) or 1
            for j,label in enumerate(block["items"]):
                html += btn('<span>'+escape(label)+f'<i style="width:{100*value[j]/scale:.2f}%"></i></span><b>{value[j]:g}</b>',j)
            html += "<small>Tap a row to edit its value.</small>"
        return html+"</section>"

    def page(self,page):
        b = self.b
        if page=="ai-apps":
            html = '<h1>Mini-apps</h1><div class="ai-guide"><h2>Make a small tool</h2><p>Try a daily tracker, study cards, an editable chart or a unit converter.</p>'
            html += b("generate",icon("chat")+"Describe a mini-app",partial(self.a.create,"mini"),"primary")+"</div>"
            html += self.a.option("sample-app","Study break","Try an offline example",partial(self.preview,EXAMPLE),"layers")
            for key,title,_,_ in self.store.rows("app"):
                html += self.a.option("app-"+str(key),title,"Saved on this phone",partial(self.open,key),"star")
            return html
        html = '<small>'+("Saved · changes stay on this phone" if self.key else "Preview · save to keep changes")+"</small>"
        html += "<h1>"+escape(self.spec["title"])+"</h1>"
        if not self.key:
            html += b("keep","Save mini-app",self.save,"primary")
        html += "".join(self.block(i,item) for i,item in enumerate(self.spec["blocks"]))
        html += '<small>Runs offline. Check generated content and formulas before relying on them.</small>'
        html += '<details><summary>Manage</summary>'+b("reset-app","Reset all values",self.reset,"secondary")
        if self.key:
            html += b("remove-app","Remove…",partial(self.a.library.record,"app",self.key),"secondary")
        return html+"</details>"

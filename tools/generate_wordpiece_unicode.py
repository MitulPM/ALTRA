"""Reproducible Unicode 15.0.0 static data, no runtime Python dependency."""
import unicodedata as u
from pathlib import Path
assert u.unidata_version=="15.0.0"
def ranges(pred):
 out=[];start=None
 for cp in range(0x110000):
  ok=pred(cp)
  if ok and start is None:start=cp
  if not ok and start is not None:out.append((start,cp-1));start=None
 if start is not None:out.append((start,0x10ffff))
 return ",".join(f"{a}:{b}" for a,b in out)
p=Path("src/wordpiece_unicode.blood")
data=[]
for cp in range(0x110000):
 if 0xd800<=cp<=0xdfff:continue
 c=chr(cp);n="".join(x for x in u.normalize("NFD",c.lower()) if u.category(x)!="Mn")
 if c!=n:
  data.append(f"{cp}:"+",".join(str(ord(x)) for x in n))
text="namespace altra.wordpiece\n\n// Generated Unicode 15.0.0 data; see tools/generate_wordpiece_unicode.py.\n"
text+='priv const WP_NORMAL:str="""\n'+"\n".join(data)+'\n"""\n'
for name,pred in [("WP_PUNCT",lambda n:u.category(chr(n)).startswith("P")),("WP_SPACE",lambda n:u.category(chr(n))=="Zs"),("WP_CONTROL",lambda n:u.category(chr(n)) in ("Cc","Cf")),("WP_UNSUPPORTED_MARK",lambda n:u.category(chr(n))!="Mn" and u.combining(chr(n))!=0)]:
 text+=f'priv const {name}:str="{ranges(pred)}"\n'
p.write_text(text)

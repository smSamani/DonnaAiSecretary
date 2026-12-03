"""Pure text helpers shared by the repository (chunking) and retrieval (matching)."""
from __future__ import annotations
import re, unicodedata

# Persian (U+06F0..) and Arabic-Indic (U+0660..) digits -> ASCII.
_DIGITS={chr(base+i):str(i) for base in (0x06F0,0x0660) for i in range(10)}
# Arabic yeh/kaf/alef maksura -> Persian forms, ZWNJ -> space, ZWJ and tatweel removed.
_MAP=str.maketrans({'ي':'ی','ك':'ک','ى':'ی','‌':' ','‍':'','ـ':'',**_DIGITS})
_MARKS=re.compile('[ً-ٰٟ]')  # Arabic harakat; \w would otherwise split words on them

def normalize(s):
    s=unicodedata.normalize('NFKC',s or '').casefold().translate(_MAP)
    return ' '.join(re.findall(r'\w+',_MARKS.sub('',s)))

def label(field):
    return field.replace('_',' ').capitalize()

def chunk_text(text,size=700,overlap=100):
    """Paragraph(line)-aware packing into chunks of at most `size` characters.
    Lines are kept whole where possible; a single over-long line is split with `overlap`."""
    lines=[p.strip() for p in re.split(r'\n+',text or '') if p.strip()]
    chunks=[];cur=''
    for line in lines:
        pieces=[];start=0
        while True:
            pieces.append(line[start:start+size])
            if start+size>=len(line):break
            start+=size-overlap
        for piece in pieces:
            if cur and len(cur)+1+len(piece)>size:
                chunks.append(cur);cur=piece
            else:
                cur=f'{cur}\n{piece}' if cur else piece
    if cur:chunks.append(cur)
    return chunks

def chunk_header(company,role,kind,stamp=None):
    """Context prefix so every chunk names its case: 'Company – Role – kind – date'."""
    return ' – '.join(x for x in (company,role,kind,stamp) if x)

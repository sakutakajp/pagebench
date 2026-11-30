"""Only exact reviewed component manifests from the packaged DataPack are eligible."""
import base64
import hashlib
import json
import struct
import zlib

# Manifest and DER SHA-256, independently extracted from Debian Chromium 154.
# A different Chrome package must prove the same document before attribution.
CATALOG = (
    ("SPEECH","dfcc24ca40f2be448b8a3d303b785d4147604f3ff50565f0fa0013ea22bee3eb",
     "586d585ed81baed0f87ca50acb6a1a25da1bf5464d07160cd5cc5f7068e468a2","service_worker.js"),
    ("GEMINI","f6ae75ca8701484f6394befb2969e922dea1fd440395796d341d6893c811884a",
     "03c229ace2a535be26669563023e3a3507ab56fc67ba57ae335da90629297ba7","background.js"))
def digest(b):return hashlib.sha256(b).hexdigest()

def catalog(path):
    if path.stat().st_size>80_000_000: raise ValueError("PACK")
    data=path.read_bytes()
    if len(data)<18 or struct.unpack_from("<I",data)[0]!=5: raise ValueError("PACK")
    count,aliases=struct.unpack_from("<HH",data,8)
    start=12+6*(count+1)+4*aliases
    entries=[struct.unpack_from("<HI",data,12+i*6) for i in range(count+1)]
    offsets=[r[1] for r in entries]
    if offsets!=sorted(offsets) or offsets[0]<start or offsets[-1]!=len(data):raise ValueError("PACK")
    found={}
    for lo,hi in zip(offsets,offsets[1:]):
        if not 0<hi-lo<=8192:continue
        buf=data[lo:hi]
        if buf.startswith(b'\x1f\x8b'):
            dec=zlib.decompressobj(31)
            try:buf=dec.decompress(buf,32768)
            except zlib.error:continue
            if not dec.eof or dec.unused_data:continue
        if b'"manifest_version"' not in buf:continue
        h=digest(buf)
        for label,manifest,key,pathpart in CATALOG:
            if h!=manifest:continue
            obj=json.loads(buf)
            if obj.get("manifest_version")!=3 or digest(base64.b64decode(obj["key"],validate=True))!=key or obj["background"]["service_worker"]!=pathpart:
                raise ValueError("MANIFEST")
            ext="".join(chr(97+int(c,16)) for c in key[:32])
            url="chrome-extension://"+ext+"/"+pathpart
            if url in found:raise ValueError("DUPLICATE")
            found[url]=label
    return found

def origin(url,known):
    if not isinstance(url,str) or not url or len(url)>8192:return "MISSING_OR_INVALID"
    if url in known:return known[url]
    for label,_,key,entry in CATALOG:
        host="chrome-extension://"+"".join(chr(97+int(c,16)) for c in key[:32])+"/"
        if url==host+entry:return label+"_ENTRY_UNATTESTED"
        if url.startswith(host):return label+"_OTHER_ENTRY"
    if url.startswith("chrome-extension://"):return "UNVERIFIED_EXTENSION"
    if url.startswith(("http://","https://")):return "WEB"
    return "OTHER"

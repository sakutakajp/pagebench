"""Decode only the expected headless Chrome viewport in memory with system libpng."""
import ctypes as c
import base64
from struct import unpack

class Image(c.Structure):
    _fields_ = [('opaque', c.c_void_p), ('version', c.c_uint32), ('width', c.c_uint32),
                ('height', c.c_uint32), ('format', c.c_uint32), ('flags', c.c_uint32),
                ('entries', c.c_uint32), ('error', c.c_uint32), ('message', c.c_char * 64)]

def rgba(encoded, *, width=721, heights=(1440, 1441)):
    if not isinstance(encoded, str) or not 0 < len(encoded) < 900_000:
        raise ValueError('PNG_SIZE')
    png = base64.b64decode(encoded, validate=True)
    if png[:8] != b'\x89PNG\r\n\x1a\n' or png[12:16] != b'IHDR' or len(png) < 33:
        raise ValueError('PNG_HEADER')
    w, h = unpack('>II', png[16:24])
    if w != width or h not in heights:
        raise ValueError('PIXEL_VIEWPORT')
    lib = c.CDLL('libpng16.so.16')
    p = c.POINTER(Image)
    lib.png_image_begin_read_from_memory.argtypes = [p,c.c_void_p,c.c_size_t]
    lib.png_image_finish_read.argtypes = [p,c.c_void_p,c.c_void_p,c.c_int32,c.c_void_p]
    lib.png_image_free.argtypes = [p]
    lib.png_image_free.restype = None
    image = Image(version=1)
    try:
        if not lib.png_image_begin_read_from_memory(c.byref(image), png, len(png)) or (image.width,image.height) != (w,h):
            raise ValueError('PNG_DECODE')
        image.format = 3  # PNG_FORMAT_RGBA
        buf = c.create_string_buffer(w*h*4)
        if not lib.png_image_finish_read(c.byref(image), None, buf, 0, None):
            raise ValueError('PNG_DECODE')
        return buf.raw
    finally:
        lib.png_image_free(c.byref(image))

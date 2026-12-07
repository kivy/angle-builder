"""Check that a Windows ANGLE build renders, without any other library.

Usage: python egl_smoke.py <folder with libEGL.dll and libGLESv2.dll>
                           [--warp]

Creates a D3D11 display (WARP, the software rasterizer, with --warp), draws
a red triangle over a pbuffer with a shader, reads the pixel back, and
prints the renderer and the d3dcompiler that was loaded. Exits non-zero on
any failure.
"""
import ctypes
import os
import platform
import sys
from ctypes import c_char_p, c_int, c_uint, c_void_p, wintypes

EGL_NONE = 0x3038
EGL_PLATFORM_ANGLE_ANGLE = 0x3202
EGL_PLATFORM_ANGLE_TYPE_ANGLE = 0x3203
EGL_PLATFORM_ANGLE_TYPE_D3D11_ANGLE = 0x3208
EGL_PLATFORM_ANGLE_DEVICE_TYPE_ANGLE = 0x3209
EGL_PLATFORM_ANGLE_DEVICE_TYPE_D3D_WARP_ANGLE = 0x320B
EGL_RED_SIZE, EGL_GREEN_SIZE, EGL_BLUE_SIZE = 0x3024, 0x3023, 0x3022
EGL_SURFACE_TYPE, EGL_PBUFFER_BIT = 0x3033, 0x0001
EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT = 0x3040, 0x0004
EGL_WIDTH, EGL_HEIGHT = 0x3057, 0x3056
EGL_CONTEXT_CLIENT_VERSION = 0x3098

GL_VERTEX_SHADER, GL_FRAGMENT_SHADER = 0x8B31, 0x8B30
GL_COMPILE_STATUS, GL_LINK_STATUS = 0x8B81, 0x8B82
GL_RENDERER, GL_VERSION = 0x1F01, 0x1F02
GL_TRIANGLES, GL_FLOAT = 0x0004, 0x1406
GL_RGBA, GL_UNSIGNED_BYTE = 0x1908, 0x1401
GL_COLOR_BUFFER_BIT = 0x4000

VERTEX = b"attribute vec2 pos; void main() { gl_Position = vec4(pos, 0, 1); }"
FRAGMENT = b"precision mediump float; void main() { gl_FragColor = vec4(1, 0, 0, 1); }"


def attribs(*values):
    return (c_int * (len(values) + 1))(*values, EGL_NONE)


def loaded(substring):
    psapi = ctypes.WinDLL("psapi")
    kernel32 = ctypes.WinDLL("kernel32")
    kernel32.GetCurrentProcess.restype = wintypes.HANDLE
    psapi.EnumProcessModules.argtypes = [
        wintypes.HANDLE, ctypes.POINTER(wintypes.HMODULE), wintypes.DWORD,
        ctypes.POINTER(wintypes.DWORD)]
    psapi.GetModuleFileNameExW.argtypes = [
        wintypes.HANDLE, wintypes.HMODULE, wintypes.LPWSTR, wintypes.DWORD]
    process = kernel32.GetCurrentProcess()
    modules = (wintypes.HMODULE * 1024)()
    needed = wintypes.DWORD()
    psapi.EnumProcessModules(process, modules, ctypes.sizeof(modules),
                             ctypes.byref(needed))
    found = []
    for handle in modules[:needed.value // ctypes.sizeof(wintypes.HMODULE)]:
        name = ctypes.create_unicode_buffer(1024)
        psapi.GetModuleFileNameExW(process, handle, name, 1024)
        if substring in name.value.lower():
            found.append(name.value)
    return found


def main():
    folder = os.path.abspath(sys.argv[1])
    warp = "--warp" in sys.argv[2:]
    egl = ctypes.CDLL(os.path.join(folder, "libEGL.dll"))
    gl = ctypes.CDLL(os.path.join(folder, "libGLESv2.dll"))

    egl.eglGetProcAddress.restype = c_void_p
    egl.eglGetProcAddress.argtypes = [c_char_p]
    get_platform_display = ctypes.CFUNCTYPE(c_void_p, c_uint, c_void_p,
                                            c_void_p)(
        egl.eglGetProcAddress(b"eglGetPlatformDisplayEXT"))
    for name, restype in (("eglInitialize", c_uint),
                          ("eglChooseConfig", c_uint),
                          ("eglCreatePbufferSurface", c_void_p),
                          ("eglCreateContext", c_void_p),
                          ("eglMakeCurrent", c_uint),
                          ("eglGetError", c_int)):
        getattr(egl, name).restype = restype
    egl.eglInitialize.argtypes = [c_void_p, c_void_p, c_void_p]
    egl.eglChooseConfig.argtypes = [c_void_p, c_void_p, c_void_p, c_int,
                                    c_void_p]
    egl.eglCreatePbufferSurface.argtypes = [c_void_p, c_void_p, c_void_p]
    egl.eglCreateContext.argtypes = [c_void_p, c_void_p, c_void_p, c_void_p]
    egl.eglMakeCurrent.argtypes = [c_void_p, c_void_p, c_void_p, c_void_p]
    gl.glGetString.restype = c_char_p
    gl.glCreateShader.restype = c_uint
    gl.glCreateProgram.restype = c_uint
    gl.glVertexAttribPointer.argtypes = [c_uint, c_int, c_uint, c_uint,
                                         c_int, c_void_p]

    display_attribs = [EGL_PLATFORM_ANGLE_TYPE_ANGLE,
                       EGL_PLATFORM_ANGLE_TYPE_D3D11_ANGLE]
    if warp:
        display_attribs += [EGL_PLATFORM_ANGLE_DEVICE_TYPE_ANGLE,
                            EGL_PLATFORM_ANGLE_DEVICE_TYPE_D3D_WARP_ANGLE]
    display = get_platform_display(EGL_PLATFORM_ANGLE_ANGLE, None,
                                   attribs(*display_attribs))
    major, minor = c_int(), c_int()
    assert display and egl.eglInitialize(display, ctypes.byref(major),
                                         ctypes.byref(minor)), \
        "eglInitialize failed: 0x%x" % egl.eglGetError()

    config, count = c_void_p(), c_int()
    egl.eglChooseConfig(display, attribs(
        EGL_RED_SIZE, 8, EGL_GREEN_SIZE, 8, EGL_BLUE_SIZE, 8,
        EGL_SURFACE_TYPE, EGL_PBUFFER_BIT,
        EGL_RENDERABLE_TYPE, EGL_OPENGL_ES2_BIT),
        ctypes.byref(config), 1, ctypes.byref(count))
    assert count.value == 1, "no config: 0x%x" % egl.eglGetError()
    surface = egl.eglCreatePbufferSurface(display, config, attribs(
        EGL_WIDTH, 64, EGL_HEIGHT, 64))
    context = egl.eglCreateContext(display, config, None, attribs(
        EGL_CONTEXT_CLIENT_VERSION, 2))
    assert surface and context and egl.eglMakeCurrent(
        display, surface, surface, context), \
        "context failed: 0x%x" % egl.eglGetError()

    program = gl.glCreateProgram()
    for kind, source in ((GL_VERTEX_SHADER, VERTEX),
                         (GL_FRAGMENT_SHADER, FRAGMENT)):
        shader = gl.glCreateShader(kind)
        gl.glShaderSource(shader, 1, ctypes.byref(c_char_p(source)), None)
        gl.glCompileShader(shader)
        ok = c_int()
        gl.glGetShaderiv(shader, GL_COMPILE_STATUS, ctypes.byref(ok))
        assert ok.value, "shader compile failed"
        gl.glAttachShader(program, shader)
    gl.glBindAttribLocation(program, 0, b"pos")
    gl.glLinkProgram(program)
    ok = c_int()
    gl.glGetProgramiv(program, GL_LINK_STATUS, ctypes.byref(ok))
    assert ok.value, "program link failed"

    vertices = (ctypes.c_float * 6)(-1, -1, 3, -1, -1, 3)
    gl.glViewport(0, 0, 64, 64)
    gl.glClearColor(ctypes.c_float(0), ctypes.c_float(0), ctypes.c_float(1),
                    ctypes.c_float(1))
    gl.glClear(GL_COLOR_BUFFER_BIT)
    gl.glUseProgram(program)
    gl.glEnableVertexAttribArray(0)
    gl.glVertexAttribPointer(0, 2, GL_FLOAT, 0, 0, vertices)
    gl.glDrawArrays(GL_TRIANGLES, 0, 3)
    pixel = (ctypes.c_ubyte * 4)()
    gl.glReadPixels(32, 32, 1, 1, GL_RGBA, GL_UNSIGNED_BYTE, pixel)

    print("machine:", platform.machine(), platform.architecture()[0])
    print("EGL:", "%d.%d" % (major.value, minor.value))
    print("renderer:", gl.glGetString(GL_RENDERER).decode())
    print("version:", gl.glGetString(GL_VERSION).decode())
    print("pixel:", list(pixel))
    print("d3dcompiler:", loaded("d3dcompiler"))
    assert list(pixel) == [255, 0, 0, 255], "wrong pixel"
    print("OK")


if __name__ == "__main__":
    main()

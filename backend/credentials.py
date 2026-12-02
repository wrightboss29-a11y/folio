"""Private service credentials, deliberately separate from exports and frontend state."""
import json
import os
from pathlib import Path
import re
import tempfile

_DPAPI_MARKER=b'FOLIO-DPAPI1\n'

def _dpapi(value,protect):
    """Protect credentials for the current Windows user; never prompt for UI."""
    import ctypes
    from ctypes import wintypes
    class DataBlob(ctypes.Structure):
        _fields_=[('cbData',wintypes.DWORD),('pbData',ctypes.POINTER(ctypes.c_byte))]
    source_buffer=ctypes.create_string_buffer(value)
    source=DataBlob(len(value),ctypes.cast(source_buffer,ctypes.POINTER(ctypes.c_byte)))
    target=DataBlob()
    crypt32=ctypes.WinDLL('crypt32',use_last_error=True)
    if protect:
        fn=crypt32.CryptProtectData
        fn.argtypes=[ctypes.POINTER(DataBlob),wintypes.LPCWSTR,ctypes.POINTER(DataBlob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(DataBlob)]
        fn.restype=wintypes.BOOL
        ok=fn(ctypes.byref(source),'Folio provider credentials',None,None,None,0x1,ctypes.byref(target))
    else:
        fn=crypt32.CryptUnprotectData
        description=wintypes.LPWSTR()
        fn.argtypes=[ctypes.POINTER(DataBlob),ctypes.POINTER(wintypes.LPWSTR),ctypes.POINTER(DataBlob),ctypes.c_void_p,ctypes.c_void_p,wintypes.DWORD,ctypes.POINTER(DataBlob)]
        fn.restype=wintypes.BOOL
        ok=fn(ctypes.byref(source),ctypes.byref(description),None,None,None,0x1,ctypes.byref(target))
    if not ok:raise ctypes.WinError(ctypes.get_last_error())
    try:return ctypes.string_at(target.pbData,target.cbData)
    finally:
        kernel32=ctypes.WinDLL('kernel32',use_last_error=True);kernel32.LocalFree.argtypes=[ctypes.c_void_p];kernel32.LocalFree.restype=ctypes.c_void_p
        kernel32.LocalFree(ctypes.cast(target.pbData,ctypes.c_void_p))

def load(directory):
    path=Path(directory)/'provider-credentials.json'
    if not path.exists():return {}
    raw=path.read_bytes()
    if raw.startswith(_DPAPI_MARKER):
        # A Windows data folder can be copied to macOS for the D:-independent
        # source launcher. Its DPAPI blob cannot be unlocked there; keep the
        # file untouched and let the user enter portable-machine keys again.
        if os.name!='nt':return {}
        raw=_dpapi(raw[len(_DPAPI_MARKER):],False)
    return json.loads(raw.decode('utf-8'))

def has_foreign_protected_credentials(directory):
    """Tell a non-Windows UI when a copied Windows key file needs re-entry."""
    if os.name=='nt':return False
    try:return (Path(directory)/'provider-credentials.json').read_bytes().startswith(_DPAPI_MARKER)
    except OSError:return False

def _save(directory,values):
    directory=Path(directory);raw=json.dumps(values,separators=(',',':')).encode('utf-8')
    if os.name=='nt':raw=_dpapi(raw,True);raw=_DPAPI_MARKER+raw
    fd,tmp=tempfile.mkstemp(dir=directory,prefix='.provider-')
    try:
        with os.fdopen(fd,'wb') as f:f.write(raw)
        try:os.chmod(tmp,0o600)
        except OSError:pass
        os.replace(tmp,directory/'provider-credentials.json')
    finally:
        if os.path.exists(tmp):os.unlink(tmp)

def save_market_key(directory,value):
    if not isinstance(value,str) or not re.fullmatch(r'[A-Za-z0-9_.-]{12,250}',value):raise ValueError('Enter a valid market-data API key')
    values=load(directory);values['massive_api_key']=value;_save(directory,values)

def save_alpaca_keys(directory,key,secret):
    """Store personal Alpaca data credentials beside the existing provider key."""
    if not isinstance(key,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,160}',key):raise ValueError('Enter a valid Alpaca key ID')
    if not isinstance(secret,str) or not re.fullmatch(r'[A-Za-z0-9_-]{8,200}',secret):raise ValueError('Enter a valid Alpaca secret key')
    values=load(directory);values['alpaca_key_id']=key;values['alpaca_secret_key']=secret;_save(directory,values)
